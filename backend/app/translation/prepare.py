"""Prepare: the glossary, character and style guide requests, reply parsing, and the job runner (spec 2.1-2.3)."""

import threading
from collections import Counter, deque
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal, TypeVar

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.characters import name_part_english
from app.core import proc as procs
from app.core.config import Settings
from app.db.models import Character, GlossaryEntry, Job, Line, Project, Proposal, ScriptFile
from app.glossary_forms import KIND_FIXED, KIND_FLEXIBLE, forms_of
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.person_names import all_owners, name_term_filter
from app.projects import ProjectContext, parser_config
from app.proposals import AUDIT_KIND, CATEGORIES, CONTEXT_KIND, STYLE_GUIDE_KEY, ProposalConflict, ProposalInvalid, accept, flag
from app.qc.recheck import recheck_terms
from app.style_guide_text import context_span, with_context
from app.translation.auto_names import ask_boxes, keep_honorifics, merge_twins, name_boxes, open_boxes
from app.translation.call_owner import link_call_owners
from app.translation.candidates import (
    Candidate,
    SAMPLES_BLOCKED,
    Sample,
    find_candidates,
    form_evidence,
    pick_samples,
    plain_text,
    sample_limit,
)
from app.translation.context_evidence import context_request, parse_context_reply
from app.translation.events import (
    attach_and_record_name_parts,
    record,
    record_naming_conflicts,
    record_naming_reply,
)
from app.translation.family_detect import propose_family_names
from app.translation.identity_detect import IDENTITY_BATCH, IDENTITY_KIND, IdentityPair, collect_identity, find_identity_pairs, identity_request
from app.translation.long_phrases import lengthen_entries
from app.translation.name_conflicts import flag_conflicts, project_readings
from app.translation.names import _flat
from app.translation.note_forms import NOTE_BATCH, english_names, note_request, notes_to_read, save_note_forms
from app.translation.pipeline import (
    _fails_job_on_error,
    _fallback_for,
    _finish_job,
    _locked_job,
    _retry_hook,
    _speakers,
    runner_for,
)
from app.translation.prepare_characters import (
    CHARACTER_BATCH,
    SPEAKER_SAMPLES,
    CharacterReply,
    SpeakerCandidate,
    character_request,
    find_speaker_candidates,
    parse_character_reply,
)
from app.translation.prepare_style import (
    BASE_STYLE_GUIDE,
    StyleAsk,
    parse_style_reply,
    style_ask,
    style_guide_request,
    style_samples,
    without_context_placeholder,
    STYLE_GUIDE_CUT,
)
from app.translation.prepare_evidence import ReferenceEvidence
from app.translation.prepare_judge import (
    JUDGE_BATCH,
    JUDGE_SUGGEST_SYSTEM,
    JUDGE_SCAN_SYSTEM,  # noqa: F401 (the Scan's judge prompt, beside SYSTEM for whoever reads either)
    Settled,
    judge_scan_request,
    settle,
    split_to_fit,
    suggestion,
)
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Reply, Runner, RunnerError, RunnerResult
from app.translation.style_judge import judged_record, label_sample, quoted_names, settle_style, style_judge_request, style_verdict
from app.translation.speaker_merge import merge_held_speakers, merge_message
from app.translation.style_heal import (
    FAILED_PREFIX, ROLLED_BACK, apply_heal, decline_walk_on_styles, heal_candidates, heal_inputs, heal_reason, waited_names,
)
from app.translation.style_scope import WALK_ON_NOTE
from app.translation.speakers import ERROR_CUT, KNOWN_NAMES, MAX_SPEAKERS, Naming, ask_order, name_speakers, speaker_lines, unnamed_tags, usable_english

if TYPE_CHECKING:
    from app.translation.audit import AuditTerm

PREPARE_STAGE = "prepare"
FAILED_LIMIT = 3
SYSTEM_PREFIX = "You help set up a glossary"
BATCH = 10
ENTRY_NOTE_CUT = 300
NOTE_CUT = 300
KNOWN_ENTRIES = 40

SYSTEM = f"""{SYSTEM_PREFIX} for a visual novel translation.
Propose an entry only when a fixed rendering matters: an invented or setting-specific term, place, organisation, title or form of address, item, recurring phrase, or a term the samples render two or more ways.
Propose a recurring person's name, shared surname or nickname with category "person".
For a place name the samples use with a suffix such as の国, give its full English in "entry_note" ("Land of Kagami" for カガミの国).
Never propose ordinary words, ordinary loanwords, or sound effects. A fragment cut off an everyday verb or adjective phrase (責任取 from 責任取る) needs no entry; a coined or setting-specific word cut before its okurigana is still a term (魔法使 from 魔法使い).
Follow the style guide for honorifics and forms of address.
Distinguish a person from an organisation. If a company or institution takes a personal suffix in Japanese, propose its complete English rendering; a source-supported narrow exception to a generic personal-honorific rule may be proposed for owner review.
Reply with only one JSON object from each candidate number to:
- "text": the proposed English translation, or "-" if no entry is needed.
- "note": a short reason why you proposed this rendering or declined it.
- "category": one of "location", "item", "concept", "other", "person".
"person" is a person's name, name part, name with an honorific, or nickname; never a role or title such as 師匠 or 当主様.
- "marker": "drift" if translations in the samples are inconsistent, "stiff" if the current rendering is overly literal, or "" otherwise.
- "entry_note": operational guidance under 160 characters, with the exact recommended wording first, or "". Put explanations in "note".
- "kind": "fixed" for a term that names one thing (person, place, organisation, item, setting term), "flexible" for a way of speaking (a self-reference, a form of address, a title used as a nickname, a catchphrase); "fixed" when unsure. A "stiff" marker on a way of speaking is a strong hint for "flexible"; when "kind" is "flexible", say why in "note".
Write no other text.
Example reply: {{"1": {{"text": "Hyouji", "note": "Setting term, samples drift between Hyouji and Hakarigoto.", "category": "concept", "marker": "drift", "entry_note": "Keep Hyouji.", "kind": "fixed"}}, "2": {{"text": "-", "note": "Ordinary word.", "category": "other", "marker": "", "entry_note": "", "kind": "fixed"}}}}"""


@dataclass(frozen=True)
class GlossaryReply:
    english: str | None
    note: str
    category: str
    marker: str
    entry_note: str
    kind: str


def request_header(
    project: Project,
    characters: Sequence[Character],
    entries: Sequence[GlossaryEntry],
    guide: str,
) -> list[str]:
    """The language lines, style guide, known characters and existing entries every glossary-style request opens with."""
    parts: list[str] = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    if guide.strip():
        parts.append(f"Style guide:\n{guide.strip()}")

    char_lines = [
        f"{c.name_jp} = {c.name_en.strip()}"
        for c in characters
        if (c.name_en or "").strip()
    ][:KNOWN_NAMES]
    if char_lines:
        parts.append("Known characters (Japanese = English):\n" + "\n".join(char_lines))

    entry_lines = [
        f"{e.source_term} → {e.target_term}"
        for e in entries
        if e.source_term and e.target_term
    ][:KNOWN_ENTRIES]
    if entry_lines:
        parts.append("Existing glossary entries:\n" + "\n".join(entry_lines))
    return parts


def glossary_request(
    project: Project,
    characters: Sequence[Character],
    entries: Sequence[GlossaryEntry],
    batch: Sequence[Candidate],
    samples: Mapping[str, Sequence[Sample]],
    *,
    style_guide: str | None = None,
) -> ChunkRequest:
    """`style_guide` stands in for the project's own, so a run can show the model a guide that is not stored."""
    guide = (project.style_guide if style_guide is None else style_guide) or ""
    parts = request_header(project, characters, entries, guide)

    cand_sections: list[str] = []
    for number, cand in enumerate(batch, start=1):
        lines_label = f" (in {cand.count} lines)" if cand.count != 1 else " (in 1 line)"
        section_lines = [f"{number}. {cand.term}{lines_label}"]
        for s in samples.get(cand.term, ()):
            if s.translation and s.translation.strip():
                section_lines.append(f"   - {s.source} | {s.translation}")
            else:
                section_lines.append(f"   - {s.source}")
        cand_sections.append("\n".join(section_lines))

    parts.append("Candidates to consider for glossary, each with sample lines:\n" + "\n".join(cand_sections))

    return ChunkRequest(
        system=SYSTEM,
        user="\n\n".join(parts),
        line_ids=tuple(range(1, len(batch) + 1)),
    )


def parse_glossary_reply(reply: Reply | None) -> GlossaryReply | None:
    if reply is None:
        return None

    raw_text = (reply.text or "").strip()
    is_declined = raw_text == "-"
    english = None if is_declined else usable_english(raw_text)
    if english is None and not is_declined:
        return None

    note = _flat(reply.note)[:NOTE_CUT] if isinstance(reply.note, str) else ""

    extra = reply.extra if isinstance(reply.extra, dict) else {}

    raw_category = extra.get("category")
    category = raw_category if raw_category in CATEGORIES else "other"

    raw_marker = extra.get("marker")
    marker = raw_marker if raw_marker in ("drift", "stiff") else ""

    raw_entry_note = extra.get("entry_note")
    entry_note = (
        raw_entry_note.strip()[:ENTRY_NOTE_CUT]
        if isinstance(raw_entry_note, str)
        else ""
    )
    raw_kind = extra.get("kind")
    kind = raw_kind if raw_kind in (KIND_FIXED, KIND_FLEXIBLE) else KIND_FIXED

    return GlossaryReply(
        english=english,
        note=note,
        category=category,
        marker=marker,
        entry_note=entry_note,
        kind=kind,
    )


def prepare_runner_for(settings: Settings, project: Project) -> Runner:
    """Prepare runner when set on the project, otherwise draft runner."""
    stage = "prepare" if (project.stage_runners or {}).get("prepare") else "draft"
    return runner_for(settings, project, stage)


class _Stopped(Exception):
    """The owner pressed Stop during a batch: nothing of that batch is written."""


@dataclass
class _Shared:
    """What the batches of one run write together. `lock` guards the counts and every write to the job."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    halted: threading.Event = field(default_factory=threading.Event)  # FAILED_LIMIT batches in a row failed
    crashed: threading.Event = field(default_factory=threading.Event)  # a worker raised
    proposed: int = 0
    declined: int = 0
    failed_in_a_row: int = 0


@dataclass(frozen=True)
class _Env:
    """What every request of one prepare run reads."""

    ctx: ProjectContext
    job_id: int
    runner: Runner
    project: Project
    characters: Sequence[Character]
    entries: Sequence[GlossaryEntry]
    by_id: Mapping[int, Line]
    config: ParserConfig
    shared: _Shared = field(default_factory=_Shared)
    fallback: Runner | None = None  # asked once for a part the Reference runner failed twice
    fallback_gate: threading.Semaphore | None = None  # the fallback's max_concurrency, for the whole run
    base_style: str = BASE_STYLE_GUIDE  # what an empty guide is written from
    guide: str = ""  # the guide the glossary and character prompts carry: the project's, else the base, never stored
    evidence: ReferenceEvidence | None = None
    paths: Mapping[int, str] = field(default_factory=dict)  # each file id's relative path, for the Context request
    context_text: str | None = None  # an empty guide's Context, written by this run: the style step keeps it


_Item = TypeVar("_Item")


@dataclass(frozen=True)
class _Batch:
    kind: str
    items: "tuple[Candidate | SpeakerCandidate | StyleAsk | AuditTerm | IdentityPair, ...]"


def _halves(batch: _Batch) -> list[_Batch]:
    if len(batch.items) <= 1:
        return [batch]
    mid = len(batch.items) // 2
    return [_Batch(batch.kind, batch.items[:mid]), _Batch(batch.kind, batch.items[mid:])]


@dataclass(frozen=True)
class _Harvest:
    """What requests brought back: proposals to store, and whether any request answered at all."""

    proposals: tuple[Proposal, ...] = ()
    proposed: int = 0
    declined: int = 0
    usable: bool = False

    def __add__(self, other: "_Harvest") -> "_Harvest":
        return _Harvest(
            self.proposals + other.proposals,
            self.proposed + other.proposed,
            self.declined + other.declined,
            self.usable or other.usable,
        )


def _is_stopped(env: _Env) -> bool:
    with env.ctx.Session() as db:
        return db.get(Job, env.job_id).status == "cancelled"


def _items(batch: _Batch, kind: type[_Item]) -> tuple[_Item, ...]:
    """The batch's items as `kind`. A batch holding anything else is a bug, not something to skip."""
    items = tuple(item for item in batch.items if isinstance(item, kind))
    if len(items) != len(batch.items):
        raise TypeError(f"a {batch.kind} batch holds items that are not {kind.__name__}")
    return items


def _request_glossary(
    env: _Env, items: Sequence[Candidate], *, blocked: bool
) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]:
    samples: dict[str, list[Sample]] = {}
    for cand in items:
        limit = sample_limit(cand, env.by_id, blocked=blocked)
        samples[cand.term] = env.evidence.glossary(cand, limit) if env.evidence else pick_samples(cand, env.by_id, env.config, limit)
    return glossary_request(env.project, env.characters, env.entries, items, samples, style_guide=env.guide), samples


def _request_characters(
    env: _Env, items: Sequence[SpeakerCandidate], *, blocked: bool
) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]:
    limit = SAMPLES_BLOCKED if blocked else SPEAKER_SAMPLES
    samples = {cand.term: env.evidence.character(cand, limit) if env.evidence else pick_samples(cand, env.by_id, env.config, limit) for cand in items}
    return character_request(env.project, items, samples, style_guide=env.guide), samples


def _request_style_guide(
    env: _Env, ask: StyleAsk, *, blocked: bool
) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]:
    samples = style_samples(ask, env.by_id, env.config, blocked=blocked)
    if env.evidence and (context := env.evidence.relationship(blocked=blocked)):
        samples["context"] = context
    return style_guide_request(env.project, samples, env.base_style, context_given=env.context_text is not None), samples


def _request_context(env: _Env, *, blocked: bool) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]:
    lines = [l for l in env.by_id.values() if l.status != ORPHANED and l.line_type != "choice"]
    req, ids = context_request(lines, env.paths, env.characters, env.config, blocked=blocked)
    return req, {"context": [Sample(i, "", None) for i in ids]}  # only the ids travel to _collect_context


def _request_for(
    env: _Env,
    batch: _Batch,
    *,
    blocked: bool,
) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]:
    if batch.kind == "glossary":
        return _request_glossary(env, _items(batch, Candidate), blocked=blocked)
    if batch.kind == "character":
        return _request_characters(env, _items(batch, SpeakerCandidate), blocked=blocked)
    if batch.kind == STYLE_GUIDE_KEY:
        [ask] = _items(batch, StyleAsk)
        return _request_style_guide(env, ask, blocked=blocked)
    if batch.kind == CONTEXT_KIND:
        return _request_context(env, blocked=blocked)
    if batch.kind == IDENTITY_KIND:
        return identity_request(_items(batch, IdentityPair)), {}
    if batch.kind == AUDIT_KIND:
        from app.translation.audit import AuditTerm, audit_request  # it imports this module

        items = _items(batch, AuditTerm)
        return audit_request(env.project, env.characters, env.entries, items, env.guide, blocked=blocked), {}
    raise ValueError(f"unknown batch kind: {batch.kind}")


def _execute_subbatch(
    env: _Env,
    batch: _Batch,
    runner: Runner,
    *,
    blocked: bool,
) -> tuple[RunnerResult | None, Exception | None, Mapping[str, Sequence[Sample]]]:
    req, samples_map = _request_for(env, batch, blocked=blocked)
    with env.ctx.Session() as db:
        hook = _retry_hook(db, env.job_id, PREPARE_STAGE, runner)
        try:
            return runner.translate(req, on_retry=hook), None, samples_map
        except RunnerError as e:
            return None, e, samples_map


def _glossary_proposal(
    job_id: int, cand: Candidate, parsed: GlossaryReply, sample_line_ids: list[int], by_id: Mapping[int, Line],
    characters: Sequence[Character] = (),
) -> Proposal:
    if parsed.english is None:
        return Proposal(kind="glossary", key=cand.term, payload={}, status="declined", note=parsed.note, job_id=job_id)
    english, note = parsed.english, parsed.note
    if (found := _naming_character(characters, cand.term)) is not None:  # not the model's guess
        source = f"English from character {found[0].name_jp}"
        english, note = found[1], f"{note} ({source})" if note else source
    payload = {
        "english": english,
        "category": "person" if all_owners(cand.term, characters) else parsed.category,
        "entry_note": parsed.entry_note,
        "marker": parsed.marker,
        "evidence": form_evidence(cand, english, by_id),
        "sample_line_ids": sample_line_ids,
        "kind": KIND_FIXED if any(cand.term == c.name_jp or cand.term in (c.aliases or []) for c in characters) else parsed.kind,
    }
    return Proposal(kind="glossary", key=cand.term, payload=payload, status="pending", note=note, job_id=job_id)


def align_with_characters(db: Session) -> list[tuple[Proposal, str, str]]:
    """Gives every pending glossary proposal whose key names a character that character's English (an earlier Scan,
    before the character existed, may hold the model's guess). Returns each changed proposal with its old English and
    the naming character's Japanese name."""
    characters = db.query(Character).all()
    changed: list[tuple[Proposal, str, str]] = []
    for prop in db.query(Proposal).filter_by(kind="glossary", status="pending"):
        old = prop.payload.get("english")
        if (found := _naming_character(characters, prop.key)) is None or found[1] == old:
            continue
        c, known = found
        source = f"English from character {c.name_jp}"
        prop.payload = {**prop.payload, "english": known, "kind": KIND_FIXED}
        prop.note = f"{prop.note} ({source})" if prop.note else source
        changed.append((prop, old, c.name_jp))
    return changed


def _naming_character(characters: Sequence[Character], key: str) -> tuple[Character, str] | None:
    """The first character that has English for `key`, with that English."""
    return next(((c, known) for c in characters if (known := name_part_english(c, key)) is not None), None)


def _align_proposals(env: _Env) -> None:
    with env.ctx.Session() as db:
        for prop, old, name in align_with_characters(db):
            record(
                db, env.job_id, PREPARE_STAGE, "judged",
                f'"{prop.key}": {old} -> {prop.payload["english"]} (English from character {name})',
            )
        db.commit()


def _merge_held_speakers(env: _Env) -> None:
    with env.ctx.Session() as db:
        for _, action, name, old_key in merge_held_speakers(db):
            record(db, env.job_id, PREPARE_STAGE, "judged", merge_message(old_key, action, name))
        db.commit()


def _decline_walk_on_styles(env: _Env) -> None:
    with env.shared.lock, env.ctx.Session() as db:
        declined = 0
        for prop, outcome in decline_walk_on_styles(db):
            if outcome.startswith("refused"):
                record(db, env.job_id, PREPARE_STAGE, "warning", f'Left the style of "{prop.key}" in place: {outcome}')
                continue
            declined += 1
            prefix = "Rolled back and declined" if outcome == ROLLED_BACK else "Declined"
            record(db, env.job_id, PREPARE_STAGE, "judged", f'{prefix} the style of "{prop.key}": {WALK_ON_NOTE.lower()}')
        job = db.get(Job, env.job_id)
        job.summary = {**job.summary, "walk_on_declined": declined}
        db.commit()


def _flag_name_conflicts(env: _Env) -> None:
    with env.ctx.Session() as db:
        for prop, reason in flag_conflicts(db):
            record(db, env.job_id, PREPARE_STAGE, "judged", f'Flagged "{prop.key}": {reason}')
        db.commit()


def _propose_family_names(env: _Env) -> None:
    shared = env.shared
    with shared.lock, env.ctx.Session() as db:
        lines = db.query(Line).filter(Line.status != ORPHANED).order_by(Line.id).all()
        props = propose_family_names(db, lines, env.config, env.job_id)
        for prop in props:
            payload = prop.payload
            message = (
                f"Proposed family name {payload['family_jp']} ({payload['family_en']}) for {payload['name_jp']}: "
                f"{payload['line_count']} lines."
            )
            record(db, env.job_id, PREPARE_STAGE, "judged", message)
        if props:
            shared.proposed += len(props)
            job = db.get(Job, env.job_id)
            job.summary = {**job.summary, "proposed": shared.proposed}
        db.commit()


def _link_call_owners(env: _Env) -> None:
    """The entries and waiting proposals of a form of address get the character who answers to it."""
    with env.ctx.Session() as db:
        links = link_call_owners(db, env.config)
        for link in links:
            message = f'Linked "{link.term}" to {link.name}, who answers {link.answers} of {link.calls} calls.'
            record(db, env.job_id, PREPARE_STAGE, "judged", message)
        recheck_terms(db, [link.term for link in links], "glossary entry")  # the holder decides whether "you" is right
        db.commit()


def _read_notes(env: _Env) -> None:
    """Lists the other wordings the notes of the flexible entries allow (`note_forms`), this run's new entries among
    them. An optional step: the notes of a failed call are asked about one at a time, since one of them can make a
    runner refuse the others, and a note that fails alone is left for the next run."""
    with env.ctx.Session() as db:
        if not (waiting := notes_to_read(db)):
            return
        _put_step(db.get(Job, env.job_id), "notes", env.runner.name, len(waiting))
        db.commit()
    batches = deque(waiting[start : start + NOTE_BATCH] for start in range(0, len(waiting), NOTE_BATCH))
    failed_in_a_row = 0
    while batches and not _is_stopped(env):
        asked = batches.popleft()
        if _read_note_batch(env, asked):
            failed_in_a_row = 0
        elif len(asked) > 1:
            batches.extendleft([entry] for entry in reversed(asked))
        elif (failed_in_a_row := failed_in_a_row + 1) >= FAILED_LIMIT:
            with env.ctx.Session() as db:
                message = "Stopped reading glossary notes after several failed replies. The next Reference run asks again."
                record(db, env.job_id, PREPARE_STAGE, "warning", message)
                db.commit()
            return


def _ask_notes(env: _Env, db: Session, asked: Sequence[GlossaryEntry], what: str) -> tuple[RunnerResult | None, Runner | None, str]:
    """The Reference runner's answer, else the fallback's with that runner beside it, else None and what went wrong."""

    def ask(runner: Runner) -> RunnerResult:
        with procs.owned_by((env.ctx.slug, env.job_id)):  # Stop kills the call's child process too
            res = runner.translate(note_request(asked), on_retry=_retry_hook(db, env.job_id, PREPARE_STAGE, runner))
        if not res.replies:
            raise RunnerError("no usable reply")
        return res

    try:
        return ask(env.runner), None, ""
    except RunnerError as e:
        error = str(e)[:ERROR_CUT]
    if env.fallback is None or _is_stopped(env):
        return None, None, error
    message = f"{env.runner.name} could not read {what} ({error}). Sending it to {env.fallback.name}"
    record(db, env.job_id, PREPARE_STAGE, "fallback", message, data={"kind": "failed", "fallback": env.fallback.name})
    db.commit()
    try:
        return ask(env.fallback), env.fallback, ""
    except RunnerError as e:
        return None, None, f"{error}; fallback {env.fallback.name} also failed: {str(e)[:ERROR_CUT]}"


def _read_note_batch(env: _Env, asked: Sequence[GlossaryEntry]) -> bool:
    """One call, and what it found written. False when a Stop landed or the call failed."""
    alone = len(asked) == 1
    what = f'the note of "{asked[0].source_term}"' if alone else f"{len(asked)} glossary notes"
    with env.ctx.Session() as db:
        res, fallback, error = _ask_notes(env, db, asked, what)
        db.rollback()
        if _locked_job(db, env.job_id).status == "cancelled":
            db.rollback()
            return False
        if res is None:
            then = "The next Reference run asks again." if alone else "Asking about them one at a time."
            record(db, env.job_id, PREPARE_STAGE, "warning", f"Could not read {what} ({error}). {then}")
            db.commit()
            return False
        entries = db.query(GlossaryEntry).all()
        by_id, names = {e.id: e for e in entries}, english_names(db.query(Character))
        changed = []
        for number, was in enumerate(asked, start=1):
            entry, reply = by_id.get(was.id), res.replies.get(number)
            if entry is None or reply is None or (entry.notes, entry.kind) != (was.notes, was.kind):
                continue  # asked again in the next run
            before = forms_of(db, entry)
            texts = save_note_forms(db, entry, reply, names, entries)
            if texts:
                record(db, env.job_id, PREPARE_STAGE, "info", f'Listed for "{entry.source_term}", from its note: {", ".join(texts)}')
            if forms_of(db, entry) != before:  # a changed note can also take a wording away
                changed.append(entry.source_term)
        recheck_terms(db, changed, "glossary note")
        db.commit()
    _record_reply_event(env, res, fallback=fallback)
    return True


def _ask_identities(env: _Env) -> bool:
    """Asks about the character pairs the script says may be one person. An optional step: its failures are
    logged but never fail the run or skip the judge, so it counts its own failures and clears the halt after."""
    with env.ctx.Session() as db:
        pairs = find_identity_pairs(db, list(env.by_id.values()), env.config)
        if not pairs:
            return False
        batches = [_Batch(IDENTITY_KIND, tuple(pairs[i : i + IDENTITY_BATCH])) for i in range(0, len(pairs), IDENTITY_BATCH)]
        job = db.get(Job, env.job_id)
        job.chunks_total += len(batches)
        job.summary = {**job.summary, "identity": {"pairs": len(pairs)}}
        names = ", ".join(f"{p.a_name} and {p.b_name}" for p in pairs)
        record(db, env.job_id, PREPARE_STAGE, "info", f"Asking whether these are one person: {names}")
        db.commit()
    env.shared.failed_in_a_row = 0
    if _run_batches(env, batches):
        env.shared.halted.clear()
        with env.ctx.Session() as db:
            record(db, env.job_id, PREPARE_STAGE, "warning", "Stopped asking about names after several failed replies.")
            db.commit()
    return False


def _character_proposal(
    job_id: int, cand: SpeakerCandidate, parsed: CharacterReply, sample_line_ids: list[int]
) -> Proposal:
    if parsed.style is None:
        return Proposal(kind="character", key=cand.term, payload={}, status="declined", note=parsed.note, job_id=job_id)
    payload = {
        "name": parsed.name,
        "is_new": cand.is_new,
        "style": parsed.style,
        "held": {
            "name_en": cand.name_en if not cand.is_new else "",
            "gender": cand.gender if not cand.is_new else "",
            "notes": cand.notes if not cand.is_new else "",
        },
        "line_count": cand.count,
        "sample_line_ids": sample_line_ids,
    }
    return Proposal(kind="character", key=cand.term, payload=payload, status="pending", note=parsed.note, job_id=job_id)


def _harvest_of(proposals: Sequence[Proposal]) -> _Harvest:
    """The harvest of a batch. It is usable when at least one candidate parsed; a declined one counts as parsed."""
    declined = sum(p.status == "declined" for p in proposals)
    return _Harvest(tuple(proposals), len(proposals) - declined, declined, usable=bool(proposals))


def _collect_glossary(
    env: _Env, items: Sequence[Candidate], res: RunnerResult, samples: Mapping[str, Sequence[Sample]]
) -> _Harvest:
    proposals: list[Proposal] = []
    for number, cand in enumerate(items, start=1):
        parsed = parse_glossary_reply(res.replies.get(number))
        if parsed is None:
            continue
        sample_line_ids = [s.line_id for s in samples.get(cand.term, ())]
        proposals.append(_glossary_proposal(env.job_id, cand, parsed, sample_line_ids, env.by_id, env.characters))
    return _harvest_of(proposals)


def _collect_characters(
    env: _Env, items: Sequence[SpeakerCandidate], res: RunnerResult, samples: Mapping[str, Sequence[Sample]]
) -> _Harvest:
    proposals: list[Proposal] = []
    for number, cand in enumerate(items, start=1):
        parsed = parse_character_reply(res.replies.get(number), key=cand.term, is_new=cand.is_new)
        if parsed is None:
            continue
        sample_line_ids = [s.line_id for s in samples.get(cand.term, ())]
        proposals.append(_character_proposal(env.job_id, cand, parsed, sample_line_ids))
    return _harvest_of(proposals)


def _collect_style_guide(env: _Env, ask: StyleAsk, res: RunnerResult, samples: Mapping[str, Sequence[Sample]]) -> _Harvest:
    parsed = parse_style_reply(
        res.replies.get(1),
        current=env.project.style_guide or "",
    )
    if parsed is None:
        return _Harvest(usable=False)
    if parsed.text is None and not parsed.rules:
        return _Harvest(usable=True)
    sample_line_ids = list(dict.fromkeys(s.line_id for group in samples.values() for s in group))
    if parsed.rules:
        payload = {"rules": list(parsed.rules), "sample_line_ids": sample_line_ids}
    else:
        payload = {"text": parsed.text, "based_on": env.project.style_guide or "", "sample_line_ids": sample_line_ids}
    guide = Proposal(
        kind=STYLE_GUIDE_KEY,
        key=STYLE_GUIDE_KEY,
        payload=payload,
        status="pending",
        note=parsed.note,
        job_id=env.job_id,
    )
    return _Harvest((guide,), 1, 0, usable=True)


def _collect_context(env: _Env, res: RunnerResult, samples: Mapping[str, Sequence[Sample]]) -> _Harvest:
    reply = res.replies.get(1)
    text = parse_context_reply(reply)
    if text is None:
        return _Harvest(usable=False)
    guide = env.project.style_guide or ""
    span = context_span(guide)
    payload = {
        "text": text,
        "replaces": guide[span[0] : span[1]] if span else "",
        "sample_line_ids": [s.line_id for s in samples.get("context", ())],
    }
    note = _flat(reply.note)[:NOTE_CUT] if isinstance(reply.note, str) else ""
    proposal = Proposal(kind=CONTEXT_KIND, key=CONTEXT_KIND, payload=payload, status="pending", note=note, job_id=env.job_id)
    return _Harvest((proposal,), 1, 0, usable=True)


def _collect(
    env: _Env,
    batch: _Batch,
    res: RunnerResult,
    samples: Mapping[str, Sequence[Sample]],
) -> _Harvest:
    if batch.kind == "glossary":
        return _collect_glossary(env, _items(batch, Candidate), res, samples)
    if batch.kind == "character":
        return _collect_characters(env, _items(batch, SpeakerCandidate), res, samples)
    if batch.kind == STYLE_GUIDE_KEY:
        [ask] = _items(batch, StyleAsk)
        return _collect_style_guide(env, ask, res, samples)
    if batch.kind == CONTEXT_KIND:
        return _collect_context(env, res, samples)
    if batch.kind == IDENTITY_KIND:
        return _harvest_of(collect_identity(env.job_id, _items(batch, IdentityPair), res.replies))
    if batch.kind == AUDIT_KIND:
        from app.translation.audit import AuditTerm, collect_audit  # it imports this module

        return _harvest_of(collect_audit(env.job_id, _items(batch, AuditTerm), res.replies, env.by_id))
    raise ValueError(f"unknown batch kind: {batch.kind}")


_FallbackKind = Literal["blocked", "failed"]


def _fallback_kind(error: Exception | None) -> _FallbackKind:
    """Why a part goes to the fallback: `blocked` only when the retry's prompt was blocked."""
    return "blocked" if isinstance(error, RunnerError) and error.reason == "blocked" else "failed"


def _error_text(error: Exception | None) -> str:
    return str(error) if error is not None else "empty reply"


def _describe(batch: _Batch) -> str:
    """What a batch asks about, for the log."""
    n = len(batch.items)
    if batch.kind == "glossary":
        return f"{n} glossary term{'' if n == 1 else 's'}"
    if batch.kind == "character":
        return f"{n} character{'' if n == 1 else 's'}"
    if batch.kind == AUDIT_KIND:
        return f"{n} audit term{'' if n == 1 else 's'}"
    if batch.kind == IDENTITY_KIND:
        return f"{n} name pair{'' if n == 1 else 's'}"
    if batch.kind == CONTEXT_KIND:
        return "the Context line"
    return "the style guide"


def _record_fallback_event(env: _Env, batch: _Batch, kind: _FallbackKind, error: Exception | None) -> None:
    what = _describe(batch)
    if kind == "blocked":
        text = f"{env.runner.name} blocked the prompt for {what}. Sending it to {env.fallback.name}"
    else:
        text = (
            f"{env.runner.name} still failed on {what} ({_error_text(error)[:120]}). Sending it to {env.fallback.name}"
        )
    with env.ctx.Session() as db:
        record(db, env.job_id, PREPARE_STAGE, "fallback", text, data={"kind": kind, "fallback": env.fallback.name})
        db.commit()


def _note_answered_by(env: _Env, harvest: _Harvest, kind: _FallbackKind) -> None:
    """Says on each of the fallback's fresh proposals that it answered, and why. They are not stored yet."""
    why = "blocked the prompt" if kind == "blocked" else "failed"
    sentence = f"(Answered by {env.fallback.name}: {env.runner.name} {why}.)"
    for proposal in harvest.proposals:
        proposal.note = f"{proposal.note or ''} {sentence}".strip()


def _failure_details(
    env: _Env, error: Exception | None, fallback_error: tuple[str, Exception | None] | None
) -> dict:
    """The failed event's error details: each runner's response and why it was refused."""

    def attempt(runner: str, err: Exception | None) -> dict:
        reason = getattr(err, "diagnostic_reason", None) or _error_text(err)
        return {"runner": runner, "response": getattr(err, "diagnostic_response", None), "reason": reason[:300]}

    attempts = [attempt(env.runner.name, error)]
    if fallback_error is not None:
        attempts.append({"title": "Fallback", **attempt(*fallback_error)})
    return {"runner": env.runner.name if fallback_error is None else None, "attempts": attempts}


def _log_failed_request(
    env: _Env, error: Exception | None, fallback_error: tuple[str, Exception | None] | None = None
) -> None:
    error_msg = _error_text(error)
    fb_detail = None
    if fallback_error is not None:
        name, fb_error = fallback_error
        error_msg += f" (fallback {name} also failed: {_error_text(fb_error)})"
        fb_detail = getattr(fb_error, "detail", None)
    with env.shared.lock, env.ctx.Session() as db:  # the log is read, extended and written back
        job = db.get(Job, env.job_id)
        job.log = [*job.log, {"line_ids": [], "error": error_msg}]
        data: dict[str, str] = {"note": error_msg}
        if getattr(error, "detail", None):
            data["detail"] = error.detail
        if fb_detail:
            data["fallback_detail"] = fb_detail
        data["diagnostics"] = _failure_details(env, error, fallback_error)
        record(db, env.job_id, PREPARE_STAGE, "failed", f"Request failed: {error_msg}", data=data)
        db.commit()


def _record_reply_event(env: _Env, res: RunnerResult, *, fallback: Runner | None = None, stage: str = PREPARE_STAGE) -> None:
    data: dict[str, float | int | bool] = {
        "tokens_in": res.tokens_in,
        "tokens_out": res.tokens_out,
        "latency_ms": res.latency_ms,
    }
    if res.tokens_cached is not None:
        data["tokens_cached"] = res.tokens_cached
    if res.cost is not None:
        data["cost"] = res.cost
    text = f"Reply in {res.latency_ms / 1000:.1f} s"
    if fallback is not None:
        data["fallback"] = True
        text += f" from {fallback.name}"
    with env.ctx.Session() as db:
        record(db, env.job_id, stage, "reply", text, data=data)
        db.commit()


def _ask(
    env: _Env, batch: _Batch, *, blocked: bool = False, runner: Runner | None = None
) -> tuple[_Harvest | None, Exception | None]:
    """One request, to `runner` (default the Reference runner). (harvest, None) when it answered, (None, error) when it failed or came back empty.

    Raises _Stopped, writing nothing, when the run is halted or another worker crashed before the call, or
    when the job was stopped while it ran.
    """
    if env.shared.halted.is_set() or env.shared.crashed.is_set():
        raise _Stopped
    res, error, samples_map = _execute_subbatch(env, batch, runner or env.runner, blocked=blocked)
    if _is_stopped(env):
        raise _Stopped
    if res is None or not res.replies:
        return None, error
    _record_reply_event(env, res, fallback=runner)  # a reply that yielded nothing still cost tokens
    harvest = _collect(env, batch, res, samples_map)
    if not harvest.usable:
        return None, error or Exception("unusable reply")
    return harvest, None


def _retry(env: _Env, parts: Sequence[_Batch], *, blocked: bool) -> _Harvest:
    """The retry of a failed batch. A part that fails again goes once to the fallback runner, when there is one;
    each part that fails last is logged."""
    total = _Harvest()
    for part in parts:
        harvest, error = _ask(env, part, blocked=blocked)
        fallback_error = None
        if harvest is None and env.fallback is not None:
            kind = _fallback_kind(error)
            with env.fallback_gate:
                if env.shared.halted.is_set() or env.shared.crashed.is_set() or _is_stopped(env):
                    raise _Stopped  # a worker that waited here must not start a call after Stop or a halt
                _record_fallback_event(env, part, kind, error)
                harvest, fb_error = _ask(env, part, runner=env.fallback)
            if harvest is not None:
                _note_answered_by(env, harvest, kind)
            fallback_error = (env.fallback.name, fb_error)
        if harvest is None:
            _log_failed_request(env, error, fallback_error)
        else:
            total = total + harvest
    return total


def _run_batch(env: _Env, batch: _Batch) -> _Harvest:
    """The first try; then one retry: a blocked prompt with fewer samples, anything else as two halves."""
    harvest, error = _ask(env, batch)
    if harvest is not None:
        return harvest
    if isinstance(error, RunnerError) and error.reason == "blocked":
        return _retry(env, [batch], blocked=True)
    return _retry(env, _halves(batch), blocked=False)


def _without_stale_guide(db: Session, harvest: _Harvest) -> _Harvest:
    """Replace stale unaccepted guide proposals, retaining accepted snapshots and their Roll back action.
    An older pending proposal restored during the run wins over this run's proposal."""
    guides = [p for p in harvest.proposals if p.kind == STYLE_GUIDE_KEY]
    if not guides:
        return harvest
    if db.query(Proposal.id).filter(Proposal.kind == STYLE_GUIDE_KEY, Proposal.status == "pending").first():
        kept = tuple(p for p in harvest.proposals if p.kind != STYLE_GUIDE_KEY)
        return _Harvest(kept, harvest.proposed - len(guides), harvest.declined, harvest.usable)
    rows = db.query(Proposal).filter(Proposal.kind == STYLE_GUIDE_KEY).all()
    # An accepted snapshot and a rejected addition (kept for History) stay; any other old row is replaced.
    stale = [p for p in rows if p.status != "accepted" and not (p.status == "rejected" and "rules" in (p.payload or {}))]
    for row in stale:
        db.delete(row)
    db.flush()
    if len(stale) < len(rows):
        for guide in guides:
            guide.key = f"{STYLE_GUIDE_KEY}:{guide.job_id}"
    return harvest


def _keyed_context(db: Session, harvest: _Harvest) -> _Harvest:
    """A Context proposal is keyed `context`, or `context:<job>` when a row of that kind exists (one key per kind)."""
    if any(p.kind == CONTEXT_KIND for p in harvest.proposals):
        if db.query(Proposal.id).filter(Proposal.kind == CONTEXT_KIND).first() is not None:
            for proposal in harvest.proposals:
                if proposal.kind == CONTEXT_KIND:
                    proposal.key = f"{CONTEXT_KIND}:{proposal.job_id}"
    return harvest


REPLACEABLE_AUDIT = ("pending", "flagged", "declined")


def _without_replaced_audit(db: Session, harvest: _Harvest) -> _Harvest:
    """The harvest as it is to be stored. An audit proposal replaces the term's pending, flagged or declined row
    unless the owner rolled it back; when the owner accepted, rejected or rolled back that row during the run, the owner's decision stays and the proposal is
    dropped. The delete checks the status itself, so a decision that lands after the harvest was read still wins."""
    dropped: set[int] = set()
    for proposal in harvest.proposals:
        if proposal.kind != AUDIT_KIND:
            continue
        held = (Proposal.kind == AUDIT_KIND, Proposal.key == proposal.key)
        replaceable = (Proposal.status.in_(REPLACEABLE_AUDIT), Proposal.payload["rolled_back"].as_boolean().is_not(True))
        db.execute(delete(Proposal).where(*held, *replaceable))
        if db.query(Proposal.id).filter(*held).first() is not None:
            dropped.add(id(proposal))
    if not dropped:
        return harvest
    gone = [p for p in harvest.proposals if id(p) in dropped]
    declined = sum(p.status == "declined" for p in gone)
    kept = tuple(p for p in harvest.proposals if id(p) not in dropped)
    return _Harvest(kept, harvest.proposed - (len(gone) - declined), harvest.declined - declined, harvest.usable)


def _store_batch(env: _Env, harvest: _Harvest) -> None:
    """Counts the batch, writes its proposals and the job's progress, and halts the run on the limit.
    One batch at a time: SQLite has one writer, and the counts and `chunks_done` are read and written back."""
    shared = env.shared
    with shared.lock, env.ctx.Session() as db:
        harvest = _keyed_context(db, _without_replaced_audit(db, _without_stale_guide(db, harvest)))
        shared.proposed += harvest.proposed
        shared.declined += harvest.declined
        shared.failed_in_a_row = 0 if harvest.usable else shared.failed_in_a_row + 1
        job = db.get(Job, env.job_id)
        db.add_all(harvest.proposals)
        job.chunks_done += 1
        job.summary = {**job.summary, "proposed": shared.proposed, "declined": shared.declined}
        db.commit()
        if shared.failed_in_a_row >= FAILED_LIMIT:
            shared.halted.set()


def _work_batch(env: _Env, batch: _Batch) -> None:
    """One batch on a pool thread: asked, retried when it fails, stored. Does nothing once the run is over."""
    shared = env.shared
    with procs.owned_by((env.ctx.slug, env.job_id)):  # a ContextVar does not cross into a pool thread
        try:
            if shared.halted.is_set() or shared.crashed.is_set() or _is_stopped(env):
                return
            _store_batch(env, _run_batch(env, batch))
        except _Stopped:
            return
        except Exception:
            shared.crashed.set()  # the job fails, so the other workers stop asking
            raise


def _run_batches(env: _Env, batches: Sequence[_Batch]) -> bool:
    """Runs the batches, as many at once as the runner allows, started in order.
    True when FAILED_LIMIT batches failed one after the other; False when done or stopped."""
    workers = max(1, min(env.runner.max_concurrency, len(batches)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_work_batch, env, batch) for batch in batches]
        for future in futures:
            future.result()  # re-raises a worker's error
    return env.shared.halted.is_set()


def _claim(ctx: ProjectContext, job_id: int) -> bool:
    """Marks a queued job running. False, with the job ended cancelled, when a Stop came before the thread did."""
    with ctx.Session() as db:
        db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running"))
        db.commit()
        if db.get(Job, job_id).status != "cancelled":
            return True
        _finish_job(db, _locked_job(db, job_id), "cancelled")
        return False


def _decided_keys(db: Session, kind: str, *, include_declined: bool) -> set[str]:
    """The keys of that kind's pending, flagged, accepted, rejected rows, plus declined unless asked again."""
    statuses = ["pending", "flagged", "accepted", "rejected"] + ([] if include_declined else ["declined"])
    rows = db.query(Proposal.key).filter(Proposal.kind == kind, Proposal.status.in_(statuses)).all()
    return {key for (key,) in rows}


def _skipped_terms(db: Session, entries: Sequence[GlossaryEntry], *, include_declined: bool) -> set[str]:
    """Terms already in the glossary, and the keys an earlier run left pending, or the owner accepted or rejected,
    or the agent declined (unless the owner asked for declined terms again). Every term the term audit holds a
    proposal for is skipped, whatever its status: the audit decides those terms."""
    audited = {key for (key,) in db.query(Proposal.key).filter(Proposal.kind == "audit")}
    return (
        {e.source_term for e in entries if e.source_term}
        | _decided_keys(db, "glossary", include_declined=include_declined)
        | audited
    )


def settled_keys(db: Session, entries: Sequence[GlossaryEntry]) -> set[str]:
    """Terms the project already decided: glossary source terms and the keys of glossary and audit proposals in
    any status but rejected. `find_candidates` leaves a お/ご form out when its bare form is here."""
    held = db.query(Proposal.key).filter(
        Proposal.kind.in_(("glossary", AUDIT_KIND)), Proposal.status.in_(("pending", "flagged", "accepted", "declined"))
    )
    return {e.source_term for e in entries if e.source_term} | {key for (key,) in held}


STEP_KINDS = ("naming", "batches", "judge_terms", "judge_styles", "notes")


def _put_step(job: Job, kind: str, runner: str, count: int | None = None) -> None:
    """Records the step the run is on, so Reference can say what it is doing and with which runner."""
    job.summary = {**job.summary, "step": {"kind": kind, "runner": runner, "count": count}}


def _lengthen_entries(ctx: ProjectContext, job_id: int) -> None:
    """The judge's own entries take the phrase their term nearly always stands in, before the Scan reads the glossary."""
    with ctx.Session() as db:
        changed = lengthen_entries(db, parser_config(db.get(Project, ctx.slug)))
        for term, phrase in changed:
            message = f'Glossary entry "{term}" is now "{phrase}", the phrase it nearly always stands in.'
            record(db, job_id, PREPARE_STAGE, "judged", message)
        recheck_terms(db, [term for pair in changed for term in pair], "glossary entry")
        db.commit()


def _plan(
    ctx: ProjectContext, job_id: int, runner: Runner, base_style: str
) -> tuple[_Env, list[_Batch], list[_Batch], list[_Batch]]:
    """Reads the project, drops the declined proposals when they are asked again, finds the glossary terms and the
    speakers to ask about, plans the Context batch (an empty guide with its style batch; a saved one while no
    Context proposal exists but declined ones) and the style guide batch (phase 1) when none is pending and it has room, and
    sets the job's counts. Returns the env, the Context batches, the style batches and the glossary and character
    batches (phase 2)."""
    with ctx.Session() as db:
        project = db.get(Project, ctx.slug)
        config = parser_config(project)
        lines = db.query(Line).filter(Line.status != ORPHANED).all()
        characters = db.query(Character).all()
        entries = db.query(GlossaryEntry).all()
        paths = {f.id: f.relative_path for f in db.query(ScriptFile)}

        job = db.get(Job, job_id)
        include_declined = job.options.get("include_declined") is True
        if include_declined:  # the unique (kind, key) would block writing a new answer for the same term
            # A Context row stays: its keys never collide (`context:<job>` once a row exists).
            db.execute(delete(Proposal).where(Proposal.status == "declined", Proposal.kind.not_in(("audit", CONTEXT_KIND))))

        # Glossary batches
        skip = _skipped_terms(db, entries, include_declined=include_declined)
        candidates, total_candidates = find_candidates(
            lines, config, name_term_filter(characters), skip, settled=settled_keys(db, entries), lengthen=True
        )
        glossary_batches = [
            _Batch("glossary", tuple(candidates[i : i + BATCH]))
            for i in range(0, len(candidates), BATCH)
        ]

        # Character batches
        char_skip = _decided_keys(db, "character", include_declined=include_declined)
        speaker_cands = find_speaker_candidates(lines, characters, skip=char_skip)
        char_batches = [
            _Batch("character", tuple(speaker_cands[i : i + CHARACTER_BATCH]))
            for i in range(0, len(speaker_cands), CHARACTER_BATCH)
        ]

        # Saved guides receive pending additions; only an initial guide auto-accepts.
        guide = (project.style_guide or "").strip()
        style_batches: list[_Batch] = []
        has_pending_guide = (
            db.query(Proposal.id)
            .filter(Proposal.kind == STYLE_GUIDE_KEY, Proposal.status == "pending")
            .first()
            is not None
        )
        has_text = style_ask(lines)  # non-orphaned dialogue or narration
        ask = has_text if len(guide) < STYLE_GUIDE_CUT and not has_pending_guide else None
        if not guide and has_pending_guide:
            record(
                db, job_id, PREPARE_STAGE, "info",
                "Style guide not written from the base guide: an earlier style proposal is waiting on Reference.",
            )
        if ask is not None:
            style_batches.append(_Batch(STYLE_GUIDE_KEY, (ask,)))
        # Only the run declines a Context row (the owner never saw it), so a declined one does not count as asked.
        asked_context = (
            db.query(Proposal.id).filter(Proposal.kind == CONTEXT_KIND, Proposal.status != "declined").first()
            is not None
        )
        # An empty guide's Context goes into the guide the style batch writes, so it is asked only with that batch.
        wants_context = (not guide and ask is not None) or (bool(guide) and not asked_context)
        context_batches = [_Batch(CONTEXT_KIND, ())] if has_text and wants_context else []

        batches = [*glossary_batches, *char_batches]

        job.started_at = job.started_at or datetime.now(UTC)
        job.chunks_total = len(context_batches) + len(style_batches) + len(batches)
        job.chunks_done = 0
        _put_step(job, "batches", runner.name)
        job.summary = {
            **job.summary,
            "candidates": total_candidates,
            "asked": len(candidates),
            "proposed": 0,
            "declined": 0,
        }
        record(db, job_id, PREPARE_STAGE, "info", "Prepare started")
        db.commit()

    by_id = {line.id: line for line in lines}
    env = _Env(ctx, job_id, runner, project, characters, entries, by_id, config, base_style=base_style,
               guide=guide or without_context_placeholder(base_style),
               evidence=ReferenceEvidence(by_id, config) if style_batches or batches else None, paths=paths)
    return env, context_batches, style_batches, batches


def _finish(ctx: ProjectContext, job_id: int, hit_failed_limit: bool) -> None:
    with ctx.Session() as db:
        job = _locked_job(db, job_id)
        if job.status == "cancelled":
            outcome = "cancelled"
        elif hit_failed_limit:
            outcome = "failed"
        else:
            outcome = "done_with_errors" if job.log else "done"
        _finish_job(db, job, outcome)


def _accept_written_guide(env: _Env, context_text: str | None = None) -> str | None:
    """Accepts the guide this run's style batch stored, writing it to the project, with this run's Context put back
    when `context_text` is given (the model may have changed it). Returns its text, or None when the batch stored
    nothing or the owner wrote a guide meanwhile (the proposal then stays pending)."""
    if _is_stopped(env):  # a Stop that came after the style batch: the guide is not written
        return None
    with env.ctx.Session() as db:
        proposal = (
            db.query(Proposal)
            .filter(Proposal.kind == STYLE_GUIDE_KEY, Proposal.job_id == env.job_id, Proposal.status == "pending")
            .first()
        )
        if proposal is None:
            return None
        if context_text is not None:
            proposal.payload = {**proposal.payload, "text": with_context(proposal.payload["text"], context_text)}
        try:
            accept(db, proposal)
        except ProposalConflict:
            return None
        record(
            db, env.job_id, PREPARE_STAGE, "info",
            "Style guide written from the base guide.",
        )
        db.commit()
        return proposal.payload["text"]


def _with_context_line(env: _Env) -> _Env:
    """On an empty guide, the env whose base guide carries the Context this run proposed; without one, a warning
    and the env unchanged (the style step then writes the Context from its own samples)."""
    if (env.project.style_guide or "").strip():
        return env  # a saved guide's Context waits on Reference
    with env.ctx.Session() as db:
        proposal = (
            db.query(Proposal)
            .filter(Proposal.kind == CONTEXT_KIND, Proposal.job_id == env.job_id, Proposal.status == "pending")
            .first()
        )
        if proposal is not None:
            text = proposal.payload["text"]
            return replace(env, base_style=with_context(env.base_style, text), context_text=text)
        log = db.get(Job, env.job_id).log
        reason = (log[-1].get("error") if log else None) or "no usable reply"
        record(
            db, env.job_id, PREPARE_STAGE, "warning",
            f"Context line not written ({reason[:120]}); the style step wrote it from its samples.",
        )
        db.commit()
        return env


def _settle_context(env: _Env, written: bool) -> None:
    """On an empty guide, this run's Context proposal is accepted when the guide was written (it is in it), else
    declined, so the next run asks again. A saved guide's proposal stays pending for the owner."""
    if (env.project.style_guide or "").strip():
        return
    with env.ctx.Session() as db:
        proposal = (
            db.query(Proposal)
            .filter(Proposal.kind == CONTEXT_KIND, Proposal.job_id == env.job_id, Proposal.status == "pending")
            .first()
        )
        if proposal is None:
            return
        proposal.status = "accepted" if written else "declined"
        proposal.decided_at = datetime.now(UTC)
        if not written:
            proposal.note = "Guide not written; asked again next run."
        db.commit()


def _warn_guide_not_written(env: _Env) -> None:
    with env.ctx.Session() as db:
        record(
            db, env.job_id, PREPARE_STAGE, "warning",
            "Style guide not written from the base guide (no usable reply, or the guide changed meanwhile). "
            "The glossary and characters use the base guide.",
        )
        db.commit()


JUDGE_KEYS = ("asked", "accepted", "edited", "flagged", "failed")
FLAG_SUGGEST_KEYS = ("asked", "suggested", "failed")


def _tally_keys(key: str) -> tuple[str, ...]:
    return FLAG_SUGGEST_KEYS if key == "flag_suggest" else JUDGE_KEYS


def _judge_samples(db: Session, props: Sequence[Proposal], config: ParserConfig) -> dict[int, list[Sample]]:
    """Each proposal's sample lines as they are now: the judge reads translations made since the Scan."""
    ids = {lid for p in props for lid in p.payload.get("sample_line_ids") or []}
    lines = {line.id: line for line in db.query(Line).filter(Line.id.in_(ids))} if ids else {}
    return {
        p.id: [
            Sample(lid, plain_text(lines[lid], config), lines[lid].translation)
            for lid in p.payload.get("sample_line_ids") or []
            if lid in lines
        ]
        for p in props
    }


def _style_judge_samples(db: Session, props: Sequence[Proposal], config: ParserConfig) -> dict[int, list[Sample]]:
    """`_judge_samples` with each line's speaker tag in front, and a line the proposal's character does not speak
    marked (context): the style judge must not read a neighbour's voice as the character's."""
    ids = {lid for p in props for lid in p.payload.get("sample_line_ids") or []}
    lines = {line.id: line for line in db.query(Line).filter(Line.id.in_(ids))} if ids else {}
    owners = {c.name_jp: c.id for c in db.query(Character).filter(Character.name_jp.in_({p.key for p in props}))}
    return {
        p.id: [
            Sample(
                lid,
                label_sample(
                    plain_text(lines[lid], config),
                    (lines[lid].speaker_raw or "").strip(" \t\u3000") or None,
                    lines[lid].character_id is not None and lines[lid].character_id == owners.get(p.key),
                ),
                lines[lid].translation,
            )
            for lid in p.payload.get("sample_line_ids") or []
            if lid in lines
        ]
        for p in props
    }


def _add_judge_tally(
    db: Session, env: _Env, tally: Counter[str], message: str | None = None, key: str = "judge"
) -> None:
    """Adds a batch's counts to the job's summary (under `key`) and its event. The caller holds the lock and commits."""
    job = db.get(Job, env.job_id)
    total = Counter(job.summary.get(key) or {})
    total.update(tally)
    keys = _tally_keys(key)
    job.summary = {**job.summary, key: {k: total[k] for k in keys}}
    if key == "flag_suggest":
        text = f"Judge suggestions for flags: {tally['asked']} asked, {tally['suggested']} suggested, {tally['failed']} failed"
    else:
        text = f"{'Judge' if key == 'judge' else 'Style judge'}: {tally['asked']} asked, {tally['accepted']} accepted, {tally['edited']} edited, {tally['flagged']} flagged, {tally['failed']} failed"
    record(db, env.job_id, PREPARE_STAGE, "judge_summary", message or text, data={k: tally[k] for k in keys})


def _scan_verdict_line(key: str, before: Mapping, settled: Settled) -> str:
    """The live log's line for an accepted or edited proposal."""
    edits = settled.edits
    if settled.verdict == "accept":
        return f'Judge accepted "{key}" as "{before.get("english", "")}": {settled.reason}'
    parts = []
    if "english" in edits:
        parts.append(f'changed "{key}" to "{edits["english"]}"')
    if "kind" in edits:
        subject = "it" if "english" in edits else f'"{key}"'
        parts.append(f'made {subject} {edits["kind"]}')
    if "category" in edits:
        parts.append(f'set category {edits["category"]}' if parts else f'set category {edits["category"]} on "{key}"')
    if not parts:
        change = f'rewrote the note on "{key}" and'
    else:
        change = parts[0] + " and" if len(parts) == 1 else ", ".join(parts) + ", and"
    return f"Judge {change} accepted it: {settled.reason}"


def _scan_flag_line(key: str, before: Mapping, settled: Settled) -> str:
    """The live log's line for a flagged proposal: the judge's reason, or the gate's with the judge's beside it."""
    head = f'Judge flagged "{key}" ("{before.get("english", "")}") for you: '
    if not settled.gate:
        return head + settled.reason + _suggestion_tail(settled)
    proposed = f'it proposed "{settled.proposed}", but ' if settled.proposed else ""
    return f"{head}{proposed}{settled.gate} (judge: {settled.reason})"  # the proposed English is the suggestion


def _suggestion_parts(s: Mapping[str, str]) -> str:
    """The fields a suggestion names, comma-separated."""
    return ", ".join([
        *([f'"{s["english"]}"'] if "english" in s else []),
        *([s["kind"]] if "kind" in s else []),
        *([f'category {s["category"]}'] if "category" in s else []),
        *(["note"] if "entry_note" in s else []),
    ])


def _suggestion_tail(settled: Settled) -> str:
    """` (suggests ...)` naming the fields a flag suggests, or nothing."""
    return f" (suggests {parts})" if (parts := _suggestion_parts(settled.suggested)) else ""


def _judge_failed(env: _Env, count: int, reason: str, detail: str | None = None, key: str = "judge") -> None:
    """`count` proposals stay as they were (pending, or flagged for the suggestion pass): the judge's call failed or
    could not be made. One verdict, no second round."""
    with env.shared.lock, env.ctx.Session() as db:
        name = "Style judge" if key == "style_judge" else "Judge"
        left = "flagged proposals as they were" if key == "flag_suggest" else "proposals pending"
        record(db, env.job_id, PREPARE_STAGE, "warning", f"{name} left {count} {left}: {reason}",
               data={"detail": detail} if detail else None)  # the runner's whole answer, for a later look
        _add_judge_tally(db, env, Counter(asked=count, failed=count), key=key)
        db.commit()


def _settle_batch(db: Session, env: _Env, judge: Runner, ids: Sequence[int], res: RunnerResult) -> Counter[str]:
    """Writes the verdicts of one call. A proposal the owner settled meanwhile, or one whose answer is missing or
    unusable or whose accept the glossary refuses, stays as it is."""
    tally: Counter[str] = Counter(asked=len(ids))
    props = {p.id: p for p in db.query(Proposal).filter(Proposal.id.in_(ids), Proposal.status == "pending")}
    characters = db.query(Character).all()
    readings = project_readings(db)
    samples = _judge_samples(db, list(props.values()), env.config)
    accepted_keys: list[str] = []
    for number, pid in enumerate(ids, start=1):
        if (prop := props.get(pid)) is None:
            continue
        translations = [s.translation or "" for s in samples[pid]]
        if (settled := settle(prop, res.replies.get(number), characters, translations, readings=readings)) is None:
            tally["failed"] += 1
            continue
        before = prop.payload
        judged = {"verdict": settled.verdict, "reason": settled.reason, "runner": judge.name,
                  **({"english": settled.proposed} if settled.proposed else {}),
                  **({"suggest": dict(settled.suggested)} if settled.suggested else {}),
                  **({"suggest_asked": True} if settled.verdict == "flag" else {})}  # it had its say
        prop.payload = {**before, "judged": {**judged, **({"gate": settled.gate} if settled.gate else {})}}
        if settled.verdict == "flag":
            flag(db, prop, settled.gate or settled.reason)
            tally["flagged"] += 1
            record(db, env.job_id, PREPARE_STAGE, "judged", _scan_flag_line(prop.key, before, settled))
            continue
        try:
            with db.begin_nested():
                accept(db, prop, settled.edits)
        except (ProposalConflict, ProposalInvalid) as exc:
            prop.payload = before
            tally["failed"] += 1
            record(db, env.job_id, PREPARE_STAGE, "warning", f'Judge could not accept "{prop.key}": {exc}')
            continue
        prop.note = f"{prop.note or ''} (Accepted by the judge: {settled.reason})".strip()
        accepted_keys.append(prop.key)
        tally["edited" if settled.verdict == "edit" else "accepted"] += 1
        record(db, env.job_id, PREPARE_STAGE, "judged", _scan_verdict_line(prop.key, before, settled))
    if accepted_keys:
        recheck_terms(db, accepted_keys, "glossary entry")  # as the owner's Accept does
    return tally


_JudgeParts = Callable[[_Env, Session, Sequence[Proposal]], list[tuple[list[int], ChunkRequest | None]]]
_SettleWith = Callable[[Session, _Env, Runner, Sequence[int], RunnerResult], Counter[str]]


def _scan_judge_parts(env: _Env, db: Session, props: Sequence[Proposal]) -> list[tuple[list[int], ChunkRequest | None]]:
    """The Scan's judge requests for these proposals, split to the prompt budget."""
    samples = _judge_samples(db, props, env.config)
    project, characters = db.get(Project, env.ctx.slug), db.query(Character).all()
    return [
        ([p.id for p in chunk], request)
        for chunk, request in split_to_fit(
            lambda chunk: judge_scan_request(project, characters, env.guide, chunk, samples), props
        )
    ]


def _judge_batch(
    env: _Env,
    judge: Runner,
    ids: Sequence[int],
    *,
    parts_for: _JudgeParts = _scan_judge_parts,
    settle_with: _SettleWith = _settle_batch,
    key: str = "judge",
    statuses: tuple[str, ...] = ("pending",),
) -> bool:
    """Asks the judge about these proposals (each in one of `statuses`), as many requests as the prompt budget needs. False when
    the job was stopped: nothing of the call it interrupted is written."""
    with env.ctx.Session() as db:
        props = db.query(Proposal).filter(Proposal.id.in_(ids), Proposal.status.in_(statuses)).order_by(Proposal.id).all()
        parts = parts_for(env, db, props)
    for chunk_ids, request in parts:
        if request is None:
            _judge_failed(env, len(chunk_ids), "its prompt is over the length limit even alone", key=key)
            continue
        if _is_stopped(env):
            return False
        res, failure, detail = _judge_ask(env, judge, request)
        if _is_stopped(env):
            return False
        answered_by = judge
        if (res is None or not res.replies) and env.fallback is not None:
            fallback = env.fallback
            if res is not None:
                _record_reply_event(env, res, stage="judge")  # the empty answer still cost tokens
            _record_judge_fallback(env, judge, len(chunk_ids), failure)
            with env.fallback_gate or nullcontext():
                if _is_stopped(env):
                    return False
                res, fb_failure, fb_detail = _judge_ask(env, fallback, request)
            if _is_stopped(env):
                return False
            if res is None or not res.replies:
                failure, detail = f"{failure} (fallback {fallback.name} also failed: {fb_failure})", fb_detail or detail
            else:
                answered_by = fallback
        if res is None or not res.replies:
            _judge_failed(env, len(chunk_ids), f"{judge.name} {failure}", detail, key=key)
            continue
        # booked apart from the Scan's own calls; a fallback's under fallback, as everywhere
        _record_reply_event(env, res, stage="judge", fallback=None if answered_by is judge else answered_by)
        with env.shared.lock, env.ctx.Session() as db:
            _add_judge_tally(db, env, settle_with(db, env, answered_by, chunk_ids, res), key=key)
            db.commit()
    return True


def _judge_ask(env: _Env, runner: Runner, request: ChunkRequest) -> tuple[RunnerResult | None, str, str | None]:
    """One judge request: the result (None when it raised), why it failed, and the runner's detail."""
    with env.ctx.Session() as db:
        try:
            return runner.translate(request, on_retry=_retry_hook(db, env.job_id, PREPARE_STAGE, runner)), "no usable answer", None
        except RunnerError as exc:
            return None, f"failed ({_error_text(exc)[:120]})", exc.detail


def _record_judge_fallback(env: _Env, judge: Runner, count: int, failure: str) -> None:
    what = "1 proposal" if count == 1 else f"{count} proposals"
    with env.ctx.Session() as db:
        record(db, env.job_id, "judge", "fallback", f"{judge.name} {failure}. Asking {env.fallback.name} about {what}",
               data={"kind": "failed", "fallback": env.fallback.name})
        db.commit()


def _judge_proposals(env: _Env, judge: Runner) -> None:
    """The judge phase (spec, Scan): once, over every glossary proposal still pending, the older ones too, in
    batches of JUDGE_BATCH. Accepted, rejected and flagged proposals are never asked again, and neither is one the
    judge already judged that the owner rolled back or restored: the judge never overrides the owner (Settled 1).
    A failed or unusable call writes no "judged", so those are asked again."""
    with env.ctx.Session() as db:
        rows = db.query(Proposal.id, Proposal.payload).filter(Proposal.kind == "glossary", Proposal.status == "pending").order_by(Proposal.id)
        ids = [pid for pid, payload in rows if "judged" not in (payload or {})]
    _judge_all(env, judge, ids)


def _judge_all(
    env: _Env,
    judge: Runner,
    ids: Sequence[int],
    *,
    parts_for: _JudgeParts = _scan_judge_parts,
    settle_with: _SettleWith = _settle_batch,
    key: str = "judge",
    statuses: tuple[str, ...] = ("pending",),
    reset: bool = True,
) -> None:
    """Starts the job's judge counts (under `key`) at zero (`reset=False` adds to counts already there), then asks the judge about `ids` in batches of JUDGE_BATCH
    until a Stop."""
    with env.ctx.Session() as db:
        job = db.get(Job, env.job_id)
        if reset or key not in job.summary:
            job.summary = {**job.summary, key: dict.fromkeys(_tally_keys(key), 0)}
        if ids:  # an empty list only zeroes the tally
            _put_step(job, "judge_styles" if key == "style_judge" else "judge_terms", judge.name, len(ids))
        db.commit()
    with procs.owned_by((env.ctx.slug, env.job_id)):  # Stop kills the judge's child process too
        for start in range(0, len(ids), JUDGE_BATCH):
            if not _judge_batch(
                env, judge, ids[start : start + JUDGE_BATCH],
                parts_for=parts_for, settle_with=settle_with, key=key, statuses=statuses,
            ):
                return


def _settle_suggest_batch(db: Session, env: _Env, judge: Runner, ids: Sequence[int], res: RunnerResult) -> Counter[str]:
    """Writes the suggestions of one call, advice only: a flag the owner settled meanwhile, or one whose answer is
    missing or unusable, stays as it is; any other gets `suggest_asked` and, when the reply gave fields, `suggest`."""
    tally: Counter[str] = Counter(asked=len(ids))
    props = {p.id: p for p in db.query(Proposal).filter(Proposal.id.in_(ids), Proposal.status == "flagged")}
    for number, pid in enumerate(ids, start=1):
        if (prop := props.get(pid)) is None:
            continue
        reply = res.replies.get(number)
        if (suggested := suggestion(prop, reply)) is None:
            tally["failed"] += 1
            continue
        judged = {**(prop.payload.get("judged") or {}), "suggest_asked": True, **({"suggest": dict(suggested)} if suggested else {})}
        prop.payload = {**prop.payload, "judged": judged}
        if suggested:
            tally["suggested"] += 1
            record(db, env.job_id, PREPARE_STAGE, "judged",
                   f'Judge suggests for flagged "{prop.key}": {_suggestion_parts(suggested)}')
        else:
            record(db, env.job_id, PREPARE_STAGE, "judged",
                   f'Judge has no suggestion for flagged "{prop.key}": {_flat(reply.text)[:NOTE_CUT]}')
    return tally


def _suggest_judge_parts(env: _Env, db: Session, props: Sequence[Proposal]) -> list[tuple[list[int], ChunkRequest | None]]:
    """The scan judge's requests for these flags, with the suggestion pass's own system prompt."""
    return [(ids, None if request is None else replace(request, system=JUDGE_SUGGEST_SYSTEM))
            for ids, request in _scan_judge_parts(env, db, props)]


def _suggest_for_flags(env: _Env, judge: Runner) -> None:
    """Once per flagged glossary proposal with no suggestion, asked or not (a flag from before the suggestion, or
    one the name check wrote): the judge may add a suggestion, nothing else. A failed or unusable call is asked again."""
    with env.ctx.Session() as db:
        rows = db.query(Proposal.id, Proposal.payload).filter(Proposal.kind == "glossary", Proposal.status == "flagged").order_by(Proposal.id)
        ids = [pid for pid, payload in rows if not {"suggest", "suggest_asked"} & ((payload or {}).get("judged") or {}).keys()]
    if ids:
        _judge_all(
            env, judge, ids, parts_for=_suggest_judge_parts, settle_with=_settle_suggest_batch,
            key="flag_suggest", statuses=("flagged",),
        )


def _style_judge_parts(
    env: _Env, db: Session, props: Sequence[Proposal], *, heal: bool = False
) -> list[tuple[list[int], ChunkRequest | None]]:
    """The style judge's requests for these proposals, split to the prompt budget."""
    samples = _style_judge_samples(db, props, env.config)
    project, characters, entries = db.get(Project, env.ctx.slug), db.query(Character).all(), db.query(GlossaryEntry).all()
    return [
        ([p.id for p in chunk], request)
        for chunk, request in split_to_fit(
            lambda chunk: style_judge_request(project, characters, env.guide, chunk, samples, entries, heal=heal), props
        )
    ]


def _settle_style_batch(db: Session, env: _Env, judge: Runner, ids: Sequence[int], res: RunnerResult) -> Counter[str]:
    """Writes the verdicts of one style call. A proposal the owner settled meanwhile, one whose character now has a
    style, or one whose answer is missing or unusable stays as it is. An accepted style is not the owner's edit."""
    tally: Counter[str] = Counter(asked=len(ids))
    props = {p.id: p for p in db.query(Proposal).filter(Proposal.id.in_(ids), Proposal.status == "pending")}
    characters, glossary = db.query(Character).all(), db.query(GlossaryEntry).all()
    for number, pid in enumerate(ids, start=1):
        if (prop := props.get(pid)) is None:
            continue
        if (settled := settle_style(prop, res.replies.get(number), characters, glossary)) is None:
            tally["failed"] += 1
            continue
        before = prop.payload
        prop.payload = {**before, "judged": judged_record(settled, judge.name, characters, glossary)}
        if settled.verdict == "flag":
            flag(db, prop, settled.gate or settled.reason)
            tally["flagged"] += 1
            why = f"{settled.gate} (judge: {settled.reason})" if settled.gate else settled.reason
            record(db, env.job_id, PREPARE_STAGE, "judged", f'Judge flagged the style of "{prop.key}" for you: {why}')
            continue
        try:
            with db.begin_nested():
                accept(db, prop, settled.edits, mark_owner=False)
        except (ProposalConflict, ProposalInvalid) as exc:
            prop.payload = before
            tally["failed"] += 1
            record(db, env.job_id, PREPARE_STAGE, "warning", f'Judge could not accept the style of "{prop.key}": {exc}')
            continue
        prop.note = f"{prop.note or ''} (Accepted by the judge: {settled.reason})".strip()
        tally["edited" if settled.verdict == "edit" else "accepted"] += 1
        what = "edited and accepted" if settled.verdict == "edit" else "accepted"
        record(db, env.job_id, PREPARE_STAGE, "judged", f'Judge {what} the style of "{prop.key}": {settled.reason}')
    return tally


def _judge_styles(env: _Env, judge: Runner) -> None:
    """The style judge phase: once, over every pending style proposal of a character that still has no style, never
    over a new speaker. A judged proposal (flagged, or one the owner restored) is not asked again."""
    with env.ctx.Session() as db:
        unstyled = {c.name_jp for c in db.query(Character) if not (c.personality_prompt or "").strip()}
        rows = db.query(Proposal.id, Proposal.key, Proposal.payload).filter(
            Proposal.kind == "character", Proposal.status == "pending"
        ).order_by(Proposal.id)
        ids = [
            pid for pid, key, payload in rows
            if key in unstyled and not (payload or {}).get("is_new") and "judged" not in (payload or {})
        ]
    if ids:
        _judge_all(env, judge, ids, parts_for=_style_judge_parts, settle_with=_settle_style_batch, key="style_judge")


def _heal_why(reason: str, prop: Proposal) -> str:
    if reason == "samples":
        return "its samples now name their speakers"
    judged = (prop.payload or {}).get("judged") or {}
    names = quoted_names(judged.get("reason") or "") if reason == "known_names" else waited_names(judged)
    quoted = ", ".join(f"'{n}'" for n in names)
    now = "" if reason == "known_names" else "now "
    return f"{quoted} {'is' if len(names) == 1 else 'are'} {now}known"


def _settle_heal_batch(db: Session, env: _Env, judge: Runner, ids: Sequence[int], res: RunnerResult) -> Counter[str]:
    """Writes the verdicts of one heal call. Each proposal and its holder are read again here: one the owner changed
    since it was chosen (settled it, edited the style) is left alone, and so is one whose answer is unusable."""
    tally: Counter[str] = Counter(asked=len(ids))
    props = {p.id: p for p in db.query(Proposal).filter(Proposal.id.in_(ids))}
    characters, glossary, counts, lines = heal_inputs(db, list(props.values()))
    holders = {c.name_jp: c for c in characters}
    for number, pid in enumerate(ids, start=1):
        if (prop := props.get(pid)) is None or (holder := holders.get(prop.key)) is None:
            continue
        if (why := heal_reason(prop, holder, characters, glossary, counts, lines)) is None:
            tally["asked"] -= 1
            if prop.status == "accepted" and (
                holder.personality_prompt != (prop.payload or {}).get("style")
                or "personality_prompt" in (holder.user_edited_fields or [])
            ):
                record(db, env.job_id, PREPARE_STAGE, "warning", f'Judge left the style of "{prop.key}" alone: it changed since it was chosen')
            continue
        if (settled := style_verdict(prop, res.replies.get(number), characters, glossary)) is None:
            tally["failed"] += 1
            continue
        because = _heal_why(why, prop)
        outcome = apply_heal(db, prop, holder, settled, judge.name, characters, glossary)
        if outcome.startswith(FAILED_PREFIX):
            tally["failed"] += 1
            record(db, env.job_id, PREPARE_STAGE, "warning", f'Judge could not re-check the style of "{prop.key}": {outcome.removeprefix(FAILED_PREFIX)}')
            continue
        tally[outcome] += 1
        why_settled = f"{settled.gate} (judge: {settled.reason})" if settled.gate else settled.reason or "no reason given"
        record(db, env.job_id, PREPARE_STAGE, "judged", f'Judge re-checked the style of "{prop.key}" ({because}): {outcome}: {why_settled}')
    return tally


def _heal_styles(env: _Env, judge: Runner) -> None:
    """Asks the style judge again about a flag whose names are now known, and once about a decision made on mixed
    samples. Adds its counts to the first pass's."""
    with env.ctx.Session() as db:
        ids = heal_candidates(db)
    if ids:
        _judge_all(
            env, judge, ids, parts_for=lambda e, db, props: _style_judge_parts(e, db, props, heal=True),
            settle_with=_settle_heal_batch,
            key="style_judge", statuses=("flagged", "accepted"), reset=False,
        )


def _with_judge_fallback(env: _Env, judge: Runner, fallback: Runner | None) -> _Env:
    """The env the judge runs in: the judge's own fallback (the job's runner may be the fallback)."""
    judge_fallback = _fallback_for(judge, fallback)
    gate = env.fallback_gate or (threading.Semaphore(judge_fallback.max_concurrency) if judge_fallback else None)
    return replace(env, fallback=judge_fallback, fallback_gate=gate)


def _name_speakers_first(ctx: ProjectContext, job_id: int, runner: Runner) -> bool:
    """Names every speaker tag no character holds (the glossary's English for a glossary-key tag, else a checked
    model guess) before the Scan proposes characters, so it never proposes a guessed name as a new speaker: one call
    per MAX_SPEAKERS tags, the most lines first, each batch committed. Best effort: a runner error is a warning and
    the Reference run goes on. False when a Stop landed; the batch it landed in is rolled back, earlier ones stay.
    A tag that is a part of one character's name is attached to it first (committed before the call, so a Stop
    keeps it), so it is neither named nor proposed."""
    with ctx.Session() as db:
        attach_and_record_name_parts(db, job_id, PREPARE_STAGE)
        db.commit()
        project = db.get(Project, ctx.slug)
        config = parser_config(project)
        lines = speaker_lines(db, config)
        tags = unnamed_tags(lines)
        done: set[str] = set()
        while left := len(ask_order(tags, done)):
            if _locked_job(db, job_id).status == "cancelled":
                db.rollback()
                return False
            asked = min(left, MAX_SPEAKERS)
            record(db, job_id, PREPARE_STAGE, "info", f"Naming {_speakers(asked)}")
            _put_step(db.get(Job, job_id), "naming", runner.name)
            db.commit()  # visible while the runner works
            stopped, naming = _name_batch(ctx, db, job_id, runner, (project, config, lines), done, asked)
            if stopped:
                return False
            if naming is None:  # a runner error, or every tag left was a character's alias
                break
            done.update(naming.asked)
    return True


def _name_batch(
    ctx: ProjectContext,
    db: Session,
    job_id: int,
    runner: Runner,
    scope: tuple[Project, ParserConfig, list[Line]],
    done: set[str],
    asked: int,
) -> tuple[bool, Naming | None]:
    """One naming call, logged and committed. (True, None) when a Stop landed (the batch rolled back); the Naming is
    None after a runner error or when nothing was left to ask."""
    project, config, lines = scope
    try:
        hook = _retry_hook(db, job_id, PREPARE_STAGE, runner)
        with procs.owned_by((ctx.slug, job_id)):  # Stop kills the naming call's child process too
            naming = name_speakers(db, runner, project, config, lines, hook, skip=done)
    except RunnerError as e:
        naming, error = None, str(e)[:ERROR_CUT]
    else:
        error = None
    if _locked_job(db, job_id).status == "cancelled":  # holds the write lock: a Stop cannot land before the commit
        db.rollback()  # the characters name_speakers added
        return True, None
    if error is not None:
        record(db, job_id, PREPARE_STAGE, "warning", f"Could not name {_speakers(asked)} ({error}). The Reference run goes on.")
    elif naming is not None:
        if naming.named:
            pairs = ", ".join(f"{tag} → {name}" for tag, name in naming.named.items())
            data = {"names": naming.named, "tokens_in": naming.tokens_in, "tokens_out": naming.tokens_out}
            record(db, job_id, PREPARE_STAGE, "info", f"Named {_speakers(len(naming.named))}: {pairs}", data=data)
        elif not naming.conflicts:
            record(db, job_id, PREPARE_STAGE, "info", f"Could not name {_speakers(asked)} (no usable reply)")
        record_naming_conflicts(db, job_id, PREPARE_STAGE, naming)
        record_naming_reply(db, job_id, PREPARE_STAGE, naming)
    db.commit()
    return False, naming


def _record_boxes(db: Session, job_id: int, boxes: Sequence[tuple[str, str]]) -> None:
    if boxes:
        pairs = ", ".join(f"{tag} → {name}" for tag, name in boxes)
        record(db, job_id, PREPARE_STAGE, "info", f"Set the name box of {_speakers(len(boxes))}: {pairs}")


def _fix_auto_names(ctx: ProjectContext, job_id: int, runner: Runner) -> bool:
    """Puts right the names this or an earlier run gave speaker tags (`auto_names`); the owner's names stay. Best
    effort, as the naming before it: after a runner error the name boxes left are asked about in the next run.
    False when a Stop landed; the call it landed in is rolled back."""
    with ctx.Session() as db:
        project = db.get(Project, ctx.slug)
        config, engine = parser_config(project), project.engine
        for old, tag in merge_twins(db):
            record(db, job_id, PREPARE_STAGE, "info", f'Joined "{old}" (VNDB) with the speaker "{tag}": the same full name')
        for tag, name in keep_honorifics(db):
            record(db, job_id, PREPARE_STAGE, "info", f"Named {tag} {name}, with its honorific")
        _record_boxes(db, job_id, name_boxes(db, engine, {}))
        db.commit()
        asked: set[str] = set()
        while boxes := {shown: c_id for shown, c_id in open_boxes(db, engine).items() if shown not in asked}:
            if _locked_job(db, job_id).status == "cancelled":
                db.rollback()
                return False
            boxes = dict(list(boxes.items())[:MAX_SPEAKERS])
            _put_step(db.get(Job, job_id), "naming", runner.name)
            db.commit()  # visible while the runner works
            naming, error = None, None
            try:
                with procs.owned_by((ctx.slug, job_id)):  # Stop kills the call's child process too
                    naming = ask_boxes(db, runner, project, config, boxes, _retry_hook(db, job_id, PREPARE_STAGE, runner))
            except RunnerError as e:
                error = str(e)[:ERROR_CUT]
            if _locked_job(db, job_id).status == "cancelled":
                db.rollback()
                return False
            if naming is None:
                message = f"Could not name the box of {_speakers(len(boxes))} ({error}). The Reference run goes on."
                record(db, job_id, PREPARE_STAGE, "warning", message)
                db.commit()
                break
            _record_boxes(db, job_id, name_boxes(db, engine, naming.named))
            record_naming_reply(db, job_id, PREPARE_STAGE, naming)
            db.commit()
            asked.update(boxes)
    return True


def run_prepare(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    fallback: Runner | None = None,
    base_style: str = BASE_STYLE_GUIDE,
    judge: Runner | None = None,
    context: Runner | None = None,
) -> None:
    """Runs a prepare job. Phase 1: the Context line on `context` (default `runner`), then review the guide alone;
    only an empty guide's initial proposal auto-accepts, with that Context in it.
    Phase 2: the glossary and character batches, which carry that guide (spec 2.1-2.3). Phase 3, with a judge: it
    settles every pending glossary proposal."""
    with _fails_job_on_error(ctx, job_id):
        if not _claim(ctx, job_id):
            return
        if not _name_speakers_first(ctx, job_id, runner):
            return _finish(ctx, job_id, False)
        if not _fix_auto_names(ctx, job_id, runner):
            return _finish(ctx, job_id, False)
        _lengthen_entries(ctx, job_id)
        env, context_batches, style_batches, batches = _plan(ctx, job_id, runner, base_style)
        if chosen := _fallback_for(runner, fallback):
            env = replace(env, fallback=chosen, fallback_gate=threading.Semaphore(chosen.max_concurrency))
        hit_failed_limit = False
        if context_batches:
            context_runner = context or runner  # its own fallback and gate, as the judge has
            context_env = _with_judge_fallback(replace(env, runner=context_runner), context_runner, fallback)
            hit_failed_limit = _run_batches(context_env, context_batches)
            env.shared.failed_in_a_row = 0  # a failed Context does not count toward the later batches' halt
            if hit_failed_limit or _is_stopped(env):
                _settle_context(env, False)
                return _finish(ctx, job_id, hit_failed_limit)
            env = _with_context_line(env)
        saved_guide = bool((env.project.style_guide or "").strip())
        if style_batches:
            hit_failed_limit = _run_batches(env, style_batches)
            written = None
            if not saved_guide and not hit_failed_limit and not _is_stopped(env):
                written = _accept_written_guide(env, env.context_text)
            _settle_context(env, written is not None)
            if hit_failed_limit or _is_stopped(env):
                return _finish(ctx, job_id, hit_failed_limit)
            if saved_guide:
                pass  # additions to an existing guide wait on Reference, never used before Accept
            elif written is None:
                _warn_guide_not_written(env)
            else:
                env = replace(env, guide=written)
        hit_failed_limit = _run_batches(env, batches)
        if not hit_failed_limit and not _is_stopped(env):
            _merge_held_speakers(env)
            _align_proposals(env)
            _flag_name_conflicts(env)
            _propose_family_names(env)
            _link_call_owners(env)
            if not _is_stopped(env):
                hit_failed_limit = _ask_identities(env)
        if not hit_failed_limit and not _is_stopped(env):
            _decline_walk_on_styles(env)
        if judge is not None and not hit_failed_limit and not _is_stopped(env):
            judge_env = _with_judge_fallback(env, judge, fallback)
            _judge_proposals(judge_env, judge)
            if not _is_stopped(env):
                _suggest_for_flags(judge_env, judge)
            if not _is_stopped(env):
                _judge_styles(judge_env, judge)
            if not _is_stopped(env):
                _heal_styles(judge_env, judge)
        if not hit_failed_limit and not _is_stopped(env):
            _read_notes(env)
        _finish(ctx, job_id, hit_failed_limit)
