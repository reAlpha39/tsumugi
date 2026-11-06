"""Prepare: the glossary, character and style guide requests, reply parsing, and the job runner (spec 2.1-2.3)."""

import threading
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Literal, TypeVar

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.core import proc as procs
from app.core.config import Settings
from app.db.models import Character, GlossaryEntry, Job, Line, Project, Proposal
from app.glossary_forms import KIND_FIXED, KIND_FLEXIBLE
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.projects import ProjectContext, parser_config
from app.proposals import CATEGORIES, STYLE_GUIDE_KEY, ProposalConflict, accept
from app.translation.candidates import (
    Candidate,
    SAMPLES_BLOCKED,
    Sample,
    find_candidates,
    form_evidence,
    name_keys,
    pick_samples,
    sample_limit,
)
from app.translation.events import record
from app.translation.names import _flat
from app.translation.pipeline import (
    _fails_job_on_error,
    _fallback_for,
    _finish_job,
    _locked_job,
    _retry_hook,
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
)
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Reply, Runner, RunnerError, RunnerResult
from app.translation.speakers import KNOWN_NAMES, NAME_CUT, clean_speaker_name, is_placeholder

PREPARE_STAGE = "prepare"
FAILED_LIMIT = 3
SYSTEM_PREFIX = "You help set up a glossary"
BATCH = 10
ENTRY_NOTE_CUT = 300
NOTE_CUT = 300
KNOWN_ENTRIES = 40

SYSTEM = f"""{SYSTEM_PREFIX} for a visual novel translation.
Propose an entry only when a fixed rendering matters: an invented or setting-specific term, place, organisation, title or form of address, item, recurring phrase, or a term the samples render two or more ways.
Never propose ordinary words, ordinary loanwords, or sound effects.
Keep Japanese honorifics as romaji suffixes.
Reply with only one JSON object from each candidate number to:
- "text": the proposed English translation, or "-" if no entry is needed.
- "note": a short reason why you proposed this rendering or declined it.
- "category": one of "location", "item", "concept", "other".
- "marker": "drift" if translations in the samples are inconsistent, "stiff" if the current rendering is overly literal, or "" otherwise.
- "entry_note": guidance to put in the glossary notes, or "".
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
    parts: list[str] = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    guide = (project.style_guide if style_guide is None else style_guide) or ""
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


def _usable_english(raw_text: str) -> str | None:
    """The cleaned reply, or None when it is too long to be a term, has no letter or digit, or is a placeholder.

    A reply is never truncated: a cut sentence would be stored as a term the owner might accept.
    """
    if len(_flat(raw_text)) > NAME_CUT:
        return None
    cleaned = clean_speaker_name(raw_text)
    return None if is_placeholder(cleaned) else cleaned


def parse_glossary_reply(reply: Reply | None) -> GlossaryReply | None:
    if reply is None:
        return None

    raw_text = (reply.text or "").strip()
    is_declined = raw_text == "-"
    english = None if is_declined else _usable_english(raw_text)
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
    stage = "prepare" if project.stage_runners and "prepare" in project.stage_runners else "draft"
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


_Item = TypeVar("_Item")


@dataclass(frozen=True)
class _Batch:
    kind: str
    items: tuple[Candidate | SpeakerCandidate | StyleAsk, ...]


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
        samples[cand.term] = pick_samples(cand, env.by_id, env.config, limit)
    return glossary_request(env.project, env.characters, env.entries, items, samples, style_guide=env.guide), samples


def _request_characters(
    env: _Env, items: Sequence[SpeakerCandidate], *, blocked: bool
) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]:
    limit = SAMPLES_BLOCKED if blocked else SPEAKER_SAMPLES
    samples = {cand.term: pick_samples(cand, env.by_id, env.config, limit) for cand in items}
    return character_request(env.project, items, samples, style_guide=env.guide), samples


def _request_style_guide(
    env: _Env, ask: StyleAsk, *, blocked: bool
) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]:
    samples = style_samples(ask, env.by_id, env.config, blocked=blocked)
    return style_guide_request(env.project, samples, env.base_style), samples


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
    payload = {
        "english": parsed.english,
        "category": parsed.category,
        "entry_note": parsed.entry_note,
        "marker": parsed.marker,
        "evidence": form_evidence(cand, parsed.english, by_id),
        "sample_line_ids": sample_line_ids,
        "kind": KIND_FIXED if any(cand.term == c.name_jp or cand.term in (c.aliases or []) for c in characters) else parsed.kind,
    }
    return Proposal(kind="glossary", key=cand.term, payload=payload, status="pending", note=parsed.note, job_id=job_id)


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


def _collect_style_guide(env: _Env, ask: StyleAsk, res: RunnerResult) -> _Harvest:
    parsed = parse_style_reply(
        res.replies.get(1),
        current=env.project.style_guide or "",
    )
    if parsed is None:
        return _Harvest(usable=False)
    if parsed.text is None:
        return _Harvest(usable=True)
    payload = {"text": parsed.text, "based_on": env.project.style_guide or "", "sample_line_ids": []}
    guide = Proposal(
        kind=STYLE_GUIDE_KEY,
        key=STYLE_GUIDE_KEY,
        payload=payload,
        status="pending",
        note=parsed.note,
        job_id=env.job_id,
    )
    return _Harvest((guide,), 1, 0, usable=True)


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
        return _collect_style_guide(env, ask, res)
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
        record(db, env.job_id, PREPARE_STAGE, "failed", f"Request failed: {error_msg}", data=data)
        db.commit()


def _record_reply_event(env: _Env, res: RunnerResult, *, fallback: Runner | None = None) -> None:
    data: dict[str, float | int | bool] = {
        "tokens_in": res.tokens_in,
        "tokens_out": res.tokens_out,
        "latency_ms": res.latency_ms,
    }
    if res.cost is not None:
        data["cost"] = res.cost
    text = f"Reply in {res.latency_ms / 1000:.1f} s"
    if fallback is not None:
        data["fallback"] = True
        text += f" from {fallback.name}"
    with env.ctx.Session() as db:
        record(db, env.job_id, PREPARE_STAGE, "reply", text, data=data)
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
    """The harvest as it is to be stored. A style guide proposal replaces the old non-pending row; when a pending
    row exists by now (the owner restored the rejected one during the run) that row wins and the proposal is dropped."""
    guides = [p for p in harvest.proposals if p.kind == STYLE_GUIDE_KEY]
    if not guides:
        return harvest
    if db.query(Proposal.id).filter(Proposal.kind == STYLE_GUIDE_KEY, Proposal.status == "pending").first():
        kept = tuple(p for p in harvest.proposals if p.kind != STYLE_GUIDE_KEY)
        return _Harvest(kept, harvest.proposed - len(guides), harvest.declined, harvest.usable)
    db.execute(delete(Proposal).where(Proposal.kind == STYLE_GUIDE_KEY))
    return harvest


def _store_batch(env: _Env, harvest: _Harvest) -> None:
    """Counts the batch, writes its proposals and the job's progress, and halts the run on the limit.
    One batch at a time: SQLite has one writer, and the counts and `chunks_done` are read and written back."""
    shared = env.shared
    with shared.lock, env.ctx.Session() as db:
        harvest = _without_stale_guide(db, harvest)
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
    """The keys of that kind's pending, accepted, rejected rows, plus declined unless asked again."""
    statuses = ["pending", "accepted", "rejected"] + ([] if include_declined else ["declined"])
    rows = db.query(Proposal.key).filter(Proposal.kind == kind, Proposal.status.in_(statuses)).all()
    return {key for (key,) in rows}


def _skipped_terms(db: Session, entries: Sequence[GlossaryEntry], *, include_declined: bool) -> set[str]:
    """Terms already in the glossary, and the keys an earlier run left pending, or the owner accepted or rejected,
    or the agent declined (unless the owner asked for declined terms again)."""
    return {e.source_term for e in entries if e.source_term} | _decided_keys(
        db, "glossary", include_declined=include_declined
    )


def _plan(
    ctx: ProjectContext, job_id: int, runner: Runner, base_style: str
) -> tuple[_Env, list[_Batch], list[_Batch]]:
    """Reads the project, drops the declined proposals when they are asked again, finds the glossary terms and the
    speakers to ask about, plans the style guide batch (phase 1) when the guide is empty and none is pending, and
    sets the job's counts. Returns the env, the style batches and the glossary and character batches (phase 2)."""
    with ctx.Session() as db:
        project = db.get(Project, ctx.slug)
        config = parser_config(project)
        lines = db.query(Line).filter(Line.status != ORPHANED).all()
        characters = db.query(Character).all()
        entries = db.query(GlossaryEntry).all()

        job = db.get(Job, job_id)
        include_declined = job.options.get("include_declined") is True
        if include_declined:  # the unique (kind, key) would block writing a new answer for the same term
            db.execute(delete(Proposal).where(Proposal.status == "declined"))

        # Glossary batches
        names = name_keys(characters)
        skip = _skipped_terms(db, entries, include_declined=include_declined)
        candidates, total_candidates = find_candidates(lines, config, names, skip)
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

        # Style guide batch: only for an empty guide, and not while an older proposal waits for the owner
        guide = (project.style_guide or "").strip()
        style_batches: list[_Batch] = []
        has_pending_guide = (
            db.query(Proposal.id)
            .filter(Proposal.kind == STYLE_GUIDE_KEY, Proposal.status == "pending")
            .first()
            is not None
        )
        ask = style_ask(lines) if not guide and not has_pending_guide else None
        if not guide and has_pending_guide:
            record(
                db, job_id, PREPARE_STAGE, "info",
                "Style guide not written from the base guide: an earlier style proposal is waiting on Reference.",
            )
        if ask is not None:
            style_batches.append(_Batch(STYLE_GUIDE_KEY, (ask,)))

        batches = [*glossary_batches, *char_batches]

        job.started_at = job.started_at or datetime.now(UTC)
        job.chunks_total = len(style_batches) + len(batches)
        job.chunks_done = 0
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
    env = _Env(ctx, job_id, runner, project, characters, entries, by_id, config, base_style=base_style, guide=guide or without_context_placeholder(base_style))
    return env, style_batches, batches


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


def _accept_written_guide(env: _Env) -> str | None:
    """Accepts the guide this run's style batch stored, writing it to the project. Returns its text, or None when
    the batch stored nothing or the owner wrote a guide meanwhile (the proposal then stays pending)."""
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
        try:
            accept(db, proposal)
        except ProposalConflict:
            return None
        record(
            db, env.job_id, PREPARE_STAGE, "info",
            "Style guide written from the base guide and accepted. Roll it back on Reference.",
        )
        db.commit()
        return proposal.payload["text"]


def _warn_guide_not_written(env: _Env) -> None:
    with env.ctx.Session() as db:
        record(
            db, env.job_id, PREPARE_STAGE, "warning",
            "Style guide not written from the base guide (no usable reply, or the guide changed meanwhile). "
            "The glossary and characters use the base guide.",
        )
        db.commit()


def run_prepare(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    fallback: Runner | None = None,
    base_style: str = BASE_STYLE_GUIDE,
) -> None:
    """Runs a prepare job. Phase 1: the style guide batch alone, for an empty guide, accepted when it is usable.
    Phase 2: the glossary and character batches, which carry that guide (spec 2.1-2.3)."""
    with _fails_job_on_error(ctx, job_id):
        if not _claim(ctx, job_id):
            return
        env, style_batches, batches = _plan(ctx, job_id, runner, base_style)
        if chosen := _fallback_for(runner, fallback):
            env = replace(env, fallback=chosen, fallback_gate=threading.Semaphore(chosen.max_concurrency))
        hit_failed_limit = False
        if style_batches:
            hit_failed_limit = _run_batches(env, style_batches)
            if hit_failed_limit or _is_stopped(env):
                return _finish(ctx, job_id, hit_failed_limit)
            if (written := _accept_written_guide(env)) is None:
                if _is_stopped(env):
                    return _finish(ctx, job_id, False)
                _warn_guide_not_written(env)
            else:
                env = replace(env, guide=written)
        hit_failed_limit = _run_batches(env, batches)
        _finish(ctx, job_id, hit_failed_limit)
