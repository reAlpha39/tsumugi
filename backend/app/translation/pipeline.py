"""The agent loop. A job selects lines, sends them chunk by chunk to a runner, and saves the replies with QC.
Run pipeline first names the speakers no character holds, then accepts the clean lines. Pause and Stop are checked
between chunks.
In M1 the pipeline is draft, then QC (inside save_translation), then acceptance; M2 and M3 add stages before acceptance.
"""

import math
import re
import threading
import time
import traceback
from collections import Counter, deque
from collections.abc import Callable, Collection, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import partial
from itertools import groupby
from typing import Any, Literal, NamedTuple

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.qc.repair import repaired
from app.core import proc as procs
from app.core.agy import NO_AGY, AgyPathError, resolve_agy
from app.core.codex import NO_CODEX, CodexPathError, resolve_codex
from app.core.config import RunnerConfig, Settings
from app.core.secrets import get_key
from app.semantic_macros import with_semantic_rules
from app.translation.semantic_policy import capture_policy, policy_matches
from app.db.models import (
    AiResponse,
    GlossaryEntry,
    Job,
    JobEvent,
    Line,
    Project,
    Revision,
    ScriptFile,
)
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import mask_for_line, unmask
from app.glossary_forms import guard_terms, parse_term_notes, write_term_notes
from app.importer import ORPHANED
from app.projects import ProjectContext, parser_config
from app.qc.rules import apply_qc, blank_source, reimport_message
from app.queries import line_id_in, needs_polish_filter, needs_review_filter
from app.translation.agy_runner import MAX_PROMPT_CHARS, AgyRunner
from app.translation.codex_runner import CodexRunner
from app.translation.autofix import (
    BEFORE_LINES,
    apply_fix,
    build_autofix_request,
    make_autofix_chunks,
    overflow_feedback,
    repair_hearts,
    select_autofix_lines,
)
from app.translation.chunker import (
    FLUENCY_LINES,
    chunks_phrase,
    ChunkContext,
    build_context,
    format_context,
    lines_json,
    make_chunks,
    select_lines,
    with_history,
)
from app.translation.escalate import (
    AGENT_FLAG_STAGES,
    ESCALATE_GROUP_MAX_CHARS,
    ESCALATE_PROMPT_BUDGET,
    ESCALATE_STEPS,
    ESCALATE_TOO_LONG,
    build_escalate_request,
    make_escalate_chunks,
    over_budget,
    runner_prompt_cap,
    select_escalate_lines,
)
from app.translation.escalate_apply import EscalateOutcome, apply_blocked, apply_escalate
from app.translation.events import (
    attach_and_record_name_parts,
    figures_with_stages,
    prune_old_runs,
    record,
    record_naming_conflicts,
    record_naming_reply,
)
from app.translation.fluency import FluencyOutcome, apply_fluency, guard_source, build_fluency_request, select_fluency_lines
from app.translation.judge import ASKING_STAGES, TOO_LONG, Judged, apply_verdicts, build_judge_request, collect_asks
from app.translation.ladder import BLOCKED_STEPS, Step, Streaks, describe_lines, split
from app.translation.names import EMPTY, characters_block, glossary_block, glossary_entries
from app.translation.quota import Hit, QuotaGate
from app.translation.repeats import Copied, HeldLine, copy_repeats, held_lines
from app.translation.rereview_check import (
    CHECK_GROUP_STAGE,
    CHECK_STAGE,
    CheckCase,
    build_check_group_request,
    build_check_request,
    check_cases,
    check_decision,
    group_cases,
)
from app.translation.response_schemas import translation_item, typed
from app.translation.prompt import LANG_NAMES, TemplateText, active_template, render, stable_chars
from app.translation.review import ReviewOutcome, apply_review, build_review_request, select_review_lines
from app.translation.route_select import route_line_ids, select_route_lines, settled_in_run, unread_route_lines
from app.translation.runners import (
    MAX_ATTEMPTS,
    ApiRunner,
    ChunkRequest,
    Reply,
    RetryHook,
    Runner,
    RunnerError,
    RunnerResult,
    with_answered,
)
from app.translation.speakers import MAX_SPEAKERS, ask_order, name_speakers, unnamed_tags

Outcome = Literal["done", "done_with_errors", "cancelled", "failed"]


class Failure(NamedTuple):
    line_ids: list[int]
    error: str
    detail: str | None = None
    blocked: bool = False
    diagnostics: dict | None = None


FileChunks = list[tuple[int, list[Line]]]  # one file's chunks with their 1-based index in the job

LOCKED = ("reviewed", "approved")
MISSING_ERROR = "Invalid reply: no valid entry after one retry"
NOT_COPIED = "Not copied: the first copy has no translation"


def _request(
    db: Session, project: Project, chunk: list[Line], context: ChunkContext, config: ParserConfig, *, characters: bool = True,
    template: TemplateText | None = None,
) -> ChunkRequest:
    template = template or active_template(db, "draft")
    values = {
        "source_lang": LANG_NAMES.get(project.source_lang, project.source_lang),
        "target_lang": LANG_NAMES.get(project.target_lang, project.target_lang),
        "style_guide": project.style_guide,
        "characters": characters_block(db, context) if characters else EMPTY,
        "glossary": glossary_block(db, context),
        # Japanese only: with its own earlier English in view, Draft copied one slip into later lines
        # (docs/records/2026-11-30-draft-attrib-results.md); the 2026-12-01 pilot read no worse without it.
        "history": format_context(context.history, with_translation=False),
        "preview": format_context(context.preview, with_translation=False),
        "lines": lines_json(context.lines),
    }
    request = ChunkRequest(
        system=with_semantic_rules(render(template.system, values), config),
        user=render(template.user, values),
        stable_chars=stable_chars(template.user, values),
        line_ids=tuple(line.id for line in chunk),
    )
    return typed(request, translation_item([entry.id for entry in glossary_entries(db, context)]))


def build_request(
    db: Session, project: Project, chunk: list[Line], config: ParserConfig, *, template: TemplateText | None = None
) -> ChunkRequest:
    return _request(db, project, chunk, build_context(db, chunk, config, engine=project.engine), config, template=template)


RequestBuilder = Callable[[Session, Project, list[Line], ParserConfig, int | None, bool], ChunkRequest]


def _build_draft_request(
    db: Session,
    project: Project,
    piece: list[Line],
    config: ParserConfig,
    history_lines: int | None,
    characters: bool,
    *,
    template: TemplateText | None = None,
) -> ChunkRequest:
    context = build_context(db, piece, config, engine=project.engine)
    if history_lines is not None:
        context = with_history(context, history_lines)
    return _request(db, project, piece, context, config, characters=characters, template=template)


def _build_autofix_request(
    db: Session,
    project: Project,
    piece: list[Line],
    config: ParserConfig,
    history_lines: int | None,
    characters: bool,
    *,
    feedback: dict[int, dict] | None = None,
) -> ChunkRequest:
    """None is the default two before lines. A ladder step with history sends one fewer than that, so it differs
    from the prompt that was blocked; no history sends none."""
    before_lines = BEFORE_LINES if history_lines is None else min(history_lines, BEFORE_LINES - 1)
    return build_autofix_request(db, project, piece, config, before_lines=before_lines, characters=characters,
                                 feedback=feedback)


def _build_review_request(
    db: Session,
    project: Project,
    piece: list[Line],
    config: ParserConfig,
    history_lines: int | None,
    characters: bool,
    *,
    ignore_reviews: bool = False,
    first_look: Collection[int] = (),
    judge_on: bool = False,
) -> ChunkRequest:
    return build_review_request(db, project, piece, config, history_lines=history_lines, characters=characters,
                                ignore_reviews=ignore_reviews, first_look=first_look, judge_on=judge_on)


def _build_fluency_request(
    db: Session,
    project: Project,
    piece: list[Line],
    config: ParserConfig,
    history_lines: int | None,
    characters: bool,
    *,
    judge_on: bool = False,
) -> ChunkRequest:
    return build_fluency_request(db, project, piece, config, history_lines=history_lines, characters=characters,
                                 judge_on=judge_on)


def _build_escalate_request(
    db: Session,
    project: Project,
    piece: list[Line],
    config: ParserConfig,
    history_lines: int | None,
    characters: bool,
    *,
    judge_on: bool = False,
    capped: bool = True,
) -> ChunkRequest:
    return build_escalate_request(db, project, piece, config, history_lines=history_lines, characters=characters,
                                  judge_on=judge_on, capped=capped)


def save_translation(
    db: Session, line: Line, reply: Reply, *, stage: str, author: str, job_id: int | None, config: ParserConfig
) -> None:
    masked = mask_for_line(line, config, engine=db.query(Project.engine).scalar())
    line.qc_ignored = []  # what was dismissed on the old text says nothing about this one
    text = repaired(db, line, unmask(reply.text, masked), config)  # raw LLM output
    revision = Revision(line_id=line.id, stage=stage, author=author, job_id=job_id, text=text)
    db.add(revision)
    db.flush()  # for revision.id
    write_term_notes(db, line.id, parse_term_notes(reply.extra))
    line.translation = text
    line.status = "drafted"
    line.flags = [f for f in (line.flags or []) if f.get("stage") not in AGENT_FLAG_STAGES]
    apply_qc(line, config)
    db.add(
        AiResponse(
            line_id=line.id,
            job_id=job_id,
            stage=stage,
            author=author,
            action="translated",
            note=with_answered(reply.note, reply),
            revision_id=revision.id,
        )
    )


def _keep_blank_sources(db: Session, job: Job, lines: list[Line]) -> None:
    """A source with no text keeps itself as its translation and is accepted, with no runner call: a model answers
    such a line with blank text, which no stage takes, so it failed on every run."""
    config = parser_config(db.query(Project).one())
    for line in lines:
        revision = Revision(line_id=line.id, stage="draft", author="rule", job_id=job.id, text=line.source_raw)
        db.add(revision)
        db.flush()  # for revision.id
        line.translation = line.source_raw
        line.status = "drafted"
        line.qc_ignored = []
        apply_qc(line, config)
        if line.qc_status == "clean":
            line.status = "accepted"
        db.add(AiResponse(line_id=line.id, job_id=job.id, stage="draft", author="rule", action="kept",
                          note="The source holds no text; kept as it is.", revision_id=revision.id))
    if accepted := sum(line.status == "accepted" for line in lines):  # the end of the run adds to it
        job.summary = {**job.summary, "accepted": job.summary.get("accepted", 0) + accepted}
    if lines:
        count = "1 line" if len(lines) == 1 else f"{len(lines)} lines"
        record(db, job.id, job.stage, "info", f"Kept {count} whose source holds no text ({_ids([l.id for l in lines])})",
               line_ids=[line.id for line in lines])


def _ids(ids: list[int]) -> str:
    return ", ".join(f"#{i}" for i in ids)


class _PauseLog:
    """Records "Paused" and "Resumed" once per pause, whichever worker sees the change first."""

    def __init__(self, job_id: int, stage: str):
        self._job_id, self._stage = job_id, stage
        self._lock = threading.Lock()
        self._paused = False

    def mark(self, db: Session, paused: bool) -> None:
        with self._lock:
            if self._paused == paused:
                return
            self._paused = paused
            record(db, self._job_id, self._stage, "info", "Paused" if paused else "Resumed")
            db.commit()  # at once, so a waiting worker holds no SQLite write lock


Checks = dict[int, tuple[str | None, str | None]]  # line id -> (keep | restore | flag | None, note)
CHECK_ACTION = {"keep": "kept", "restore": "confirmed", "flag": "confirmed", None: "failed"}
CHECK_TALLY = {"keep": "kept_fluency", "restore": "confirmed", "flag": "confirmed", None: "failed"}


@dataclass(frozen=True)
class _Run:
    job_id: int
    stage: str
    runner: Runner
    chunks_total: int
    paths: dict[int, str]  # file id -> relative path
    pauses: _PauseLog
    sleep: Callable[[float], None]
    build_request: RequestBuilder
    crashed: threading.Event = field(default_factory=threading.Event)  # set by a worker that raised
    streaks: Streaks = field(default_factory=Streaks)
    chunk_index: int | None = None
    repairs_only: bool = False
    first_look: Collection[int] = ()  # the lines of a Re-review that nobody reviewed yet: the unread route lines
    start_ai_id: int = 0
    standalone_honorifics: bool = True  # the fluency guard's project setting, read once when the stage starts
    blocked_steps: tuple[Step, ...] = BLOCKED_STEPS  # what a blocked prompt is retried with; Escalate has its own
    fallback: Runner | None = None  # the project's fallback runner, None when the stage's own runner is it
    fallback_gate: threading.Semaphore | None = None  # one per run, shared by every stage
    judge: Runner | None = None  # the project's glossary judge; only review, fluency, escalate and Read-through runs carry it
    judge_fallback: Runner | None = None  # asked once when a judge call fails; shares the run's fallback gate
    judge_gate: threading.Semaphore | None = None  # one per run, shared by those stages
    quota: QuotaGate | None = None  # one per pipeline run, shared by every stage's run
    check: Runner | None = None  # the re-review check's runner (the Escalate runner); review runs carry it
    check_gate: threading.Semaphore | None = None  # one per review run, shared by its files


def _proceed(db: Session, job: Job, run: _Run) -> bool:
    """Waits out a pause; False once the job is stopped or another worker crashed or streaks halted."""
    if run.crashed.is_set() or run.streaks.halted.is_set():
        return False
    db.refresh(job)  # sessions don't expire on commit, so this is how a worker sees Pause and Stop
    while job.status == "paused" and not run.crashed.is_set() and not run.streaks.halted.is_set():  # a crash ends the run even while it is paused
        if not procs.in_flight(procs.current_owner.get()):  # calls sent before the Pause still run: not paused yet
            run.pauses.mark(db, True)
        run.sleep(1)
        db.refresh(job)
    if job.status == "running":
        run.pauses.mark(db, False)
    return job.status == "running" and not run.crashed.is_set() and not run.streaks.halted.is_set()


def _hold(db: Session, job: Job, run: _Run) -> bool:
    """Waits out a Pause right before a call goes out; False once the job is stopped, or halts while it is paused."""
    if not _proceed(db, job, run):  # stopped, or another worker crashed or halted the run
        db.refresh(job)
    return job.status == "running" and not procs.is_cancelled()


def _announce(
    db: Session,
    run: _Run,
    project: Project,
    index: int,
    chunk: list[Line],
    request: ChunkRequest,
    context: ChunkContext | None = None,
) -> None:
    first, last, runner = chunk[0], chunk[-1], run.runner
    files = len({line.file_id for line in chunk})
    path = run.paths[first.file_id]
    if files > 1:  # Auto-fix packs lines of several files into one call: no single file or range describes it
        place, where = f"{len(chunk)} lines from {files} files", {"files": files}
    else:
        place = f"{path}, lines {first.ordinal} to {last.ordinal}"
        where = {"file": path, "first_ordinal": first.ordinal, "last_ordinal": last.ordinal}
    record(
        db,
        run.job_id,
        run.stage,
        "chunk_sent",
        f"Chunk {index} of {run.chunks_total} sent: {place}, "
        f"{runner.name} ({runner.model})",
        data={
            "chunk_index": index,
            "chunks_total": run.chunks_total,
            **where,
            "model": runner.model,
        },
    )
    style_guide = "on" if (project.style_guide or "").strip() else "off"
    n = request.estimated_prompt_tokens
    if run.stage == "autofix":
        message = (
            f"Context: {BEFORE_LINES} lines before each line, "
            f"style guide {style_guide}, prompt ~{n:,} tokens"
        )
    else:
        if request.window is not None:  # a wide-window request: what it holds, not a ChunkContext
            history_len, preview_len = request.window
        else:
            history_len = len(context.history) if context is not None else 0
            preview_len = len(context.preview) if context is not None else 0
        message = (
            f"Context: {history_len} lines before, {preview_len} after, "
            f"style guide {style_guide}, prompt ~{n:,} tokens"
        )
    record(db, run.job_id, run.stage, "context", message,
           data={"prompt_chars": request.prompt_chars, "prompt_tokens_estimate": n}, chunk_index=run.chunk_index)
    db.commit()  # visible while the runner works


def _retry_hook(
    db: Session, job_id: int, stage: str, runner: Runner, chunk_index: int | None = None,
    hold: Callable[[], object] | None = None,
) -> RetryHook:
    """What a runner calls before it waits to try again: the event is committed at once, so the log shows it. The
    runner calls `hold` after the wait; it waits out a Pause, so a paused run sends no further try."""

    def on_retry(attempt: int, wait: float, reason: str) -> Callable[[], object] | None:
        message = f"{runner.name} returned {reason}. Retry {attempt} of {MAX_ATTEMPTS - 1} in {wait:g} s"
        record(
            db,
            job_id,
            stage,
            "retry",
            message,
            data={"attempt": attempt, "wait": wait, "reason": reason},
            chunk_index=chunk_index,
        )
        db.commit()
        return hold

    return on_retry


def _send(db: Session, run: _Run, job: Job, runner: Runner, request: ChunkRequest, stage: str) -> RunnerResult:
    """One runner call: it waits out a Pause, then counts as in flight, so a Pause shows as Pausing until it ends."""
    if not _hold(db, job, run):
        raise _Stopped()
    on_retry = _retry_hook(db, run.job_id, stage, runner, run.chunk_index, hold=lambda: _proceed(db, job, run))
    with procs.calling():
        return runner.translate(request, on_retry)


class _Stopped(Exception):
    """Raised when a job is cancelled between runner calls or during a runner error."""


class FallbackFailed(RunnerError):
    """The fallback runner failed on a piece the quota gate sent it. The piece is over: `_solve` neither walks its
    ladder nor asks the fallback again, because the stage's own runner is not what failed. `reason="quota"` is
    the reason `_solve` already ends a piece on."""

    def __init__(self, message: str, runner: str, cause: RunnerError) -> None:
        super().__init__(message, reason="quota", detail=cause.detail, diagnostic_response=cause.diagnostic_response,
                         diagnostic_reason=cause.diagnostic_reason)
        self.runner = runner


def _ran(error: RunnerError, default: str) -> str:
    """Whose error it is: the fallback's name for a `FallbackFailed`, else the runner that was called."""
    return error.runner if isinstance(error, FallbackFailed) else default


def _call_once(
    db: Session, run: _Run, job: Job, request: ChunkRequest, runner: Runner, is_fallback: bool
) -> RunnerResult:
    with run.fallback_gate if is_fallback else nullcontext():
        # ponytail: a Stop landing between the status check and the process start still lets that call run to timeout_s; a per-job stop flag would close it.
        try:
            result = _send(db, run, job, runner, request, run.stage)
        except RunnerError as e:
            db.refresh(job)
            if job.status == "cancelled" or procs.is_cancelled():
                raise _Stopped()
            trace = {"runner": runner.name, "attempts": [{
                "runner": runner.name, "line_ids": list(request.line_ids), "response": e.diagnostic_response,
                "reason": (e.diagnostic_reason or str(e))[:300],
            }]}
            if e.reason in ("failed", "timeout"):  # a quota error is the gate's business, never a streak
                run.streaks.failed(str(e)[:200], trace)
            elif e.reason == "blocked" and not e.guarded:  # the guard is the owner's setting, not the CLI refusing
                run.streaks.blocked((e.detail or str(e))[:200], trace)
            raise
    if is_fallback:  # an id nobody asked for is not an answer
        asked = set(request.line_ids)
        result = replace(result, replies={lid: r for lid, r in result.replies.items() if lid in asked})
        if result.replies:
            run.streaks.rescued()  # a block it rescued is no reason to halt; a failing stage runner still is
    elif result.replies:
        run.streaks.reply()
    return result


def _call(db: Session, run: _Run, job: Job, request: ChunkRequest, runner: Runner | None = None) -> RunnerResult:
    """One runner call: the stage's own runner, or the fallback when it is passed (capped by the run's fallback gate).
    Under the run's quota gate: it holds while the runner is out of quota, or goes to the fallback when the gate
    says so, and a quota error is answered by the gate's decision, never by the failure paths."""
    runner = runner or run.runner
    is_fallback = runner is not run.runner
    result = _with_quota(
        db, run, job, runner, None if is_fallback else run.fallback, request,
        lambda: _call_once(db, run, job, request, runner, is_fallback),
    )
    if result is not None:
        return result
    fallback = run.fallback
    sentence = f"(Answered by {fallback.name}: {runner.name} reached its quota.)"
    try:
        answered = _call(db, run, job, request, fallback)
    except RunnerError as e:  # the fallback's own error ends the piece, as a failed hand-off does
        ids = list(request.line_ids)
        record(db, run.job_id, run.stage, "warning", f"Fallback {fallback.name} failed: {str(e)[:300]}",
               line_ids=ids, chunk_index=run.chunk_index)
        db.commit()
        raise FallbackFailed(f"Fallback {fallback.name} failed: {e}", fallback.name, e) from e
    return replace(
        answered,
        fallback="quota",  # the stage runner is out of quota, not failing
        replies={
            lid: replace(reply, answered_by=fallback.author, answered_with=sentence)
            for lid, reply in answered.replies.items()
        },
    )


QUOTA_POLL_S = 1  # how often a held call looks for Stop, Pause, the owner's answer and the reset time


def _hhmm(moment: datetime) -> str:
    """The server's local time, the minute rounded up."""
    local = moment.astimezone()
    if local.second or local.microsecond:
        local += timedelta(minutes=1)
    return local.strftime("%H:%M")


def _span(seconds: int) -> str:
    minutes = math.ceil(seconds / 60)
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{minutes} min"
    return f"{hours} h {rest} min" if rest else f"{hours} h"


def _quota_text(run: _Run, hit: Hit, name: str, fallback: str | None, reset_s: int | None, ids: tuple[int, ...]) -> str:
    gate = run.quota
    if hit.decision == "wait":
        lines = re.sub(r"^(lines? |\d+ lines, )", "", describe_lines(ids))
        minutes = math.ceil(max(reset_s, 1) / 60)
        return (f"{name} quota reached. Waiting until {_hhmm(hit.resets_at)} ({minutes} min), "
                f"then sending {lines} again")
    if reset_s is None or reset_s > gate.max_wait_s:
        when = "no reset time given" if reset_s is None else f"resets in {_span(reset_s)}"
        return (f"{name} quota reached and {when}, past the {gate.max_wait_s // 60} min limit; "
                f"sending the lines to {fallback}")
    return f"{name} quota reached. Sending lines to {fallback} until {_hhmm(hit.resets_at)}"


def _clear_question(db: Session, job: Job, runner: str | None = None) -> None:
    db.refresh(job)
    if job.quota and (runner is None or job.quota.get("runner") == runner):
        job.quota, job.quota_choice = None, None
        db.commit()


def _on_quota(
    db: Session, run: _Run, job: Job, runner: Runner, fallback: Runner | None, request: ChunkRequest,
    error: RunnerError,
) -> bool:
    """A call met its quota. False when the lines must fail with it; else the call goes round again through the
    gate. Only the call that opened the hit logs it and, under Ask me, asks the owner."""
    db.refresh(job)
    if job.status == "cancelled" or procs.is_cancelled():
        raise _Stopped()
    hit = run.quota.hit(runner.name, error.reset_s, fallback.name if fallback else None)
    if hit.decision == "fail":
        return False
    if not hit.opened:
        return True
    text = _quota_text(run, hit, runner.name, fallback.name if fallback else None, error.reset_s, request.line_ids)
    stage = "judge" if runner is run.judge else run.stage
    data = {"runner": runner.name, "resets_at": hit.resets_at.isoformat() if hit.resets_at else None,
            "decision": hit.decision, "fallback": fallback.name if fallback else None}
    record(db, run.job_id, stage, "quota", text, line_ids=list(request.line_ids), data=data,
           chunk_index=run.chunk_index)
    db.refresh(job)
    if hit.decision == "wait" and run.quota.action == "ask" and (not job.quota or job.quota.get("runner") == runner.name):
        job.quota = {"runner": runner.name, "resets_at": hit.resets_at.isoformat(),
                     "fallback": fallback.name if fallback else None}
        job.quota_choice = None  # a new question is not yet answered
    db.commit()
    return True


def _await_route(db: Session, run: _Run, job: Job, runner: Runner, can_reroute: bool) -> str:
    """"go" or "fallback" for the call about to be made; holds while the gate says wait. The hold honours Pause and
    Stop the way `_proceed` does, and takes the owner's answer to the open question."""
    name = runner.name
    while True:
        route = run.quota.route(name)
        if route == "go":
            if run.quota.close(name):
                _clear_question(db, job, name)
            return route
        if route == "fallback" and can_reroute:
            return route
        if not _proceed(db, job, run):
            raise _Stopped()
        if job.quota_choice and job.quota and job.quota.get("runner") == name:
            if run.quota.decide(name, job.quota_choice):
                record(db, run.job_id, run.stage, "quota",
                       f"{name} quota: sending lines to {job.quota.get('fallback')} until "
                       f"{_hhmm(datetime.fromisoformat(job.quota['resets_at']))}", chunk_index=run.chunk_index)
                db.commit()
                continue
        run.sleep(QUOTA_POLL_S)


def _with_quota(
    db: Session, run: _Run, job: Job, runner: Runner, fallback: Runner | None, request: ChunkRequest,
    call: Callable[[], RunnerResult],
) -> RunnerResult | None:
    """`call()` for `runner` under the run's quota gate: its result, None when the gate sends the call to
    `fallback`, or the call's own error when it is final (a quota error with no wait or fallback to give)."""
    if run.quota is None:
        return call()
    while True:
        if _await_route(db, run, job, runner, fallback is not None) == "fallback":
            return None
        try:
            return call()
        except RunnerError as e:
            if e.reason != "quota" or not _on_quota(db, run, job, runner, fallback, request, e):
                raise


def _note(
    db: Session, run: _Run, ids: list[int], text: str, request: ChunkRequest, reason: str, attempt: int
) -> None:
    message = f"{text}, prompt {request.prompt_chars:,} characters"
    data = {"attempt": attempt, "wait": 0, "reason": reason, "prompt_chars": request.prompt_chars}
    record(db, run.job_id, run.stage, "retry", message, line_ids=ids, data=data, chunk_index=run.chunk_index)
    db.commit()


def _failure(piece: list[Line], error: RunnerError, fallback_error: tuple[str, RunnerError] | None = None) -> Failure:
    text = f"Runner error: {error}"
    if fallback_error:
        text += f" (fallback {fallback_error[0]} also failed: {fallback_error[1]})"
    return Failure([line.id for line in piece], text, error.detail)


def _resend_missing(
    db: Session,
    run: _Run,
    job: Job,
    project: Project,
    config: ParserConfig,
    lines: list[Line],
    left: list[Line],
    runner: Runner,
    diagnostics: list[dict],
    use_fallback: bool = False,
    named: str | None = None,
) -> tuple[list[RunnerResult], list[Failure]]:
    """`named`: who answered the piece, when that is not `runner` (the quota gate sent it to the fallback)."""
    results: list[RunnerResult] = []
    failures: list[Failure] = []
    stubborn: list[Line] = []  # still left out when sent alone

    def send(part: list[Line], missing: list[Line]) -> None:
        ids = [line.id for line in part]
        if run.streaks.halted.is_set():
            failures.append(Failure(ids, f"Run stopped: {run.streaks.message}"))
            return
        if not _proceed(db, job, run):
            raise _Stopped()
        request = run.build_request(db, project, part, config, None, True)
        left_ids = [line.id for line in missing]
        action = "Retrying them alone" if len(missing) == 1 else f"Splitting: sending {describe_lines(ids)}"
        text = f"{named or runner.name} left {describe_lines(left_ids)} out of its reply. {action}"
        _note(db, run, ids, text, request, "missing ids", 1)
        try:
            result = _call(db, run, job, request, runner)
        except RunnerError as error:
            _capture_diagnostic(diagnostics, ids, error.diagnostic_response, runner=_ran(error, runner.name),
                                error=str(error), reason=error.diagnostic_reason)
            failures.append(_failure(part, error))
            return
        _capture_diagnostic(diagnostics, ids, result.diagnostic_response,
                            runner=run.fallback.name if result.fallback else runner.name,
                            reason=result.diagnostic_reason,
                            missing={line.id for line in part if line.id not in result.replies})
        results.append(result)
        still = [line for line in part if line.id not in result.replies]
        if not still:
            return
        if len(part) == 1:
            stubborn.extend(part)
        elif len(still) == 1:
            send(still, still)
        else:
            for half in split(still):
                send(half, still)

    if len(left) == 1:
        send(left, left)
    elif left:
        for part in split(left):
            send(part, left)
    if stubborn:
        r, f = _hand_off_missing(db, run, job, project, config, stubborn, use_fallback, diagnostics)
        results.extend(r)
        failures.extend(f)
    return results, failures


def _hand_off_missing(
    db: Session,
    run: _Run,
    job: Job,
    project: Project,
    config: ParserConfig,
    stubborn: list[Line],
    use_fallback: bool,
    diagnostics: list[dict],
) -> tuple[list[RunnerResult], list[Failure]]:
    """Lines still left out after their alone retry go to the fallback together, once; else each fails as
    missing."""
    if not (use_fallback and run.fallback):
        return [], [Failure([line.id], MISSING_ERROR) for line in stubborn]
    request = run.build_request(db, project, stubborn, config, None, True)
    error = RunnerError(MISSING_ERROR)
    handed = _hand_off(db, run, job, project, config, stubborn, request, "failed", error, diagnostics)
    if isinstance(handed, tuple):
        return handed
    note = f"{MISSING_ERROR} (fallback {run.fallback.name} also failed: {handed})"
    return [], [Failure([line.id], note, handed.detail) for line in stubborn]


def _finish(
    db: Session,
    run: _Run,
    job: Job,
    project: Project,
    config: ParserConfig,
    piece: list[Line],
    result: RunnerResult,
    runner: Runner | None = None,
    diagnostics: list[dict] | None = None,
    use_fallback: bool = False,
) -> tuple[list[RunnerResult], list[Failure]]:
    """use_fallback: whether the piece's left-out lines may still go to the fallback (it has not been asked for it)."""
    runner = runner or run.runner
    diagnostics = diagnostics if diagnostics is not None else []
    left = [line for line in piece if line.id not in result.replies]
    named = run.fallback.name if result.fallback else runner.name  # a quota reroute answered it
    _capture_diagnostic(diagnostics, [line.id for line in piece], result.diagnostic_response, runner=named,
                        reason=result.diagnostic_reason,
                        missing={line.id for line in left})
    results, failures = _resend_missing(db, run, job, project, config, piece, left, runner, diagnostics, use_fallback,
                                        named)
    failures = [_with_diagnostics(failure, diagnostics) for failure in failures]
    return [result, *results], failures


def _capture_diagnostic(traces: list[dict], ids: list[int], response: str | None, *, runner: str,
                        missing: set[int] | None = None, error: str | None = None,
                        reason: str | None = None) -> None:
    groups: dict[str | None, list[int]] = {}
    for line_id in ids:
        why = reason[:300] if reason else error[:300] if error else (
            "No valid entry for this line" if missing is not None and line_id in missing else None
        )
        groups.setdefault(why, []).append(line_id)
    for why, line_ids in groups.items():
        attempt = {"line_ids": line_ids, "runner": runner, "response": response}
        if why:
            attempt["reason"] = why
        traces.append(attempt)


def _with_diagnostics(failure: Failure, traces: list[dict]) -> Failure:
    failed = set(failure.line_ids)
    attempts = [
        {**attempt, "line_ids": [line_id for line_id in attempt["line_ids"] if line_id in failed]}
        for attempt in traces if failed.intersection(attempt["line_ids"])
    ]
    runners = list(dict.fromkeys(attempt["runner"] for attempt in attempts))
    diagnostics = {"runner": runners[0] if len(runners) == 1 else None, "attempts": attempts}
    return Failure(failure.line_ids, failure.error, failure.detail, failure.blocked, diagnostics)


def _hand_off(
    db: Session,
    run: _Run,
    job: Job,
    project: Project,
    config: ParserConfig,
    piece: list[Line],
    request: ChunkRequest,
    kind: Literal["blocked", "failed"],
    error: RunnerError,
    diagnostics: list[dict],
) -> tuple[list[RunnerResult], list[Failure]] | RunnerError:
    """Sends the piece, unchanged, to the fallback runner once. Returns what the solver returns when the fallback
    answered (or the run halted), else the fallback's own error. Never splits, never walks a ladder."""
    fallback = run.fallback
    ids = [line.id for line in piece]
    if run.streaks.halted.is_set():
        return [], [Failure(ids, f"Run stopped: {run.streaks.message}")]
    if not _proceed(db, job, run):
        raise _Stopped()
    lines, name = describe_lines(ids), run.runner.name
    if kind == "blocked" and error.guarded:
        text = (f"The content guard kept the prompt from {name} for {lines}. "
                f"Sending it to {fallback.name} with the full prompt, {request.prompt_chars:,} characters")
        sentence = f"(Answered by {fallback.name}: the content guard kept the prompt from {name}.)"
    elif kind == "blocked":
        text = f"{name} blocked the prompt for {lines}. Sending it to {fallback.name} with the full prompt, {request.prompt_chars:,} characters"
        sentence = f"(Answered by {fallback.name}: {name} blocked the prompt.)"
    else:
        text = f"{name} still failed on {lines} ({str(error)[:120]}). Sending them to {fallback.name}"
        sentence = f"(Answered by {fallback.name}: {name} failed.)"
    data = {"kind": kind, "fallback": fallback.name, "prompt_chars": request.prompt_chars}
    record(db, run.job_id, run.stage, "fallback", text, line_ids=ids, data=data, chunk_index=run.chunk_index)
    db.commit()
    try:
        result = _call(db, run, job, request, fallback)
        _capture_diagnostic(diagnostics, ids, result.diagnostic_response, runner=fallback.name,
                            reason=result.diagnostic_reason,
                            missing={line.id for line in piece if line.id not in result.replies})
        if not result.replies:
            error = RunnerError(f"{fallback.name} answered none of the asked lines")
            record(db, run.job_id, run.stage, "warning", f"Fallback {fallback.name} failed: {error}",
                   line_ids=ids, chunk_index=run.chunk_index)
            db.commit()
            return error
        results = [result]
        left = [line.id for line in piece if line.id not in result.replies]
        failures = [Failure([lid], MISSING_ERROR) for lid in left]
    except RunnerError as e:
        _capture_diagnostic(diagnostics, ids, e.diagnostic_response, runner=fallback.name,
                            error=str(e), reason=e.diagnostic_reason)
        record(db, run.job_id, run.stage, "warning", f"Fallback {fallback.name} failed: {str(e)[:300]}",
               line_ids=ids, chunk_index=run.chunk_index)
        db.commit()
        return e
    tagged = [
        replace(
            r,
            fallback=kind,
            replies={
                lid: replace(reply, answered_by=fallback.author, answered_with=sentence)
                for lid, reply in r.replies.items()
            },
        )
        for r in results
    ]
    return tagged, failures


def _solve(
    db: Session,
    run: _Run,
    job: Job,
    project: Project,
    config: ParserConfig,
    piece: list[Line],
    request: ChunkRequest,
    use_fallback: bool = True,
    fallback_error: tuple[str, RunnerError] | None = None,
    diagnostics: list[dict] | None = None,
    first: bool = True,
) -> tuple[list[RunnerResult], list[Failure]]:
    """Solves one piece. The fallback runner is asked at most once per piece `_solve` is first given: split parts
    are solved with `use_fallback=False` and carry the fallback's error only for the failure text. The blocked
    steps run on that first piece and on a single line, never on the halves between."""
    diagnostics = diagnostics if diagnostics is not None else []
    if run.streaks.halted.is_set():
        return [], [Failure([l.id for l in piece], f"Run stopped: {run.streaks.message}")]
    try:
        return _finish(db, run, job, project, config, piece, _call(db, run, job, request), diagnostics=diagnostics,
                       use_fallback=use_fallback)
    except RunnerError as e:
        error = e
        _capture_diagnostic(diagnostics, [line.id for line in piece], e.diagnostic_response,
                            runner=_ran(e, run.runner.name), error=str(e), reason=e.diagnostic_reason)
    if error.reason == "quota":  # the gate had no wait or fallback to give: these lines fail with it
        return [], [_failure(piece, error, fallback_error)]
    fallback = run.fallback if use_fallback else None
    if error.reason is None and not fallback:
        return [], [_failure(piece, error)]
    ladder_exhausted = False
    if error.reason == "blocked":
        # a guarded block tries less context on the stage's own runner first: a listed word often sits only in context
        guarded = error if error.guarded else None
        if fallback and not guarded:
            handed = _hand_off(db, run, job, project, config, piece, request, "blocked", error, diagnostics)
            if isinstance(handed, tuple):
                return handed
        # a group's span stays whole at every step, so a blocked group splits at once
        steps = () if run.stage == "escalate" and len(piece) > 1 else (
            run.blocked_steps if first or len(piece) == 1 else ())
        for attempt, step in enumerate(steps, 1):
            if run.streaks.halted.is_set():
                return [], [Failure([l.id for l in piece], f"Run stopped: {run.streaks.message}")]
            if not _proceed(db, job, run):
                raise _Stopped()
            step_req = run.build_request(db, project, piece, config, step.history, step.characters)
            ids = [line.id for line in piece]
            describe = describe_lines(ids)
            text = (f"The content guard kept the prompt from {run.runner.name}. Retrying {describe} with {step.label}"
                    if error.guarded else f"{run.runner.name} blocked the prompt. Retrying {describe} with {step.label}")
            _note(db, run, ids, text, step_req, "blocked", attempt)
            try:
                result = _call(db, run, job, step_req)
                answered_with = step.answered_with
                if run.stage == "autofix" and answered_with is None:
                    answered_with = f"(Answered with {step.label}.)"
                if answered_with is not None:
                    result = replace(result, replies={
                        lid: replace(reply, answered_with=answered_with) for lid, reply in result.replies.items()
                    })
                return _finish(db, run, job, project, config, piece, result, diagnostics=diagnostics)
            except RunnerError as e:
                error = e
                _capture_diagnostic(diagnostics, [line.id for line in piece], e.diagnostic_response,
                                    runner=_ran(e, run.runner.name), error=str(e), reason=e.diagnostic_reason)
                if e.reason in (None, "quota"):
                    return [], [_failure(piece, e)]
                if e.reason != "blocked":
                    break
        else:
            # a halt tripped by the last step's call is a streak, not a verdict on this line: no mark
            ladder_exhausted = bool(steps) and not run.streaks.halted.is_set()
        if guarded and fallback:  # no step answered, whether the guard, the CLI or a failure stopped it
            handed = _hand_off(db, run, job, project, config, piece, request, "blocked", guarded, diagnostics)
            if isinstance(handed, tuple):
                return handed
            fallback_error = (fallback.name, handed)
    else:
        if error.reason == "failed":
            if run.streaks.halted.is_set():
                return [], [Failure([l.id for l in piece], f"Run stopped: {run.streaks.message}")]
            if not _proceed(db, job, run):
                raise _Stopped()
            ids = [line.id for line in piece]
            text = f"{run.runner.name} failed ({str(error)[:120]}). Retrying {describe_lines(ids)} unchanged"
            _note(db, run, ids, text, request, error.reason, 1)
            try:
                return _finish(db, run, job, project, config, piece, _call(db, run, job, request),
                               diagnostics=diagnostics, use_fallback=use_fallback)
            except RunnerError as e:
                error = e
                _capture_diagnostic(diagnostics, [line.id for line in piece], e.diagnostic_response,
                                    runner=_ran(e, run.runner.name), error=str(e), reason=e.diagnostic_reason)
                if e.reason == "quota":  # no wait or fallback to give, or the fallback already had this piece
                    return [], [_failure(piece, e, fallback_error)]
        if fallback:
            kind = "blocked" if error.reason == "blocked" else "failed"
            handed = _hand_off(db, run, job, project, config, piece, request, kind, error, diagnostics)
            if isinstance(handed, tuple):
                return handed
            fallback_error = (fallback.name, handed)
        if error.reason is None:  # no reason to split on
            return [], [_failure(piece, error, fallback_error)]
    if len(piece) == 1:
        if error.reason == "blocked" and error.guarded:
            return [], [Failure([piece[0].id], f"Kept from {run.runner.name} by the content guard", error.detail, blocked=True)]
        if error.reason == "blocked" and ladder_exhausted:
            return [], [Failure([piece[0].id], "Runner error: blocked by agy's prompt filter", error.detail, blocked=True)]
        return [], [_failure(piece, error, fallback_error)]
    results: list[RunnerResult] = []
    failures: list[Failure] = []
    for part in split(piece):
        if run.streaks.halted.is_set():
            failures.append(Failure([l.id for l in part], f"Run stopped: {run.streaks.message}"))
            continue
        if not _proceed(db, job, run):
            raise _Stopped()
        req = run.build_request(db, project, part, config, None, True)
        ids_part = [line.id for line in part]
        text = (
            f"Splitting {describe_lines([l.id for l in piece])} after {str(error)[:120]}: "
            f"sending {describe_lines(ids_part)}"
        )
        _note(db, run, ids_part, text, req, "split", 1)
        r, f = _solve(db, run, job, project, config, part, req, False, fallback_error, diagnostics, first=False)
        results.extend(r)
        failures.extend(f)
    return results, failures


def _translate(
    db: Session,
    run: _Run,
    job: Job,
    project: Project,
    chunk: list[Line],
    config: ParserConfig,
    request: ChunkRequest,
) -> tuple[list[RunnerResult], list[Failure]]:
    diagnostics: list[dict] = []
    try:
        results, failures = _solve(db, run, job, project, config, chunk, request, diagnostics=diagnostics)
        return results, [_with_diagnostics(failure, diagnostics) if failure.diagnostics is None else failure for failure in failures]
    except _Stopped:
        return [], []


def _writable(line: Line, job: Job) -> bool:
    """A person may edit or approve a selected line while the job runs, so this is checked again at save time."""
    if line.status == ORPHANED:
        return False
    return line.status not in LOCKED or bool(job.options.get("overwrite_reviewed"))


def _record_reply(db: Session, run: _Run, result: RunnerResult, stage: str | None = None) -> None:
    count = len(result.replies)
    tokens = ""
    if result.tokens_in is not None and result.tokens_out is not None:
        tokens = f", {result.tokens_in} tokens in, {result.tokens_out} out"
    data = {"tokens_in": result.tokens_in, "tokens_out": result.tokens_out}
    if result.tokens_cached is not None:  # part of tokens_in; absent when the runner does not report it
        data["tokens_cached"] = result.tokens_cached
    if result.batch:
        data["batch"] = True  # a batch has no latency per chunk, so its replies stay out of the average
    else:
        data["latency_ms"] = result.latency_ms
    if result.cost is not None:
        data["cost"] = result.cost
    if result.fallback is not None:
        data["fallback"] = True  # the fallback runner answered: its usage is told apart from the stage runner's
    took = "Reply" if result.latency_ms is None else f"Reply in {result.latency_ms / 1000:.1f} s"
    message = f"{took}: {count} lines{tokens}"
    record(db, run.job_id, stage or run.stage, "reply", message, data={**data, "lines": count}, chunk_index=run.chunk_index)


TRACE_CHARS = 3000  # the end of an internal error's traceback, kept in its failed event

STAGE_FAILURE_PREFIXES = {"review": "Review failed", "fluency": "Fluency failed"}


def _record_failures(db: Session, run: _Run, job: Job, failures: list[Failure]) -> None:
    prefix = STAGE_FAILURE_PREFIXES.get(run.stage)
    for failure in failures:
        error = failure.error
        if prefix and not error.startswith("Re-import needed") and not error.startswith(f"{prefix}:"):
            error = f"{prefix}: {error}"
        job.log = [*job.log, {"line_ids": failure.line_ids, "error": error}]
        message = f"Lines {_ids(failure.line_ids)} failed: {error}"
        data = {"note": error}
        if failure.detail is not None:
            data["detail"] = failure.detail
        if failure.diagnostics is not None:
            data["diagnostics"] = failure.diagnostics
        record(
            db,
            run.job_id,
            run.stage,
            "failed",
            message,
            line_ids=failure.line_ids,
            data=data,
            chunk_index=run.chunk_index,
        )


def _author(run: _Run, reply: Reply) -> str:
    """Who wrote the reply: the fallback runner when it answered, else the stage's own runner."""
    return reply.answered_by or run.runner.author


def _count_fallback(job: Job, results: list[RunnerResult]) -> None:
    """Adds the lines the fallback runner answered to `summary["fallback"]`; the key exists only once one did."""
    tally = dict(job.summary.get("fallback") or {})
    for result in results:
        if result.fallback is None:
            continue
        count = len(result.replies)
        tally = {
            "answered": tally.get("answered", 0) + count,
            "blocked": tally.get("blocked", 0) + (count if result.fallback == "blocked" else 0),
            "failed": tally.get("failed", 0) + (count if result.fallback == "failed" else 0),
            "quota": tally.get("quota", 0) + (count if result.fallback == "quota" else 0),
        }
    if tally:
        job.summary = {**job.summary, "fallback": tally}


def _save_draft(
    db: Session,
    run: _Run,
    job: Job,
    chunk: list[Line],
    config: ParserConfig,
    results: list[RunnerResult],
) -> None:
    replies = {line_id: reply for result in results for line_id, reply in result.replies.items()}
    ids = [line.id for line in chunk if line.id in replies]
    fresh = db.query(Line).filter(Line.id.in_(ids)).order_by(Line.ordinal).populate_existing().all()
    saved = [line for line in fresh if _writable(line, job)]
    for line in saved:
        save_translation(
            db,
            line,
            replies[line.id],
            stage=run.stage,
            author=_author(run, replies[line.id]),
            job_id=run.job_id,
            config=config,
        )
    if saved:
        record(db, run.job_id, run.stage, "info", f"Translated {len(saved)} lines", chunk_index=run.chunk_index)
        errors = [line.id for line in saved if line.qc_status == "error"]
        clean = sum(line.qc_status == "clean" for line in saved)
        message = f"Checked {len(saved)} lines: {clean} clean, {len(errors)} with errors"
        record(
            db,
            run.job_id,
            "qc",
            "qc",
            message + (f" ({_ids(errors)})" if errors else ""),
            line_ids=errors,
            chunk_index=run.chunk_index,
        )


def _save_autofix(
    db: Session,
    run: _Run,
    job: Job,
    chunk: list[Line],
    config: ParserConfig,
    results: list[RunnerResult],
) -> None:
    selected = {line.id: (line.source_raw, line.translation, line.qc_ignored) for line in chunk}
    project = db.query(Project).one()
    current_settings = db.query(Project.parser_config, Project.chars_per_line, Project.lines_per_box).one()
    if current_settings != (project.parser_config, project.chars_per_line, project.lines_per_box):
        return  # parsing or box settings changed while the request was outstanding
    replies = {line_id: reply for result in results for line_id, reply in result.replies.items()}
    ids = [line.id for line in chunk if line.id in replies]
    fresh = db.query(Line).filter(Line.id.in_(ids)).order_by(Line.ordinal).populate_existing().all()
    repaired: list[Line] = []
    for line in fresh:
        if line.status != "drafted" or (line.source_raw, line.translation, line.qc_ignored) != selected.get(line.id):
            continue
        if line.qc_status == "clean":  # the owner dismissed the warning while the chunk was out: nothing left to fix
            continue
        outcome = apply_fix(
            db,
            line,
            replies[line.id],
            author=_author(run, replies[line.id]),
            job_id=run.job_id,
            config=config,
        )
        if outcome.action == "fixed":
            repaired.append(line)
            message = f"Repaired #{line.id}: {', '.join(outcome.cleared)}"
            data = {
                "diff": {"before": outcome.before, "after": outcome.after},
                "cleared": outcome.cleared,
                "remaining": outcome.remaining,
            }
            if outcome.note is not None:
                data["note"] = outcome.note
            record(
                db,
                run.job_id,
                run.stage,
                "fixed",
                message,
                line_ids=[line.id],
                data=data,
                chunk_index=run.chunk_index,
            )
        else:
            message = f"Kept #{line.id} as it was"
            record(
                db,
                run.job_id,
                run.stage,
                "flagged",
                message,
                line_ids=[line.id],
                data={"note": outcome.note},
                chunk_index=run.chunk_index,
            )

    if repaired:
        clean = sum(line.qc_status == "clean" for line in repaired)
        still_with_issues = len(repaired) - clean
        message = f"Checked {len(repaired)} repaired lines: {clean} clean, {still_with_issues} still with issues"
        record(db, run.job_id, "qc", "qc", message, chunk_index=run.chunk_index)


def _record_outcome(
    db: Session, run: _Run, line: Line, outcome: ReviewOutcome | FluencyOutcome | EscalateOutcome
) -> None:
    """The Activity log entry of an outcome: a rewrite or restore with its diff, a flag; a keep has none, except Escalate's,
    which settles a doubt and says so."""
    kind = outcome.action
    if outcome.action in ("rewrote", "restored"):
        data: dict[str, Any] = {"diff": {"before": outcome.before, "after": outcome.after}}
        if outcome.action == "restored":
            message = f"Restored #{line.id} to the text from before {outcome.changed_by}"
        else:
            message = f"Rewrote #{line.id}"
    elif outcome.action == "blocked":
        data = {}
        kind, message = "flagged", f"Blocked #{line.id}: agy's prompt filter refused every window"
    elif outcome.action == "flagged":
        data = {}
        message = f"Flagged #{line.id}"
    elif isinstance(outcome, EscalateOutcome):  # by its type: Route review's closing answers are Escalate's too
        data = {}
        kind, message = "settled", f"Settled #{line.id}: kept as it was"
    else:
        return
    if outcome.note is not None:
        data["note"] = outcome.note
    record(
        db,
        run.job_id,
        run.stage,
        kind,
        message,
        line_ids=[line.id],
        data=data,
        chunk_index=run.chunk_index,
    )


def _save_review(
    db: Session,
    run: _Run,
    job: Job,
    chunk: list[Line],
    config: ParserConfig,
    results: list[RunnerResult],
    checks: Checks | None = None,
    selected: dict[int, str | None] | None = None,
) -> None:
    selected_translations = selected if selected is not None else {line.id: line.translation for line in chunk}
    replies = {line_id: reply for result in results for line_id, reply in result.replies.items()}
    for line_id, (decision, note) in (checks or {}).items():
        reply = replies.get(line_id)
        if decision is None or reply is None or reply.extra.get("action") not in ("restore", "flag", "rewrite"):
            continue
        if decision == "keep":
            replies[line_id] = Reply("", f"Verify kept Fluency's rewrite: {note or 'no reason given'}",
                                     {"action": "keep"})
        else:  # restore or flag: re-review's answer stands, with the check's note beside its own
            joined = f"{reply.note} " if reply.note else ""
            replies[line_id] = replace(reply, note=f"{joined}Verify agreed: {note or 'no reason given'}")
    ids = [line.id for line in chunk if line.id in replies]
    fresh = db.query(Line).filter(Line.id.in_(ids)).order_by(Line.ordinal).populate_existing().all()
    include_accepted = bool(job.options.get("review_accepted"))
    for line in fresh:
        if line.id not in replies or line.id not in selected_translations:
            continue
        outcome = apply_review(
            db,
            line,
            replies[line.id],
            selected=selected_translations[line.id],
            author=_author(run, replies[line.id]),
            job_id=run.job_id,
            config=config,
            include_accepted=include_accepted,
            ignore_reviews=bool(job.options.get("review_again")),
            first_look=line.id in run.first_look,
        )
        if outcome is not None:
            _record_outcome(db, run, line, outcome)


def _save_fluency(
    db: Session,
    run: _Run,
    job: Job,
    chunk: list[Line],
    config: ParserConfig,
    results: list[RunnerResult],
    selected: dict[int, str | None] | None = None,
) -> None:
    selected_translations = selected if selected is not None else {line.id: line.translation for line in chunk}
    replies = {line_id: reply for result in results for line_id, reply in result.replies.items()}
    ids = [line.id for line in chunk if line.id in replies]
    fresh = db.query(Line).filter(Line.id.in_(ids)).order_by(Line.ordinal).populate_existing().all()
    include_accepted = bool((job.options or {}).get("fluency_accepted"))
    for line in fresh:
        if line.id not in replies or line.id not in selected_translations:
            continue
        glossary_targets, form_groups = guard_terms(db, guard_source(db, line, config))
        outcome = apply_fluency(
            db,
            line,
            replies[line.id],
            selected=selected_translations[line.id],
            author=_author(run, replies[line.id]),
            job_id=run.job_id,
            config=config,
            include_accepted=include_accepted,
            glossary_targets=glossary_targets,
            form_groups=form_groups,
            standalone_honorifics=run.standalone_honorifics,
        )
        if outcome is not None:
            _record_outcome(db, run, line, outcome)


def _save_escalate(
    db: Session,
    run: _Run,
    job: Job,
    chunk: list[Line],
    config: ParserConfig,
    results: list[RunnerResult],
) -> None:
    selected_translations = {line.id: line.translation for line in chunk}
    replies = {line_id: reply for result in results for line_id, reply in result.replies.items()}
    ids = [line.id for line in chunk if line.id in replies]
    fresh = db.query(Line).filter(Line.id.in_(ids)).order_by(Line.ordinal).populate_existing().all()
    for line in fresh:
        if line.id not in replies or line.id not in selected_translations:
            continue
        outcome = apply_escalate(
            db,
            line,
            replies[line.id],
            selected=selected_translations[line.id],
            author=_author(run, replies[line.id]),
            job_id=run.job_id,
            config=config,
        )
        if outcome is not None:
            _record_outcome(db, run, line, outcome)


JUDGE_ACCEPTED_OPTION = {"review": "review_accepted", "fluency": "fluency_accepted"}


def _ask_judge(
    db: Session, run: _Run, job: Job, project: Project, chunk: list[Line], config: ParserConfig,
    results: list[RunnerResult],
) -> Judged | None:
    """The chunk's one judge call, made after the stage's own and before the save holds any write lock. Never a
    retry, never a second round: a failed, stopped or too long call is a Judged without a result."""
    if run.judge is None or run.stage not in ASKING_STAGES or run.repairs_only:  # a re-review never asks
        return None
    asks = collect_asks(db, run.stage, chunk, results, config)
    if not asks:
        return None
    try:
        request = build_judge_request(db, project, chunk, asks, config)
    except ParseError as e:
        return Judged(asks, None, reimport_message(e.reason))
    if over_budget(request):
        return Judged(asks, None, TOO_LONG)
    with run.judge_gate or nullcontext():
        if not _hold(db, job, run):
            return Judged(asks, None, "Run stopped before the judge was asked")
        result, error = _judge_call(db, run, job, run.judge, request)
    fallback = run.judge_fallback
    if (result is not None and result.replies) or fallback is None:
        return Judged(asks, result, error)
    db.refresh(job)
    if job.status == "cancelled" or procs.is_cancelled():  # a Stop that killed the call is no failure to hand on
        return Judged(asks, result, error)
    if result is not None:
        _record_reply(db, run, result, "judge")  # the empty answer still cost tokens
    why = f"failed ({error.removeprefix('Judge failed: ')[:120]})" if result is None else "answered none of the asked lines"
    record(db, run.job_id, "judge", "fallback", f"{run.judge.name} {why}. Asking {fallback.name}",
           line_ids=[ask.line_id for ask in asks], data={"kind": "failed", "fallback": fallback.name},
           chunk_index=run.chunk_index)
    db.commit()
    with run.fallback_gate or nullcontext():
        if not _hold(db, job, run):
            return Judged(asks, None, "Run stopped before the fallback was asked")
        answer, fallback_error = _judge_call(db, run, job, fallback, request)
    if answer is None or not answer.replies:
        failure = fallback_error or f"{fallback.name} answered none of the asked lines"
        return Judged(asks, None, f"{error or 'Judge answered none of the asked lines'} (fallback {fallback.name} also failed: {failure})")
    return Judged(asks, replace(answer, fallback="failed"), author=fallback.author)


def _judge_call(
    db: Session, run: _Run, job: Job, runner: Runner, request: ChunkRequest
) -> tuple[RunnerResult | None, str]:
    """One judge request to `runner`: its result, or None and why. It follows the run's quota gate by runner name;
    a judge the gate sends to its fallback is a failed call, which `_ask_judge` hands to that fallback."""
    fallback = run.judge_fallback if runner is run.judge else None
    try:
        result = _with_quota(
            db, run, job, runner, fallback, request,
            lambda: _send(db, run, job, runner, request, "judge"),
        )
    except RunnerError as e:
        return None, f"Judge failed: {e}"
    except _Stopped:
        return None, "Run stopped while the judge waited for its quota"
    if result is None:
        return None, f"Judge failed: {runner.name} is out of quota"
    return result, ""


def _apply_judge(
    db: Session, run: _Run, job: Job, chunk: list[Line], results: list[RunnerResult], judged: Judged
) -> dict[int, Reply]:
    """Inside `_save`'s lock: the verdicts' entry writes and records; returns the stage replies they replace."""
    if judged.result is not None:
        _record_reply(db, run, judged.result, "judge")
    include_accepted = bool((job.options or {}).get(JUDGE_ACCEPTED_OPTION.get(run.stage, "")))
    swaps, tally, events = apply_verdicts(
        db,
        judged,
        {line_id: reply for result in results for line_id, reply in result.replies.items()},
        author=judged.author or run.judge.author,
        job_id=run.job_id,
        selected={line.id: line.translation for line in chunk},
        statuses=("drafted", "accepted") if include_accepted else ("drafted",),
    )
    total = Counter(job.summary.get("judge") or {})
    total.update(tally)
    job.summary = {**job.summary, "judge": dict(total)}
    message = (
        f"Judge: {tally['asked']} asked, {tally['picked']} picked, {tally['baseline']} kept, {tally['failed']} failed"
    )
    for line_id, event in events:
        record(db, run.job_id, run.stage, "judged", event, line_ids=[line_id], chunk_index=run.chunk_index)
    record(db, run.job_id, run.stage, "judge_summary", message, line_ids=[a.line_id for a in judged.asks],
           data=tally, chunk_index=run.chunk_index)
    return swaps


class _CheckOutOfQuota(Exception):
    """The check runner has no quota and the project's settings give no wait for it."""


def _check_call(db: Session, run: _Run, job: Job, request: ChunkRequest) -> tuple[RunnerResult | None, str]:
    """One check request to the check runner, under the run's quota gate: its result, or None and why.
    Raises `_Stopped` when Stop ended the call or its quota wait, `_CheckOutOfQuota` when the gate gives no wait."""
    runner = run.check
    try:
        result = _with_quota(
            db, run, job, runner, None, request,
            lambda: _send(db, run, job, runner, request, CHECK_STAGE),
        )
    except RunnerError as e:
        db.refresh(job)
        if job.status == "cancelled" or procs.is_cancelled():
            raise _Stopped() from e
        if e.reason == "quota":
            raise _CheckOutOfQuota() from e
        return None, str(e)
    if result is None:
        raise _CheckOutOfQuota()
    return result, ""


def _without(results: list[RunnerResult], line_ids: set[int]) -> list[RunnerResult]:
    if not line_ids:
        return results
    return [replace(r, replies={lid: reply for lid, reply in r.replies.items() if lid not in line_ids}) for r in results]


def _check_request(
    db: Session, project: Project, by_id: dict[int, Line], group: list[CheckCase], hidden: frozenset[int],
    templates: dict[str, TemplateText],
) -> ChunkRequest:
    """A group of one is the one-line request on its own template; only two or more use the grouped one."""
    if len(group) == 1:
        [case] = group
        return build_check_request(db, project, by_id[case.line_id], case, hidden, templates[CHECK_STAGE])
    lines = [by_id[case.line_id] for case in group]
    return build_check_group_request(db, project, lines, group, hidden, templates[CHECK_GROUP_STAGE])


def _check_restores(
    db: Session, run: _Run, job: Job, project: Project, chunk: list[Line], results: list[RunnerResult],
    *, calls: bool = True,
) -> tuple[list[RunnerResult], Checks]:
    """Any review, after its reply and before the save holds any write lock: one check call per group of the lines it
    wants to restore or flag that only Fluency changed (a resumed run's first Review has such lines too). A line its
    group does not settle is asked again alone, and a failed call for one line is
    (None, None), so the review's answer applies. A line whose check could not be asked (a Stop, no quota, or
    `calls` False) loses its reply: it keeps Fluency's text and waits for the next run, never an unchecked restore."""
    if run.check is None or run.stage != "review":
        return results, {}
    replies = {line_id: reply for result in results for line_id, reply in result.replies.items()}
    cases = check_cases(db, chunk, replies, ignore_reviews=bool((job.options or {}).get("review_again")),
                        first_look=run.first_look)
    if not cases:
        return results, {}
    asked = {case.line_id for case in cases}
    if not calls:
        return _without(results, asked), {}
    reviewer = "Re-review" if run.repairs_only else "Review"
    hidden = frozenset(case.line_id for case in cases)
    templates = {stage: active_template(db, stage) for stage in (CHECK_STAGE, CHECK_GROUP_STAGE)}
    by_id = {line.id: line for line in chunk}
    checks: Checks = {}
    queue = deque(group_cases(cases, by_id))
    while queue:  # ponytail: one group at a time per chunk; the gate bounds files in parallel
        group = queue.popleft()
        with run.check_gate or nullcontext():
            if not _hold(db, job, run):
                return _without(results, asked), {}
            request = _check_request(db, project, by_id, group, hidden, templates)
            try:
                result, error = _check_call(db, run, job, request)
            except _Stopped:
                return _without(results, asked), {}
            except _CheckOutOfQuota:
                waiting = asked - checks.keys()
                record(db, run.job_id, CHECK_STAGE, "info", f"{run.check.name} is out of quota: "
                       f"{describe_lines(sorted(waiting))} not checked, left for the next run",
                       line_ids=sorted(waiting), chunk_index=run.chunk_index)
                db.commit()
                return _without(results, waiting), checks
        if result is not None:
            _record_reply(db, run, result, CHECK_STAGE)
        lost = []
        for case in group:
            decision, note = check_decision(result, case.line_id)
            if decision is None and len(group) > 1:
                lost.append(case)
                continue
            checks[case.line_id] = (decision, note)
            if decision is None:
                why = error or f"{run.check.name} answered no valid entry for the line"
                record(db, run.job_id, CHECK_STAGE, "fallback", f"Check failed for #{case.line_id}: {why[:200]}. "
                       f"{reviewer}'s answer applies", line_ids=[case.line_id], data={"note": why},
                       chunk_index=run.chunk_index)
            else:
                verb = "kept Fluency's rewrite of" if decision == "keep" else f"confirmed {reviewer.lower()} on"
                record(db, run.job_id, CHECK_STAGE, "settled", f"Check {verb} #{case.line_id}: {note}",
                       line_ids=[case.line_id], data={"decision": decision, "note": note}, chunk_index=run.chunk_index)
        if lost:
            why = error[:200].rstrip(".") or "no valid answer for these lines"
            record(db, run.job_id, CHECK_STAGE, "info", f"Verify could not settle {len(lost)} of {len(group)} lines "
                   f"together: {why}. Asking them one at a time.", line_ids=[case.line_id for case in lost],
                   chunk_index=run.chunk_index)
            queue.extendleft([case] for case in reversed(lost))
        db.commit()
    return results, checks


def _record_checks(db: Session, run: _Run, job: Job, checks: Checks) -> None:
    """Inside `_save`'s lock: one AiResponse per check (its own stage, so re-review's counts stay as they are) and
    the job's `rereview_check` counts."""
    tally: Counter = Counter(job.summary.get("rereview_check") or {})
    for line_id, (decision, note) in checks.items():
        db.add(AiResponse(line_id=line_id, job_id=run.job_id, stage=CHECK_STAGE, author=f"check:{run.check.name}",
                          action=CHECK_ACTION[decision], note=note or "No usable answer; re-review's answer applied"))
        tally.update(["asked", CHECK_TALLY[decision]])
    job.summary = {**job.summary, "rereview_check": dict(tally)}


def _with_verdicts(run: _Run, results: list[RunnerResult], swaps: dict[int, Reply]) -> list[RunnerResult]:
    """The stage's results with each picked option in place of its reply. While a judge is on, a Draft note no
    longer backs a form, so Fluency and Escalate lose their `new_form`."""
    drops_forms = run.judge is not None and run.stage in ("fluency", "escalate")

    def final(line_id: int, reply: Reply) -> Reply:
        if line_id in swaps:
            return swaps[line_id]
        if drops_forms and "new_form" in reply.extra:
            return replace(reply, extra={k: v for k, v in reply.extra.items() if k != "new_form"})
        return reply

    if not swaps and not drops_forms:
        return results
    return [replace(r, replies={line_id: final(line_id, reply) for line_id, reply in r.replies.items()}) for r in results]


def _save(
    db: Session,
    run: _Run,
    job: Job,
    chunk: list[Line],
    config: ParserConfig,
    results: list[RunnerResult],
    failures: list[Failure],
    judged: Judged | None = None,
    policies: dict | None = None,
    checks: Checks | None = None,
    selected: dict[int, str | None] | None = None,
) -> None:
    """One transaction: the chunk's translations, its events, its failures and its progress."""
    # The increment goes first: it takes SQLite's write lock, so no edit lands between the checks below and the commit.
    db.execute(update(Job).where(Job.id == run.job_id).values(chunks_done=Job.chunks_done + 1))
    db.refresh(job)  # the log as of the lock, since other workers append to it too
    if policies is not None and not all(policy_matches(db, lid, stamp) for lid, stamp in policies.items()):
        results, judged, checks = [], None, None
        failures = [Failure(list(policies), "Settings changed while translating; result skipped")]
    for result in results:
        _record_reply(db, run, result)
    _count_fallback(job, results)
    results = _with_verdicts(run, results, _apply_judge(db, run, job, chunk, results, judged) if judged else {})
    if run.stage == "autofix":
        _save_autofix(db, run, job, chunk, config, results)
    elif run.stage == "review":
        if checks:
            _record_checks(db, run, job, checks)
        _save_review(db, run, job, chunk, config, results, checks, selected)
    elif run.stage == "fluency":
        _save_fluency(db, run, job, chunk, config, results, selected)
    elif run.stage == "escalate":
        _save_escalate(db, run, job, chunk, config, results)
        escalate_selected = {line.id: line.translation for line in chunk}
        blocked_ids = {lid for failure in failures if failure.blocked for lid in failure.line_ids} & escalate_selected.keys()
        for line in db.query(Line).filter(Line.id.in_(blocked_ids)).populate_existing().all():
            outcome = apply_blocked(db, line, selected=escalate_selected[line.id], author=run.runner.author, job_id=run.job_id)
            if outcome is not None:
                _record_outcome(db, run, line, outcome)
        failures = [failure for failure in failures if not failure.blocked]
    elif run.stage == "draft":
        _save_draft(db, run, job, chunk, config, results)
    else:
        raise ValueError(f"unknown stage: {run.stage}")
    _record_failures(db, run, job, failures)
    db.commit()


def _escalate_limit(run: _Run, chunk: list[Line]) -> int:
    """An Escalate request's prompt limit: the ceiling for a group on a runner with no prompt cap, else the budget."""
    if len(chunk) > 1 and runner_prompt_cap(run.runner) is None:
        return ESCALATE_GROUP_MAX_CHARS
    return ESCALATE_PROMPT_BUDGET


def _chunk(db: Session, run: _Run, job: Job, project: Project, index: int, chunk: list[Line]) -> None:
    run = replace(run, chunk_index=index)
    config = parser_config(project)  # the current settings: they may have changed since selection
    policies = {line.id: capture_policy(project, line) for line in chunk}
    try:
        if run.stage == "draft":  # built once: the request and the Context event share it
            context = build_context(db, chunk, config, engine=project.engine)
            request = _request(db, project, chunk, context, config)
        elif run.stage in ("review", "fluency"):
            context = build_context(db, chunk, config, engine=project.engine)
            request = run.build_request(db, project, chunk, config, None, True)
        else:
            context, request = None, run.build_request(db, project, chunk, config, None, True)
    except ParseError as e:  # a line of this chunk no longer parses
        error = reimport_message(e.reason)
        _save(db, run, job, chunk, config, [], [Failure([line.id for line in chunk], error)])
        return
    if run.stage == "escalate" and over_budget(request, _escalate_limit(run, chunk)):
        if len(chunk) > 1:  # a group over its limit is tried again in halves, down to single lines
            # one piece becomes two, so the progress total grows by one and still meets chunks_done at the end
            db.execute(update(Job).where(Job.id == run.job_id).values(chunks_total=Job.chunks_total + 1))
            db.commit()
            for half in split(chunk):
                if not _proceed(db, job, run):
                    return
                _chunk(db, run, job, project, index, half)
            return
        # even the floor window does not fit: no call, next line
        too_long = Failure([line.id for line in chunk], f"Runner error: {ESCALATE_TOO_LONG}")
        _save(db, run, job, chunk, config, [], [too_long])
        return
    _announce(db, run, project, index, chunk, request, context)
    results, failures = _translate(db, run, job, project, chunk, config, request)
    if (run.stage == "autofix" and results and _proceed(db, job, run)
            and all(policy_matches(db, lid, stamp) for lid, stamp in policies.items())):
        # Column reads see owner edits without replacing the selected ORM objects used by the final save guard.
        current = {row.id: row for row in db.query(
            Line.id, Line.source_raw, Line.translation, Line.status, Line.qc_ignored, Line.qc_status
        ).filter(Line.id.in_([line.id for line in chunk]))}
        settings = db.query(Project.parser_config, Project.chars_per_line, Project.lines_per_box).one()
        unchanged_settings = settings == (project.parser_config, project.chars_per_line, project.lines_per_box)
        replies = {lid: reply for result in results for lid, reply in result.replies.items()}
        feedback = {}
        for line in chunk:
            now = current.get(line.id)
            if (not unchanged_settings or now is None or now.status != "drafted" or now.qc_status == "clean"
                    or (now.source_raw, now.translation, now.qc_ignored)
                    != (line.source_raw, line.translation, line.qc_ignored)):
                continue
            if line.id in replies and (rejected := overflow_feedback(db, line, replies[line.id], config)):
                feedback[line.id] = rejected
        if feedback:
            piece = [line for line in chunk if line.id in feedback]
            retry_run = replace(run, build_request=partial(_build_autofix_request, feedback=feedback))
            retry_request = retry_run.build_request(db, project, piece, config, None, True)
            record(db, run.job_id, run.stage, "info", "Retrying rejected shortening once: overflow remains",
                   line_ids=list(feedback), chunk_index=index)
            db.commit()  # never hold a write lock over the extra runner call
            retried, retry_failures = _translate(db, retry_run, job, project, piece, config, retry_request)
            results += retried
            failures += retry_failures
    checks: Checks = {}
    judged = None
    if all(policy_matches(db, lid, stamp) for lid, stamp in policies.items()):
        results, checks = _check_restores(db, run, job, project, chunk, results)
        judged = _ask_judge(db, run, job, project, chunk, config, _without(results, set(checks)))
    _save(db, run, job, chunk, config, results, failures, judged, policies, checks)


def _work_file(ctx: ProjectContext, run: _Run, chunks: FileChunks) -> None:
    """One file's chunks, in order, so history always holds fresh translations."""
    with procs.owned_by((ctx.slug, run.job_id)):
        try:
            with ctx.Session() as db:
                job = db.get(Job, run.job_id)
                project = db.get(Project, ctx.slug)
                for index, chunk in chunks:
                    if not _proceed(db, job, run):
                        return
                    db.expire_all()  # fresh neighbour lines, parser settings and style guide
                    _chunk(db, run, job, project, index, chunk)
        except Exception:
            run.crashed.set()  # the job fails, so the other workers stop sending chunks
            raise


class _Continued(NamedTuple):
    """What a continued run already did in the stage it stopped in."""

    start: int  # the last AiResponse id before the stage first started
    answered: dict[int, int]  # line id -> file id


def _continued(db: Session, job: Job, key: str) -> _Continued | None:
    """Set only for the stage a stopped or failed run continues from (`summary["continue_from"]`)."""
    start = job.summary.get("stage_starts", {}).get(key)
    if job.summary.get("continue_from") != key or start is None:
        return None
    stage = "review" if key in ("route_review", "rereview") else key
    rows = (
        db.query(Line.id, Line.file_id)
        .join(AiResponse, AiResponse.line_id == Line.id)
        .filter(AiResponse.job_id == job.id, AiResponse.stage == stage, AiResponse.id > start)
    )
    return _Continued(start, {line_id: file_id for line_id, file_id in rows})


def _failed_in(entry: dict, stage: str) -> bool:
    """Whether the job log entry is a failure of the stage. Only Review and Fluency name themselves in theirs."""
    named = next((s for s, prefix in STAGE_FAILURE_PREFIXES.items() if entry["error"].startswith(f"{prefix}:")), None)
    return entry["error"].startswith("Re-import needed") or named == (stage if stage in STAGE_FAILURE_PREFIXES else None)


def _left_to_do(job: Job, stage: str, lines: list[Line], continued: _Continued | None) -> list[Line]:
    """The lines a continued stage still has to answer, all of them for a fresh one. Their earlier failures in this
    stage leave the job's log: they are tried again, so only a new failure counts."""
    if continued is None:
        return lines
    left = [line for line in lines if line.id not in continued.answered]
    retried = {line.id for line in left}
    log = [
        {**entry, "line_ids": [i for i in entry["line_ids"] if i not in retried]} if _failed_in(entry, stage) else entry
        for entry in job.log
    ]
    job.log = [entry for entry in log if entry["line_ids"]]
    return left


def _last_answer(db: Session) -> int:
    return db.query(func.max(AiResponse.id)).scalar() or 0


def _stage_files(
    db: Session, job: Job, key: str, lines: list[Line], paths: dict[int, str], continued: _Continued | None = None,
    *, after: int | None = None,
) -> dict:
    """The stage's lines per file, and the last answer before it, so the Pipeline page's Files list counts each
    file's progress through the stage that is running (the stages run one after another). `stage_starts` keeps
    every stage's start, so the strip can tell Re-review's answers (saved as `review`) from first Review's.
    `stage_order` starts empty, which is story order; `_longest_first` fills it. `after` is for a stage that has
    written answers before this call."""
    if continued:
        after = continued.start
    elif after is None:
        after = _last_answer(db)
    answered = continued.answered.values() if continued else ()
    return {
        "stage_files": dict(Counter(paths[file_id] for file_id in (*answered, *(line.file_id for line in lines)))),
        "stage_after": after,
        "stage_order": [],
        "stage_starts": {**job.summary.get("stage_starts", {}), key: after},
    }


def _counted(db: Session, job: Job) -> set[int]:
    """The lines that an earlier stage of the run already added to its files. An answer alone does not tell: a failed
    call leaves a line without one, and so does Read-through when a route has too few lines for a session."""
    answered = db.scalars(select(AiResponse.line_id).where(AiResponse.job_id == job.id))
    failed = (line_id for entry in job.log for line_id in entry["line_ids"])
    offered = route_line_ids(db, job) if "route_review" in job.summary.get("stage_starts", {}) else ()
    return {*answered, *failed, *offered}


def _prepare_pipeline_stage(
    db: Session,
    job: Job,
    stage: str,
    lines: list[Line],
    skipped: int,
    chunk_size: int,
    paths: dict[int, str],
    queued_message: str,
    summary_key: str,
    chunks: list[list[Line]] | None = None,
    continued: _Continued | None = None,
) -> tuple[list[list[Line]], int, int]:
    """Shared setup for pipeline stages that run after draft (autofix, review):
    chunk numbering, queued event, files summary and skipped line logging. `chunks`, when given, replaces
    make_chunks(lines, chunk_size)."""
    chunks = chunks if chunks is not None else make_chunks(lines, chunk_size)
    previous_chunks_total = job.chunks_total or 0
    new_chunks_total = previous_chunks_total + len(chunks)
    job.chunks_total = new_chunks_total
    record(db, job.id, stage, f"{stage}_queued", queued_message)

    # a continued stage's lines were counted when it first started
    counted = frozenset() if continued else _counted(db, job)
    new_lines = [] if continued else [line for line in lines if line.id not in counted]
    files_summary = dict(job.summary.get("files", {}))
    for path, count in Counter(paths[line.file_id] for line in new_lines).items():
        files_summary[path] = files_summary.get(path, 0) + count
    job.summary = {
        **job.summary,
        "files": files_summary,
        summary_key: {"selected": len(lines) + (len(continued.answered) if continued else 0)},
        "stage": summary_key,
        **_stage_files(db, job, summary_key, lines, paths, continued),
    }

    if skipped:
        job.summary = {**job.summary, "skipped": job.summary.get("skipped", 0) + skipped}
        lines_word_skip = "line" if skipped == 1 else "lines"
        reason = "whose source no longer parses with the parser settings — re-import needed"
        record(db, job.id, stage, "info", f"Skipped {skipped} {lines_word_skip} {reason}")

    job.started_at = job.started_at or datetime.now(UTC)
    db.commit()
    start_index = previous_chunks_total + 1
    return chunks, new_chunks_total, start_index


def _fallback_for(runner: Runner, fallback: Runner | None) -> Runner | None:
    """The fallback a stage may use: none when there is none, when it is the stage's own runner, or for a batch
    runner (its answers come back apart from the chunk loop)."""
    from app.translation.batch_stage import is_batch_runner  # it imports this module

    if fallback is None or fallback.name == runner.name or is_batch_runner(runner):
        return None
    return fallback


def _carry_fallback(
    run: _Run, runner: Runner, fallback: Runner | None, gate: threading.Semaphore | None
) -> _Run:
    chosen = _fallback_for(runner, fallback)
    if chosen is None:
        return run
    return replace(run, fallback=chosen, fallback_gate=gate or threading.Semaphore(chosen.max_concurrency))


def _start_queued_stage(
    db: Session,
    job: Job,
    runner: Runner,
    paths: dict[int, str],
    sleep: Callable[[float], None],
    chunk_size: int,
    *,
    stage: str,
    summary_key: str,
    label: str,
    lines: list[Line],
    skipped: int,
    build_request: RequestBuilder,
    chunks: list[list[Line]] | None = None,
    continued: _Continued | None = None,
    **run_fields: Any,
) -> tuple[_Run, list[list[Line]], int]:
    """The start of review, fluency and escalate: queues the selected lines, or, with none, leaves the stage out of
    the strip. The chunks come back empty then, and the run is built the same way."""
    if not lines:
        # with 0 selected the strip leaves this stage out; a continued one may have answered every line already
        job.summary = {**job.summary, summary_key: {"selected": len(continued.answered) if continued else 0}}
        db.commit()
        run = _Run(
            job.id,
            stage,
            runner,
            job.chunks_total or 0,
            paths,
            _PauseLog(job.id, stage),
            sleep,
            build_request,
            start_ai_id=continued.start if continued else 0,
            **run_fields,
        )
        return run, [], 1
    n, k = len(lines), len(chunks) if chunks is not None else len(make_chunks(lines, chunk_size))
    lines_word = "1 line" if n == 1 else f"{n} lines"
    chunks_word = chunks_phrase(k, chunk_size)
    start_ai_id = continued.start if continued else db.query(func.max(AiResponse.id)).scalar() or 0
    chunks, new_chunks_total, start_index = _prepare_pipeline_stage(
        db, job, stage, lines, skipped, chunk_size, paths, f"{label}: {lines_word}, {chunks_word}", summary_key,
        chunks=chunks, continued=continued,
    )
    run = _Run(
        job.id,
        stage,
        runner,
        new_chunks_total,
        paths,
        _PauseLog(job.id, stage),
        sleep,
        build_request,
        start_ai_id=start_ai_id,
        **run_fields,
    )
    return run, chunks, start_index


def _now() -> datetime:
    return datetime.now(UTC)


def _quota_gate(ctx: ProjectContext) -> QuotaGate:
    """The run's quota gate, from the project's setting."""
    with ctx.Session() as db:
        project = db.get(Project, ctx.slug)
        return QuotaGate(project.quota_action, project.quota_max_wait_min * 60, _now)


def _start(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    chunk_size: int,
    sleep: Callable[[float], None],
    stage: str = "draft",
    repairs_only: bool = False,
    fallback: Runner | None = None,
    fallback_gate: threading.Semaphore | None = None,
    judge: Runner | None = None,
    judge_gate: threading.Semaphore | None = None,
    quota: QuotaGate | None = None,
    check: Runner | None = None,
    check_gate: threading.Semaphore | None = None,
) -> tuple[_Run, list[FileChunks], int]:
    """Moves the job to running, selects and chunks its lines; returns the run, the chunks by file and the log size."""
    with ctx.Session() as db:
        # Conditional, so a Pause or Stop sent before the worker started is kept.
        db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running"))
        db.commit()
        job = db.get(Job, job_id)
        paths = dict(db.query(ScriptFile.id, ScriptFile.relative_path).all())
        if stage == "autofix":
            lines, skipped = select_autofix_lines(db, job.scope)
            tried = len(select_autofix_lines(db, job.scope, retry_tried=True)[0]) - len(lines)
            continued = _continued(db, job, "autofix")
            lines = _left_to_do(job, stage, lines, continued)
            if not lines:
                # with 0 selected the strip leaves this stage out
                job.summary = {**job.summary, "autofix": {"selected": len(continued.answered) if continued else 0}}
                db.commit()
                run = _Run(
                    job_id,
                    stage,
                    runner,
                    job.chunks_total or 0,
                    paths,
                    _PauseLog(job_id, stage),
                    sleep,
                    _build_autofix_request,
                )
                return _carry_fallback(run, runner, fallback, fallback_gate), [], len(job.log)
            chunks = make_autofix_chunks(db, lines, chunk_size)
            n = len(lines)
            lines_word = "1 line" if n == 1 else f"{n} lines"
            chunks_word = chunks_phrase(len(chunks), chunk_size)
            queued_msg = f"Auto-fix: {lines_word} with QC issues, {chunks_word}"
            if tried:
                queued_msg += f"; left out {tried} already kept with the same text and issues"
            chunks, new_chunks_total, start_index = _prepare_pipeline_stage(
                db, job, stage, lines, skipped, chunk_size, paths, queued_msg, "autofix", chunks=chunks,
                continued=continued,
            )
            run = _Run(
                job_id,
                stage,
                runner,
                new_chunks_total,
                paths,
                _PauseLog(job_id, stage),
                sleep,
                _build_autofix_request,
            )
        elif stage == "review":
            lines, skipped = select_review_lines(
                db, job.scope, job.options, repaired_in_job=job_id if repairs_only else None
            )
            route_ids = route_line_ids(db, job)
            unread = unread_route_lines(db, job) if repairs_only else []
            lines = [line for line in lines if line.id not in route_ids] + unread  # make_chunks puts them in order
            first_look = {line.id for line in unread}
            continued = _continued(db, job, "rereview" if repairs_only else "review")
            lines = _left_to_do(job, stage, lines, continued)
            run, chunks, start_index = _start_queued_stage(
                db,
                job,
                runner,
                paths,
                sleep,
                chunk_size,
                stage=stage,
                summary_key="rereview" if repairs_only else "review",
                label="Re-review" if repairs_only else "Review",
                lines=lines,
                skipped=skipped,
                build_request=partial(_build_review_request, ignore_reviews=bool(job.options.get("review_again")),
                                      first_look=first_look),
                repairs_only=repairs_only,
                first_look=first_look,
                chunks=None if repairs_only and not unread
                else make_chunks(lines, chunk_size, _held_spots(_held(db, job))),
                continued=continued,
            )
        elif stage == "fluency":
            lines, skipped = select_fluency_lines(db, job.scope or {}, job.options or {})
            continued = _continued(db, job, "fluency")
            lines = _left_to_do(job, stage, lines, continued)
            run, chunks, start_index = _start_queued_stage(
                db,
                job,
                runner,
                paths,
                sleep,
                chunk_size,
                stage=stage,
                summary_key="fluency",
                label="Fluency",
                lines=lines,
                skipped=skipped,
                build_request=_build_fluency_request,
                chunks=make_chunks(lines, chunk_size, _held_spots(_held(db, job))),
                continued=continued,
                standalone_honorifics=bool(db.get(Project, ctx.slug).fluency_guard_standalone_honorifics),
            )
        elif stage == "escalate":
            lines, skipped = select_escalate_lines(db, job.scope or {}, job.options or {})
            settled = settled_in_run(db, job)
            lines = [line for line in lines if line.id not in settled]
            continued = _continued(db, job, "escalate")
            lines = _left_to_do(job, stage, lines, continued)
            size = db.get(Project, ctx.slug).escalate_group_size  # read once: a change applies from the next run
            run, chunks, start_index = _start_queued_stage(
                db,
                job,
                runner,
                paths,
                sleep,
                size,  # the project's group size, whatever size the caller passed
                stage=stage,
                summary_key="escalate",
                label="Escalate",
                lines=lines,
                skipped=skipped,
                build_request=partial(_build_escalate_request, capped=runner_prompt_cap(runner) is not None),
                chunks=make_escalate_chunks(lines, size),
                continued=continued,
                blocked_steps=ESCALATE_STEPS,
            )
        elif stage == "draft":
            lines, skipped = select_lines(db, job)
            before_blanks = _last_answer(db)
            # a blank source kept by an earlier run is left alone, so a redraft writes no new History entry
            blanks = [line for line in lines if blank_source(line.source_raw) and line.translation != line.source_raw]
            _keep_blank_sources(db, job, blanks)
            lines = [line for line in lines if not blank_source(line.source_raw)]
            continued = _continued(db, job, "draft")
            lines = _left_to_do(job, stage, lines, continued)
            # after _left_to_do, so a held line's failure from the stopped half leaves the log
            held = _held(db, job)
            lines = [line for line in lines if line.id not in held]
            chunks = make_chunks(lines, chunk_size, _held_spots(held))
            if held:
                lines_word = "1 line of repeated scenes; it gets" if len(held) == 1 else (
                    f"{len(held)} lines of repeated scenes; they get")
                record(db, job_id, job.stage, "info", f"Held {lines_word} the first copy's English when the run ends")
            start_index = (job.chunks_total or 0) + 1
            job.chunks_total = (job.chunks_total or 0) + len(chunks)
            # a continued Draft finds the blanks among its answers
            drafted = lines if continued else [*blanks, *lines]
            stage_files = _stage_files(db, job, "draft", drafted, paths, continued, after=before_blanks)
            job.summary = {
                **job.summary,
                "files": stage_files["stage_files"],
                "draft": {"selected": sum(stage_files["stage_files"].values())},
                "stage": "draft",
                **stage_files,
            }
            if skipped:
                job.summary = {**job.summary, "skipped": skipped}
                lines_word = "line" if skipped == 1 else "lines"
                reason = "whose source no longer parses with the parser settings — re-import needed"
                record(db, job_id, job.stage, "info", f"Skipped {skipped} {lines_word} {reason}")
            if lines:
                lines_word = "1 line" if len(lines) == 1 else f"{len(lines)} lines"
                record(db, job_id, job.stage, "info", f"Draft: {lines_word}, {chunks_phrase(len(chunks), chunk_size)}")
            job.started_at = job.started_at or datetime.now(UTC)
            db.commit()
            run = _Run(
                job_id,
                job.stage,
                runner,
                job.chunks_total,
                paths,
                _PauseLog(job_id, job.stage),
                sleep,
                _build_draft_request,
            )
        else:
            raise ValueError(f"unknown stage: {stage}")
        logged = len(job.log)
    numbered = list(enumerate(chunks, start=start_index))
    by_file = [list(group) for _, group in groupby(numbered, key=lambda item: item[1][0].file_id)]
    run = replace(_carry_fallback(run, runner, fallback, fallback_gate), quota=quota or _quota_gate(ctx))
    if judge is not None and stage in ASKING_STAGES:
        run = replace(run, judge=judge, judge_gate=judge_gate or threading.Semaphore(judge.max_concurrency))
        if judge_fallback := _fallback_for(judge, fallback):
            gate = run.fallback_gate or fallback_gate or threading.Semaphore(judge_fallback.max_concurrency)
            run = replace(run, judge_fallback=judge_fallback, fallback_gate=gate)
        if not run.repairs_only:  # a re-review never asks, so its prompt never invites an ask
            run = replace(run, build_request=partial(run.build_request, judge_on=True))
    if check is not None and stage == "review":
        run = replace(run, check=check, check_gate=check_gate or threading.Semaphore(check.max_concurrency))
    return run, by_file, logged


def _locked_job(db: Session, job_id: int) -> Job:
    """The job, read in a transaction that a no-op write opened: it holds SQLite's write lock until the commit,
    so a Stop cannot land between this read and the final status."""
    no_op = update(Job).where(Job.id == job_id).values(status=Job.status)
    db.execute(no_op, execution_options={"synchronize_session": False})
    return db.get(Job, job_id, populate_existing=True)


def _finish_job(db: Session, job: Job, status: str) -> None:
    """The last write of a run: the live stream ends once finished_at is set."""
    job.summary = {**job.summary, "figures": figures_with_stages(db, job.id)}
    job.quota, job.quota_choice = None, None  # a run that ended leaves no open question
    job.status = status
    job.finished_at = datetime.now(UTC)
    db.commit()


@contextmanager
def _fails_job_on_error(ctx: ProjectContext, job_id: int) -> Iterator[None]:
    """An unexpected error still ends the job, so its live stream ends and a new run can start.
    A job already stopped stays cancelled: the error is logged, the Stop is kept."""
    try:
        yield
    except Exception as e:
        error = f"Internal error: {type(e).__name__}: {e}"
        with ctx.Session() as db:  # fresh: the failing session may be mid-transaction
            job = _locked_job(db, job_id)  # a Stop cannot land between this read and the final status
            job.log = [*job.log, {"line_ids": [], "error": error}]
            trace = traceback.format_exc().strip()[-TRACE_CHARS:]  # where it broke, folded in the error details
            details = {"attempts": [{"title": "Traceback", "response": trace, "reason": error}]}
            record(db, job_id, job.stage, "failed", f"Run failed: {error}", data={"note": error, "diagnostics": details})
            _finish_job(db, job, "cancelled" if job.status == "cancelled" else "failed")
        raise
    finally:
        procs.drop_owner((ctx.slug, job_id))


def _record_stage_summary(
    db: Session,
    job: Job,
    run: _Run,
    stage: str,
    summary_key: str,
    label: str,
) -> None:
    selected = job.summary.get(summary_key, {}).get("selected", 0)
    ai_query = db.query(AiResponse).filter(
        AiResponse.job_id == job.id,
        AiResponse.stage == stage,
        AiResponse.id > run.start_ai_id,
    )
    kept = ai_query.filter(AiResponse.action == "kept").count()
    rewrote = ai_query.filter(AiResponse.action == "rewrote").count()
    flagged = ai_query.filter(AiResponse.action == "flagged").count()
    if stage == "fluency":
        # A flag on an accepted line is stored as a `kept` row (no flag, no status change) but logged as a
        # `flagged` event, so the events tell it apart: one event per flagged outcome.
        flagged_events = db.query(JobEvent).filter_by(job_id=job.id, stage=stage, kind="flagged").count()
        kept, flagged = kept - (flagged_events - flagged), flagged_events
    counts = {"selected": selected, "kept": kept, "rewrote": rewrote}
    if stage == "review":
        counts["restored"] = ai_query.filter(AiResponse.action == "restored").count()
    counts["flagged"] = flagged
    if stage == "escalate":
        counts["blocked"] = ai_query.filter(AiResponse.action == "blocked").count()
    job.summary = {**job.summary, summary_key: counts}
    lines_word = "1 line" if selected == 1 else f"{selected} lines"
    message = f"{label}: {lines_word}, {kept} kept, {rewrote} rewritten"
    if stage == "review":
        message += f", {counts['restored']} restored"
    message += f", {flagged} flagged"
    if stage == "escalate":
        message += f", {counts['blocked']} blocked"
    if summary_key == "route_review":  # why a line was not read stands in the route's own rows
        read = ai_query.with_entities(func.count(func.distinct(AiResponse.line_id))).scalar()
        if not read:
            message = f"{label}: {lines_word}, {'skipped' if selected == 1 else 'all skipped'}"
        elif read < selected:
            message += f", {selected - read} skipped"
    record(db, job.id, run.stage, "info", message)
    db.commit()


def _longest_first(ctx: ProjectContext, run: _Run, by_file: list[FileChunks]) -> list[FileChunks]:
    """The files by all their lines in the stage, so no long one is left to a single worker at the end. A continued
    stage goes by the whole file too, not by what is left of it: the files keep the places they had before the Stop.
    The order is saved for the Pipeline page's Files list, with the files that were done by then."""
    with ctx.Session() as db:
        job = db.get(Job, run.job_id)
        totals = job.summary["stage_files"]
        order = sorted(totals, key=totals.get, reverse=True)
        job.summary = {**job.summary, "stage_order": order}
        db.commit()
    place = {path: n for n, path in enumerate(order)}
    return sorted(by_file, key=lambda chunks: place[run.paths[chunks[0][1][0].file_id]])


def _run(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    chunk_size: int | None,
    sleep: Callable[[float], None],
    stage: str = "draft",
    repairs_only: bool = False,
    fallback: Runner | None = None,
    fallback_gate: threading.Semaphore | None = None,
    judge: Runner | None = None,
    judge_gate: threading.Semaphore | None = None,
    quota: QuotaGate | None = None,
    check: Runner | None = None,
    check_gate: threading.Semaphore | None = None,
) -> Outcome:
    size = chunk_size if chunk_size is not None else runner.chunk_size
    if stage == "fluency":
        size = min(size, FLUENCY_LINES)
    run, by_file, logged = _start(
        ctx,
        job_id,
        runner,
        size,
        sleep,
        stage=stage,
        repairs_only=repairs_only,
        fallback=fallback,
        fallback_gate=fallback_gate,
        judge=judge,
        judge_gate=judge_gate,
        quota=quota,
        check=check,
        check_gate=check_gate,
    )
    from app.translation.batch_stage import batch_stage, is_batch_runner, run_batch_stage  # it imports this module

    if is_batch_runner(runner) and batch_stage(stage, repairs_only):  # the other stages make normal calls
        run_batch_stage(ctx, run, by_file, runner.batch_client(), sleep=sleep)
    else:
        if by_file and runner.max_concurrency > 1:  # one worker gains no time: story order
            by_file = _longest_first(ctx, run, by_file)
        with ThreadPoolExecutor(runner.max_concurrency) as pool:  # files in parallel, each file's chunks in order
            list(pool.map(lambda chunks: _work_file(ctx, run, chunks), by_file))  # list() re-raises a worker's error
    return _end_stage(ctx, run, stage, logged)


def _end_stage(ctx: ProjectContext, run: _Run, stage: str, logged: int) -> Outcome:
    """How a stage ended whose workers are done; `logged` is the size of the job's log when it started."""
    with ctx.Session() as db:
        job = db.get(Job, run.job_id)
        if job.status == "cancelled":
            return "cancelled"
        if run.streaks.halted.is_set():
            message = f"Run stopped: {run.streaks.message}"
            job.log = [*job.log, {"line_ids": [], "error": message}]
            data = {"note": run.streaks.message}
            if run.streaks.diagnostics is not None:
                data["diagnostics"] = run.streaks.diagnostics
            record(db, run.job_id, run.stage, "failed", message, data=data)
            db.commit()
            return "failed"
        summary_key = "rereview" if run.repairs_only else stage
        worked = bool((job.summary.get(summary_key) or {}).get("selected"))  # a continued stage may have none left
        if stage == "review" and worked:
            label = "Re-review" if run.repairs_only else "Review"
            _record_stage_summary(db, job, run, "review", summary_key, label)
        elif stage == "route_review" and worked:
            _record_stage_summary(db, job, run, "review", "route_review", "Read-through")
        elif stage == "fluency" and worked:
            _record_stage_summary(db, job, run, "fluency", "fluency", "Fluency")
        elif stage == "escalate" and worked:
            _record_stage_summary(db, job, run, "escalate", "escalate", "Escalate")
        return "done_with_errors" if len(job.log) > logged else "done"


def run_job(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    *,
    chunk_size: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
    finish: bool = True,
    stage: str = "draft",
    repairs_only: bool = False,
    fallback: Runner | None = None,
    fallback_gate: threading.Semaphore | None = None,
    judge: Runner | None = None,
    judge_gate: threading.Semaphore | None = None,
    quota: QuotaGate | None = None,
    check: Runner | None = None,
    check_gate: threading.Semaphore | None = None,
) -> Outcome:
    def run() -> Outcome:
        return _run(
            ctx,
            job_id,
            runner,
            chunk_size,
            sleep,
            stage=stage,
            repairs_only=repairs_only,
            fallback=fallback,
            fallback_gate=fallback_gate,
            judge=judge,
            judge_gate=judge_gate,
            quota=quota,
            check=check,
            check_gate=check_gate,
        )

    if not finish:  # run_pipeline finishes the job, and fails it on an error
        return run()
    with _fails_job_on_error(ctx, job_id):
        outcome = run()
        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            outcome = "cancelled" if job.status == "cancelled" else outcome  # never overwrite a Stop
            _finish_job(db, job, outcome)
    return outcome


def _named_config(settings: Settings, name: str) -> RunnerConfig:
    config = next((runner for runner in settings.runners if runner.name == name), None)
    if config is None:
        raise LookupError(f"no runner named {name}")
    return config


def runner_named(settings: Settings, name: str) -> Runner:
    config = _named_config(settings, name)
    if config.type == "codex":  # no endpoint and no key
        if (codex := resolve_codex(settings.codex_path)) is None:
            raise CodexPathError(NO_CODEX)
        return CodexRunner(config, codex, custom_agent=settings.cli_custom_agent.get("codex", False),
                           guard=settings.cli_content_guard.get("codex", False))
    if config.type == "agy":  # no endpoint and no key
        if (agy := resolve_agy(settings.agy_path)) is None:
            raise AgyPathError(NO_AGY)
        return AgyRunner(config, agy, custom_agent=settings.cli_custom_agent.get("agy", False),
                         guard=settings.cli_content_guard.get("agy", False))
    return ApiRunner(config, get_key(config.name, config.base_url))


def is_guarded(settings: Settings, runner: Runner | None) -> bool:
    """Whether the content guard keeps explicit text from this runner: it is a setting of each CLI."""
    cli = "codex" if isinstance(runner, CodexRunner) else "agy" if isinstance(runner, AgyRunner) else None
    return settings.cli_content_guard.get(cli, False)


def prompt_limit(settings: Settings, name: str) -> int | None:
    return MAX_PROMPT_CHARS if _named_config(settings, name).type == "agy" else None


def runner_for(settings: Settings, project: Project, stage: str) -> Runner:
    name = (project.stage_runners or {}).get(stage)
    if stage == "autofix" and not name:
        name = (project.stage_runners or {}).get("draft")
    if not any(runner.name == name for runner in settings.runners):
        raise LookupError(f"no runner set for {stage} stage")
    return runner_named(settings, name)


def _waits_for_review(require_reviewed: bool, route_ids: frozenset[int]) -> ColumnElement[bool]:
    """The lines a run must not accept before a review. With Review off, only those of the run's routes: first Review
    left them out for a later stage, and the run may have been continued without one."""
    if require_reviewed:
        return needs_review_filter()
    return and_(line_id_in(route_ids, "route_ids"), needs_review_filter())


def accept_clean(
    db: Session,
    scope: dict,
    *,
    require_reviewed: bool = False,
    require_polished: bool = False,
    route_ids: frozenset[int] = frozenset(),
) -> int:
    """Accepts drafted lines with clean QC and no flags; never touches any other status. With require_reviewed, a
    line that still needs review (see needs_review_filter) stays drafted too; one of `route_ids` does so either way.
    With require_polished, a line that still needs polish (see needs_polish_filter) stays drafted too."""
    query = update(Line).where(
        Line.status == "drafted", Line.qc_status == "clean", func.json_array_length(Line.flags) == 0
    )
    if require_reviewed or route_ids:
        query = query.where(~_waits_for_review(require_reviewed, route_ids))
    if require_polished:
        query = query.where(~needs_polish_filter())
    if (file_ids := scope.get("file_ids")) is not None:
        query = query.where(Line.file_id.in_(file_ids))
    result = db.execute(query.values(status="accepted"), execution_options={"synchronize_session": False})
    return result.rowcount


def _held(db: Session, job: Job) -> dict[int, HeldLine]:
    """The copies of repeated scenes this run leaves to its end; only a pipeline run has any."""
    return held_lines(db, job.scope or {}) if job.options.get("pipeline") else {}


def _held_spots(held: dict[int, HeldLine]) -> set[tuple[int, int]]:
    return {(line.file_id, line.ordinal) for line in held.values()}


def _files_of_finished_run(db: Session, job: Job) -> dict[str, int]:
    """The lines of a finished run per file, each once: those it answered, those it failed on, and those its log names
    as left by Read-through that still need work. Counted from what happened, because the lines a stage has can change
    between a Stop and Continue. A halted run keeps the sum of its stages: it has lines that no call has reached yet."""
    ids = set(db.scalars(select(AiResponse.line_id).where(AiResponse.job_id == job.id)))
    ids.update(line_id for entry in job.log if entry["error"] != NOT_COPIED for line_id in entry["line_ids"])
    told = db.scalars(select(JobEvent.line_ids).where(JobEvent.job_id == job.id, JobEvent.stage == "route_review"))
    if left := {line_id for line_ids in told for line_id in line_ids} - ids:
        ids.update(line.id for line in select_route_lines(db, job)[0] if line.id in left)
    rows = (
        db.query(ScriptFile.relative_path, func.count(Line.id))
        .join(Line, Line.file_id == ScriptFile.id)
        .filter(line_id_in(ids, "worked_on_ids"))
        .group_by(ScriptFile.id)
        .order_by(ScriptFile.id)
    )
    return {path: count for path, count in rows}


def _report_copies(db: Session, job: Job, copied: Copied) -> None:
    if count := len(copied.line_ids):
        lines_word = "1 line" if count == 1 else f"{count} lines"
        record(db, job.id, job.stage, "info", f"Copied {lines_word} of repeated scenes, {copied.accepted} accepted",
               line_ids=copied.line_ids)
    if count := len(copied.missing):
        lines_word = "1 line not copied: its" if count == 1 else f"{count} lines not copied: their"
        record(db, job.id, job.stage, "info", f"{lines_word} first copy has no translation", line_ids=copied.missing)
        job.log = [*job.log, {"line_ids": copied.missing, "error": NOT_COPIED}]  # one entry: Logs counts entries


def _put_hearts_back(db: Session, job: Job) -> None:
    """Repairs the lost hearts code can place. The lines count in the run's files like any other it worked on."""
    counted = _counted(db, job)
    lines = repair_hearts(db, job.scope, job.id)
    if not lines:
        return
    new = Counter(line.file_id for line in lines if line.id not in counted)
    paths = dict(db.query(ScriptFile.id, ScriptFile.relative_path).filter(ScriptFile.id.in_(new)).all())
    files = dict(job.summary.get("files", {}))
    for file_id, count in new.items():
        total = files.get(paths[file_id], 0)
        if job.summary.get("continue_from") == "autofix":  # it counted its lines when it first started, maybe these too
            answered = select(AiResponse.line_id).where(AiResponse.job_id == job.id)
            done = db.query(func.count(Line.id)).filter(Line.file_id == file_id, Line.id.in_(answered)).scalar()
            files[paths[file_id]] = max(total, done)
        else:
            files[paths[file_id]] = total + count
    job.summary = {**job.summary, "files": files}
    record(db, job.id, "qc", "qc", f"Put the lost hearts back in {len(lines)} {'line' if len(lines) == 1 else 'lines'}",
           line_ids=[line.id for line in lines])


def _finish_pipeline(
    db: Session,
    job: Job,
    outcome: Outcome,
    *,
    require_reviewed: bool = False,
    require_polished: bool = False,
) -> None:
    route_ids = route_line_ids(db, job)
    accepted = accept_clean(
        db,
        job.scope,
        require_reviewed=require_reviewed,
        require_polished=require_polished,
        route_ids=route_ids,
    )
    is_halted = outcome == "failed"
    copied = Copied([], 0, []) if is_halted else copy_repeats(db, job.id, _held(db, job))
    # a run that halted in Auto-fix or Escalate accepted lines before it was continued
    summary_updates: dict[str, Any] = {"accepted": accepted + copied.accepted + job.summary.get("accepted", 0)}
    if not is_halted:
        summary_updates["files"] = _files_of_finished_run(db, job)
    unreviewed = 0
    if require_reviewed or route_ids:
        unreviewed_query = db.query(func.count(Line.id)).filter(
            Line.status == "drafted",
            Line.qc_status == "clean",
            func.json_array_length(Line.flags) == 0,
            _waits_for_review(require_reviewed, route_ids),
        )
        if (file_ids := job.scope.get("file_ids")) is not None:
            unreviewed_query = unreviewed_query.filter(Line.file_id.in_(file_ids))
        unreviewed = unreviewed_query.scalar() or 0
        if unreviewed > 0:
            summary_updates["unreviewed"] = unreviewed

    unpolished = 0
    if require_polished:
        unpolished_query = db.query(func.count(Line.id)).filter(
            Line.status == "drafted",
            Line.qc_status == "clean",
            func.json_array_length(Line.flags) == 0,
            needs_polish_filter(),
        )
        if (file_ids := job.scope.get("file_ids")) is not None:
            unpolished_query = unpolished_query.filter(Line.file_id.in_(file_ids))
        unpolished = unpolished_query.scalar() or 0
        if unpolished > 0:
            summary_updates["unpolished"] = unpolished

    job.summary = {**job.summary, **summary_updates}
    record(db, job.id, job.stage, "info", f"Accepted {accepted} lines")
    _report_copies(db, job, copied)
    if copied.missing and outcome == "done":
        outcome = "done_with_errors"
    if unreviewed > 0:
        lines_word = "1 line" if unreviewed == 1 else f"{unreviewed} lines"
        record(db, job.id, job.stage, "info", f"{lines_word} awaiting review")
    if require_polished and unpolished > 0:
        lines_word = "1 line" if unpolished == 1 else f"{unpolished} lines"
        record(db, job.id, job.stage, "info", f"{lines_word} awaiting polish")
    _finish_job(db, job, outcome)


def _settle_stage(
    ctx: ProjectContext,
    job_id: int,
    stage_outcome: Outcome,
    outcome: Outcome,
) -> tuple[bool, Outcome]:
    """Settles the outcome of a stage (review, fluency, route_review, rereview): handles Stop (cancelled)
    or halt (failed), or carries over done_with_errors. Returns (True, outcome) if the pipeline
    must exit early, or (False, outcome) to continue."""
    with ctx.Session() as db:
        job = _locked_job(db, job_id)
        if stage_outcome == "cancelled" or job.status == "cancelled":
            record(db, job_id, job.stage, "info", "Stopped. Finished lines are kept; nothing was accepted.")
            _finish_job(db, job, "cancelled")
            return True, outcome
        if stage_outcome == "failed":
            record(
                db,
                job_id,
                job.stage,
                "info",
                "The run stopped early. Finished lines are kept; nothing was accepted.",
            )
            _finish_job(db, job, "failed")
            return True, outcome
        if stage_outcome == "done_with_errors":
            outcome = "done_with_errors"
        return False, outcome


def _speakers(count: int) -> str:
    return f"{count} speaker" if count == 1 else f"{count} speakers"


def _wait_out_pause(db: Session, job: Job, sleep: Callable[[float], None]) -> None:
    db.refresh(job)
    while job.status == "paused":
        sleep(1)
        db.refresh(job)


def _name_speakers(ctx: ProjectContext, job_id: int, runner: Runner, sleep: Callable[[float], None]) -> None:
    """Spec 2.9: extra calls give the speaker tags no character holds an English name, so the chunks that follow
    already see the new characters: one call per MAX_SPEAKERS tags, the most lines first, each batch committed.
    Best effort: a runner error is logged and the draft goes on; a stopped job and a run with nothing to name make
    no call, and a Stop during a call rolls back only that batch."""
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        if job.status == "cancelled":
            return
        attach_and_record_name_parts(db, job_id, job.stage)
        db.commit()
        lines, _ = select_lines(db, job)
        tags = unnamed_tags(lines)
        if not tags:
            return
        # Running from here, not from _start: the API accepts Pause only for a running job, and the calls can take
        # minutes. Conditional, like _start's own update, so a Pause or Stop that landed meanwhile is kept.
        db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running"))
        db.commit()
        project = db.get(Project, ctx.slug)
        done: set[str] = set()
        while left := len(ask_order(tags, done)):
            _wait_out_pause(db, job, sleep)
            if job.status == "cancelled":
                return
            asked = min(left, MAX_SPEAKERS)
            record(db, job_id, job.stage, "info", f"Naming {_speakers(asked)}")
            db.commit()  # visible while the runner works
            try:
                hook = _retry_hook(db, job_id, job.stage, runner, hold=lambda: _wait_out_pause(db, job, sleep))
                with procs.owned_by((ctx.slug, job_id)), procs.calling():
                    naming = name_speakers(db, runner, project, parser_config(project), lines, hook, skip=done)
            except RunnerError as e:
                db.refresh(job)
                if job.status == "cancelled":
                    return
                message = f"Could not name {_speakers(asked)} ({str(e)[:200]}). Drafting goes on."
                record(db, job_id, job.stage, "info", message)
                if (unasked := left - asked) > 0:
                    if unasked > 1:
                        message = f"{unasked} more speakers have no character; add them on Reference."
                    else:
                        message = "1 more speaker has no character; add it on Reference."
                    record(db, job_id, job.stage, "info", message)
                db.commit()
                return
            db.refresh(job)
            if job.status == "cancelled":
                db.rollback()  # the characters this batch added
                return
            if naming is None:  # every tag left became a character's alias, nothing was asked
                db.commit()
                return
            if naming.named:
                pairs = ", ".join(f"{tag} → {name}" for tag, name in naming.named.items())
                data = {"names": naming.named, "tokens_in": naming.tokens_in, "tokens_out": naming.tokens_out}
                record(db, job_id, job.stage, "info", f"Named {_speakers(len(naming.named))}: {pairs}", data=data)
            elif not naming.conflicts:
                message = f"Could not name {_speakers(asked)} (no usable reply). Drafting goes on."
                record(db, job_id, job.stage, "info", message)
            record_naming_conflicts(db, job_id, job.stage, naming)
            record_naming_reply(db, job_id, job.stage, naming)
            db.commit()
            done.update(naming.asked)


def _run_escalate(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    chunk_size: int | None,
    sleep: Callable[[float], None],
    outcome: Outcome,
    *,
    require_reviewed: bool,
    require_polished: bool,
    fallback: Runner | None = None,
    fallback_gate: threading.Semaphore | None = None,
    judge: Runner | None = None,
    judge_gate: threading.Semaphore | None = None,
    quota: QuotaGate | None = None,
) -> tuple[bool, Outcome]:
    """Runs the Escalate stage and settles it. A Stop ends the run cancelled with nothing accepted. A halt ends it
    failed but still accepts the clean drafts, as an auto-fix halt does: Escalate only touches lines accept_clean
    already refuses, so withholding the rest would protect nothing. Returns (True, outcome) when the run is
    finished, else (False, outcome with a done_with_errors carried over)."""
    stage_outcome = run_job(
        ctx,
        job_id,
        runner,
        chunk_size=chunk_size,
        sleep=sleep,
        finish=False,
        stage="escalate",
        fallback=fallback,
        fallback_gate=fallback_gate,
        judge=judge,
        judge_gate=judge_gate,
        quota=quota,
    )
    with ctx.Session() as db:
        job = _locked_job(db, job_id)
        if stage_outcome == "cancelled" or job.status == "cancelled":
            record(db, job_id, job.stage, "info", "Stopped. Finished lines are kept; nothing was accepted.")
            _finish_job(db, job, "cancelled")
            return True, outcome
        if stage_outcome == "failed":
            record(db, job_id, "escalate", "info", "Escalate stopped early. Finished lines are kept.")
            _finish_pipeline(db, job, "failed", require_reviewed=require_reviewed, require_polished=require_polished)
            return True, outcome
        return False, "done_with_errors" if stage_outcome == "done_with_errors" else outcome


PIPELINE_ORDER = ("draft", "review", "fluency", "autofix", "route_review", "rereview", "escalate")


def _repaired(db: Session, job_id: int) -> bool:
    """Whether Auto-fix or Fluency changed a line in this run, before or after it was continued."""
    return db.query(
        db.query(AiResponse.id)
        .filter(
            AiResponse.job_id == job_id,
            or_(
                and_(AiResponse.stage == "autofix", AiResponse.action == "fixed"),
                and_(AiResponse.stage == "fluency", AiResponse.action == "rewrote"),
            ),
        )
        .exists()
    ).scalar()


def run_pipeline(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    *,
    autofix_runner: Runner | None = None,
    review_runner: Runner | None = None,
    fluency_runner: Runner | None = None,
    escalate_runner: Runner | None = None,
    fallback_runner: Runner | None = None,
    judge_runner: Runner | None = None,
    chunk_size: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Runs the stages in order. A job with `summary["continue_from"]` (a stopped or failed run, see the continue
    route) starts at that stage and leaves out the lines the stage already answered."""
    fb = {
        "fallback": fallback_runner,
        "fallback_gate": threading.Semaphore(fallback_runner.max_concurrency) if fallback_runner else None,
        "quota": _quota_gate(ctx),  # one gate for every stage of the run
    }
    jb = {  # only the stages that ask line by line get it: review, fluency, the re-review and escalate
        "judge": judge_runner,
        "judge_gate": threading.Semaphore(judge_runner.max_concurrency) if judge_runner else None,
    }
    with _fails_job_on_error(ctx, job_id):
        with ctx.Session() as db:
            # Verify borrows the Escalate runner, and only while the project allows it. First Review gets it too:
            # after a stopped run it reads the lines that run's Fluency rewrote.
            check_runner = escalate_runner if db.get(Project, ctx.slug).check_rereview_restores else None
            prune_old_runs(db)
            job = db.get(Job, job_id)
            continue_from = job.summary.get("continue_from")
            record(db, job_id, job.stage, "info", "Run resumed" if continue_from else "Run started")
            db.commit()
        first = PIPELINE_ORDER.index(continue_from) if continue_from else 0

        def due(stage: str) -> bool:
            return PIPELINE_ORDER.index(stage) >= first

        if first == 0:  # naming asks only for tags still unnamed, so a Stop during it loses none
            _name_speakers(ctx, job_id, runner, sleep)
        outcome: Outcome = "done"
        if due("draft"):
            outcome = run_job(ctx, job_id, runner, chunk_size=chunk_size, sleep=sleep, finish=False, **fb)
        with ctx.Session() as db:
            job = _locked_job(db, job_id)  # a Stop sent after the last chunk still skips acceptance
            if outcome == "cancelled" or job.status == "cancelled":
                record(db, job_id, job.stage, "info", "Stopped. Finished lines are kept; nothing was accepted.")
                _finish_job(db, job, "cancelled")
                return
            if outcome == "failed":
                record(
                    db,
                    job_id,
                    job.stage,
                    "info",
                    "The run stopped early. Finished lines are kept; nothing was accepted.",
                )
                _finish_job(db, job, "failed")
                return

        if review_runner is not None and due("review"):
            stage_outcome = run_job(
                ctx,
                job_id,
                review_runner,
                chunk_size=chunk_size,
                sleep=sleep,
                finish=False,
                stage="review",
                check=check_runner,
                **fb,
                **jb,
            )
            stopped, outcome = _settle_stage(ctx, job_id, stage_outcome, outcome)
            if stopped:
                return

        if fluency_runner is not None and due("fluency"):
            stage_outcome = run_job(
                ctx,
                job_id,
                fluency_runner,
                chunk_size=chunk_size,
                sleep=sleep,
                finish=False,
                stage="fluency",
                **fb,
                **jb,
            )
            stopped, outcome = _settle_stage(ctx, job_id, stage_outcome, outcome)
            if stopped:
                return

        with ctx.Session() as db:
            job = _locked_job(db, job_id)  # a person's edit cannot land between reading a line and writing its hearts
            if due("autofix") and job.status != "cancelled":
                _put_hearts_back(db, job)
            db.commit()
            autofix_lines = select_autofix_lines(db, job.scope)[0] if due("autofix") else []

        if autofix_lines or continue_from == "autofix":
            stage_runner = autofix_runner or runner
            stage_outcome = run_job(
                ctx,
                job_id,
                stage_runner,
                chunk_size=chunk_size,
                sleep=sleep,
                finish=False,
                stage="autofix",
                **fb,
            )
            with ctx.Session() as db:
                job = _locked_job(db, job_id)
                if stage_outcome == "cancelled" or job.status == "cancelled":
                    record(db, job_id, job.stage, "info", "Stopped. Finished lines are kept; nothing was accepted.")
                    _finish_job(db, job, "cancelled")
                    return

                selected = job.summary["autofix"]["selected"]
                fixed = (
                    db.query(func.count(AiResponse.id))
                    .filter(AiResponse.job_id == job_id, AiResponse.stage == "autofix", AiResponse.action == "fixed")
                    .scalar()
                    or 0
                )
                kept = (
                    db.query(func.count(AiResponse.id))
                    .filter(AiResponse.job_id == job_id, AiResponse.stage == "autofix", AiResponse.action == "flagged")
                    .scalar()
                    or 0
                )
                clean = (
                    db.query(func.count(Line.id))
                    .join(AiResponse, AiResponse.line_id == Line.id)
                    .filter(
                        AiResponse.job_id == job_id,
                        AiResponse.stage == "autofix",
                        AiResponse.action == "fixed",
                        Line.qc_status == "clean",
                    )
                    .scalar()
                    or 0
                )
                job.summary = {
                    **job.summary,
                    "autofix": {"selected": selected, "fixed": fixed, "clean": clean, "kept": kept},
                }

                if stage_outcome == "failed":
                    record(db, job_id, "autofix", "info", "Auto-fix stopped early. Finished repairs are kept.")
                    _finish_pipeline(
                        db,
                        job,
                        "failed",
                        require_reviewed=review_runner is not None,
                        require_polished=fluency_runner is not None,
                    )
                    return

                lines_word = "1 line" if selected == 1 else f"{selected} lines"
                message = f"Auto-fix: {lines_word}, {fixed} repaired ({clean} now clean), {kept} kept as they were"
                if (untouched := selected - fixed - kept) > 0:  # a chunk failed, or a line changed meanwhile
                    message += f", {untouched} left untouched"
                record(db, job_id, "autofix", "info", message)
                if stage_outcome == "done_with_errors":
                    outcome = "done_with_errors"
                db.commit()

        with ctx.Session() as db:
            options = db.get(Job, job_id).options
        if options.get("routes") and due("route_review"):
            from app.translation.route_stage import run_route_stage, tell_switched_off  # it imports this module

            if not options.get("route_review"):
                tell_switched_off(ctx, job_id)
            elif review_runner is not None:  # else no route is in scope: the start was not refused
                stage_outcome = run_route_stage(ctx, job_id, review_runner, sleep=sleep, judge=judge_runner, **fb)
                stopped, outcome = _settle_stage(ctx, job_id, stage_outcome, outcome)
                if stopped:
                    return

        with ctx.Session() as db:
            needs_rereview = due("rereview") and (
                continue_from == "rereview"  # stopped on its last call, only its counts may be left
                or _repaired(db, job_id)
                or bool(unread_route_lines(db, db.get(Job, job_id)))
            )

        if review_runner is not None and needs_rereview:
            rereview_outcome = run_job(
                ctx,
                job_id,
                review_runner,
                chunk_size=chunk_size,
                sleep=sleep,
                finish=False,
                stage="review",
                repairs_only=True,
                check=check_runner,
                **fb,
                **jb,
            )
            stopped, outcome = _settle_stage(ctx, job_id, rereview_outcome, outcome)
            if stopped:
                return

        if escalate_runner is not None:  # last: nothing re-reviews or re-polishes what it answered
            finished, outcome = _run_escalate(
                ctx,
                job_id,
                escalate_runner,
                chunk_size,
                sleep,
                outcome,
                require_reviewed=review_runner is not None,
                require_polished=fluency_runner is not None,
                **fb,
                **jb,
            )
            if finished:
                return

        with ctx.Session() as db:
            job = _locked_job(db, job_id)
            if job.status == "cancelled":
                record(db, job_id, job.stage, "info", "Stopped. Finished lines are kept; nothing was accepted.")
                _finish_job(db, job, "cancelled")
                return
            if outcome == "done" and job.log:  # failures from before the run was continued, not tried again
                outcome = "done_with_errors"
            _finish_pipeline(
                db,
                job,
                outcome,
                require_reviewed=review_runner is not None,
                require_polished=fluency_runner is not None,
            )

