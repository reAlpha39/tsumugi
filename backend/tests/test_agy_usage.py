import json
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Event

import pytest
from pydantic import ValidationError

from app.agy_usage import AgyUsageService, UsageLimit, UsageReadError, parse_usage, read_usage

STAMP = "2026-11-14T01:00:00Z"
NOW = datetime(2026, 11, 13, tzinfo=timezone.utc)
SAMPLE = "\n".join([
    "Gemini Models\tWeekly Limit Remaining\t3%\t2026-11-13T23:44:01Z",
    "Gemini Models\tFive Hour Limit Remaining\t1%\t2026-11-13T04:53:34Z",
    "Claude and GPT models\tWeekly Limit Remaining\t100%\t2026-11-20T03:59:57Z",
    "Claude and GPT models\tFive Hour Limit Remaining\t100%\t2026-11-13T08:59:57Z",
    "Gemini 4 Argon\tGemini 4 Argon Weekly Limit\t81%\t2026-11-14T03:25:19Z",
])


GEMINI_OFF = "You have hit your weekly limit, the 5-hour limit does not currently apply."
# AGY 1.5.29 `-p /usage --output-format json`, trimmed.
JSON_SAMPLE = json.dumps({"status": "SUCCESS", "response": "ignored when command data is present", "command": {
    "name": "usage", "data": {"description": "Within each group ...", "groups": [
        {"name": "Gemini Models", "buckets": [
            {"id": "gemini-weekly", "name": "Weekly Limit Remaining", "window": "weekly",
             "remaining_fraction": 0, "reset_time": "2026-12-12T22:40:49Z"},
            {"id": "gemini-5h", "name": "Five Hour Limit Remaining", "window": "5h",
             "description": GEMINI_OFF, "disabled": True, "remaining_fraction": 1}]},
        {"name": "Claude and GPT models", "buckets": [
            {"id": "3p-weekly", "name": "Weekly Limit Remaining", "remaining_fraction": 0.1275},
            {"id": "3p-5h", "name": "Five Hour Limit Remaining", "remaining_fraction": 1}]}]}}})


def bucket_json(*buckets, group="Group"):
    return json.dumps({"command": {"data": {"groups": [{"name": group, "buckets": list(buckets)}]}}})


def test_json_groups_buckets_percent_reset_and_disabled():
    groups = parse_usage(JSON_SAMPLE)
    assert [g.name for g in groups] == ["Gemini Models", "Claude and GPT models"]
    weekly, five = groups[0].limits
    assert (weekly.name, weekly.remaining_percent, weekly.disabled) == ("Weekly Limit Remaining", 0, False)
    assert weekly.resets_at == datetime(2026, 12, 12, 22, 40, 49, tzinfo=timezone.utc)
    assert (five.remaining_percent, five.disabled, five.resets_at, five.description) == (None, True, None, GEMINI_OFF)
    assert [x.remaining_percent for x in groups[1].limits] == [12.75, 100]


def test_json_odd_fields_keep_the_row_with_blanks():
    groups = parse_usage(bucket_json(
        {"name": "Bad fraction", "remaining_fraction": "most", "reset_time": "tomorrow"},
        {"name": "Over one", "remaining_fraction": 1.5, "reset_time": "2026-12-12T22:40:49"},
        {"name": "Not a bool", "disabled": "yes", "remaining_fraction": 0.5, "description": 7},
        {"id": "only-id", "remaining_fraction": 0.25},
        {"remaining_fraction": 0.5}, "not a bucket"))
    limits = groups[0].limits
    assert [x.name for x in limits] == ["Bad fraction", "Over one", "Not a bool", "only-id"]
    assert [x.remaining_percent for x in limits] == [None, None, 50, 25]
    assert all(x.resets_at is None and not x.disabled and x.description is None for x in limits)


def test_json_unknown_group_shapes_are_skipped_but_some_row_is_required():
    good = {"name": "Group", "buckets": [{"name": "Limit", "remaining_fraction": 1}]}
    data = {"command": {"data": {"groups": ["odd", {"buckets": "odd"}, {"buckets": [{"name": "Unnamed group"}]}, good]}}}
    assert [g.name for g in parse_usage(json.dumps(data))] == ["Other", "Group"]
    for empty in [{"command": {"data": {"groups": []}}}, {"command": {"data": {"groups": [{"name": "G", "buckets": []}]}}},
                  {"status": "SUCCESS"}, [], "text"]:
        with pytest.raises(UsageReadError):
            parse_usage(json.dumps(empty))


def test_json_without_command_data_falls_back_to_its_text_response():
    assert parse_usage(json.dumps({"status": "SUCCESS", "response": SAMPLE})) == parse_usage(SAMPLE)


def one(group="Other", percent="12.5%"):
    return parse_usage(f"{group}\tNew limit\t{percent}\t{STAMP}")


def test_parse_groups_preserves_returned_order_and_unknown_names():
    groups = parse_usage(SAMPLE + f"\nUnknown family\tOdd limit\t12.5%\t{STAMP}")
    assert [g.name for g in groups] == ["Gemini Models", "Claude and GPT models", "Gemini 4 Argon", "Unknown family"]
    assert [[x.remaining_percent for x in g.limits] for g in groups] == [[3, 1], [100, 100], [81], [12.5]]
    assert groups[-1].limits[0].name == "Odd limit"
    assert groups[0].limits[0].resets_at == datetime(2026, 11, 13, 23, 44, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_blank_lines_and_line_endings(newline):
    assert parse_usage(newline + SAMPLE.replace("\n", newline + newline) + newline) == parse_usage(SAMPLE)


@pytest.mark.parametrize("percent,want", [("0%", 0), ("100%", 100), ("12.75%", 12.75)])
def test_percentage_boundaries(percent, want):
    assert one(percent=percent)[0].limits[0].remaining_percent == want


@pytest.mark.parametrize("bad", ["", " \n\r\n", "group\tlimit", f"group\t\t5%\t{STAMP}",
    f"\tlimit\t5%\t{STAMP}", f"group\tlimit\t5%\t{STAMP}\textra",
    *[f"group\tlimit\t{x}\t{STAMP}" for x in ["NaN%", "inf%", "-inf%", "-1%", "101%", "five%", "50", "50%%"]],
    *[f"group\tlimit\t5%\t{x}" for x in ["tomorrow", "2026-11-13T01:00:00"]],
])
def test_unreadable_output_fails_whole_read(bad):
    with pytest.raises(UsageReadError):
        parse_usage(bad)
    with pytest.raises(UsageReadError):
        parse_usage(SAMPLE + "\n" + (bad if bad.strip() else "bad row"))


def test_empty_reset_means_no_reset_time():
    # AGY 1.5.28 leaves the reset blank on a limit that is still full.
    groups = parse_usage(SAMPLE + "\nClaude and GPT models\tFive Hour Limit Remaining\t100%\t\n")
    assert groups[1].limits[-1].resets_at is None


def test_disabled_limit_has_no_percent():
    # AGY 1.5.29 prints "disabled" for the Gemini five-hour limit once the weekly one is spent.
    groups = parse_usage(SAMPLE + "\nGemini Models\tFive Hour Limit Remaining\tdisabled\t\n")
    assert groups[0].limits[-1].remaining_percent is None
    assert groups[0].limits[-1].disabled
    assert groups[0].limits[-1].resets_at is None


@pytest.mark.parametrize("percent", [-1, 101, float("nan"), float("inf")])
def test_model_rejects_invalid_percent(percent):
    with pytest.raises(ValidationError):
        UsageLimit(name="limit", remaining_percent=percent, resets_at=NOW)


def test_model_rejects_naive_reset_time():
    with pytest.raises(ValidationError):
        UsageLimit(name="limit", remaining_percent=50, resets_at=datetime(2026, 11, 13))


def test_cache_boundary_force_and_snapshot_replacement():
    tick = [0.0]
    rows = iter([parse_usage(SAMPLE), one("Gemini Models"), one("Third")])
    service = AgyUsageService(lambda path: next(rows), clock=lambda: tick[0], now=lambda: NOW)
    first = service.get("agy")
    assert first.checked_at == NOW and not first.stale and first.error is None
    tick[0] = 59.999
    assert service.get("agy") == first
    tick[0] = 60
    assert [g.name for g in service.get("agy").groups] == ["Gemini Models"]
    assert [g.name for g in service.get("agy", refresh=True).groups] == ["Third"]


def test_failure_preserves_snapshot_timestamp_and_error_until_recovery():
    rows = iter([one(), UsageReadError("AGY usage timed out"), one("Recovered")])
    def read(path):
        result = next(rows)
        if isinstance(result, Exception):
            raise result
        return result
    service = AgyUsageService(read, now=lambda: NOW)
    good = service.get("agy")
    failed = service.get("agy", refresh=True)
    assert failed.groups == good.groups and failed.checked_at == good.checked_at
    assert failed.stale is True and failed.error == "AGY usage timed out"
    assert service.get("agy") == failed
    recovered = service.get("agy", refresh=True)
    assert [g.name for g in recovered.groups] == ["Recovered"]
    assert recovered.error is None and not recovered.stale


def test_unset_path_and_initial_failure_have_no_data_and_safe_errors():
    def read(path):
        raise RuntimeError("private raw diagnostics")
    service = AgyUsageService(read)
    for path in [None, "agy"]:
        result = service.get(path)
        assert result.groups == [] and result.checked_at is None and not result.stale
        assert result.error and "private" not in result.error


def test_instances_and_paths_never_share_snapshots():
    service = AgyUsageService(lambda path: one(path))
    assert service.get("a").groups[0].name == "a"
    assert service.get("b").groups[0].name == "b"
    assert service.get(None).groups == []
    assert AgyUsageService(lambda path: one("separate")).get("a").groups[0].name == "separate"


@pytest.mark.parametrize("fails", [False, True])
@pytest.mark.parametrize("forced", [False, True])
def test_overlapping_calls_join_one_read_and_recover(monkeypatch, fails, forced):
    entered, release, joined = Event(), Event(), Event()
    calls = []
    class ObservedFuture(Future):
        def result(self, timeout=None):
            joined.set()
            return super().result(timeout)
    monkeypatch.setattr("app.agy_usage.Future", ObservedFuture)
    def read(path):
        calls.append(path)
        entered.set()
        assert release.wait(3)
        if fails and len(calls) == 1:
            raise UsageReadError("AGY usage timed out")
        return one()
    service = AgyUsageService(read)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.get, "agy")
        try:
            assert entered.wait(3)
            second = pool.submit(service.get, "agy", refresh=forced)
            assert joined.wait(3)
        finally:
            release.set()
        a, b = first.result(3), second.result(3)
    assert a == b and calls == ["agy"]
    if fails:
        assert a.error and a.checked_at is None
        assert service.get("agy").error is None
        assert calls == ["agy", "agy"]


def test_old_inflight_path_cannot_replace_new_path_snapshot():
    entered, release = Event(), Event()
    def read(path):
        if path == "old":
            entered.set()
            assert release.wait(3)
        return one(path)
    service = AgyUsageService(read)
    with ThreadPoolExecutor(max_workers=1) as pool:
        old = pool.submit(service.get, "old")
        try:
            assert entered.wait(3)
            assert service.get("new").groups[0].name == "new"
        finally:
            release.set()
        assert old.result(3).groups[0].name == "old"
    assert service.get("new").groups[0].name == "new"


@pytest.fixture
def child(monkeypatch):
    import subprocess
    from contextlib import contextmanager
    from pathlib import Path
    from types import SimpleNamespace
    from app.core import proc
    state = SimpleNamespace(argv=None, options=None, tracked=False, killed=False, waits=[], fail=None, code=0)
    class Child:
        returncode = 0
        def communicate(self, timeout):
            state.waits.append(timeout)
            if state.fail is not None and len(state.waits) == 1:
                raise state.fail
            self.returncode = state.code
            return JSON_SAMPLE, "private diagnostic"
    process = Child()
    def popen(argv, **kwargs):
        state.argv, state.options = argv, kwargs
        assert Path(kwargs["cwd"]).is_dir()
        assert list(Path(kwargs["cwd"]).iterdir()) == []
        return process
    @contextmanager
    def tracked(p):
        assert p is process
        state.tracked = True
        yield
    def kill(p):
        assert p is process
        state.killed = True
    monkeypatch.setattr("app.agy_usage.resolve_agy", lambda path: "/server/agy.exe")
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(proc, "tracked", tracked)
    monkeypatch.setattr(proc, "kill_tree", kill)
    return state


def test_usage_command_has_no_model_shell_or_project_context(child):
    from pathlib import Path
    from app.core import proc
    from app.core.agy import AGY_NO_TOOLS
    assert read_usage("configured-agy") == parse_usage(JSON_SAMPLE)
    assert child.argv == ["/server/agy.exe", "-p", "/usage", "--output-format", "json", "--settings", AGY_NO_TOOLS]
    assert child.options == {"cwd": child.options["cwd"], "stdout": -1, "stderr": -1,
        "text": True, "encoding": "utf-8", "errors": "replace", **proc.NEW_GROUP}
    assert not Path(child.options["cwd"]).exists()
    assert child.tracked and child.waits == [30] and not child.killed


@pytest.mark.parametrize("failure", ["timeout", "interrupt", "error"])
def test_child_failure_kills_and_reaps_tree(child, failure):
    import subprocess
    child.fail = {"timeout": subprocess.TimeoutExpired("private argv", 30),
        "interrupt": KeyboardInterrupt(), "error": OSError("private diagnostic")}[failure]
    expected = KeyboardInterrupt if failure == "interrupt" else UsageReadError
    with pytest.raises(expected) as error:
        read_usage("agy")
    assert "private" not in str(error.value)
    assert child.killed and child.waits == [30, 5]


def test_nonzero_exit_exposes_no_raw_diagnostics(child):
    child.code = 7
    with pytest.raises(UsageReadError) as error:
        read_usage("agy")
    assert "private" not in str(error.value) and "7" in str(error.value)


@pytest.mark.parametrize("path", [None, "missing"])
def test_unresolved_executable_never_launches(monkeypatch, path):
    monkeypatch.setattr("app.agy_usage.resolve_agy", lambda path: None)
    def forbidden(*args, **kwargs):
        pytest.fail("unresolved executable must not launch")
    monkeypatch.setattr("subprocess.Popen", forbidden)
    with pytest.raises(UsageReadError):
        read_usage(path)


def test_startup_failure_has_safe_error(child, monkeypatch):
    def failed(*args, **kwargs):
        raise OSError("private diagnostic")
    monkeypatch.setattr("subprocess.Popen", failed)
    with pytest.raises(UsageReadError) as error:
        read_usage("agy")
    assert "private" not in str(error.value)


def test_interruption_resolves_waiting_callers(monkeypatch):
    entered, release, joined = Event(), Event(), Event()
    class ObservedFuture(Future):
        def result(self, timeout=None):
            joined.set()
            return super().result(timeout)
    monkeypatch.setattr("app.agy_usage.Future", ObservedFuture)
    def read(path):
        entered.set()
        assert release.wait(3)
        raise KeyboardInterrupt()
    service = AgyUsageService(read)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.get, "agy")
        try:
            assert entered.wait(3)
            second = pool.submit(service.get, "agy")
            assert joined.wait(3)
        finally:
            release.set()
        with pytest.raises(KeyboardInterrupt):
            first.result(3)
        assert second.result(3).error
