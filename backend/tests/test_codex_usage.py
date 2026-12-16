import io
import json
import subprocess
import threading
from datetime import datetime, timezone

import pytest

from app import codex_usage
from app.agy_usage import UsageReadError
from app.codex_usage import parse_rate_limits, read_codex_usage
from app.core import proc

REPLY = {"rateLimitsByLimitId": {"codex": {"limitId": "codex", "limitName": None,
    "primary": {"usedPercent": 60, "windowDurationMins": 300, "resetsAt": 1798594430},
    "secondary": {"usedPercent": 12.5, "windowDurationMins": 10080, "resetsAt": 1799000000}}}}


def _limit(used, mins):
    return {"usedPercent": used, "windowDurationMins": mins, "resetsAt": 1798594430}


def test_parse_rate_limits():
    [group] = parse_rate_limits(REPLY)
    assert group.name == "Codex"
    assert [(l.name, l.remaining_percent) for l in group.limits] == [("Five-hour", 40.0), ("Weekly", 87.5)]
    assert group.limits[0].resets_at == datetime.fromtimestamp(1798594430, timezone.utc)


def test_null_window_is_left_out():
    [group] = parse_rate_limits({"rateLimitsByLimitId": {"codex": {"primary": _limit(10, 300), "secondary": None}}})
    assert [l.name for l in group.limits] == ["Five-hour"]


def test_window_names():
    [group] = parse_rate_limits({"rateLimitsByLimitId": {"codex": {"primary": _limit(0, 43200), "secondary": _limit(0, 120)}}})
    assert [l.name for l in group.limits] == ["30 days", "2 hours"]


def test_named_limit_group():
    [group] = parse_rate_limits({"rateLimitsByLimitId": {"x": {"limitName": "GPT-6", "primary": _limit(0, 300)}}})
    assert group.name == "Codex GPT-6"


def test_falls_back_to_rate_limits_when_the_map_is_missing():
    [group] = parse_rate_limits({"rateLimits": {"primary": _limit(25, 300)}})
    assert group.limits[0].remaining_percent == 75.0


def test_unreadable_reply_raises_usage_read_error():
    with pytest.raises(UsageReadError):
        parse_rate_limits({})


class FakeServer:
    pid = 77

    def __init__(self, stdout):
        self.stdin, self.stdout, self.returncode = io.StringIO(), stdout, None

    def communicate(self, timeout=None):
        return "", ""

    def poll(self):
        return self.returncode


@pytest.fixture
def server(monkeypatch):
    state = {"stdout": io.StringIO(""), "launched": [], "killed": []}

    def popen(argv, **kwargs):
        state["launched"].append(argv)
        state["fake"] = FakeServer(state["stdout"])
        return state["fake"]

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(proc, "kill_tree", state["killed"].append)
    monkeypatch.setattr(codex_usage, "resolve_codex", lambda path: path)
    return state


def _lines(*objs):
    return io.StringIO("".join(json.dumps(o) + "\n" for o in objs))


def test_usage_skips_notifications(server):
    server["stdout"] = _lines({"id": 1, "result": {}}, {"method": "remoteControl/status/changed", "params": {}},
                              {"id": 2, "result": REPLY})
    [group] = read_codex_usage("codex")
    assert group.name == "Codex" and server["killed"]


def test_usage_sends_initialize_initialized_and_read(server):
    server["stdout"] = _lines({"id": 1, "result": {}}, {"id": 2, "result": REPLY})
    read_codex_usage("codex")
    sent = [json.loads(line) for line in server["fake"].stdin.getvalue().splitlines()]
    assert [m.get("method") for m in sent] == ["initialize", "initialized", "account/rateLimits/read"]
    assert sent[0]["id"] == 1 and sent[0]["params"]["clientInfo"]["name"] == "tsumugi"
    assert sent[2]["id"] == 2 and "id" not in sent[1]
    assert server["launched"] == [["codex", "app-server"]]


def test_usage_error_reply_raises(server):
    server["stdout"] = _lines({"id": 2, "error": {"message": "not logged in"}})
    with pytest.raises(UsageReadError, match="^Codex returned no usage: not logged in$"):
        read_codex_usage("codex")


class Silent:
    """A stdout that never yields a line until released."""

    def __init__(self):
        self.release = threading.Event()

    def __iter__(self):
        return self

    def __next__(self):
        self.release.wait(5)
        raise StopIteration


def test_usage_kills_a_silent_server(server, monkeypatch):
    monkeypatch.setattr(codex_usage, "READ_TIMEOUT_S", 0.2)
    silent = Silent()
    server["stdout"] = silent
    with pytest.raises(UsageReadError, match="timed out"):
        read_codex_usage("codex")
    silent.release.set()
    assert server["killed"]


def test_unset_path_is_an_error():
    with pytest.raises(UsageReadError):
        read_codex_usage("")


def test_usage_error_reply_without_a_message_keeps_the_plain_text(server):
    server["stdout"] = _lines({"id": 2, "error": {"code": -32603}})
    with pytest.raises(UsageReadError, match="^Codex returned no usage$"):
        read_codex_usage("codex")
