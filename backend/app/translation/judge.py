"""The glossary judge (Part 2): the question a stage asks, the one request that rules on it, the verdict read back."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.semantic_macros import with_semantic_rules
from app.db.models import AiResponse, GlossaryEntry, GlossaryForm, Line, Project
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import macro_problems, mask, mask_for_line, mask_translation, unmask
from app.glossary_forms import ENTRY_ACTIONS, KIND_FLEXIBLE, JudgeWrite, entry_hints, forms_of, judge_write, notes_for_lines
from app.translation.chunker import build_context, format_context
from app.translation.escalate import over_budget
from app.translation.judge_evidence import judge_evidence
from app.translation.names import EMPTY, _glossary_line, characters_block, plain_source
from app.translation.prompt import LANG_NAMES, TemplateText, active_template, render
from app.translation.response_schemas import judge_item, typed
from app.translation.runners import ChunkRequest, Reply, RunnerResult

JUDGE_HISTORY, JUDGE_PREVIEW = 3, 2
MAX_OPTIONS = 2
LETTERS = ("A", "B")
UNUSABLE = "Judge answer unusable"
NO_REASON = "no reason given"
TALLY_KEYS = ("asked", "picked", "added", "made_flexible", "suggested", "flagged", "baseline", "failed")
TOO_LONG = "Judge request too long"
ASKING_STAGES = ("review", "fluency", "escalate")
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


def parse_ask(
    db: Session, line: Line, reply: Reply, *, stage: str, baseline: str, config: ParserConfig | None = None
) -> Ask | None:
    """The stage's question about one entry in one line, or None when it is malformed or breaks a rule."""
    raw = reply.extra.get("ask") if isinstance(reply.extra, Mapping) else None
    if stage not in ("review", "fluency", "escalate") or not isinstance(raw, Mapping):
        return None
    entry_id, raw_options = raw.get("entry"), raw.get("options")
    if not _is_id(entry_id) or not isinstance(raw_options, list) or not 1 <= len(raw_options) <= MAX_OPTIONS:
        return None
    entry = db.get(GlossaryEntry, entry_id)
    if entry is None or not entry.source_term or entry.source_term not in plain_source(mask_for_line(line, config or ParserConfig(), engine=db.query(Project.engine).scalar()).view):
        return None  # a guessed id: the question is only about a term the line holds
    options = tuple(_parse_option(item, baseline) for item in raw_options)
    if None in options:
        return None
    if config and config.semantic_macros:
        engine = db.query(Project.engine).scalar()
        masked = mask_for_line(line, config, engine=engine)
        try:
            if any(macro_problems(line.source_raw, text, config, engine=engine, line_type=line.line_type)
                   or macro_problems(line.source_raw, unmask(text, masked), config, engine=engine, line_type=line.line_type)
                   for text in (baseline, *(option.text for option in options))):
                return None
        except ParseError:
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


def _glossary_text(db: Session, entries: Sequence[GlossaryEntry], empty: str = EMPTY) -> str:
    rows = []
    for entry in entries:
        forms = (
            db.query(GlossaryForm).filter(GlossaryForm.entry_id == entry.id, GlossaryForm.status.in_(("listed", "pending")))
            .order_by(GlossaryForm.id).all()
            if entry.kind == KIND_FLEXIBLE
            else None
        )
        rows.append(_glossary_line(entry, forms, entry_hints(db, entry)))
    return "\n".join(rows) or empty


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
    db: Session, project: Project, lines: Sequence[Line], asks: Sequence[Ask], config: ParserConfig,
    template: TemplateText | None = None, no_entry: str = EMPTY,
) -> ChunkRequest:
    """One request for every ask of a chunk. Over the agy command-line limit the evidence is the part that goes.
    Prompt Studio passes the template being edited, and the glossary text for a sample line with no entry;
    a run reads the active template."""
    template = template or active_template(db, "judge")
    asked = {ask.line_id for ask in asks}
    chunk = [line for line in lines if line.id in asked]
    context = build_context(db, chunk, config, engine=project.engine, history_lines=JUDGE_HISTORY, preview_lines=JUDGE_PREVIEW)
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
        "style_guide": project.style_guide or "",
        "characters": characters_block(db, context),
        "glossary": _glossary_text(db, entries, no_entry),
        "history": format_context(context.history, with_translation=True),
        "preview": format_context(context.preview, with_translation=True),
        "lines": json.dumps(items, ensure_ascii=False),
    }

    def render_request(evidence: str) -> ChunkRequest:
        values = {**base, "evidence": evidence}
        return ChunkRequest(with_semantic_rules(render(template.system, values), config), render(template.user, values), tuple(by_id))

    request = render_request(judge_evidence(db, entries, asked))
    return typed(render_request(EVIDENCE_CUT) if over_budget(request) else request, judge_item())


@dataclass(frozen=True)
class Judged:
    """One chunk's judge call: what was asked, and either the judge's result or why there is none."""

    asks: tuple[Ask, ...]
    result: RunnerResult | None
    error: str = ""
    author: str = ""  # the fallback runner's author when it answered; empty for the judge itself


def collect_asks(
    db: Session, stage: str, chunk: Sequence[Line], results: Sequence[RunnerResult], config: ParserConfig | None = None
) -> tuple[Ask, ...]:
    """The stage's questions of one chunk: a keep or rewrite reply that carries a valid `ask`."""
    by_id = {line.id: line for line in chunk}
    asks = []
    for result in results:
        for line_id, reply in result.replies.items():
            action = reply.extra.get("action")
            if line_id not in by_id or action not in ("keep", "rewrite"):
                continue
            baseline = reply.text if action == "rewrite" else by_id[line_id].translation
            if action == "keep" and baseline and config and config.semantic_macros:
                engine = db.query(Project.engine).scalar()
                baseline = mask_translation(baseline, mask_for_line(by_id[line_id], config, engine=engine))
            if ask := parse_ask(db, by_id[line_id], reply, stage=stage, baseline=baseline or "", config=config):
                asks.append(ask)
    return tuple(asks)


def _picked_reply(reply: Reply, option: Option, reason: str) -> Reply:
    note = " ".join(part for part in (reply.note, f"Judge: {reason}") if part)
    extra = {k: v for k, v in reply.extra.items() if k not in ("ask", "new_form")}
    return replace(reply, text=option.text, note=note, extra={**extra, "action": "rewrite"})


def _rule(db: Session, ask: Ask, verdict: Verdict) -> tuple[JudgeWrite | None, JudgeWrite | None]:
    """The writes a verdict asks for: (the suggestion's, the pick's). None for a write it did not ask for."""
    line = db.get(Line, ask.line_id)
    reason = verdict.reason or NO_REASON
    hint = None
    if verdict.action == "suggest" and verdict.suggestion:
        hint = judge_write(db, line, ask.entry_id, "suggest", verdict.suggestion, "", reason)
    if verdict.pick == 0:
        return hint, None
    option = ask.options[verdict.pick - 1]
    return hint, judge_write(db, line, ask.entry_id, verdict.action, option.form, verdict.when_note, reason)


def apply_verdicts(
    db: Session,
    judged: Judged,
    stage_replies: Mapping[int, Reply],
    *,
    author: str,
    job_id: int,
    selected: Mapping[int, str],
    statuses: Sequence[str],
) -> tuple[dict[int, Reply], dict[str, int], list[tuple[int, str]]]:
    """Rules on every ask of a chunk: the entry write, one `AiResponse(stage="judge")` per ask, and the stage reply
    that replaces the baseline where the pick stands. A line a person took over, a failed call and an unusable
    answer keep the baseline and write nothing. The line rows are read by column, so the objects the stage's own
    save compares against stay as they were selected. Also returns one log line per ask, by line id."""
    asked = [ask.line_id for ask in judged.asks]
    now = {row.id: row for row in db.execute(select(Line.id, Line.status, Line.translation).where(Line.id.in_(asked)))}
    swaps: dict[int, Reply] = {}
    tally = dict.fromkeys(TALLY_KEYS, 0)
    events: list[tuple[int, str]] = []
    for ask in judged.asks:
        tally["asked"] += 1
        row, action, note = now.get(ask.line_id), "baseline", ""
        entry = db.get(GlossaryEntry, ask.entry_id)
        term = entry.source_term if entry else f"entry {ask.entry_id}"
        about = f"#{ask.line_id} ({term})"
        reply = judged.result.replies.get(ask.line_id) if judged.result else None
        verdict = parse_verdict(ask, reply) if judged.result else None
        if verdict is None or verdict.reason.startswith(UNUSABLE):
            action, note = "failed", verdict.reason if verdict else judged.error
            event = f"Judge could not rule on {about}: {note}"
        elif row is None or row.translation != selected.get(ask.line_id) or row.status not in statuses:
            note = "The line changed while the judge was asked; nothing was written."
            event = f"Judge left {about} alone: the line changed while it was asked"
        else:
            hint, written = _rule(db, ask, verdict)
            tally["suggested"] += bool(hint and hint.wrote == "suggested")
            tally["flagged"] += bool(written and written.wrote == "flagged")
            reason = verdict.reason or NO_REASON
            refused = written.reason if written and not written.ok else ""
            if written and written.ok:
                option = ask.options[verdict.pick - 1]
                action, note = "picked", f"{reason} Baseline: {ask.baseline} Picked: {option.text}"
                swaps[ask.line_id] = _picked_reply(stage_replies[ask.line_id], option, reason)
                if written.wrote == "listed":  # a pick of a form the entry already lists writes nothing
                    tally["added" if verdict.action == "add" else "made_flexible"] += 1
                change = {"listed": "form added" if verdict.action == "add" else "made flexible"}.get(written.wrote, "listed form")
                event = f'Judge picked "{option.form}" for #{ask.line_id} ({term}, {change}): {reason}'
            elif refused:
                note = f"{reason} Refused: {refused}."
                flagged = ", flagged for you" if written.wrote == "flagged" else ""
                event = f"Judge picked a form for {about}, refused: {refused}{flagged}; the baseline is kept"
            else:
                note = reason
                event = f"Judge kept the baseline for {about}: {reason}"
            if hint and hint.wrote == "suggested":
                event = f'{event}; hint for you: "{verdict.suggestion}"'
        if action != "picked":
            note = f"{note} Baseline kept: {ask.baseline}"
        tally[action] += 1
        events.append((ask.line_id, event))
        db.add(AiResponse(line_id=ask.line_id, job_id=job_id, stage="judge", author=author, action=action, note=note))
    return swaps, tally, events
