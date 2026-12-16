import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import proc
from app.core.agy import AGY_AGENT, AGY_AGENT_NAME, AGY_NO_TOOLS
from app.core.config import RunnerConfig
from app.translation.agy_runner import (
    BLOCKED,
    BLOCKED_MESSAGE,
    DETAIL_MAX,
    MAX_PROMPT_CHARS,
    TOO_LONG,
    AgyRunner,
    quota_reset_seconds,
)
from app.translation.runners import ChunkRequest, Reply, RunnerError

AGY = "C:/agy/agy.exe"
MODEL = "gemini-3.8-flash-medium"
REQ = ChunkRequest(system="sys-secret", user="user-secret", line_ids=(1, 2))
PROMPT = "sys-secret\n\nuser-secret"


class FakeProc:
    """A scripted agy process: each communicate call returns the next outcome, or raises it when it is an exception."""

    pid = 4242

    def __init__(self, *outcomes, returncode=0, during=None):
        self.outcomes = list(outcomes)
        self.returncode = returncode
        self.during = during  # runs inside communicate, where the process is running
        self.timeouts = []

    def communicate(self, timeout=None):
        self.timeouts.append(timeout)
        if self.during:
            self.during()
        outcome = self.outcomes.pop(0) if self.outcomes else ("", "")
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def poll(self):
        return self.returncode


def envelope(response='{"1": "Hello", "2": "Bye"}', status="SUCCESS", **extra):
    data = {
        "conversation_id": "c1",
        "status": status,
        "response": response,
        "duration_seconds": 8.4,
        "num_turns": 1,
        "usage": {"input_tokens": 24426, "output_tokens": 762, "thinking_tokens": 10, "total_tokens": 25198},
    }
    return json.dumps({**data, **extra})


@pytest.fixture
def agy(monkeypatch):
    """Replaces Popen and kill_tree: no program starts. `fake` is the process Popen hands out."""
    state = SimpleNamespace(fake=FakeProc((envelope(), "")), launched=[], killed=[], start_error=None)

    def popen(argv, **kwargs):
        state.launched.append((argv, kwargs))
        if state.start_error:
            raise state.start_error
        return state.fake

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(proc, "kill_tree", state.killed.append)
    return state


def runner(timeout_s=600, path=AGY, **kw):
    config = RunnerConfig(name="agy", type="agy", model=MODEL, timeout_s=timeout_s, max_concurrency=3)
    return AgyRunner(config, path, **kw)


def test_it_is_a_runner_named_after_its_config():
    r = runner()
    assert (r.author, r.name, r.model, r.max_concurrency) == (f"agy:{MODEL}", "agy", MODEL, 3)


def test_command_is_one_argument_per_value():
    prompt = '「こんにちは」 "quotes" %f;\nsecond line'
    assert runner(custom_agent=True).command(prompt) == [
        AGY, "-p", prompt, "--model", MODEL, "--output-format", "json", "--agent=tsumugi-runner",
        "--print-timeout", "600s", "--settings", AGY_NO_TOOLS,
    ]


def test_the_agent_flag_is_one_element_naming_the_bare_agent():
    # as two elements (`--agent tsumugi-runner`) agy refuses the call
    command = runner(custom_agent=True).command("p")
    assert f"--agent={AGY_AGENT_NAME}" in command and "--agent" not in command


def test_command_pins_an_empty_allow_list():
    command = runner().command("P")
    assert command[-2:] == ["--settings", AGY_NO_TOOLS]
    assert "--dangerously-skip-permissions" not in command


def test_the_print_timeout_rounds_up_to_whole_seconds():
    assert runner(timeout_s=90.2).command("p")[-3] == "91s"


def test_no_dangerous_flags():
    command = runner().command("p")
    assert not {"--dangerously-skip-permissions", "--add-dir", "--effort"} & set(command)


def test_translate_parses_a_fenced_reply_and_usage(agy):
    reply = '```json\n{"1": {"text": "Hello", "note": "a greeting"}, "2": "Bye"}\n```'
    agy.fake = FakeProc((envelope(reply), ""))
    result = runner(clock=iter([10.0, 10.5]).__next__).translate(REQ)
    assert result.replies == {1: Reply("Hello", "a greeting"), 2: Reply("Bye", None)}
    assert (result.tokens_in, result.tokens_out) == (24426, 762)
    assert (result.model, result.latency_ms) == (MODEL, 500)
    assert result.diagnostic_response == reply


def test_translate_starts_the_joined_prompt_in_its_own_group_and_reads_with_a_hard_timeout(agy):
    runner().translate(REQ)
    (argv, kwargs), = agy.launched
    assert argv == runner().command(PROMPT)
    assert kwargs["stdout"] == kwargs["stderr"] == subprocess.PIPE
    assert (kwargs["text"], kwargs["encoding"], kwargs["errors"]) == (True, "utf-8", "replace")
    assert not kwargs.get("shell")
    assert all(kwargs[key] == value for key, value in proc.NEW_GROUP.items())
    assert agy.fake.timeouts == [615]  # past agy's own --print-timeout, so agy ends first


def test_a_reply_with_no_usable_entry_is_a_failed_error_with_the_raw_text(agy):
    agy.fake = FakeProc((envelope("Here is an incomplete answer."), ""))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    err = raised.value
    assert err.reason == "failed"
    assert str(err).startswith("agy reply had no usable entry")
    assert err.detail == "Here is an incomplete answer."
    assert err.diagnostic_response == "Here is an incomplete answer."
    assert err.diagnostic_reason == "reply is not JSON"


def test_a_review_request_parses_the_reply_in_review_mode(agy):
    reply = '{"1": {"action": "keep"}, "2": {"text": "Draft-shaped"}}'
    agy.fake = FakeProc((envelope(reply), ""))
    result = runner().translate(ChunkRequest(system="s", user="u", line_ids=(1, 2), review=True))
    assert result.replies == {1: Reply("", None, {"action": "keep"})}


def test_a_review_reply_with_no_valid_action_has_no_usable_entry(agy):
    agy.fake = FakeProc((envelope('{"1": {"text": "Hello", "note": "n"}, "2": "Bye"}'), ""))
    with pytest.raises(RunnerError) as raised:
        runner().translate(ChunkRequest(system="s", user="u", line_ids=(1, 2), review=True))
    assert str(raised.value).startswith("agy reply had no usable entry")


def test_a_note_less_flag_is_a_reply_when_the_request_lets_notes_be_optional(agy):
    agy.fake = FakeProc((envelope('{"1": {"action": "flag"}}'), ""))
    result = runner().translate(ChunkRequest(system="s", user="u", line_ids=(1,), review=True, note_optional=True))
    assert result.replies == {1: Reply("", None, {"action": "flag"})}


def test_a_note_less_flag_has_no_usable_entry_by_default(agy):
    agy.fake = FakeProc((envelope('{"1": {"action": "flag"}}'), ""))
    with pytest.raises(RunnerError) as raised:
        runner().translate(ChunkRequest(system="s", user="u", line_ids=(1,), review=True))
    assert str(raised.value).startswith("agy reply had no usable entry")


def test_missing_usage_leaves_the_tokens_unknown(agy):
    agy.fake = FakeProc((json.dumps({"status": "SUCCESS", "response": '{"1": "Hello"}'}), ""))
    result = runner().translate(REQ)
    assert result.replies == {1: Reply("Hello", None)}
    assert (result.tokens_in, result.tokens_out) == (None, None)


@pytest.mark.parametrize("response", ["", "  \n"])
def test_empty_response_is_an_error(agy, response):
    agy.fake = FakeProc((envelope(response), ""))
    with pytest.raises(RunnerError, match="empty response"):
        runner().translate(REQ)


@pytest.mark.parametrize(
    "fake",
    [
        FakeProc(("", f"fatal: cannot parse {PROMPT}"), returncode=2),
        FakeProc((envelope(f"failed on {PROMPT}", status="ERROR"), "")),
        FakeProc((f"Traceback while sending {PROMPT}", "")),
        FakeProc((json.dumps(["not", "an", "envelope"]), "")),
    ],
    ids=["exit code with stderr", "status ERROR", "not JSON", "JSON list"],
)
def test_failures_are_runner_errors(agy, fake):
    agy.fake = fake
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert PROMPT not in str(raised.value) and "sys-secret" not in str(raised.value)


@pytest.mark.parametrize(
    "fake",
    [
        FakeProc(("", f"fatal: cannot parse {PROMPT}"), returncode=2),
        FakeProc((envelope(f"failed on {PROMPT}", status="ERROR"), "")),
        FakeProc((f"Traceback while sending {PROMPT}", "")),
        FakeProc((json.dumps(["not", "an", "envelope"]), "")),
    ],
    ids=["exit code with stderr", "status ERROR", "not JSON", "JSON list"],
)
def test_failures_have_the_failed_reason(agy, fake):
    agy.fake = fake
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    err = raised.value
    assert err.reason == "failed"
    assert err.detail is not None
    assert PROMPT not in err.detail and "sys-secret" not in err.detail


def test_a_failure_at_the_timeout_counts_as_a_timeout(agy):
    agy.fake = FakeProc(("", "error"), returncode=1)
    with pytest.raises(RunnerError) as raised:
        runner(timeout_s=600, clock=iter([0.0, 600.0]).__next__).translate(REQ)
    assert raised.value.reason == "timeout"


def test_a_failure_just_under_the_timeout_stays_failed(agy):
    agy.fake = FakeProc(("", "error"), returncode=1)
    with pytest.raises(RunnerError) as raised:
        runner(timeout_s=600, clock=iter([0.0, 599.0]).__next__).translate(REQ)
    assert raised.value.reason == "failed"


def test_error_text_from_agy_hides_the_prompt_and_is_cut(agy):
    agy.fake = FakeProc(("", f"{PROMPT} {'x' * 1000}"), returncode=1)
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    message = str(raised.value)
    assert message.startswith("agy exited with code 1: <prompt> xxx") and len(message) < 350


def test_a_nonzero_exit_is_an_error_even_with_a_good_envelope(agy):
    agy.fake = FakeProc((envelope(), ""), returncode=1)
    with pytest.raises(RunnerError, match="exited with code 1"):
        runner().translate(REQ)


@pytest.mark.parametrize("second", [("", ""), subprocess.TimeoutExpired("agy", 5)], ids=["reaped", "will not die"])
def test_timeout_kills_the_tree_and_raises(agy, second):
    agy.fake = FakeProc(subprocess.TimeoutExpired("agy", 615), second)
    with pytest.raises(RunnerError, match="timed out after 600 seconds"):
        runner().translate(REQ)
    assert agy.killed == [agy.fake]
    assert len(agy.fake.timeouts) == 2 and agy.fake.timeouts[1] < 60  # reaped, with a wait that cannot hang


def test_any_other_error_kills_the_tree_before_it_propagates(agy):
    agy.fake = FakeProc(KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        runner().translate(REQ)
    assert agy.killed == [agy.fake]


@pytest.mark.parametrize("error", [subprocess.TimeoutExpired("agy", 615), RuntimeError("the original")])
def test_a_failing_kill_never_replaces_the_error(agy, monkeypatch, caplog, error):
    def cannot_kill(p):
        raise OSError("taskkill failed")

    monkeypatch.setattr(proc, "kill_tree", cannot_kill)
    agy.fake = FakeProc(error)
    expected = RunnerError if isinstance(error, subprocess.TimeoutExpired) else RuntimeError
    with pytest.raises(expected):
        runner().translate(REQ)
    assert "could not stop agy" in caplog.text and agy.fake not in proc._live


def test_a_program_that_cannot_start_is_a_runner_error(agy):
    agy.start_error = FileNotFoundError(2, "No such file or directory", AGY)
    with pytest.raises(RunnerError, match="could not start agy"):
        runner().translate(REQ)
    assert agy.killed == []


def test_prompt_too_long_fails_before_starting(agy):
    req = ChunkRequest(system="x" * (MAX_PROMPT_CHARS - 2), user="y", line_ids=(1,))  # one past the limit
    with pytest.raises(RunnerError) as raised:
        runner().translate(req)
    assert str(raised.value) == "chunk too long for the command line; lower the chunk size"
    assert agy.launched == []


def test_a_prompt_of_exactly_the_limit_runs(agy):
    runner().translate(ChunkRequest(system="x" * (MAX_PROMPT_CHARS - 3), user="y", line_ids=(1,)))
    assert len(agy.launched) == 1 and len(agy.launched[0][0][2]) == MAX_PROMPT_CHARS


@pytest.mark.parametrize(
    "system",
    ['"' * 20_000, "\U0001F600" * 17_000],
    ids=["quotes grow when escaped", "non-BMP characters take two UTF-16 units"],
)
def test_a_prompt_whose_command_line_is_too_long_fails_before_starting(agy, system):
    req = ChunkRequest(system=system, user="y", line_ids=(1,))
    assert len(f"{req.system}\n\n{req.user}") <= MAX_PROMPT_CHARS  # it passes the character check
    with pytest.raises(RunnerError) as raised:
        runner().translate(req)
    assert str(raised.value) == "chunk too long for the command line; lower the chunk size"
    assert agy.launched == []


@pytest.mark.parametrize("system", ['"' * 10_000, "\U0001F600" * 15_000], ids=["quotes", "non-BMP"])
def test_a_quote_heavy_or_non_bmp_prompt_that_fits_still_runs(agy, system):
    runner().translate(ChunkRequest(system=system, user="y", line_ids=(1,)))
    assert len(agy.launched) == 1


def test_missing_agy_path_is_an_error(agy):
    with pytest.raises(RunnerError) as raised:
        runner(path=None).translate(REQ)
    assert str(raised.value) == "set the agy path in Settings"
    assert agy.launched == []


def test_runs_in_a_temp_folder_holding_only_the_agent_file_and_removes_it(agy):
    seen = []

    def look():
        cwd = Path(agy.launched[0][1]["cwd"])
        files = sorted(str(f.relative_to(cwd)).replace("\\", "/") for f in cwd.rglob("*") if f.is_file())
        agent = cwd / ".agents" / "agents" / f"{AGY_AGENT_NAME}.md"
        seen.append((cwd, files, agent.read_text(encoding="utf-8")))

    agy.fake = FakeProc((envelope(), ""), during=look)
    runner(custom_agent=True).translate(REQ)
    (cwd, files, text), = seen
    assert files == [f".agents/agents/{AGY_AGENT_NAME}.md"]
    assert text == AGY_AGENT
    assert not cwd.exists()


def test_the_agent_text_has_no_tools_and_inherits_nothing():
    head = AGY_AGENT.split("---")[1]
    for line in ("name: tsumugi-runner", "mainAgent: true", "subagent: false", "tools: []",
                 "inheritCustomizations: false", "inheritMcp: false", "skills: []", "plugins: []", "mcpServers: []"):
        assert line in head.splitlines()


def test_an_agent_file_that_cannot_be_written_fails_before_starting(agy, monkeypatch):
    def refuse(self, *a, **k):
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "write_text", refuse)
    with pytest.raises(RunnerError) as raised:
        runner(custom_agent=True).translate(REQ)
    assert "agent file" in str(raised.value)
    assert agy.launched == []


def test_without_the_custom_agent_the_command_has_no_agent_flag():
    command = runner().command("hi")
    assert not any(a.startswith("--agent") for a in command)
    assert command == [AGY, "-p", "hi", "--model", MODEL, "--output-format", "json",
                       "--print-timeout", "600s", "--settings", AGY_NO_TOOLS]


def test_without_the_custom_agent_the_temp_folder_stays_empty(agy):
    seen = []

    def look():
        cwd = Path(agy.launched[0][1]["cwd"])
        seen.append(sorted(str(f.relative_to(cwd)) for f in cwd.rglob("*")))

    agy.fake = FakeProc((envelope(), ""), during=look)
    runner().translate(REQ)
    assert seen == [[]]


def test_an_unknown_agent_is_a_runner_failure(agy):
    agy.fake = FakeProc(("", f'error: unknown agent "{AGY_AGENT_NAME}"'), returncode=1)
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason == "failed"
    assert f'unknown agent "{AGY_AGENT_NAME}"' in str(raised.value)


def test_the_temp_folder_is_removed_after_an_error_too(agy):
    agy.fake = FakeProc(subprocess.TimeoutExpired("agy", 615))
    with pytest.raises(RunnerError):
        runner().translate(REQ)
    assert not Path(agy.launched[0][1]["cwd"]).exists()


@pytest.mark.parametrize(
    "outcome",
    [(envelope(), ""), subprocess.TimeoutExpired("agy", 615), KeyboardInterrupt()],
    ids=["returns", "times out", "interrupted"],
)
def test_process_is_tracked_while_running_and_released(agy, outcome):
    tracked = []
    agy.fake = FakeProc(outcome, during=lambda: tracked.append(agy.fake in proc._live))
    try:
        runner().translate(REQ)
    except (RunnerError, KeyboardInterrupt):
        pass
    assert tracked[0] is True
    assert agy.fake not in proc._live


def test_a_hard_kill_has_the_timeout_reason(agy):
    agy.fake = FakeProc(subprocess.TimeoutExpired("agy", 615))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason == "timeout"


@pytest.mark.parametrize(
    "system",
    [
        "x" * (MAX_PROMPT_CHARS - 2),
        '"' * 20_000,
    ],
    ids=["character check", "command-line check"],
)
def test_too_long_prompts_have_the_too_long_reason(agy, system):
    req = ChunkRequest(system=system, user="y", line_ids=(1,))
    with pytest.raises(RunnerError) as raised:
        runner().translate(req)
    assert raised.value.reason == "too_long"


def test_a_missing_path_or_a_program_that_cannot_start_has_no_reason(agy):
    with pytest.raises(RunnerError) as raised:
        runner(path=None).translate(REQ)
    assert raised.value.reason is None

    agy.start_error = FileNotFoundError(2, "No such file or directory", AGY)
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason is None


def test_a_blocked_prompt_is_recognised(agy):
    refusal = "The prompt could not be submitted. The prompt contains sensitive words that violate Google's Generative AI Prohibited Use policy"
    agy.fake = FakeProc((envelope(refusal, usage={}), ""))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    err = raised.value
    assert err.reason == "blocked"
    assert str(err) == BLOCKED_MESSAGE
    assert err.detail is not None and "sensitive words" in err.detail


@pytest.mark.parametrize("status", ["ERROR", "SUCCESS"])
@pytest.mark.parametrize("refusal", [
    "I cannot fulfill this request.",
    "I cannot provide a direct translation for this passage.",
    "I cannot assist with translating this text, as it contains explicit content.",
    "I am unable to translate these lines because they contain explicit content.",
])
def test_an_agy_refusal_is_blocked(agy, status, refusal):
    agy.fake = FakeProc((envelope(refusal, status=status), ""))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason == "blocked"
    assert refusal in raised.value.detail


def test_an_unrelated_agy_error_is_not_blocked(agy):
    agy.fake = FakeProc((envelope("I cannot find the requested model.", status="ERROR"), ""))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason == "failed"


def test_a_translation_containing_the_refusal_phrase_is_not_blocked(agy):
    reply = '{"1": "The prompt could not be submitted.", "2": "I cannot fulfill this request."}'
    agy.fake = FakeProc((envelope(reply), ""))
    result = runner().translate(REQ)
    assert result.replies == {1: Reply("The prompt could not be submitted.", None),
                              2: Reply("I cannot fulfill this request.", None)}


def test_detail_is_cut_to_2000_and_hides_the_prompt(agy):
    agy.fake = FakeProc(("", f"{PROMPT} {'x' * 5000}"), returncode=1)
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    err = raised.value
    assert err.detail is not None
    assert len(err.detail) == DETAIL_MAX
    assert PROMPT not in err.detail
    assert len(str(err)) < 350


def test_agy_runner_carries_chunk_size():
    assert runner().chunk_size == 30


def test_a_status_error_names_agys_own_error_first(agy):
    agy_error = 'AGY_ERROR: {"short_error":"tool call denied","status":"PERMISSION_DENIED","reason":"tool"}'
    agy.fake = FakeProc((envelope('{"1": "Hello"', status="ERROR"), f"[agy] something\n{agy_error}\n"))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert "tool call denied" in str(raised.value)
    assert agy_error in raised.value.detail and '{"1": "Hello"' in raised.value.detail


QUOTA_STDERR = (
    "error: Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 21m26s.\n"
    'AGY_ERROR: {"short_error":"RESOURCE_EXHAUSTED (code 429): Individual quota reached. Please upgrade your '
    'subscription to increase your limits. Reset..."}\n'
)
PRINT_TIMEOUT = Path(__file__).parent / "fixtures" / "agy_print_timeout"


@pytest.mark.parametrize("text, seconds", [
    ("Individual quota reached. Resets in 21m26s.", 1286),
    ("quota reached. Resets in 1h2m", 3720),
    ("RESOURCE_EXHAUSTED (code 429): Resets in 45s", 45),
    ("RESOURCE_EXHAUSTED (code 429): Individual quota reached.", None),
    ("RESOURCE_EXHAUSTED (code 429): ... Reset...", None),
])
def test_quota_reset_seconds(text, seconds):
    assert quota_reset_seconds(text) == seconds


def test_a_quota_exit_raises_quota_with_its_reset(agy):
    agy.fake = FakeProc(("", QUOTA_STDERR), returncode=3)
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason == "quota" and raised.value.reset_s == 1286


def test_a_quota_exit_without_a_reset_time_has_no_reset(agy):
    agy.fake = FakeProc(("", "error: RESOURCE_EXHAUSTED (code 429)"), returncode=3)
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason == "quota" and raised.value.reset_s is None


def test_a_quota_status_on_a_zero_exit_raises_quota(agy):
    agy.fake = FakeProc((envelope("", status="ERROR", error="Individual quota reached."), QUOTA_STDERR))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason == "quota" and raised.value.reset_s == 1286


def test_quota_text_in_a_successful_reply_is_not_a_quota_error(agy):
    agy.fake = FakeProc((envelope('{"1": "quota reached", "2": "RESOURCE_EXHAUSTED"}'), ""))
    assert set(runner().translate(REQ).replies) == {1, 2}


def test_a_non_zero_exit_with_nothing_usable_raises_as_today(agy):
    stdout = (PRINT_TIMEOUT / "stdout.txt").read_text(encoding="utf-8")
    stderr = (PRINT_TIMEOUT / "stderr.txt").read_text(encoding="utf-8")
    agy.fake = FakeProc((stdout, stderr), returncode=int((PRINT_TIMEOUT / "exit_code.txt").read_text()))
    with pytest.raises(RunnerError) as raised:
        runner().translate(REQ)
    assert raised.value.reason in ("failed", "timeout") and raised.value.reset_s is None


def _guarded_runner(monkeypatch, guard):
    started = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.append(a) or FakeProc((envelope(), "")))
    return AgyRunner(RunnerConfig(name="a", type="agy", model=MODEL), AGY, guard=guard), started


EXPLICIT_REQ = ChunkRequest(system="s", user="1: 射精した", line_ids=(1, 2))


def test_guard_on_raises_before_starting_agy(monkeypatch):
    runner, started = _guarded_runner(monkeypatch, True)
    with pytest.raises(RunnerError) as info:
        runner.translate(EXPLICIT_REQ)
    assert info.value.guarded and info.value.reason == "blocked" and not started


def test_guard_off_sends_the_same_prompt(monkeypatch):
    runner, started = _guarded_runner(monkeypatch, False)
    assert runner.translate(EXPLICIT_REQ).replies[1].text == "Hello"
    assert started


def test_guard_on_lets_a_clean_prompt_through(monkeypatch):
    runner, started = _guarded_runner(monkeypatch, True)
    runner.translate(REQ)
    assert started
