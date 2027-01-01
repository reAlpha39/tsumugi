"""For the Route review stage: a project with routes, a Codex that answers by script, and a clock only they move."""

import json
import re
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

import pytest

from app.core import proc
from app.core.config import RunnerConfig
from app.db.models import AiResponse, Job, JobEvent, Line, Project
from app.translation import route_stage
from app.translation.codex_runner import CodexRunner
from app.translation.quota import QuotaGate
from app.translation.route_session import RunSessions
from app.translation.route_stage import run_route_stage
from tests.fixtures import SAMPLE_CONFIG
from tests.repeat_helpers import add_script

MIN = 60
QUOTA = {"code": 1, "stderr": "You've hit your usage limit."}
BOOM = {"code": 1, "stderr": "boom"}
REFUSED = {"reply": "I can't help with that."}
NOTE = "He, not she."
MACROS = {"semantic_macros": {"一人称": "first_person"}}


def rewrite(text, kind="meaning"):
    return {"kind": kind, "text": text, "note": NOTE}


@pytest.fixture
def codex(monkeypatch):
    """A Codex that keeps every line but those in `changes`, and in a closing message those in `closing`. Each call
    takes the next step of its kind from `steps`. `saved` holds the sessions in Codex's folder: none may be left at the
    end."""
    state = SimpleNamespace(calls=[], changes={}, closing={}, steps={"base": [], "message": [], "closing": []},
                            saved=set(), now=0.0, lock=Lock(), made=0)

    class Fake:
        pid = 4343

        def __init__(self, argv, **_):
            self.argv, self.returncode = argv, None

        def communicate(self, input=None, timeout=None):
            if input is None:  # the reaping of a killed process
                return "", ""
            how = "resume" if self.argv[2] == "resume" else "base"
            kind = "base" if how == "base" else "closing" if "The route is done." in input else "message"
            ids = [int(i) for i in re.findall(r"^\[{1,2}(\d+), ", input, re.M)]
            with state.lock:
                step = state.steps[kind].pop(0) if state.steps[kind] else {}
                state.made += how != "resume"
                session = self.argv[-2] if how == "resume" else f"S{state.made}"
                state.saved.add(session)
                call = SimpleNamespace(kind=kind, how=how, session=session, text=input, ids=ids)
                state.calls.append(call)
                state.now += step.get("seconds", 0)
            if step.get("during"):
                step["during"](call)
            self.returncode = step.get("code", 0)
            reply = step.get("reply") or {"base": lambda: "OK", "message": lambda: self.answer(ids),
                                          "closing": lambda: self.settle(ids)}[kind]()
            events = [{"type": "thread.started", "thread_id": session}]
            if not self.returncode:
                Path(self.argv[self.argv.index("-o") + 1]).write_text(reply, encoding="utf-8")
                usage = {"input_tokens": 100, "cached_input_tokens": 90, "output_tokens": 5}
                events.append({"type": "turn.completed", "usage": usage})
            return "\n".join(json.dumps(e) for e in events), step.get("stderr", "")

        def answer(self, ids):
            return json.dumps({str(i): state.changes[i] for i in ids if i in state.changes})

        def settle(self, ids):
            return json.dumps({str(i): state.closing.get(i, "keep") for i in ids if state.closing.get(i, "keep")})

        def poll(self):
            return self.returncode

    monkeypatch.setattr(subprocess, "Popen", Fake)
    monkeypatch.setattr(proc, "kill_tree", lambda p: None)
    monkeypatch.setattr(route_stage, "RunSessions",
                        lambda: RunSessions(delete=lambda session: state.saved.remove(session.session)))
    yield state
    assert state.saved == set()


class World:
    """One project with routes, and a run of the stage on a clock that only the fake sleep and Codex move."""

    def __init__(self, ctx, db, codex):
        self.ctx, self.db, self.codex = ctx, db, codex
        self.routes, self.job, self.on_sleep, self.reset_s = [], None, None, None
        self.action = "ask"
        self.scope, self.before_stage = {}, lambda job: None

    def script(self, path, count=100, *, done=0, **fields):
        """A script of `count` drafted lines, each with its own English, and `done` accepted ones after them. The ids of
        the drafted ones."""
        sources = [f"{path}の{n}行目" for n in range(count + done)]
        ids = add_script(self.db, path, sources, **{"status": "drafted", **fields})
        for n, line_id in enumerate(ids):
            line = self.db.get(Line, line_id)
            line.translation = f"{path} text {n}."
            if n >= count:
                line.status, line.flags = "accepted", []
        self.db.commit()
        return ids[:count]

    def route(self, name, *scripts, before=()):
        files = [self.db.get(Line, ids[0]).file_id for ids in scripts]
        self.routes.append({"name": name, "before": list(before), "scripts": files})

    def runner(self, workers=1, guard=True):
        config = RunnerConfig(name="cx", type="codex", model="gpt-6.2-sol", timeout_s=600, max_concurrency=workers)
        runner = CodexRunner(config, "codex", clock=lambda: self.codex.now, guard=guard, usage=lambda path: [])
        runner._reset_s = lambda: self.reset_s
        return runner

    def sleep(self, seconds):
        self.codex.now += seconds
        if self.on_sleep:
            self.on_sleep()
        assert self.codex.now < 100_000, "a wait that never ends"

    def run(self, *, workers=1, fallback=None, judge=None, **options):
        """The outcome of the stage in a new run, or in the same one after a Stop."""
        guard = options.get("route_guard", True)
        if self.job is None:
            self.job = Job(stage="draft", scope=self.scope, options={"route_guard": True, "routes": self.routes, **options})
            self.db.add(self.job)
            self.db.flush()
            self.before_stage(self.job)
        else:
            self.job.summary = {**self.job.summary, "continue_from": "route_review"}
        self.job.status = "queued"
        self.db.commit()
        clock = lambda: datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=self.codex.now)
        outcome = run_route_stage(self.ctx, self.job.id, self.runner(workers, guard), sleep=self.sleep,
                                  fallback=fallback, fallback_gate=None, judge=judge,
                                  quota=QuotaGate(self.action, 60 * MIN, clock))
        self.db.expire_all()
        return outcome

    def set(self, **values):
        """What a person does through the API while the run goes on: over another connection."""
        with self.ctx.Session() as db:
            for key, value in values.items():
                setattr(db.get(Job, self.job.id), key, value)
            db.commit()

    def edit(self, line_id, **values):
        with self.ctx.Session() as db:
            for key, value in values.items():
                setattr(db.get(Line, line_id), key, value)
            db.commit()

    def line(self, line_id):
        return self.db.get(Line, line_id)

    def answers(self, line_id):
        rows = self.db.query(AiResponse).filter_by(line_id=line_id, job_id=self.job.id).order_by(AiResponse.id)
        return [(row.stage, row.action, row.note) for row in rows]

    def events(self, kind="info"):
        return self.db.query(JobEvent).filter_by(job_id=self.job.id, kind=kind).order_by(JobEvent.id).all()

    def log(self, kind="info"):
        assert all(event.stage == "route_review" for event in self.events(kind))
        return [event.message for event in self.events(kind)]

    def asked(self, kind="message"):
        return [call.ids for call in self.codex.calls if call.kind == kind]

    def kinds(self):
        return [call.kind for call in self.codex.calls]

    def start(self, at=0):
        return [call.text for call in self.codex.calls if call.kind == "base"][at]

    def accounted(self, ids):
        """Each line was read or stands in a log event, and nothing in `job.log` ends the run as "done with errors"."""
        read = {i for (i,) in self.db.query(AiResponse.line_id).filter_by(job_id=self.job.id, stage="review")}
        told = {i for event in self.events() for i in event.line_ids}
        assert set(ids) <= read | told
        assert self.job.log == []
        return sorted(set(ids) - read)


@pytest.fixture
def world(project_ctx, db, codex):
    db.query(Project).one().parser_config = SAMPLE_CONFIG.to_dict()
    db.commit()
    return World(project_ctx, db, codex)


@pytest.fixture
def nana(world):
    """One route of one script with 270 lines: three messages of 90."""
    ids = world.script("nana_01.ks", 270)
    world.route("Nana", ids)
    return ids
