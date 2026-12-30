"""A route's Codex conversation: one session that opens with the start and gets every message."""
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agy_usage import UsageGroup, UsageLimit
from app.core import proc
from app.core.codex import NO_CODEX
from app.core.config import RunnerConfig
from app.translation import route_session
from app.translation.codex_runner import BASE_ENDING, CODEX_INSTRUCTIONS, CodexRunner
from app.translation.route_session import RunSessions, RouteSession, SessionStale, StartFailed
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
    """Answers by script: each call takes the next entry of `script[kind]`, else the default. A session opened with a
    start (a "base") is B1, B2..., and a resumed one keeps its id."""
    state = SimpleNamespace(calls=[], script={}, now=0.0, opened={"base": 0}, killed=[])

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
def saved(deleted):
    opened = RunSessions(delete=lambda base: deleted.append(base.session))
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


def test_it_looks_like_its_runner(codex, saved):
    runner = make(codex)
    session = RouteSession(runner, START, saved)
    for name in ("name", "author", "model", "max_concurrency", "chunk_size"):
        assert getattr(session, name) == getattr(runner, name)


def test_every_message_goes_on_in_the_session_that_holds_the_start(codex, saved):
    codex.script["resume"] = [{"reply": '{"2": "Hello"}'}]
    session = RouteSession(make(codex), START, saved)
    results = [session.translate(r) for r in (ask("ONE", system="SYS"), ask("TWO"), ask("THREE"))]
    assert kinds(codex) == ["base", "resume", "resume", "resume"]  # a kept fork would be billed for the start again
    assert [c.text for c in codex.calls] == [START + BASE_ENDING, "SYS\n\nONE", "TWO", "THREE"]
    assert [c.argv[-2:] for c in codex.calls[1:]] == [["B1", "-"]] * 3
    assert not any("--ephemeral" in c.argv for c in codex.calls)
    assert {i: r.text for i, r in results[0].replies.items()} == {1: "kept", 2: "Hello"}
    assert results[0].model == "gpt-6.2-sol"


def test_no_change_is_an_answer(codex, saved):
    request = ChunkRequest(system="", user="ROWS", line_ids=(1,), parse=lambda reply, ids: json.loads(reply))
    assert RouteSession(make(codex), START, saved).translate(request).replies == {}


@pytest.mark.parametrize("custom_agent", [True, False])
def test_every_call_names_one_instructions_file_that_is_there(codex, saved, custom_agent):
    session = RouteSession(make(codex, custom_agent=custom_agent), START, saved)
    for _ in range(3):
        session.translate(ask())
    assert len({c.file for c in codex.calls}) == 1 and codex.calls[0].file.is_absolute()
    assert [c.instructions for c in codex.calls] == [CODEX_INSTRUCTIONS] * 4


def test_each_call_counts_its_own_tokens_and_the_first_one_the_start_too(codex, saved):
    codex.script["resume"] = [{"total": 100}, {"total": 150}, {"total": 230}]
    session = RouteSession(make(codex), START, saved)
    results = [session.translate(ask()) for _ in range(3)]
    assert [r.tokens_in for r in results] == [10 + 90, 50, 80]
    assert [(r.tokens_out, r.tokens_cached) for r in results] == [(100, 100), (50, 50), (80, 80)]


def test_two_routes_with_the_same_start_have_a_session_each(codex, saved):
    runner = make(codex)
    for _ in range(2):
        RouteSession(runner, START, saved).translate(ask())
    assert kinds(codex) == ["base", "resume", "base", "resume"]
    assert [c.argv[-2] for c in codex.calls if c.kind == "resume"] == ["B1", "B2"]


def test_a_session_idle_for_too_long_is_stale_and_calls_nothing(codex, saved):
    codex.script["resume"] = [{"seconds": 10 * MIN}]
    session = RouteSession(make(codex), START, saved)
    session.translate(ask())
    codex.now += 24 * MIN  # counted from the end of the last call
    session.translate(ask())
    codex.now += 26 * MIN
    with pytest.raises(SessionStale) as info:
        session.translate(ask())
    assert kinds(codex) == ["base", "resume", "resume"] and not isinstance(info.value, RunnerError)


def test_a_start_that_waited_too_long_for_its_first_message_is_sent_again(codex, saved, deleted):
    """Nothing was read in the session yet, so its route has no reason to plan a new one."""
    codex.script["resume"] = [dict(QUOTA), dict(QUOTA)]
    session = RouteSession(make(codex), START, saved)
    for minutes in (0, 24):  # a call out of quota never read the start, so it does not keep it fresh
        codex.now += minutes * MIN
        with pytest.raises(RunnerError):
            session.translate(ask())
    codex.now += 2 * MIN
    session.check_idle()
    assert session.translate(ask()).tokens_in == 100
    session.translate(ask())
    assert kinds(codex) == ["base", "resume", "resume", "base", "resume", "resume"]
    assert [c.argv[-2] for c in codex.calls if c.kind == "resume"] == ["B1", "B1", "B2", "B2"]
    session.close()
    assert sorted(deleted) == ["B1", "B2"]


def test_a_call_out_of_quota_does_not_keep_the_session_fresh(codex, saved):
    codex.script["resume"] = [{}, dict(QUOTA)]
    session = RouteSession(make(codex), START, saved)
    session.translate(ask())
    codex.now += 24 * MIN
    with pytest.raises(RunnerError):
        session.translate(ask())  # refused: it never read what Codex holds in its cache
    codex.now += 2 * MIN
    with pytest.raises(SessionStale):
        session.translate(ask())


def test_the_idle_check_can_be_asked_before_a_message_is_written(codex, saved):
    session = RouteSession(make(codex), START, saved)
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
def test_a_failed_message_gives_the_error_of_a_plain_call(codex, saved, step, reason):
    codex.script = {"plain": [dict(step)], "resume": [dict(step), {}, {}, dict(step)]}
    errors = []
    session = RouteSession(make(codex), START, saved)
    for translate in (make(codex).translate, session.translate):
        with pytest.raises(RunnerError) as info:
            translate(ask())
        errors.append((info.value.reason, str(info.value)))
    session.translate(ask()), session.translate(ask())
    with pytest.raises(RunnerError) as info:
        session.translate(ask())
    errors.append((info.value.reason, str(info.value)))
    assert errors[0][0] == reason and len(set(errors)) == 1
    assert kinds(codex) == ["plain", "base", "resume", "resume", "resume", "resume"]


@pytest.mark.parametrize("step, reason", [v for k, v in FAILURES.items() if k != "unusable reply"],
                         ids=[k for k in FAILURES if k != "unusable reply"])
def test_a_start_that_fails_says_why_and_is_tried_again(codex, saved, deleted, step, reason):
    codex.script["base"] = [dict(step)]
    session = RouteSession(make(codex), START, saved)
    with pytest.raises(RunnerError) as info:
        session.translate(ask())
    assert info.value.reason == reason and kinds(codex) == ["base"]
    session.translate(ask())
    assert kinds(codex) == ["base", "base", "resume"]
    saved.close()
    assert sorted(deleted) == [f"B{i + 1}" for i in range(codex.opened["base"])]  # the failed one too


def test_a_quota_hit_carries_its_reset(codex, saved):
    from datetime import UTC, datetime, timedelta

    limit = UsageLimit(name="Five-hour", remaining_percent=0, resets_at=datetime.now(UTC) + timedelta(hours=2))
    codex.script["resume"] = [dict(QUOTA)]
    session = RouteSession(make(codex, usage=lambda path: [UsageGroup(name="Codex", limits=[limit])]), START, saved)
    with pytest.raises(RunnerError) as info:
        session.translate(ask())
    assert 7190 <= info.value.reset_s <= 7200


@pytest.mark.parametrize("start, text", [(START, "オナニー"), ("オナニー", "ROWS")])
def test_the_guard_keeps_explicit_text_from_codex(codex, saved, start, text):
    with pytest.raises(RunnerError) as info:
        RouteSession(make(codex, guard=True), start, saved).translate(ask(text))
    assert info.value.reason == "blocked" and info.value.guarded and codex.calls == []
    assert RouteSession(make(codex), start, saved).translate(ask(text)).replies  # with the guard off it goes out


def test_a_guarded_message_leaves_the_session_open(codex, saved):
    session = RouteSession(make(codex, guard=True), START, saved)
    session.translate(ask())
    with pytest.raises(RunnerError):
        session.translate(ask("オナニー"))
    session.translate(ask())
    assert kinds(codex) == ["base", "resume", "resume"]


def test_no_codex_path_is_an_error(codex, saved):
    with pytest.raises(RunnerError, match=NO_CODEX):
        RouteSession(make(codex, path=None), START, saved).translate(ask())


def test_after_a_failed_first_message_the_next_one_does_not_pay_for_a_new_start(codex, saved, deleted):
    codex.script["resume"] = [{"code": 1, "stderr": "boom"}, {"total": 110}]
    session = RouteSession(make(codex), START, saved)
    with pytest.raises(RunnerError):
        session.translate(ask())
    assert session.translate(ask()).tokens_in == 110  # the start's tokens too: no answer carried them yet
    session.translate(ask())
    assert kinds(codex) == ["base", "resume", "resume", "resume"]
    assert {c.argv[-2] for c in codex.calls[1:]} == {"B1"}
    session.close()
    assert deleted == ["B1"]


def test_after_a_failed_message_the_next_one_goes_on_in_the_same_session(codex, saved):
    codex.script["resume"] = [{}, {"code": 1}, {"reply": "Sure.", "total": 130}, {"total": 180}]
    session = RouteSession(make(codex), START, saved)
    session.translate(ask())
    for _ in range(2):
        with pytest.raises(RunnerError):
            session.translate(ask())
    assert session.translate(ask()).tokens_in == 80  # since the last answer that counted, the unusable one included
    assert [c.argv[-2] for c in codex.calls][1:] == ["B1"] * 4


def test_closing_deletes_every_session_also_after_an_error(codex, saved, deleted):
    codex.script["resume"] = [{}, {}, {"code": 1}]
    runner = make(codex)
    one, two = RouteSession(runner, START, saved), RouteSession(runner, "ANOTHER START", saved)
    one.translate(ask()), two.translate(ask())
    with pytest.raises(RunnerError):
        one.translate(ask())
    one.close()
    assert deleted == ["B1"]
    folder = codex.calls[0].file.parent
    assert folder.is_dir()
    saved.close(), saved.close()
    assert sorted(deleted) == ["B1", "B2"] and not folder.exists()


def test_the_server_exit_closes_what_is_still_open(codex, monkeypatch):
    hooks, deleted = [], []
    # not the shared module: the temporary folder registers a hook of its own there
    monkeypatch.setattr(route_session, "atexit", SimpleNamespace(register=hooks.append, unregister=hooks.remove))
    saved = RunSessions(delete=lambda base: deleted.append(base.session))
    RouteSession(make(codex), START, saved).translate(ask())
    monkeypatch.setattr(proc, "kill_live", lambda: deleted.append("the running Codex is killed"))
    [at_exit] = hooks
    at_exit()
    assert deleted[0] == "the running Codex is killed"  # first, or a session it still writes would be deleted under it
    assert deleted[1:] == ["B1"] and hooks == []


def test_nothing_is_sent_after_closing(codex, saved):
    opened, new = [RouteSession(make(codex), START, saved) for _ in range(2)]
    opened.translate(ask())
    saved.close()
    for session in (opened, new):
        with pytest.raises(RunnerError, match="closed"):
            session.translate(ask())
    assert kinds(codex) == ["base", "resume"]


def test_closing_does_not_wait_for_a_call_that_is_out_and_its_session_is_deleted_too(codex, saved, deleted):
    codex.script["base"] = [{"during": saved.close}]  # a lock held around the call would hang here
    with pytest.raises(RunnerError, match="closed"):
        RouteSession(make(codex), START, saved).translate(ask())
    assert kinds(codex) == ["base"] and deleted == ["B1"]


@pytest.mark.parametrize("step, is_refused", [({"code": 1, "stderr": "boom"}, False),
                                              ({"reply": "I can't help with that."}, True)])
def test_a_failed_start_says_that_it_was_the_start(codex, saved, step, is_refused):
    codex.script["base"] = [step]
    with pytest.raises(StartFailed) as info:
        RouteSession(make(codex), START, saved).translate(ask())
    assert info.value.is_refused == is_refused and info.value.reason == ("blocked" if is_refused else "failed")


def test_a_start_the_guard_refuses_is_told_from_a_message_it_refuses(codex, saved):
    runner = make(codex, guard=True)
    with pytest.raises(StartFailed) as start:
        RouteSession(runner, "オナニー", saved).translate(ask())
    with pytest.raises(RunnerError) as message:
        RouteSession(runner, START, saved).translate(ask("オナニー"))
    assert start.value.is_refused and start.value.guarded and not isinstance(message.value, StartFailed)
