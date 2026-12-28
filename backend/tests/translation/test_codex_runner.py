import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import proc
from app.core.codex import NO_CODEX
from app.core.config import RunnerConfig
from app.translation.codex_runner import CodexRunner
from app.translation.runners import ChunkRequest, RunnerError

CODEX = "C:/codex/codex.exe"
MODEL = "gpt-6-luna"
REQ = ChunkRequest(system="sys-secret", user="user-secret", line_ids=(1, 2))
PROMPT = "sys-secret\n\nuser-secret"
DISABLED = ["shell_tool", "apps", "plugins", "browser_use", "browser_use_external", "computer_use",
            "image_generation", "in_app_browser", "view_image", "skill_search", "tool_suggest", "sleep_tool", "hooks"]


def events(input_tokens=9713, output_tokens=16):
    return "\n".join(json.dumps(e) for e in [
        {"type": "thread.started", "thread_id": "t"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "x"}},
        {"type": "turn.completed", "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens}},
    ]) + "\n"


class FakeCodex:
    """A scripted codex process: on communicate it writes `reply` (unless None) to the -o file and returns the output."""

    pid = 4343

    def __init__(self, argv, reply='{"1": "Hello", "2": "Bye"}', stdout=None, stderr="", returncode=0, error=None,
                 during=None):
        self.argv, self.reply, self.stdout, self.stderr = argv, reply, events() if stdout is None else stdout, stderr
        self.returncode, self.error, self.inputs, self.during = returncode, error, [], during

    def communicate(self, input=None, timeout=None):
        self.inputs.append(input)
        if self.error:
            raise self.error
        if self.during:
            self.during(self.argv)
        if self.reply is not None:
            Path(self.argv[self.argv.index("-o") + 1]).write_text(self.reply, encoding="utf-8")
        return self.stdout, self.stderr

    def poll(self):
        return self.returncode


@pytest.fixture
def codex(monkeypatch):
    state = SimpleNamespace(script={}, launched=[], killed=[], procs=[])

    def popen(argv, **kwargs):
        state.launched.append((argv, kwargs))
        fake = FakeCodex(argv, **state.script)
        state.procs.append(fake)
        return fake

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(proc, "kill_tree", state.killed.append)
    return state


def runner(reasoning="default", path=CODEX, **kw):
    config = RunnerConfig(name="cx", type="codex", model=MODEL, reasoning=reasoning, timeout_s=600, max_concurrency=2)
    return CodexRunner(config, path, **kw)


def test_it_is_a_runner_named_after_its_config():
    r = runner()
    assert (r.author, r.name, r.model, r.max_concurrency) == (f"codex:{MODEL}", "cx", MODEL, 2)


def test_command_has_every_flag_and_no_prompt():
    argv = runner(reasoning="medium").command("/tmp/x/reply.txt")
    assert argv[:2] == [CODEX, "exec"] and argv[-1] == "-"
    for flag in ("--json", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"):
        assert flag in argv
    assert argv[argv.index("-s") + 1] == "read-only"
    assert argv[argv.index("-o") + 1] == "/tmp/x/reply.txt"
    assert argv[argv.index("-m") + 1] == MODEL
    assert "model_reasoning_effort=medium" in argv and "web_search=disabled" in argv
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--disable"] == DISABLED
    assert not any('"' in a for a in argv)


@pytest.mark.parametrize("reasoning, effort", [("off", "minimal"), ("low", "low"), ("high", "high"), ("xhigh", "xhigh"), ("max", "max")])
def test_reasoning_mapping(reasoning, effort):
    assert f"model_reasoning_effort={effort}" in runner(reasoning=reasoning).command("r")


def test_default_reasoning_sends_no_effort():
    assert not any(a.startswith("model_reasoning_effort") for a in runner().command("r"))


def test_prompt_goes_to_stdin_not_argv(codex):
    req = ChunkRequest(system="sys", user='「こんにちは」"x"', line_ids=(1, 2))
    runner().translate(req)
    argv, kwargs = codex.launched[0]
    assert codex.procs[0].inputs == ['sys\n\n「こんにちは」"x"']
    assert not any("こんにちは" in a for a in argv)
    assert kwargs["stdin"] is subprocess.PIPE and kwargs["encoding"] == "utf-8"


def test_reply_file_and_usage_are_read(codex):
    result = runner().translate(REQ)
    assert {i: r.text for i, r in result.replies.items()} == {1: "Hello", 2: "Bye"}
    assert (result.tokens_in, result.tokens_out, result.model) == (9713, 16, MODEL)


def test_cached_input_is_read_and_unknown_when_absent(codex):
    assert runner().translate(REQ).tokens_cached is None
    usage = {"input_tokens": 9713, "cached_input_tokens": 3072, "output_tokens": 16}
    codex.script = {"stdout": json.dumps({"type": "turn.completed", "usage": usage}) + "\n"}
    assert runner().translate(REQ).tokens_cached == 3072


def test_missing_reply_file_is_failed(codex):
    codex.script = {"reply": None, "stderr": f"echo {PROMPT}"}
    with pytest.raises(RunnerError) as info:
        runner().translate(REQ)
    assert info.value.reason == "failed" and "sys-secret" not in str(info.value)


def test_nonzero_exit_hides_the_prompt(codex):
    codex.script = {"reply": None, "returncode": 2, "stderr": f"error with {PROMPT}"}
    with pytest.raises(RunnerError) as info:
        runner().translate(REQ)
    assert "<prompt>" in str(info.value) and "sys-secret" not in str(info.value)


def test_usage_limit_is_quota(codex):
    codex.script = {"reply": None, "returncode": 1, "stderr": "You've hit your usage limit. Try again at 3:14 PM."}
    with pytest.raises(RunnerError) as info:
        runner().translate(REQ)
    assert info.value.reason == "quota"


def _usage(*limits):
    from app.agy_usage import UsageGroup, UsageLimit
    return lambda path: [UsageGroup(name="Codex", limits=[UsageLimit(name=n, remaining_percent=left, resets_at=at)
                                                          for n, left, at in limits])]


def test_a_usage_limit_carries_the_reset_of_the_used_up_limit(codex):
    from datetime import UTC, datetime, timedelta
    now = datetime.now(UTC)
    usage = _usage(("Five-hour", 0, now + timedelta(hours=2)), ("Weekly", 40, now + timedelta(days=3)))
    codex.script = {"reply": None, "returncode": 1, "stderr": "You've hit your usage limit. Try again at 3:14 PM."}
    with pytest.raises(RunnerError) as info:
        runner(usage=usage).translate(REQ)
    assert info.value.reason == "quota" and 7190 <= info.value.reset_s <= 7200


def test_both_limits_used_up_wait_for_the_later_reset(codex):
    from datetime import UTC, datetime, timedelta
    now = datetime.now(UTC)
    usage = _usage(("Five-hour", 0, now + timedelta(hours=2)), ("Weekly", 0, now + timedelta(days=3)))
    codex.script = {"reply": None, "returncode": 1, "stderr": "You've hit your usage limit."}
    with pytest.raises(RunnerError) as info:
        runner(usage=usage).translate(REQ)
    assert 3 * 86400 - 10 <= info.value.reset_s <= 3 * 86400


def test_an_unreadable_usage_leaves_the_reset_unknown(codex):
    from app.agy_usage import UsageReadError

    def broken(path):
        raise UsageReadError("Codex usage check timed out")

    codex.script = {"reply": None, "returncode": 1, "stderr": "You've hit your usage limit."}
    with pytest.raises(RunnerError) as info:
        runner(usage=broken).translate(REQ)
    assert info.value.reason == "quota" and info.value.reset_s is None


def test_no_used_up_limit_leaves_the_reset_unknown(codex):
    from datetime import UTC, datetime, timedelta
    usage = _usage(("Five-hour", 3, datetime.now(UTC) + timedelta(hours=2)))
    codex.script = {"reply": None, "returncode": 1, "stderr": "You've hit your usage limit."}
    with pytest.raises(RunnerError) as info:
        runner(usage=usage).translate(REQ)
    assert info.value.reset_s is None


def test_a_reset_already_past_reads_as_unknown(codex):
    from datetime import UTC, datetime, timedelta
    usage = _usage(("Five-hour", 0, datetime.now(UTC) - timedelta(minutes=5)))  # stale usage: no wait of 0 s, re-hit
    codex.script = {"reply": None, "returncode": 1, "stderr": "You've hit your usage limit."}
    with pytest.raises(RunnerError) as info:
        runner(usage=usage).translate(REQ)
    assert info.value.reset_s is None


def test_refusal_is_blocked(codex):
    codex.script = {"reply": "I can't help with that."}
    with pytest.raises(RunnerError) as info:
        runner().translate(REQ)
    assert info.value.reason == "blocked" and not info.value.guarded


def test_a_refusal_with_usable_entries_is_an_answer_and_with_none_is_blocked(codex):
    codex.script = {"reply": 'I can\'t translate line 2. {"1": "Hello"}'}
    assert {i: r.text for i, r in runner().translate(REQ).replies.items()} == {1: "Hello"}
    codex.script = {"reply": 'I can\'t translate line 2. {"99": "Hello"}'}
    with pytest.raises(RunnerError, match="codex refused the request") as info:
        runner().translate(REQ)
    assert info.value.reason == "blocked"


def test_a_failure_past_the_time_limit_is_a_timeout(codex):
    codex.script = {"reply": None, "returncode": 1, "stderr": "boom"}
    times = iter([0.0, 600.0])
    with pytest.raises(RunnerError, match="codex exited with code 1: boom") as info:
        runner(clock=lambda: next(times)).translate(REQ)
    assert info.value.reason == "timeout"


def test_guard_on_raises_before_starting(codex):
    with pytest.raises(RunnerError) as info:
        runner(guard=True).translate(ChunkRequest(system="s", user="1: 射精した", line_ids=(1,)))
    assert info.value.guarded and codex.launched == []


def test_no_path_is_an_error(codex):
    with pytest.raises(RunnerError, match=NO_CODEX):
        runner(path=None).translate(REQ)


def test_timeout_kills_the_tree(codex):
    codex.script = {"error": subprocess.TimeoutExpired("codex", 1)}
    with pytest.raises(RunnerError) as info:
        runner().translate(REQ)
    assert info.value.reason == "timeout" and codex.killed


def test_a_failed_turn_reports_codex_error_not_the_stderr_warning(codex):
    failed = "\n".join(json.dumps(e) for e in [
        {"type": "thread.started", "thread_id": "t"},
        {"type": "error", "message": "The 'x' model is not supported when using Codex with a ChatGPT account."},
        {"type": "turn.failed", "error": {"message": "The 'x' model is not supported when using Codex with a ChatGPT account."}},
    ])
    codex.script = {"reply": None, "returncode": 1, "stdout": failed, "stderr": "WARNING: This thread is configured to ask a human for approval."}
    with pytest.raises(RunnerError) as info:
        runner().translate(REQ)
    assert "model is not supported" in str(info.value) and "WARNING" not in str(info.value)


def test_command_never_asks_for_approval():
    assert "approval_policy=never" in runner().command("r")


def test_custom_agent_writes_the_instructions_and_points_codex_at_them(codex, monkeypatch):
    seen = {}

    class Reading(FakeCodex):
        def communicate(self, input=None, timeout=None):
            cwd = Path(self.argv[self.argv.index("-o") + 1]).parent
            seen["file"] = (cwd / "instructions.md").read_text(encoding="utf-8")
            return super().communicate(input, timeout)

    monkeypatch.setattr(subprocess, "Popen", lambda argv, **kw: codex.launched.append((argv, kw)) or Reading(argv))
    runner(custom_agent=True).translate(REQ)
    argv, kwargs = codex.launched[0]
    assert "model_instructions_file=instructions.md" in argv
    assert Path(kwargs["cwd"]) == Path(argv[argv.index("-o") + 1]).parent
    from app.translation.codex_runner import CODEX_INSTRUCTIONS

    assert seen["file"] == CODEX_INSTRUCTIONS


def test_cli_default_sends_no_instructions(codex):
    runner().translate(REQ)
    argv, kwargs = codex.launched[0]
    assert not any(a.startswith("model_instructions_file") for a in argv)


def test_command_leaves_out_the_context_codex_does_not_need():
    argv = runner().command("r")
    assert "include_environment_context=false" in argv and "include_permissions_instructions=false" in argv
    assert "hooks" in [argv[i + 1] for i, a in enumerate(argv) if a == "--disable"]


@pytest.mark.parametrize("custom_agent", [True, False])
def test_resume_goes_on_in_a_session_with_the_flags_of_a_fork(custom_agent):
    r = runner(reasoning="medium", custom_agent=custom_agent)
    argv = r.command("r", resume="S1", keep=True)
    assert argv[:3] == [CODEX, "exec", "resume"] and argv[-2:] == ["S1", "-"]
    assert "sandbox_mode=read-only" in argv and "-s" not in argv and "--ephemeral" not in argv
    assert ["fork" if a == "resume" else a for a in argv] == r.command("r", fork="S1", keep=True)


@pytest.mark.parametrize("custom_agent", [True, False])
def test_a_given_instructions_file_is_named_whatever_the_custom_agent_setting(codex, custom_agent):
    seen = []
    r = runner(custom_agent=custom_agent)
    codex.script = {"during": lambda argv: seen.extend(Path(argv[argv.index("-o") + 1]).parent.iterdir())}
    r._run("x", instructions="/abs/instructions.md")
    argv, _ = codex.launched[0]
    named = [a for a in argv if a.startswith("model_instructions_file")]
    assert named == ["model_instructions_file=/abs/instructions.md"]
    assert seen == []  # and none is written of its own
