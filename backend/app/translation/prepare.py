"""Glossary preparation requests, reply parsing, and job runner (spec 2.1-2.3)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, update

from app.core import proc as procs
from app.core.config import Settings
from app.db.models import Character, GlossaryEntry, Job, Line, Project, Proposal
from app.engines.kirikiri.ks_parser import ParserConfig
from app.importer import ORPHANED
from app.projects import ProjectContext, parser_config
from app.translation.candidates import (
    Candidate,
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
    _finish_job,
    _locked_job,
    _retry_hook,
    runner_for,
)
from app.translation.prompt import LANG_NAMES
from app.translation.runners import ChunkRequest, Reply, Runner, RunnerError, RunnerResult
from app.translation.speakers import KNOWN_NAMES, NAME_CUT, clean_speaker_name

PREPARE_STAGE = "prepare"
FAILED_LIMIT = 3
SYSTEM_PREFIX = "You help set up a glossary"
BATCH = 10
CATEGORIES = ("location", "item", "concept", "other")
ENTRY_NOTE_CUT = 300
PLACEHOLDERS = frozenset({"n/a", "none", "null", "tbd"})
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
Write no other text.
Example reply: {{"1": {{"text": "Hyouji", "note": "Setting term, samples drift between Hyouji and Hakarigoto.", "category": "concept", "marker": "drift", "entry_note": "Keep Hyouji."}}, "2": {{"text": "-", "note": "Ordinary word.", "category": "other", "marker": "", "entry_note": ""}}}}"""


@dataclass(frozen=True)
class GlossaryReply:
    english: str | None
    note: str
    category: str
    marker: str
    entry_note: str


def glossary_request(
    project: Project,
    characters: Sequence[Character],
    entries: Sequence[GlossaryEntry],
    batch: Sequence[Candidate],
    samples: Mapping[str, Sequence[Sample]],
) -> ChunkRequest:
    parts: list[str] = [
        f"Source language: {LANG_NAMES.get(project.source_lang, project.source_lang)}",
        f"Target language: {LANG_NAMES.get(project.target_lang, project.target_lang)}",
    ]
    if (project.style_guide or "").strip():
        parts.append(f"Style guide:\n{project.style_guide.strip()}")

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
    if not any(ch.isalnum() for ch in cleaned) or cleaned.lower() in PLACEHOLDERS:
        return None
    return cleaned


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

    return GlossaryReply(
        english=english,
        note=note,
        category=category,
        marker=marker,
        entry_note=entry_note,
    )


def prepare_runner_for(settings: Settings, project: Project) -> Runner:
    """Prepare runner when set on the project, otherwise draft runner."""
    stage = "prepare" if project.stage_runners and "prepare" in project.stage_runners else "draft"
    return runner_for(settings, project, stage)


def _execute_subbatch(
    cand_subbatch: Sequence[Candidate],
    *,
    blocked: bool,
    project: Project,
    characters: Sequence[Character],
    entries: Sequence[GlossaryEntry],
    by_id: Mapping[int, Line],
    config: ParserConfig,
    runner: Runner,
    ctx: ProjectContext,
    job_id: int,
) -> tuple[RunnerResult | None, Exception | None, dict[str, list[Sample]]]:
    samples_map: dict[str, list[Sample]] = {}
    for c in cand_subbatch:
        limit = sample_limit(c, by_id, blocked=blocked)
        samples_map[c.term] = pick_samples(c, by_id, config, limit)

    req = glossary_request(project, characters, entries, cand_subbatch, samples_map)
    with ctx.Session() as db:
        hook = _retry_hook(db, job_id, PREPARE_STAGE, runner)
        try:
            res = runner.translate(req, on_retry=hook)
            return res, None, samples_map
        except RunnerError as e:
            return None, e, samples_map


def _parse_and_collect(
    cand_subbatch: Sequence[Candidate],
    res: RunnerResult,
    samples_map: Mapping[str, Sequence[Sample]],
    by_id: Mapping[int, Line],
    job_id: int,
) -> tuple[list[Proposal], int, int]:
    props: list[Proposal] = []
    proposed = 0
    declined = 0
    for idx, cand in enumerate(cand_subbatch):
        num = idx + 1
        if num not in res.replies:
            continue
        reply = res.replies[num]
        parsed = parse_glossary_reply(reply)
        if parsed is None:
            continue
        if parsed.english is None:
            props.append(
                Proposal(
                    kind="glossary",
                    key=cand.term,
                    payload={},
                    status="declined",
                    note=parsed.note,
                    job_id=job_id,
                )
            )
            declined += 1
        else:
            evidence = form_evidence(cand, parsed.english, by_id)
            sample_line_ids = [s.line_id for s in samples_map.get(cand.term, ())]
            payload = {
                "english": parsed.english,
                "category": parsed.category,
                "entry_note": parsed.entry_note,
                "marker": parsed.marker,
                "evidence": evidence,
                "sample_line_ids": sample_line_ids,
            }
            props.append(
                Proposal(
                    kind="glossary",
                    key=cand.term,
                    payload=payload,
                    status="pending",
                    note=parsed.note,
                    job_id=job_id,
                )
            )
            proposed += 1
    return props, proposed, declined


def _log_failed_request(
    ctx: ProjectContext,
    job_id: int,
    error: Exception | None,
) -> None:
    error_msg = str(error) if error is not None else "empty reply"
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        job.log = [*job.log, {"line_ids": [], "error": error_msg}]
        data: dict[str, str] = {"note": error_msg}
        if getattr(error, "detail", None):
            data["detail"] = error.detail
        record(db, job_id, PREPARE_STAGE, "failed", f"Request failed: {error_msg}", data=data)
        db.commit()


def _record_reply_event(
    ctx: ProjectContext,
    job_id: int,
    res: RunnerResult,
) -> None:
    with ctx.Session() as db:
        record(
            db,
            job_id,
            PREPARE_STAGE,
            "reply",
            f"Reply in {res.latency_ms / 1000:.1f} s",
            data={
                "tokens_in": res.tokens_in,
                "tokens_out": res.tokens_out,
                "latency_ms": res.latency_ms,
            },
        )
        db.commit()


def run_prepare(ctx: ProjectContext, job_id: int, runner: Runner) -> None:
    """Runs a glossary preparation job in batches (spec 2.1-2.3)."""
    with _fails_job_on_error(ctx, job_id):
        with ctx.Session() as db:
            db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running"))
            db.commit()
            job = db.get(Job, job_id)
            if job.status == "cancelled":
                locked = _locked_job(db, job_id)
                _finish_job(db, locked, "cancelled")
                return

            project = db.get(Project, ctx.slug)
            config = parser_config(project)
            lines = db.query(Line).filter(Line.status != ORPHANED).all()
            characters = db.query(Character).all()
            entries = db.query(GlossaryEntry).all()

            db.execute(delete(Proposal).where(Proposal.kind == "glossary", Proposal.status == "pending"))

            existing_terms = {e.source_term for e in entries if e.source_term}
            decided_proposals = db.query(Proposal.key).filter(
                Proposal.kind == "glossary",
                Proposal.status.in_(["accepted", "rejected", "declined"]),
            ).all()
            skip = existing_terms | {p[0] for p in decided_proposals}

            names = name_keys(characters)
            candidates, total_candidates = find_candidates(lines, config, names, skip)

            batches = [candidates[i : i + BATCH] for i in range(0, len(candidates), BATCH)]

            job.started_at = job.started_at or datetime.now(UTC)
            job.chunks_total = len(batches)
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
        proposed_count = 0
        declined_count = 0
        consecutive_failed = 0
        stopped_early_failed = False

        with procs.owned_by((ctx.slug, job_id)):
            for batch in batches:
                with ctx.Session() as db:
                    job = db.get(Job, job_id)
                    if job.status == "cancelled":
                        break

                res, err, samples_map = _execute_subbatch(
                    batch,
                    blocked=False,
                    project=project,
                    characters=characters,
                    entries=entries,
                    by_id=by_id,
                    config=config,
                    runner=runner,
                    ctx=ctx,
                    job_id=job_id,
                )

                with ctx.Session() as db:
                    job = db.get(Job, job_id)
                    if job.status == "cancelled":
                        break

                batch_proposals: list[Proposal] = []
                batch_produced_usable = False

                if res is not None and bool(res.replies):
                    batch_produced_usable = True
                    _record_reply_event(ctx, job_id, res)
                    props, p_count, d_count = _parse_and_collect(batch, res, samples_map, by_id, job_id)
                    batch_proposals.extend(props)
                    proposed_count += p_count
                    declined_count += d_count
                else:
                    is_blocked = isinstance(err, RunnerError) and err.reason == "blocked"
                    if is_blocked:
                        res2, err2, samples_map2 = _execute_subbatch(
                            batch,
                            blocked=True,
                            project=project,
                            characters=characters,
                            entries=entries,
                            by_id=by_id,
                            config=config,
                            runner=runner,
                            ctx=ctx,
                            job_id=job_id,
                        )
                        with ctx.Session() as db:
                            job = db.get(Job, job_id)
                            if job.status == "cancelled":
                                break
                        if res2 is not None and bool(res2.replies):
                            batch_produced_usable = True
                            _record_reply_event(ctx, job_id, res2)
                            props, p_count, d_count = _parse_and_collect(
                                batch, res2, samples_map2, by_id, job_id
                            )
                            batch_proposals.extend(props)
                            proposed_count += p_count
                            declined_count += d_count
                        else:
                            _log_failed_request(ctx, job_id, err2)
                    else:
                        mid = len(batch) // 2
                        halves = [batch[:mid], batch[mid:]] if mid > 0 else [batch]
                        for half in halves:
                            res_half, err_half, samples_map_half = _execute_subbatch(
                                half,
                                blocked=False,
                                project=project,
                                characters=characters,
                                entries=entries,
                                by_id=by_id,
                                config=config,
                                runner=runner,
                                ctx=ctx,
                                job_id=job_id,
                            )
                            with ctx.Session() as db:
                                job = db.get(Job, job_id)
                                if job.status == "cancelled":
                                    break
                            if res_half is not None and bool(res_half.replies):
                                batch_produced_usable = True
                                _record_reply_event(ctx, job_id, res_half)
                                props, p_count, d_count = _parse_and_collect(
                                    half, res_half, samples_map_half, by_id, job_id
                                )
                                batch_proposals.extend(props)
                                proposed_count += p_count
                                declined_count += d_count
                            else:
                                _log_failed_request(ctx, job_id, err_half)

                with ctx.Session() as db:
                    job = db.get(Job, job_id)
                    if job.status == "cancelled":
                        break

                    for prop in batch_proposals:
                        db.add(prop)
                    job.chunks_done += 1
                    job.summary = {
                        **job.summary,
                        "proposed": proposed_count,
                        "declined": declined_count,
                    }
                    db.commit()

                if batch_produced_usable:
                    consecutive_failed = 0
                else:
                    consecutive_failed += 1
                    if consecutive_failed >= FAILED_LIMIT:
                        stopped_early_failed = True
                        break

        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            if job.status == "cancelled":
                outcome = "cancelled"
            elif stopped_early_failed:
                outcome = "failed"
            else:
                outcome = "done_with_errors" if job.log else "done"
            _finish_job(db, job, outcome)

