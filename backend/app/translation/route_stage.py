"""Route review: one session reads a route in story order, in place of Review, Re-review and Escalate for its lines.

A route's worker plans sessions from the lines still to check, asks about 90 rows a message, saves each answer as it
comes back, and ends a session with the lines still in doubt. What it cannot read stays as it is, so the later stages
take it: the log says how many lines and why, and `job.log` stays empty, because nothing is lost.
"""

import time
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from functools import partial
from graphlib import TopologicalSorter
from itertools import batched
from threading import Semaphore
from typing import Any, NamedTuple

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core import proc as procs
from app.db.models import AiResponse, Job, Line, Project, ScriptFile
from app.engines.kirikiri.ks_parser import ParserConfig
from app.projects import ProjectContext, parser_config
from app.queries import line_id_in
from app.routes import read_before, reading_order
from app.semantic_macros import with_semantic_rules
from app.translation import pipeline
from app.translation.agy_runner import AgyRunner
from app.translation.codex_runner import CodexRunner
from app.translation.escalate import select_escalate_lines
from app.translation.events import record
from app.translation.quota import QuotaGate
from app.translation.route_agy_session import AgyRouteSession
from app.translation.route_api_session import ApiRouteSession
from app.translation.route_judge import ask_about_wordings
from app.translation.route_prompt import (
    CODEX_TOKENS,
    MESSAGE_ROWS,
    Message,
    Row,
    SameText,
    Scripts,
    closing_text,
    instructions_text,
    message_text,
    parse_answer,
    parse_closing,
    plan_sessions,
    story_text,
    tokens,
    worth_it,
)
from app.translation.route_rows import START_TOKENS, Loaded, Place, earlier_problem, load_rows, part, start_of, why_stopped
from app.translation.route_select import answered_in_run, guarded_route_lines, route_line_ids, select_route_lines
from app.translation.route_session import Conversation, RouteSession, RunSessions, SessionStale, StartFailed
from app.translation.runners import ChunkRequest, Reply, Runner, RunnerError, RunnerResult
from app.translation.semantic_policy import PolicyStamp, capture_policy, policy_matches

STAGE = "route_review"
AGAIN_NOTE = "Read-through, second look. Earlier problem:"
UNREAD = "not read with the route"  # not who reads it instead: the run may halt, and Escalate can be off


class _Lost(Exception):
    """A message got no answer. `ends_route`: no later one will get one either."""

    def __init__(self, why: str, *, ends_route: bool):
        super().__init__(why)
        self.ends_route = ends_route


class _Span(NamedTuple):
    """A planned message by its place, because its texts are read again right before it goes out."""

    script: int
    first: int
    end: int
    ids: tuple[int, ...]  # the lines it asks about


class _Asked(NamedTuple):
    """A message as it goes out, with all that saving its answer needs."""

    request: ChunkRequest
    lines: list[Line]  # the lines asked about, holding the texts as sent
    sources: dict[int, str]
    config: ParserConfig
    policies: dict[int, PolicyStamp]
    label: str  # for the log
    where: dict[str, Any]


class _Plan(NamedTuple):
    """One session before it is opened."""

    spans: list[_Span]
    ids: list[int]  # the lines it asks about
    start: str
    other: int  # the tokens it reads besides its lines

    @property
    def is_worth_it(self) -> bool:
        return worth_it(len(self.ids), self.other)


@dataclass(frozen=True)
class _Stage:
    ctx: ProjectContext
    run: pipeline._Run
    saved: RunSessions
    guard: bool
    skip: frozenset[int]  # the scripts the run leaves out of its sessions
    routes: list[dict]
    line_ids: frozenset[int]  # every line of the routes, whatever its status
    left: frozenset[int]  # the lines to check


def _open_session(runner: Runner, start: str, saved: RunSessions) -> Conversation:
    if isinstance(runner, CodexRunner):
        return RouteSession(runner, start, saved)
    return AgyRouteSession(runner, start) if isinstance(runner, AgyRunner) else ApiRouteSession(runner, start)


def _lines(count: int) -> str:
    return "1 line" if count == 1 else f"{count} lines"


def _asked_ids(rows: Iterable[Row]) -> tuple[int, ...]:
    return tuple(row.id for row in rows if row.ask and not row.out)


class _Reader:
    """Reads one route. Used by one thread, with a database session of its own."""

    def __init__(self, stage: _Stage, route: dict, db: Session):
        self.stage, self.route, self.db, self.run = stage, route, db, stage.run
        self.name = route["name"]
        self.job = db.get(Job, stage.run.job_id)
        self.project = db.get(Project, stage.ctx.slug)
        self.files = self._files(route)
        ids = {i for (i,) in db.query(Line.id).filter(Line.file_id.in_([f for f, _ in self.files]))}
        self.left = set(stage.left & ids)  # still to ask
        self.read = set(answered_in_run(db, self.job, stage.line_ids & ids, "review"))  # also before a Stop
        self.chosen = frozenset(self.left | self.read)  # fixed: a refused message must not make a script look half done
        self.at = Place(0, 0)  # what stands before it is dealt with: a new session gets it as story
        self.same = SameText()  # over all sessions of the route
        self.told: set[str] = set()  # the routes read before this one that have no English to show

    def _files(self, route: dict) -> list[tuple[int, str]]:
        return [(file_id, self.run.paths[file_id]) for file_id in route["scripts"] if file_id in self.run.paths]

    # --- the log ---

    def _log(self, text: str, ids: Iterable[int] = ()) -> None:
        record(self.db, self.run.job_id, STAGE, "info", f"{self.name}: {text}", line_ids=sorted(ids))

    def _drop(self, ids: Iterable[int], text: str) -> None:
        """These lines are not asked (again) in this run."""
        if gone := self.left.intersection(ids):
            self.left -= gone
            self._log(f"{_lines(len(gone))} {text}", gone)

    def _unread(self, ids: Iterable[int], why: str) -> None:
        self._drop(ids, f"{UNREAD}: {why}")

    # --- what the database holds now ---

    def _go_on(self) -> None:
        if not pipeline._proceed(self.db, self.job, self.run):
            raise pipeline._Stopped()

    def _load(self, first: int, last: int) -> Loaded:
        """The route's scripts `first` to `last` as they are now. A line that can no longer be asked is dropped."""
        self.db.expire_all()  # a person may have edited lines, characters or settings since
        statuses = ("drafted", "accepted") if self.job.options.get("review_accepted") else ("drafted",)
        askable = self.db.query(Line.id).filter(
            line_id_in(self.left, "route_left_ids"), Line.status.in_(statuses), Line.translation.is_not(None))
        self._drop(self.left.difference(i for (i,) in askable), "not asked: changed by hand since the run chose them")
        files = self.files[first:last + 1]
        loaded = load_rows(self.db, self.project, files, ask=self.left, guard=self.stage.guard, skip=self.stage.skip)
        self._unread(loaded.broken, "the source no longer parses with the parser settings")
        self._unread((row.id for _, rows in loaded.scripts for row in rows if row.out),
                     "kept out of the session by the content guard")
        self.db.commit()
        return loaded

    def _read_first(self) -> Scripts:
        """The scripts of every route read before this one, in story order."""
        story: Scripts = []
        for route in read_before(self.stage.routes, self.name):
            scripts = load_rows(
                self.db, self.project, self._files(route), guard=self.stage.guard, skip=self.stage.skip).scripts
            if any(row.english and not row.out for _, rows in scripts for row in rows):
                story += scripts
            elif route["name"] not in self.told:
                self.told.add(route["name"])
                self._log(f"{route['name']} has no English to show, so it is left out of the story")
        return story

    def _doubts(self) -> list[Line]:
        """The lines this run read that Escalate would take now and no closing message answered, in story order."""
        if not self.read:
            return []
        lines, _ = select_escalate_lines(self.db, self.job.scope or {}, self.job.options or {})
        settled = answered_in_run(self.db, self.job, frozenset(self.read), "escalate")
        order = {file_id: at for at, (file_id, _) in enumerate(self.files)}
        return sorted((line for line in lines if line.id in self.read - settled),
                      key=lambda line: (order[line.file_id], line.ordinal))

    # --- the route ---

    def read_route(self) -> None:
        if self.left and self.read:
            self._take_up()
        while self.left:
            self._go_on()
            scripts = self._load(0, len(self.files) - 1).scripts
            if self.left:
                self._next_session(scripts)
        self._go_on()
        if doubts := self._doubts():
            self._log(f"{_lines(len(doubts))} read but still in doubt: no closing answer",
                      [line.id for line in doubts])
            self.db.commit()

    def _take_up(self) -> None:
        """Where a run that was stopped goes on: after the last line it read before the first one left, and with the
        texts it has given to lines, so none of them goes to another line now."""
        scripts = self._load(0, len(self.files) - 1).scripts
        answers = self.db.query(AiResponse.line_id).filter(
            AiResponse.job_id == self.job.id, AiResponse.stage.in_(("review", "escalate")),
            AiResponse.action == "rewrote")
        rewrote = {line_id for (line_id,) in answers}
        for row in (row for _, rows in scripts for row in rows if row.id in rewrote and row.english):
            self.same.clash(row.id, row.english, row.source)
        for script, (_, rows) in enumerate(scripts):
            for at, row in enumerate(rows):
                if row.id in self.left:
                    return
                if row.id in self.read:
                    self.at = Place(script, at + 1)

    def _next_session(self, scripts: Scripts) -> None:
        """Opens a session for the first part of what is left, or leaves that part unread."""
        rest = part(scripts[self.at.script:], self.at, Place(len(scripts), 0))
        parts, joined = plan_sessions(rest), plan_sessions(rest, with_leftover=True)
        read_first = self._read_first()
        plan = self._plan(scripts, parts[0], read_first)
        is_worth_it = plan.is_worth_it
        if len(joined) == 1 < len(parts):
            worth = [is_worth_it, *(self._plan(scripts, messages, read_first).is_worth_it for messages in parts[1:])]
            if not all(worth):  # one would be left unread, or pay a start for a few lines
                plan = self._plan(scripts, joined[0], read_first)
                is_worth_it = any(worth) or plan.is_worth_it
        self.at = Place(plan.spans[0].script, plan.spans[0].first)
        if is_worth_it or self._has_whole_script(scripts, plan.ids):
            start_tokens = tokens(plan.start) + self._own_tokens()
            self._log(f"a session for {_lines(len(plan.ids))} to check, start ~{start_tokens:,} tokens")
            self.db.commit()
            self._session(plan.start, plan.spans)
        else:
            self._unread(plan.ids, f"too few for a session, which would read ~{plan.other:,} tokens besides them")
            self.at = Place(plan.spans[-1].script, plan.spans[-1].end)
            self.db.commit()

    def _own_tokens(self) -> int:
        return CODEX_TOKENS if isinstance(self.run.runner, CodexRunner) else 0

    def _has_whole_script(self, scripts: Scripts, ids: Iterable[int]) -> bool:
        """Whether one of these lines is in a script this run checks as a whole, not only a few lines of: at least half
        of it. A copy of a repeated scene has no English until the run ends, so it does not count."""
        asked = set(ids)
        for _, rows in scripts:
            shown = [row.id for row in rows if row.english and not row.out]
            if not asked.isdisjoint(shown) and 2 * len(self.chosen.intersection(shown)) >= len(shown):
                return True
        return False

    def _plan(self, scripts: Scripts, messages: list[Message], read_first: Scripts) -> _Plan:
        """A session of these messages, planned from where the route stands now."""
        position = {name: at for at, (name, _) in enumerate(scripts)}
        spans = []
        for message in messages:
            script = position[message.script]
            first = message.first_row - 1 + (self.at.row if script == self.at.script else 0)  # planned from `self.at`
            spans.append(_Span(script, first, first + len(message.rows), _asked_ids(message.rows)))
        story = [*read_first, *part(scripts, Place(0, 0), Place(spans[0].script, spans[0].first))]
        start = start_of(self.db, self.project, self.stage.line_ids, story, guard=self.stage.guard)
        ids = [line_id for span in spans for line_id in span.ids]
        unasked = [message._replace(rows=[row for row in message.rows if not row.ask]) for message in messages]
        other = self._own_tokens() + sum(map(tokens, (start, self._instructions(), *map(message_text, unasked))))
        return _Plan(spans, ids, start, other)

    def _session(self, start: str, spans: list[_Span]) -> None:
        session = _open_session(self.run.runner, start, self.stage.saved)
        has_answer = False
        try:
            for number, span in enumerate(spans, 1):
                title = f"message {number} of {len(spans)}"
                try:
                    is_sent = self._exchange(session, span.ids, partial(self._message, span, title, not has_answer),
                                             self._save_review)
                    has_answer = has_answer or is_sent
                except _Lost as lost:
                    self._unread(self.left if lost.ends_route else span.ids, str(lost))
                    self.db.commit()
                    if lost.ends_route:
                        break
                    is_sent = True  # its rows are not told again: they were refused
                if is_sent:
                    self.at = Place(span.script, span.end)
            if has_answer:
                self._close(session)
        except SessionStale as stale:
            if self.left:
                self._log(f"{stale}, so the rest needs a new one")
                self.db.commit()
        except Exception:
            self.db.rollback()  # before `close` starts a process: a person's edit would wait for the write lock
            raise
        finally:
            session.close()

    def _close(self, session: Conversation) -> None:
        for ids in batched([line.id for line in self._doubts()], MESSAGE_ROWS):
            try:
                self._exchange(session, ids, partial(self._closing, ids), self._save_closing)
            except _Lost as lost:
                self._log(f"the closing message for {_lines(len(ids))} got no answer: {lost}", ids)
                self.db.commit()
                if lost.ends_route:
                    return

    # --- one message ---

    def _instructions(self) -> str:
        texts = instructions_text(self.project.chars_per_line, self.project.lines_per_box)
        return with_semantic_rules(texts, parser_config(self.project))

    def _asked(self, request: ChunkRequest, lines: list[Line], rows: Iterable[Row], label: str, **where: Any) -> _Asked:
        return _Asked(request, lines, {row.id: row.source for row in rows}, parser_config(self.project),
                      {line.id: capture_policy(self.project, line) for line in lines}, label, where)

    def _message(self, span: _Span, title: str, is_first: bool) -> _Asked:
        loaded = self._load(self.at.script, span.script)
        path, script = loaded.scripts[-1]
        rows = script[span.first:span.end]
        between = part(loaded.scripts, self.at, Place(span.script, span.first))
        text = message_text(Message(path, span.first + 1, rows, story_text(between, START_TOKENS)))
        ids = _asked_ids(rows)
        shown = [loaded.lines[row.id].ordinal for row in rows]
        request = ChunkRequest(self._instructions() if is_first else "", text, ids, parse=parse_answer)
        return self._asked(request, [loaded.lines[i] for i in ids], rows,
                           f"{title} sent: {path}, lines {shown[0]} to {shown[-1]}",
                           file=path, first_ordinal=shown[0], last_ordinal=shown[-1])

    def _closing(self, ids: tuple[int, ...]) -> _Asked:
        self.db.expire_all()
        doubts = [line for line in self._doubts() if line.id in ids]
        files = [(file_id, path) for file_id, path in self.files if file_id in {line.file_id for line in doubts}]
        loaded = load_rows(self.db, self.project, files, guard=self.stage.guard, skip=self.stage.skip)
        rows = {row.id: row for _, script in loaded.scripts for row in script if not row.out}
        lines = [line for line in doubts if line.id in rows]
        text = closing_text([(rows[line.id], why_stopped(line, guard=self.stage.guard)) for line in lines],
                            self.project.chars_per_line, self.project.lines_per_box)
        request = ChunkRequest("", text, tuple(line.id for line in lines), parse=parse_closing)
        label = f"closing message sent: {_lines(len(lines))}"
        return self._asked(request, lines, rows.values(), label, files=len(files))

    def _exchange(
        self, session: Conversation, ids: tuple[int, ...], build: Callable[[], _Asked],
        save: Callable[[pipeline._Run, _Asked, RunnerResult], None],
    ) -> bool:
        """One message and its answer; False when nothing was left to ask. It is built again for each try: a wait can
        take hours, and a person may edit its lines meanwhile."""
        db, job = self.db, self.job
        db.execute(update(Job).where(Job.id == job.id).values(chunks_total=Job.chunks_total + 1))
        db.refresh(job)
        run = replace(self.run, chunk_index=job.chunks_total)
        db.commit()
        asked: _Asked | None = None

        def call() -> RunnerResult:
            nonlocal asked
            self._go_on()
            session.check_idle()
            is_first, asked = asked is None, build()
            if not asked.lines:
                return RunnerResult({}, None, None, None, run.runner.model)
            if is_first:
                sent = asked.request.estimated_prompt_tokens
                record(db, job.id, STAGE, "chunk_sent",
                       f"{self.name}: {asked.label}, {run.runner.name} ({run.runner.model}), ~{sent:,} tokens",
                       data={**asked.where, "model": run.runner.model, "chunks_total": job.chunks_total},
                       chunk_index=run.chunk_index)
            db.commit()  # no lock and no open transaction while the model works
            return pipeline._call_once(db, run, job, asked.request, session, False)

        try:
            result = self._ask(run, ids, call)
        except (_Lost, SessionStale):
            self._count_message()
            db.commit()
            raise
        self._count_message()  # first: it takes SQLite's write lock, so no edit lands between the checks and the commit
        db.refresh(job)
        if asked.lines:
            pipeline._record_reply(db, run, result)
            save(run, asked, result)
        db.commit()
        return bool(asked.lines)

    def _count_message(self) -> None:
        self.db.execute(update(Job).where(Job.id == self.job.id).values(chunks_done=Job.chunks_done + 1))

    def _ask(self, run: pipeline._Run, ids: tuple[int, ...], call: Callable[[], RunnerResult]) -> RunnerResult:
        """`call()` under the run's quota gate, once more when it fails. Raises `_Lost` when there is no answer."""
        out_of_quota = f"{run.runner.name} is out of quota"
        is_last = False
        while True:
            try:
                result = pipeline._with_quota(
                    self.db, run, self.job, run.runner, run.fallback, ChunkRequest("", "", ids), call)
            except RunnerError as e:
                if e.reason == "quota":
                    raise _Lost(out_of_quota, ends_route=True) from e
                is_start = isinstance(e, StartFailed)
                what, is_refused = ("the start", e.is_refused) if is_start else ("the message", e.reason == "blocked")
                if is_refused:
                    raise _Lost(f"{what} was refused ({e})", ends_route=is_start) from e
                if is_last:
                    raise _Lost(f"{what} failed twice ({e})", ends_route=True) from e
                is_last = True
                record(self.db, run.job_id, STAGE, "retry", f"{self.name}: no answer ({e}). Sending it once more",
                       data={"attempt": 1, "wait": 0, "reason": str(e), "detail": e.detail},
                       chunk_index=run.chunk_index)
                self.db.commit()
                continue
            if result is None:  # the project's setting: use the fallback, which has not read the route
                raise _Lost(out_of_quota, ends_route=True)
            return result

    # --- one answer ---

    def _usable(self, asked: _Asked, result: RunnerResult) -> dict[int, Reply]:
        """The replies to save: none when the line's placeholders mean something else by now, and a flag in place of a
        text that belongs to another line."""
        def checked(line_id: int, reply: Reply) -> Reply:
            if reply.extra.get("action") != "rewrite":
                return reply
            other = self.same.clash(line_id, reply.text, asked.sources[line_id])
            if other is None:
                return reply
            note = (f"Read-through: new English not used, it is the same as that of #{other}, whose Japanese says "
                    f"something else: {reply.text}")
            return Reply("", note, {"action": "flag"})

        return {line_id: checked(line_id, reply) for line_id, reply in result.replies.items()
                if policy_matches(self.db, line_id, asked.policies[line_id])}

    def _save_review(self, run: pipeline._Run, asked: _Asked, result: RunnerResult) -> None:
        replies = self._usable(asked, result)
        pipeline._save_review(self.db, run, self.job, asked.lines, asked.config, [replace(result, replies=replies)])
        self._unread(asked.policies.keys() - replies.keys(), "the settings changed while the message was out")
        answered = answered_in_run(self.db, self.job, frozenset(replies), "review")
        self._drop(replies.keys() - answered, "changed by hand while the message was out, so its answer was not used")
        self.left -= answered
        self.read |= answered

    def _save_closing(self, run: pipeline._Run, asked: _Asked, result: RunnerResult) -> None:
        """The session gives no reasons here, and a reply without one would be saved as a flag."""
        problems = {line.id: earlier_problem(line) for line in asked.lines}
        replies = {
            line_id: replace(reply, note=reply.note or f"{AGAIN_NOTE} {problems[line_id]}")
            for line_id, reply in self._usable(asked, result).items()
        }
        pipeline._save_escalate(self.db, run, self.job, asked.lines, asked.config, [replace(result, replies=replies)])


def _work(stage: _Stage, route: dict) -> None:
    with procs.owned_by((stage.ctx.slug, stage.run.job_id)):  # a Stop kills the calls of this thread
        try:
            with stage.ctx.Session() as db:
                _Reader(stage, route, db).read_route()
        except pipeline._Stopped:
            return
        except Exception:
            stage.run.crashed.set()  # the job fails, so the other routes stop
            raise


def _read_routes(stage: _Stage) -> None:
    """Every route once those it reads first are done, as many side by side as the runner takes."""
    routes = {route["name"]: route for route in stage.routes}
    order = TopologicalSorter({name: route["before"] for name, route in routes.items()})
    order.prepare()
    with ThreadPoolExecutor(stage.run.runner.max_concurrency) as pool:
        going: dict[Future[None], str] = {}
        while order.is_active():
            going |= {pool.submit(_work, stage, routes[name]): name for name in order.get_ready()}
            for future in wait(going, return_when=FIRST_COMPLETED).done:
                future.result()  # re-raises a worker's error
                order.done(going.pop(future))


def _begin(
    ctx: ProjectContext, job_id: int, runner: Runner, sleep: Callable[[float], None], saved: RunSessions
) -> tuple[_Stage, int]:
    with ctx.Session() as db:
        # Conditional, so a Pause or Stop sent before the worker started is kept.
        db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running"))
        db.commit()
        job = db.get(Job, job_id)
        paths = dict(db.query(ScriptFile.id, ScriptFile.relative_path).all())
        routes = (job.options or {}).get("routes") or []
        line_ids = route_line_ids(db, job)
        lines, skipped = select_route_lines(db, job)
        read = answered_in_run(db, job, line_ids, "review")  # those still in doubt only wait for a closing message
        lines = [line for line in lines if line.id not in read]
        continued = pipeline._continued(db, job, STAGE)
        skipped = 0 if continued else skipped  # told when the stage first started
        # not `continued`: a stage without a line to read leaves only its key in the summary
        guarded = frozenset() if STAGE in job.summary else guarded_route_lines(db, job)
        if guarded:
            stay, them = ("stays", "it") if len(guarded) == 1 else ("stay", "them")
            why = "of the content guard" if job.options.get("route_guard", True) else "Include explicit scripts is off"
            record(db, job_id, STAGE, "info", f"{_lines(len(guarded))} of the routes {stay} out of the session because "
                   f"{why}: Review and Escalate take {them} as usual", line_ids=sorted(guarded))
        if lines or skipped:
            files = {line.file_id for line in lines}
            count = sum(not files.isdisjoint(route["scripts"]) for route in routes)
            what = f"{_lines(len(lines))} in {'1 route' if count == 1 else f'{count} routes'}"
            pipeline._prepare_pipeline_stage(db, job, STAGE, lines, skipped, MESSAGE_ROWS, paths,
                                             f"Read-through: {what if lines else 'no line to read'}", STAGE,
                                             chunks=[], continued=continued)
            order = [path for path in reading_order(routes, paths) if path in job.summary["stage_files"]]
            job.summary = {**job.summary, "stage_order": order}  # for the Files list, as `_longest_first` does
            db.commit()
        else:
            job.summary = {**job.summary, STAGE: {"selected": len(continued.answered) if continued else 0}}
            db.commit()
        run = pipeline._Run(
            job_id, STAGE, runner, job.chunks_total or 0, paths, pipeline._PauseLog(job_id, STAGE), sleep,
            pipeline._build_review_request, first_look=line_ids,
            start_ai_id=job.summary.get("stage_starts", {}).get(STAGE, 0),
        )
        # `route_guard` says which lines the stage has. What goes out obeys the runner's guard too: it may be on by now.
        guard = bool((job.options or {}).get("route_guard", True)) or getattr(runner, "_guard", False)
        left = frozenset(line.id for line in lines)
        skip = frozenset((job.options or {}).get("route_skip") or [])
        return _Stage(ctx, run, saved, guard, skip, routes, line_ids, left), len(job.log)


def run_route_stage(
    ctx: ProjectContext,
    job_id: int,
    runner: Runner,
    *,
    sleep: Callable[[float], None] = time.sleep,
    fallback: Runner | None = None,
    fallback_gate: Semaphore | None = None,
    judge: Runner | None = None,
    quota: QuotaGate | None = None,
) -> pipeline.Outcome:
    """Reads the run's routes, then asks the Judge about the glossary entries that still stop lines. The caller settles
    the outcome as it does for Review. The fallback is never asked: it only tells the quota gate that a run may go on
    without this runner."""
    saved = RunSessions()
    try:
        stage, logged = _begin(ctx, job_id, runner, sleep, saved)
        run = replace(pipeline._carry_fallback(stage.run, runner, fallback, fallback_gate),
                      quota=quota or pipeline._quota_gate(ctx))
        _read_routes(replace(stage, run=run))
    finally:
        saved.close()  # after the workers: it does not wait for a call that is still out
    if judge is not None:
        ask_about_wordings(ctx, replace(run, judge=judge), stage.line_ids)
    return pipeline._end_stage(ctx, run, STAGE, logged)


def tell_switched_off(ctx: ProjectContext, job_id: int) -> None:
    """In place of the stage, in a run continued with the switch turned off: logs the lines it would have read."""
    with ctx.Session() as db:
        job = db.get(Job, job_id)
        lines, _ = select_route_lines(db, job)
        ids = frozenset(line.id for line in lines)
        if unread := ids - answered_in_run(db, job, ids, "review"):
            record(db, job_id, STAGE, "info", f"{_lines(len(unread))} {UNREAD}: Read-through was turned off",
                   line_ids=sorted(unread))
            db.commit()
