"""The glossary judge (Part 2): the question a stage asks, the one request that rules on it, the verdict read back."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.db.models import GlossaryEntry, GlossaryForm, Line, Project
from app.engines.kirikiri.ks_parser import ParserConfig
from app.glossary_forms import ENTRY_ACTIONS, KIND_FLEXIBLE, entry_hints, forms_of, notes_for_lines
from app.translation.chunker import build_context, format_context
from app.translation.escalate import over_budget
from app.translation.judge_evidence import judge_evidence
from app.translation.names import EMPTY, _glossary_line, characters_block
from app.translation.prompt import LANG_NAMES, active_template, render
from app.translation.runners import ChunkRequest, Reply

JUDGE_HISTORY, JUDGE_PREVIEW = 3, 2
MAX_OPTIONS = 2
LETTERS = ("A", "B")
UNUSABLE = "Judge answer unusable"
EVIDENCE_CUT = "(evidence left out: the request would be too long)"


@dataclass(frozen=True)
class Option:
    text: str
    form: str
    reason: str
    make_flexible: bool = False


@dataclass(frozen=True)
class Ask:
    line_id: int
    entry_id: int
    baseline: str
    options: tuple[Option, ...]


@dataclass(frozen=True)
class Verdict:
    line_id: int
    entry_id: int
    pick: int  # 0 is the baseline, 1 option A, 2 option B
    action: str
    when_note: str
    suggestion: str
    reason: str


def _is_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and -(2**63) <= value < 2**63


def _parse_option(raw: object, baseline: str) -> Option | None:
    if not isinstance(raw, Mapping):
        return None
    text, form, reason = raw.get("text"), raw.get("form"), raw.get("reason")
    if not all(isinstance(value, str) for value in (text, form, reason)):
        return None
    if not form.strip() or not reason.strip() or text.strip().casefold() == baseline.strip().casefold():
        return None
    if form.strip().casefold() not in text.casefold():
        return None
    return Option(text, form.strip(), reason.strip(), raw.get("make_flexible") is True)


def parse_ask(db: Session, line: Line, reply: Reply, *, stage: str, baseline: str) -> Ask | None:
    """The stage's question about one entry in one line, or None when it is malformed or breaks a rule."""
    raw = reply.extra.get("ask") if isinstance(reply.extra, Mapping) else None
    if stage not in ("review", "fluency", "escalate") or not isinstance(raw, Mapping):
        return None
    entry_id, raw_options = raw.get("entry"), raw.get("options")
    if not _is_id(entry_id) or not isinstance(raw_options, list) or not 1 <= len(raw_options) <= MAX_OPTIONS:
        return None
    entry = db.get(GlossaryEntry, entry_id)
    if entry is None:
        return None
    options = tuple(_parse_option(item, baseline) for item in raw_options)
    if None in options:
        return None
    if stage == "review":
        listed = {form.casefold() for form in forms_of(db, entry)}
        if len(options) != 1 or options[0].form.casefold() not in listed:
            return None
    if entry.kind == KIND_FLEXIBLE and any(option.make_flexible for option in options):
        return None
    return Ask(line.id, entry.id, baseline, options)


def parse_verdict(ask: Ask, reply: Reply | None) -> Verdict:
    """Never raises: an answer that cannot be used keeps the baseline and writes nothing."""
    reason = (reply.text or "").strip() if reply is not None else ""
    raw = reply.extra.get("verdict") if reply is not None and isinstance(reply.extra, Mapping) else None

    def unusable(why: str) -> Verdict:
        return Verdict(ask.line_id, ask.entry_id, 0, "none", "", "", f"{UNUSABLE}: {why}")

    if not isinstance(raw, Mapping):
        return unusable("no verdict")
    pick, action = raw.get("pick"), raw.get("action")
    when_note, suggestion = raw.get("when_note") or "", raw.get("suggestion") or ""
    if raw.get("entry") not in (None, ask.entry_id):
        return unusable("it names another entry")
    if isinstance(pick, bool) or not isinstance(pick, int) or not 0 <= pick <= len(ask.options):
        return unusable("the pick is not a listed option")
    if action not in ENTRY_ACTIONS:
        return unusable("the action is unknown")
    if not isinstance(when_note, str) or not isinstance(suggestion, str):
        return unusable("a note is not text")
    if action == "suggest":
        pick = 0  # Builder check 1: a pick needs an entry write, and a suggestion is not one
    if action in ("add", "make_flexible") and (pick == 0 or not when_note.strip()):
        return unusable("a glossary write needs a picked option and a when-note")
    if action == "none" and pick != 0:
        return unusable("a pick needs a glossary write")
    return Verdict(ask.line_id, ask.entry_id, pick, action, when_note.strip(), suggestion.strip(), reason)


def _glossary_text(db: Session, entries: Sequence[GlossaryEntry]) -> str:
    rows = []
    for entry in entries:
        forms = (
            db.query(GlossaryForm).filter(GlossaryForm.entry_id == entry.id, GlossaryForm.status.in_(("listed", "pending")))
            .order_by(GlossaryForm.id).all()
            if entry.kind == KIND_FLEXIBLE
            else None
        )
        rows.append(_glossary_line(entry, forms, entry_hints(db, entry)))
    return "\n".join(rows) or EMPTY


def _line_item(ask: Ask, context_line, draft_notes: str) -> dict:
    return {
        "id": str(ask.line_id),
        "speaker": context_line.speaker,
        "text": context_line.source,
        "baseline": ask.baseline,
        "options": [
            {"letter": letter, "text": option.text, "form": option.form, "reason": option.reason,
             "make_flexible": option.make_flexible}
            for letter, option in zip(LETTERS, ask.options)
        ],
        "entry": ask.entry_id,
        "draft_notes": draft_notes,
    }


def build_judge_request(
    db: Session, project: Project, lines: Sequence[Line], asks: Sequence[Ask], config: ParserConfig
) -> ChunkRequest:
    """One request for every ask of a chunk. Over the agy command-line limit the evidence is the part that goes."""
    template = active_template(db, "judge")
    asked = {ask.line_id for ask in asks}
    chunk = [line for line in lines if line.id in asked]
    context = build_context(db, chunk, config, history_lines=JUDGE_HISTORY, preview_lines=JUDGE_PREVIEW)
    by_id = {line.id: line for line in context.lines}
    notes = notes_for_lines(db, asked)
    entries = [e for e in (db.get(GlossaryEntry, i) for i in dict.fromkeys(ask.entry_id for ask in asks)) if e]
    items = [
        _line_item(ask, by_id[ask.line_id],
                   " ".join(note for entry_id, note in notes.get(ask.line_id, []) if entry_id == ask.entry_id))
        for ask in asks
    ]
    base = {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "characters": characters_block(db, context),
        "glossary": _glossary_text(db, entries),
        "history": format_context(context.history, with_translation=True),
        "preview": format_context(context.preview, with_translation=True),
        "lines": json.dumps(items, ensure_ascii=False),
    }

    def render_request(evidence: str) -> ChunkRequest:
        values = {**base, "evidence": evidence}
        return ChunkRequest(render(template.system, values), render(template.user, values), tuple(by_id))

    request = render_request(judge_evidence(db, entries, asked))
    return render_request(EVIDENCE_CUT) if over_budget(request) else request
