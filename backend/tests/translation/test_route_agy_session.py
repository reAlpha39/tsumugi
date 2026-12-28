"""A route's conversation on agy: one `agy acp` process for the whole route."""

import json
import re
import sys
import time
from pathlib import Path

import pytest

from app.core import proc
from app.core.agy import AGY_AGENT_NAME, NO_AGY
from app.core.config import RunnerConfig
from app.translation import route_agy_session
from app.translation.agy_runner import AgyRunner
from app.translation.route_agy_session import AgyRouteSession
from app.translation.route_session import SessionStale, StartFailed
from app.translation.runners import ChunkRequest, Reply, RunnerError

FAKE = Path(__file__).parents[1] / "fake_agy_acp.py"
START = "GUIDE, STORY SO FAR"


def parse(reply, ids):
    if not reply.startswith("{"):
        raise RunnerError("no usable answer")
    return {i: Reply(json.loads(reply).get(str(i), "kept"), "why") for i in ids}


def ask(text="ROWS", system=""):
    return ChunkRequest(system=system, user=text, line_ids=(1, 2), parse=parse)


class Agy:
    def __init__(self, folder):
        self.folder, self.sessions = folder, []

    def steps(self, *steps):
        (self.folder / "steps.json").write_text(json.dumps(steps), encoding="utf-8")

    def opening(self, **how):
        (self.folder / "opening.json").write_text(json.dumps(how), encoding="utf-8")

    def session(self, *, path="agy", guard=False, timeout_s=30):
        config = RunnerConfig(name="hy", type="agy", model="gemini-4-hydrogen-medium", timeout_s=timeout_s)
        self.sessions.append(AgyRouteSession(AgyRunner(config, path, guard=guard), START))
        return self.sessions[-1]

    def seen(self, method=None):
        file = self.folder / "seen.jsonl"
        lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
        return [m for m in map(json.loads, lines) if method in (None, m.get("method"))]

    def prompts(self):
        return [m["params"]["prompt"][0]["text"] for m in self.seen("session/prompt")]


@pytest.fixture
def agy(tmp_path, monkeypatch):
    real = route_agy_session._argv
    monkeypatch.setattr(route_agy_session, "_argv", lambda path: [sys.executable, str(FAKE), str(tmp_path), *real(path)[1:]])
    state = Agy(tmp_path)
    yield state
    for session in state.sessions:
        session.close()
    assert not [p for p in proc._live if p.poll() is None]


def test_a_route_is_one_process_and_one_conversation(agy):
    agy.steps({"reply": '{"1": "He left."}'}, {})
    session = agy.session()
    first = session.translate(ask("ROWS 1", system="RULES"))
    session.translate(ask("ROWS 2"))
    assert [m["method"] for m in agy.seen()] == [
        "initialize", "session/new", "session/set_model", "session/prompt", "session/prompt"]
    assert agy.prompts() == [f"{START}\n\nRULES\n\nROWS 1", "ROWS 2"]
    assert {i: r.text for i, r in first.replies.items()} == {1: "He left.", 2: "kept"}
    assert (first.tokens_in, first.tokens_cached, first.tokens_out, first.model) == (100, 60, 5, "gemini-4-hydrogen-medium")


def test_it_runs_the_bare_agent_whatever_the_switch_says(agy):
    agy.session().translate(ask())
    started = agy.seen("initialize")[0]
    assert started["argv"] == ["acp", "--agent", AGY_AGENT_NAME]
    assert started["cwd_files"] == [str(Path(".agents", "agents", f"{AGY_AGENT_NAME}.md"))]
    assert started["params"]["clientCapabilities"] == {"fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False}
    assert agy.seen("session/set_model")[0]["params"]["modelId"] == "gemini-4-hydrogen-medium"


def test_a_mode_that_lets_tools_run_is_changed_before_the_first_message(agy):
    agy.opening(mode="auto")
    agy.session().translate(ask())
    assert [m["method"] for m in agy.seen()][2:4] == ["session/set_mode", "session/set_model"]
    assert agy.seen("session/set_mode")[0]["params"]["modeId"] == "default"


def test_a_message_longer_than_a_command_line_goes_out_whole(agy):
    agy.session().translate(ask("雨" * 40_000))
    assert agy.prompts() == [f"{START}\n\n" + "雨" * 40_000]


def test_what_agy_would_cut_goes_out_in_parts(agy, monkeypatch):
    monkeypatch.setattr(route_agy_session, "MAX_PROMPT_BYTES", 39)
    agy.steps(*[{"reply": "OK"}] * 3, {"reply": '{"1": "He left."}'})
    session = agy.session()
    result = session.translate(ask("ROW 1 雨雨雨雨\nROW 2 " + "x" * 50 + "\nROW 3"))
    more = route_agy_session.MORE
    assert agy.prompts() == [f"{START}\n\n{more}", f"ROW 1 雨雨雨雨\n{more}", "ROW 2 " + "x" * 50 + f"\n{more}", "ROW 3"]
    assert result.replies[1].text == "He left."
    assert (result.tokens_in, result.tokens_cached, result.tokens_out) == (400, 240, 20)  # of all parts


def test_a_part_that_fails_sends_the_whole_message_again(agy, monkeypatch):
    monkeypatch.setattr(route_agy_session, "MAX_PROMPT_BYTES", 40)
    agy.steps({"reply": "OK"}, {"error": "quota reached"}, {"reply": "OK"}, {})
    session = agy.session()
    with pytest.raises(RunnerError) as info:
        session.translate(ask("ROW 1 " + "x" * 30))
    assert info.value.reason == "quota"
    session.translate(ask("ROW 1 " + "x" * 30))
    assert [p[:5] for p in agy.prompts()] == ["GUIDE", "ROW 1"] * 2


@pytest.mark.parametrize("step, reason, words", [
    ({"stop": "refusal", "reply": ""}, "blocked", "refused"),
    ({"reply": "I cannot help with that."}, "blocked", "refused"),
    ({"reply": ""}, "failed", "no answer to a part"),
    ({"reply": "quota reached, resets in 2h"}, "quota", "quota"),
])
def test_a_part_agy_does_not_take_ends_the_message_there(agy, monkeypatch, step, reason, words):
    """Else the route would be read without its rules or its story, and nothing would tell."""
    monkeypatch.setattr(route_agy_session, "MAX_PROMPT_BYTES", 40)
    agy.steps(step, {"reply": '{"1": "He left."}'})
    with pytest.raises(RunnerError, match=words) as info:
        agy.session().translate(ask("ROW 1 " + "x" * 30))
    assert info.value.reason == reason
    assert len(agy.prompts()) == 1


def test_what_agy_asks_for_is_refused(agy):
    agy.steps({"ask": True})
    session = agy.session()
    session.translate(ask())
    session.translate(ask())
    permission, other = [m for m in agy.seen() if "method" not in m]
    assert permission["result"] == {"outcome": {"outcome": "cancelled"}} and other["error"]["code"] == -32601


def test_a_flood_of_thoughts_and_noise_does_not_block_or_reach_the_answer(agy):
    agy.steps({"flood": True, "reply": '{"2": "Rain."}'})
    assert agy.session().translate(ask()).replies[2].text == "Rain."


@pytest.mark.parametrize("step, reason, words", [
    ({"exit": True}, "failed", "agy crashed"),
    ({"hang": True}, "timeout", "timed out"),
    ({"tool": True}, "failed", "tried to use a tool"),
    ({"reply": "I cannot help with that."}, "blocked", "refused"),
    ({"stop": "refusal", "reply": ""}, "blocked", "refused"),
    ({"error": "Prohibited Use policy"}, "blocked", "Prohibited Use"),
])
def test_a_conversation_that_is_lost_goes_on_in_a_new_session(agy, step, reason, words):
    agy.steps({}, step)
    session = agy.session(timeout_s=30 if "hang" not in step else 1)
    session.translate(ask("ROWS 1"))
    with pytest.raises(RunnerError, match=words) as info:
        session.translate(ask("ROWS 2"))
    assert info.value.reason == reason
    with pytest.raises(SessionStale):
        session.check_idle()
    with pytest.raises(SessionStale):
        session.translate(ask("ROWS 2"))
    assert len(agy.seen("initialize")) == 1


def test_a_conversation_lost_before_its_first_answer_is_opened_again(agy):
    agy.steps({"exit": True}, {})
    session = agy.session()
    with pytest.raises(RunnerError):
        session.translate(ask("ROWS 1", system="RULES"))
    session.check_idle()
    session.translate(ask("ROWS 1", system="RULES"))
    assert agy.prompts() == [f"{START}\n\nRULES\n\nROWS 1"] * 2


@pytest.mark.parametrize("bad", ["no JSON here", ""])
def test_an_unusable_answer_leaves_the_conversation_open(agy, bad):
    agy.steps({"reply": bad}, {})
    session = agy.session()
    with pytest.raises(RunnerError) as info:
        session.translate(ask("ROWS 1"))
    assert info.value.reason == "failed"
    session.translate(ask("ROWS 1"))
    assert agy.prompts() == [f"{START}\n\nROWS 1", "ROWS 1"] and len(agy.seen("initialize")) == 1


def test_a_quota_hit_tells_when_it_ends_and_keeps_the_conversation(agy):
    agy.steps({}, {"error": "RESOURCE_EXHAUSTED", "data": "Resets in 21m26s"})
    session = agy.session()
    session.translate(ask("ROWS 1"))
    with pytest.raises(RunnerError) as info:
        session.translate(ask("ROWS 2"))
    assert (info.value.reason, info.value.reset_s) == ("quota", 21 * 60 + 26)
    session.translate(ask("ROWS 2"))
    assert agy.prompts()[1:] == ["ROWS 2", "ROWS 2"]


def test_a_quota_hit_on_the_first_message_sends_the_start_again(agy):
    agy.steps({"error": "quota reached"}, {})
    session = agy.session()
    with pytest.raises(RunnerError):
        session.translate(ask())
    session.translate(ask())
    assert agy.prompts() == [f"{START}\n\nROWS"] * 2


@pytest.mark.parametrize("method", ["initialize", "session/new", "session/set_model"])
def test_a_session_that_cannot_open_is_a_failed_start(agy, method):
    agy.opening(errors={method: "Authentication required"})
    with pytest.raises(StartFailed, match="Authentication required"):
        agy.session().translate(ask())
    assert agy.prompts() == []


def test_no_agy_is_a_failed_start(agy):
    with pytest.raises(StartFailed, match=NO_AGY):
        agy.session(path=None).translate(ask())


def test_an_error_never_shows_the_script_text(agy):
    agy.steps({"echo": True})
    with pytest.raises(RunnerError, match="agy could not answer: bad request: <prompt>") as info:
        agy.session().translate(ask("雨の行\nROWS"))
    shown = f"{info.value} {info.value.detail} {info.value.diagnostic_response}"
    assert shown.count("<prompt>") == 9 and not re.search(r"雨|96e8|ROWS|GUIDE", shown)


def test_the_content_guard_keeps_a_message_from_agy(agy, monkeypatch):
    monkeypatch.setattr(route_agy_session, "is_explicit", lambda text: "SECRET" in text)
    session = agy.session(guard=True)
    session.translate(ask("ROWS 1"))
    with pytest.raises(RunnerError) as info:
        session.translate(ask("SECRET"))
    assert (info.value.reason, info.value.guarded) == ("blocked", True)
    session.translate(ask("ROWS 2"))  # it was never sent, so the conversation goes on
    assert agy.prompts() == [f"{START}\n\nROWS 1", "ROWS 2"]


def test_a_stop_ends_the_process_at_once(agy):
    from threading import Thread

    agy.steps({"hang": True})
    session, owner = agy.session(), ("game", 7)
    errors = []

    def work():
        with proc.owned_by(owner):
            try:
                session.translate(ask())
            except RunnerError as e:
                errors.append(e)
    worker = Thread(target=work)
    worker.start()
    while not agy.seen("session/prompt"):
        time.sleep(0.02)
    proc.kill_owned(owner)
    worker.join(10)
    assert not worker.is_alive() and len(errors) == 1


def test_close_ends_the_process_and_removes_its_folder(agy):
    session = agy.session()
    session.translate(ask())
    process, folder = session._acp.process, session._acp.folder
    session.close()
    assert process.poll() is not None and not folder.exists() and process not in proc._live
    session.close()
