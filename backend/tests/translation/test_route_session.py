"""A route's Codex conversation: a base with the shared start, one fork per route, all further messages in it."""
import json
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from app.agy_usage import UsageGroup, UsageLimit
from app.core import proc
from app.core.codex import NO_CODEX
from app.core.config import RunnerConfig
from app.translation import route_session
from app.translation.codex_runner import BASE_ENDING, CODEX_INSTRUCTIONS, CodexRunner
from app.translation.route_session import RouteBases, RouteSession, SessionStale, StartFailed
from app.translation.runners import ChunkRequest, Reply, RunnerError

START = "RULES, GUIDE, STORY SO FAR"
MIN = 60
QUOTA = {"code": 1, "stderr": "You've hit your usage limit."}


def kind(argv):
    return argv[2] if argv[2] in ("fork", "resume") else "plain" if "--ephemeral" in argv else "base"


def named_file(argv):
    return Path(next(a for a in argv if a.startswith("model_instructions_file=")).partition("=")[2])


@pytest.fixture
def codex(monkeypatch):
    """Answers by script: each call takes the next entry of `script[kind]`, else the default. A base is session B1,
    B2..., a fork F1, F2..., and a resumed session keeps its id."""
    state = SimpleNamespace(calls=[], script={}, now=0.0, opened={"base": 0, "fork": 0}, killed=[])

    class Fake:
        pid = 4343

        def __init__(self, argv, **_):
            self.argv, self.kind, self.returncode = argv, kind(argv), None
            queue = state.script.get(self.kind)
            self.step = {"reply": "OK" if self.kind == "base" else "{}", "total": 90 if self.kind == "base" else 100,
                         "code": 0, "stderr": "", "seconds": 0, **(queue.pop(0) if queue else {})}

        def communicate(self, input=None, timeout=None):
            if input is None:  # the reaping of a killed process
                return "", ""
            file = named_file(self.argv) if self.kind != "plain" else None
            state.calls.append(SimpleNamespace(kind=self.kind, argv=self.argv, text=input, file=file,
                                               instructions=file and file.read_text(encoding="utf-8")))
            state.now += self.step["seconds"]
            if self.step.get("during"):
                self.step["during"]()
            self.returncode = self.step["code"]
            if self.step.get("error"):
                raise self.step["error"]
            if self.step["reply"] is not None and not self.returncode:
                Path(self.argv[self.argv.index("-o") + 1]).write_text(self.step["reply"], encoding="utf-8")
            events = [{"type": "thread.started", "thread_id": self.session()}]
            if not self.returncode:
                usage = {k: self.step["total"] for k in ("input_tokens", "cached_input_tokens", "output_tokens")}
                events.append({"type": "turn.completed", "usage": usage})
            return "\n".join(json.dumps(e) for e in events), self.step["stderr"]

        def session(self):
            if self.kind == "resume":
                return self.argv[-2]
            state.opened[self.kind] = state.opened.get(self.kind, 0) + 1
            return f"{self.kind[0].upper()}{state.opened[self.kind]}"

        def poll(self):
            return self.returncode

    monkeypatch.setattr(subprocess, "Popen", Fake)
    monkeypatch.setattr(proc, "kill_tree", state.killed.append)
    return state


@pytest.fixture
def deleted():
    return []


@pytest.fixture
def bases(deleted):
    opened = RouteBases(delete=lambda base: deleted.append(base.session))
    yield opened
    opened.close()


def make(codex, path="codex", **kw):
    config = RunnerConfig(name="cx", type="codex", model="gpt-6.2-sol", timeout_s=600, max_concurrency=3, chunk_size=7)
    return CodexRunner(config, path, clock=lambda: codex.now, **{"usage": lambda path: [], **kw})


def parse(reply, ids):
    if not reply.startswith("{"):
        raise RunnerError("no usable answer")
    return {i: Reply(json.loads(reply).get(str(i), "kept"), "why") for i in ids}


def ask(text="ROWS", system=""):
    return ChunkRequest(system=system, user=text, line_ids=(1, 2), parse=parse)


def kinds(codex):
    return [c.kind for c in codex.calls]


def test_it_looks_like_its_runner(codex, bases):
    runner = make(codex)
    session = RouteSession(runner, START, bases)
    for name in ("name", "author", "model", "max_concurrency", "chunk_size"):
        assert getattr(session, name) == getattr(runner, name)


def test_the_first_message_forks_and_the_next_ones_go_on_in_that_fork(codex, bases):
    codex.script["fork"] = [{"reply": '{"2": "Hello"}'}]
    session = RouteSession(make(codex), START, bases)
    results = [session.translate(r) for r in (ask("ONE", system="SYS"), ask("TWO"), ask("THREE"))]
    assert kinds(codex) == ["base", "fork", "resume", "resume"]
    assert [c.text for c in codex.calls] == [START + BASE_ENDING, "SYS\n\nONE", "TWO", "THREE"]
    assert [c.argv[-2:] for c in codex.calls[1:]] == [["B1", "-"], ["F1", "-"], ["F1", "-"]]
    assert not any("--ephemeral" in c.argv for c in codex.calls)
    assert {i: r.text for i, r in results[0].replies.items()} == {1: "kept", 2: "Hello"}
    assert results[0].model == "gpt-6.2-sol"


def test_no_change_is_an_answer(codex, bases):
    request = ChunkRequest(system="", user="ROWS", line_ids=(1,), parse=lambda reply, ids: json.loads(reply))
    assert RouteSession(make(codex), START, bases).translate(request).replies == {}


@pytest.mark.parametrize("custom_agent", [True, False])
def test_every_call_names_one_instructions_file_that_is_there(codex, bases, custom_agent):
    session = RouteSession(make(codex, custom_agent=custom_agent), START, bases)
    for _ in range(3):
        session.translate(ask())
    assert len({c.file for c in codex.calls}) == 1 and codex.calls[0].file.is_absolute()
    assert [c.instructions for c in codex.calls] == [CODEX_INSTRUCTIONS] * 4


def test_each_call_counts_its_own_tokens_and_the_first_one_the_base_too(codex, bases):
    codex.script |= {"fork": [{"total": 100}, {"total": 120}], "resume": [{"total": 150}, {"total": 230}]}
    runner = make(codex)
    first, second = RouteSession(runner, START, bases), RouteSession(runner, START, bases)
    results = [first.translate(ask()) for _ in range(3)]
    assert [r.tokens_in for r in results] == [10 + 90, 50, 80]
    assert [(r.tokens_out, r.tokens_cached) for r in results] == [(100, 100), (50, 50), (80, 80)]
    assert second.translate(ask()).tokens_in == 30  # the base is counted once


def test_the_same_start_shares_one_base_and_another_start_opens_its_own(codex, bases):
    runner = make(codex)
    for start in (START, START, "ANOTHER START"):
        RouteSession(runner, start, bases).translate(ask())
    assert kinds(codex) == ["base", "fork", "fork", "base", "fork"]
    assert [c.argv[-2] for c in codex.calls if c.kind == "fork"] == ["B1", "B1", "B2"]


def test_a_session_idle_for_too_long_is_stale_and_calls_nothing(codex, bases):
    codex.script["fork"] = [{"seconds": 10 * MIN}]
    session = RouteSession(make(codex), START, bases)
    session.translate(ask())
    codex.now += 24 * MIN  # counted from the end of the last call
    session.translate(ask())
    codex.now += 26 * MIN
    with pytest.raises(SessionStale) as info:
        session.translate(ask())
    assert kinds(codex) == ["base", "fork", "resume"] and not isinstance(info.value, RunnerError)


def test_a_base_idle_for_too_long_is_opened_again(codex, bases):
    runner = make(codex)
    for minutes in (0, 24, 24):  # idle since a fork last read it, not since it was opened
        codex.now += minutes * MIN
        RouteSession(runner, START, bases).translate(ask())
    assert kinds(codex) == ["base", "fork", "fork", "fork"]
    codex.now += 26 * MIN
    RouteSession(runner, START, bases).translate(ask())
    assert kinds(codex)[4:] == ["base", "fork"] and codex.calls[-1].argv[-2] == "B2"


def test_a_call_out_of_quota_does_not_keep_the_session_fresh(codex, bases):
    codex.script["resume"] = [dict(QUOTA)]
    session = RouteSession(make(codex), START, bases)
    session.translate(ask())
    codex.now += 24 * MIN
    with pytest.raises(RunnerError):
        session.translate(ask())  # refused: it never read what Codex holds in its cache
    codex.now += 2 * MIN
    with pytest.raises(SessionStale):
        session.translate(ask())


def test_a_fork_out_of_quota_does_not_keep_the_base_fresh(codex, bases):
    codex.script["fork"] = [{}, dict(QUOTA)]
    runner = make(codex)
    RouteSession(runner, START, bases).translate(ask())
    session = RouteSession(runner, START, bases)
    codex.now += 24 * MIN
    with pytest.raises(RunnerError):
        session.translate(ask())
    codex.now += 2 * MIN
    session.translate(ask())
    assert kinds(codex) == ["base", "fork", "fork", "base", "fork"]


def test_the_idle_check_can_be_asked_before_a_message_is_written(codex, bases):
    session = RouteSession(make(codex), START, bases)
    codex.now += 60 * MIN
    session.check_idle()  # nothing was said yet, so nothing can be stale
    session.translate(ask())
    session.check_idle()
    codex.now += 26 * MIN
    with pytest.raises(SessionStale):
        session.check_idle()


FAILURES = {
    "quota": (QUOTA, "quota"),
    "refusal": ({"reply": "I can't help with that."}, "blocked"),
    "timeout": ({"error": subprocess.TimeoutExpired("codex", 1)}, "timeout"),
    "slow failure": ({"code": 1, "stderr": "boom", "seconds": 600}, "timeout"),
    "failure": ({"code": 1, "stderr": "boom"}, "failed"),
    "empty reply": ({"reply": " "}, "failed"),
    "unusable reply": ({"reply": "Sure, here you go."}, "failed"),
}


@pytest.mark.parametrize("step, reason", FAILURES.values(), ids=FAILURES)
def test_a_failed_message_gives_the_error_of_a_plain_call(codex, bases, step, reason):
    codex.script = {"plain": [dict(step)], "fork": [dict(step)], "resume": [{}, dict(step)]}
    errors = []
    session = RouteSession(make(codex), START, bases)
    for translate in (make(codex).translate, session.translate):
        with pytest.raises(RunnerError) as info:
            translate(ask())
        errors.append((info.value.reason, str(info.value)))
    session.translate(ask()), session.translate(ask())
    with pytest.raises(RunnerError) as info:
        session.translate(ask())
    errors.append((info.value.reason, str(info.value)))
    assert errors[0][0] == reason and len(set(errors)) == 1
    assert kinds(codex) == ["plain", "base", "fork", "fork", "resume", "resume"]


@pytest.mark.parametrize("step, reason", [v for k, v in FAILURES.items() if k != "unusable reply"],
                         ids=[k for k in FAILURES if k != "unusable reply"])
def test_a_base_that_cannot_be_opened_says_why_and_is_tried_again(codex, bases, deleted, step, reason):
    codex.script["base"] = [dict(step)]
    session = RouteSession(make(codex), START, bases)
    with pytest.raises(RunnerError) as info:
        session.translate(ask())
    assert info.value.reason == reason and kinds(codex) == ["base"]
    session.translate(ask())
    assert kinds(codex) == ["base", "base", "fork"]
    bases.close()
    assert sorted(deleted) == [f"B{i + 1}" for i in range(codex.opened["base"])] + ["F1"]  # the failed one too


def test_a_quota_hit_carries_its_reset(codex, bases):
    from datetime import UTC, datetime, timedelta

    limit = UsageLimit(name="Five-hour", remaining_percent=0, resets_at=datetime.now(UTC) + timedelta(hours=2))
    codex.script["fork"] = [dict(QUOTA)]
    session = RouteSession(make(codex, usage=lambda path: [UsageGroup(name="Codex", limits=[limit])]), START, bases)
    with pytest.raises(RunnerError) as info:
        session.translate(ask())
    assert 7190 <= info.value.reset_s <= 7200


@pytest.mark.parametrize("start, text", [(START, "オナニー"), ("オナニー", "ROWS")])
def test_the_guard_keeps_explicit_text_from_codex(codex, bases, start, text):
    with pytest.raises(RunnerError) as info:
        RouteSession(make(codex, guard=True), start, bases).translate(ask(text))
    assert info.value.reason == "blocked" and info.value.guarded and codex.calls == []
    assert RouteSession(make(codex), start, bases).translate(ask(text)).replies  # with the guard off it goes out


def test_a_guarded_message_leaves_the_session_open(codex, bases):
    session = RouteSession(make(codex, guard=True), START, bases)
    session.translate(ask())
    with pytest.raises(RunnerError):
        session.translate(ask("オナニー"))
    session.translate(ask())
    assert kinds(codex) == ["base", "fork", "resume"]


def test_no_codex_path_is_an_error(codex, bases):
    with pytest.raises(RunnerError, match=NO_CODEX):
        RouteSession(make(codex, path=None), START, bases).translate(ask())


def test_after_a_failed_first_message_the_next_one_forks_again_and_still_carries_the_base(codex, bases, deleted):
    codex.script["fork"] = [{"code": 1, "stderr": "boom"}, {"total": 110}]
    session = RouteSession(make(codex), START, bases)
    with pytest.raises(RunnerError):
        session.translate(ask())
    assert session.translate(ask()).tokens_in == 110
    session.translate(ask())
    assert kinds(codex) == ["base", "fork", "fork", "resume"] and codex.calls[-1].argv[-2] == "F2"
    session.close()
    assert sorted(deleted) == ["F1", "F2"]


def test_after_a_failed_message_the_next_one_goes_on_in_the_same_session(codex, bases):
    codex.script["resume"] = [{"code": 1}, {"reply": "Sure.", "total": 130}, {"total": 180}]
    session = RouteSession(make(codex), START, bases)
    session.translate(ask())
    for _ in range(2):
        with pytest.raises(RunnerError):
            session.translate(ask())
    assert session.translate(ask()).tokens_in == 80  # since the last answer that counted, the unusable one included
    assert [c.argv[-2] for c in codex.calls][1:] == ["B1", "F1", "F1", "F1"]


def test_closing_deletes_every_session_also_after_an_error(codex, bases, deleted):
    codex.script["resume"] = [{"code": 1}]
    runner = make(codex)
    one, two = RouteSession(runner, START, bases), RouteSession(runner, "ANOTHER START", bases)
    one.translate(ask()), two.translate(ask())
    with pytest.raises(RunnerError):
        one.translate(ask())
    one.close()
    assert deleted == ["F1"]  # the base may still serve another route
    folder = codex.calls[0].file.parent
    assert folder.is_dir()
    bases.close(), bases.close()
    assert sorted(deleted) == ["B1", "B2", "F1", "F2"] and not folder.exists()


def test_the_server_exit_closes_what_is_still_open(codex, monkeypatch):
    hooks, deleted = [], []
    # not the shared module: the temporary folder registers a hook of its own there
    monkeypatch.setattr(route_session, "atexit", SimpleNamespace(register=hooks.append, unregister=hooks.remove))
    bases = RouteBases(delete=lambda base: deleted.append(base.session))
    RouteSession(make(codex), START, bases).translate(ask())
    monkeypatch.setattr(proc, "kill_live", lambda: deleted.append("the running Codex is killed"))
    [at_exit] = hooks
    at_exit()
    assert deleted[0] == "the running Codex is killed"  # first, or a session it still writes would be deleted under it
    assert sorted(deleted[1:]) == ["B1", "F1"] and hooks == []


def test_nothing_is_opened_after_closing(codex, bases):
    bases.close()
    with pytest.raises(RunnerError, match="closed"):
        bases.open(make(codex), START)
    assert codex.calls == []


def test_closing_does_not_wait_for_a_call_that_is_out_and_its_session_is_deleted_too(codex, bases, deleted):
    codex.script["base"] = [{"during": bases.close}]  # a lock held around the call would hang here
    bases.open(make(codex), START)
    assert kinds(codex) == ["base"] and deleted == ["B1"]


@pytest.fixture
def waiting(monkeypatch):
    """Set once a second caller waits for a base that is being opened."""
    seen = Event()

    class Watched(Future):
        def result(self, timeout=None):
            seen.set()
            return super().result(timeout)

    monkeypatch.setattr(route_session, "Future", Watched)
    return seen


def test_a_second_route_waits_for_the_base_that_is_being_opened(codex, bases, waiting):
    codex.script["base"] = [{"during": lambda: waiting.wait(5)}]
    runner = make(codex)
    with ThreadPoolExecutor(2) as pool:
        one, two = [pool.submit(bases.open, runner, START) for _ in range(2)]
        assert one.result(5).session == two.result(5).session == "B1"
    assert kinds(codex) == ["base"]


def test_an_error_while_opening_reaches_every_caller(codex, bases, waiting):
    codex.script["base"] = [{**QUOTA, "during": lambda: waiting.wait(5)}]
    runner = make(codex)
    with ThreadPoolExecutor(2) as pool:
        errors = [f.exception(5) for f in [pool.submit(bases.open, runner, START) for _ in range(2)]]
    assert [e.reason for e in errors] == ["quota", "quota"] and kinds(codex) == ["base"]
    assert bases.open(runner, START).session == "B2"


@pytest.mark.parametrize("step, is_refused", [({"code": 1, "stderr": "boom"}, False),
                                              ({"reply": "I can't help with that."}, True)])
def test_a_failed_start_has_its_reason_only_for_the_caller_that_made_the_call(codex, bases, waiting, step, is_refused):
    codex.script["base"] = [{**step, "during": lambda: waiting.wait(5)}]
    runner = make(codex)
    with ThreadPoolExecutor(2) as pool:
        errors = [f.exception(5) for f in [pool.submit(bases.open, runner, START) for _ in range(2)]]
    # the run counts failures by their reason, and this was one call
    assert sorted(str(e.reason) for e in errors) == sorted(["None", "blocked" if is_refused else "failed"])
    assert all(isinstance(e, StartFailed) and e.is_refused == is_refused for e in errors)
    assert str(errors[0]) == str(errors[1])


def test_a_start_the_guard_refuses_is_told_from_a_message_it_refuses(codex, bases):
    runner = make(codex, guard=True)
    with pytest.raises(StartFailed) as start:
        RouteSession(runner, "オナニー", bases).translate(ask())
    with pytest.raises(RunnerError) as message:
        RouteSession(runner, START, bases).translate(ask("オナニー"))
    assert start.value.is_refused and start.value.guarded and not isinstance(message.value, StartFailed)
