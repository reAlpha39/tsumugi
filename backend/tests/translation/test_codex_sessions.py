"""Codex calls forked from a base session that holds the rules and the style guide."""
import json
import subprocess
from pathlib import Path
from threading import Event

import pytest

from app.core import proc
from app.core.config import RunnerConfig
from app.translation.codex_runner import MIN_SHARED_CHARS, CodexRunner
from app.translation.codex_sessions import IDLE_S, Base, BaseSessions
from app.translation.prompt import DRAFT_USER, FLUENCY_USER, REVIEW_USER, render, stable_chars
from app.translation.runners import ChunkRequest, RunnerError

GUIDE = "g" * MIN_SHARED_CHARS
BASE_USAGE = {"input_tokens": 9843, "cached_input_tokens": 6528, "output_tokens": 5}
FORK_USAGE = {"input_tokens": 21083, "cached_input_tokens": 16368, "output_tokens": 72}
PLAIN_USAGE = {"input_tokens": 11217, "cached_input_tokens": 6528, "output_tokens": 70}


def kind(argv):
    return "fork" if "fork" in argv else "plain" if "--ephemeral" in argv else "base"


@pytest.fixture
def codex(monkeypatch):
    """Records (kind, argv, stdin) of each call; a kind in `fails` exits 1."""
    calls, fails = [], {}

    class Fake:
        pid = 1

        def __init__(self, argv, **_):
            self.argv, self.kind = argv, kind(argv)
            self.returncode = 1 if self.kind in fails else 0

        def communicate(self, input=None, timeout=None):
            calls.append((self.kind, self.argv, input))
            if self.returncode:
                return "", fails[self.kind]
            Path(self.argv[self.argv.index("-o") + 1]).write_text("OK" if self.kind == "base" else '{"1": "Hello"}')
            usage = {"base": BASE_USAGE, "fork": FORK_USAGE, "plain": PLAIN_USAGE}[self.kind]
            return "\n".join(json.dumps(e) for e in [{"type": "thread.started", "thread_id": "S1"}, {"type": "turn.completed", "usage": usage}]), ""

        def poll(self):
            return self.returncode

    monkeypatch.setattr(subprocess, "Popen", Fake)
    return calls, fails


def make(clock=lambda: 0.0, **kw):
    deleted = []
    sessions = BaseSessions(delete=lambda b: deleted.append(b.session))
    config = RunnerConfig(name="cx", type="codex", model="gpt-6-luna", timeout_s=600)
    return CodexRunner(config, "codex", clock=clock, sessions=sessions, **kw), deleted


def req(lines="LINES", guide=GUIDE):
    return ChunkRequest(system="SYS", user=f"{guide}\n\n{lines}", line_ids=(1,), stable_chars=len(guide))


def kinds(calls):
    return [k for k, _, _ in calls]


def test_the_first_call_goes_whole_and_the_next_ones_fork_from_one_base(codex):
    calls, _ = codex
    runner, _ = make()
    results = [runner.translate(req(f"LINES{i}")) for i in range(3)]
    assert kinds(calls) == ["plain", "base", "fork", "fork"]
    base, fork = calls[1], calls[2]
    assert base[2].startswith(f"SYS\n\n{GUIDE}\n\n") and "LINES" not in base[2]
    assert fork[2] == "LINES1" and fork[1][-2:] == ["S1", "-"]
    assert "sandbox_mode=read-only" in fork[1] and "--ephemeral" in fork[1]
    assert all(r.replies[1].text == "Hello" for r in results)


def test_a_fork_counts_only_its_own_tokens_and_the_opening_call_carries_the_base(codex):
    runner, _ = make()
    _, opened, later = [runner.translate(req()) for _ in range(3)]
    assert (opened.tokens_in, opened.tokens_cached, opened.tokens_out) == (21083, 16368, 72)
    assert (later.tokens_in, later.tokens_cached, later.tokens_out) == (11240, 9840, 67)


def test_another_guide_model_or_short_guide_does_not_share_a_base(codex):
    calls, _ = codex
    runner, _ = make()
    runner.translate(req())
    runner.translate(req(guide="h" * MIN_SHARED_CHARS))
    for _ in range(3):
        runner.translate(req(guide="short"))
    assert set(kinds(calls)) == {"plain"}


def test_a_failed_base_sends_the_prompt_whole_and_is_not_tried_again(codex):
    calls, fails = codex
    fails["base"] = "boom"
    runner, _ = make()
    for _ in range(3):
        assert runner.translate(req()).replies
    assert kinds(calls) == ["plain", "base", "plain", "plain"]


def test_a_failed_fork_sends_the_prompt_whole_and_drops_the_base(codex):
    calls, fails = codex
    fails["fork"] = "unknown session"
    runner, deleted = make()
    for _ in range(3):
        assert runner.translate(req()).replies
    assert kinds(calls) == ["plain", "base", "fork", "plain", "plain"] and deleted == ["S1"]


def test_a_quota_hit_in_a_fork_is_reported_once(codex):
    calls, fails = codex
    fails["fork"] = "You've hit your usage limit."
    runner, deleted = make(usage=lambda path: [])
    runner.translate(req())
    with pytest.raises(RunnerError) as info:
        runner.translate(req())
    assert info.value.reason == "quota" and kinds(calls) == ["plain", "base", "fork"] and deleted == []


@pytest.mark.parametrize("failing", ["base", "fork"])
def test_a_stop_starts_no_further_call(codex, failing):
    calls, fails = codex
    runner, _ = make()
    runner.translate(req())
    fails[failing] = "killed"
    stopped = Event()
    stopped.set()
    with proc.owned_by(("p", 1), stopped), pytest.raises(RunnerError):
        runner.translate(req())
    assert kinds(calls)[-1] == failing


def test_the_guard_still_reads_the_whole_prompt(codex):
    calls, _ = codex
    runner, _ = make(guard=True)
    with pytest.raises(RunnerError):
        runner.translate(req(lines="オナニー"))
    assert calls == []


def test_an_idle_base_is_deleted_and_opened_again(codex):
    calls, _ = codex
    now = [0.0]
    runner, deleted = make(clock=lambda: now[0])
    runner.translate(req()); runner.translate(req())
    now[0] = IDLE_S - 1
    runner.translate(req())
    now[0] = 2 * IDLE_S - 2  # used within the window, so still leased
    runner.translate(req())
    assert deleted == []
    now[0] = 4 * IDLE_S
    runner.translate(req()); runner.translate(req())
    assert deleted == ["S1"] and kinds(calls)[-3:] == ["plain", "base", "fork"]


def test_a_call_made_while_the_base_opens_goes_whole():
    sessions = BaseSessions(delete=lambda b: None)
    base, inner = Base("codex", "S1", {}), []

    def opener():
        inner.append(sessions.lease("k", opener, 0.0))
        return base

    assert sessions.lease("k", opener, 0.0) == (None, False)
    assert sessions.lease("k", opener, 0.0) == (base, True)
    assert inner == [(None, False)] and sessions.lease("k", opener, 0.0) == (base, False)


@pytest.mark.parametrize("template", [DRAFT_USER, REVIEW_USER, FLUENCY_USER])
def test_the_stable_part_of_a_default_template_ends_with_the_style_guide(template):
    values = {name: f"<{name}>" for name in ("source_lang", "target_lang", "characters", "glossary", "history", "preview", "lines", "term_rule")}
    values["style_guide"] = "THE GUIDE"
    assert render(template, values)[:stable_chars(template, values)].endswith("THE GUIDE")


@pytest.mark.parametrize("template", ["{{lines}}", "{{lines}}\n{{style_guide}}"])
def test_a_template_with_no_guide_or_lines_before_it_shares_nothing(template):
    assert stable_chars(template, {"lines": "x", "style_guide": "g"}) == 0
