"""Route review inside a whole run, started and continued through the API."""

import json
import re
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.answer_stages import answer_stages
from app.core.config import RunnerConfig
from app.db.models import AiResponse, GlossaryEntry, Job, JobEvent, Line, Project, ScriptFile
from app.db.session import _fail_interrupted_jobs
from app.translation import ladder, route_agy_session
from app.translation.agy_runner import AgyRunner
from app.translation.codex_runner import CodexRunner
from app.translation.runners import ApiRunner, Reply, RunnerError
from tests.api.test_continue_run import Draft, Escalate, Fluency, Review, run  # noqa: F401  `run` is a fixture
from tests.repeat_helpers import SCENE, add_script
from tests.translation.route_world import NOTE, codex, rewrite  # noqa: F401  `codex` is a fixture
from tests.translation.test_route_judge import Judge
from tests.translation.test_route_select import BROKEN

FLAG = {"action": "flag", "note": "Who speaks?"}


def polish(text):
    return {"action": "rewrite", "text": text, "note": "n"}


def listed(runners):
    """Every call of the run in order: the runner's slot and the lines it was asked about."""
    calls = []
    for slot, runner in runners.items():
        if runner is None:  # the slot is off
            continue

        def translate(req, on_retry=None, *, slot=slot, answer=runner.translate):
            calls.append((slot, list(req.line_ids)))
            return answer(req, on_retry)
        runner.translate = translate
    return calls


# --- the switch off, or on without routes ---

# Written down from a run of the code before Route review came into it, all but the prompt sizes: a new default prompt
# changes those.
CALLS = [
    ("draft", [1, 2]),  # the names of the two speakers
    ("draft", [1, 2]), ("draft", [3, 4]), ("draft", [5, 6]), ("draft", [7]), ("draft", [8, 9]), ("draft", [10]),
    ("review", [1, 2]), ("review", [3, 4]), ("review", [5, 6]), ("review", [7]), ("review", [8, 9]), ("review", [10]),
    ("fluency", [1, 3]), ("fluency", [4, 5]), ("fluency", [6, 7]), ("fluency", [8, 9]), ("fluency", [10]),
    ("autofix", [1, 10]),
    ("review", [9, 10]),
    ("escalate", [1, 2]),
]
LOG = [
    ("draft", "Run started"),
    ("draft", "Naming 2 speakers"),
    ("draft", "Could not name 2 speakers (no usable reply). Drafting goes on."),
    ("draft", "Reply in 0.0 s: speaker names"),
    ("draft", "Draft: 10 lines, 6 chunks of up to 2 lines"),
    ("draft", "Chunk 1 of 6 sent: scenario/first.ks, lines 0 to 1, fake (fake-model)"),
    ("draft", "Context: 0 lines before, 3 after, style guide off, prompt ~N tokens"),
    ("draft", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("draft", "Translated 2 lines"),
    ("qc", "Checked 2 lines: 1 clean, 1 with errors (#1)"),
    ("draft", "Chunk 2 of 6 sent: scenario/first.ks, lines 2 to 3, fake (fake-model)"),
    ("draft", "Context: 2 lines before, 3 after, style guide off, prompt ~N tokens"),
    ("draft", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("draft", "Translated 2 lines"),
    ("qc", "Checked 2 lines: 2 clean, 0 with errors"),
    ("draft", "Chunk 3 of 6 sent: scenario/first.ks, lines 4 to 5, fake (fake-model)"),
    ("draft", "Context: 4 lines before, 1 after, style guide off, prompt ~N tokens"),
    ("draft", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("draft", "Translated 2 lines"),
    ("qc", "Checked 2 lines: 2 clean, 0 with errors"),
    ("draft", "Chunk 4 of 6 sent: scenario/first.ks, lines 6 to 6, fake (fake-model)"),
    ("draft", "Context: 6 lines before, 0 after, style guide off, prompt ~N tokens"),
    ("draft", "Reply in 0.0 s: 1 lines, 100 tokens in, 20 out"),
    ("draft", "Translated 1 lines"),
    ("qc", "Checked 1 lines: 1 clean, 0 with errors"),
    ("draft", "Chunk 5 of 6 sent: nana_a_01.ks, lines 0 to 1, fake (fake-model)"),
    ("draft", "Context: 0 lines before, 1 after, style guide off, prompt ~N tokens"),
    ("draft", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("draft", "Translated 2 lines"),
    ("qc", "Checked 2 lines: 2 clean, 0 with errors"),
    ("draft", "Chunk 6 of 6 sent: nana_a_01.ks, lines 2 to 2, fake (fake-model)"),
    ("draft", "Context: 2 lines before, 0 after, style guide off, prompt ~N tokens"),
    ("draft", "Reply in 0.0 s: 1 lines, 100 tokens in, 20 out"),
    ("draft", "Translated 1 lines"),
    ("qc", "Checked 1 lines: 0 clean, 0 with errors"),
    ("review", "Review: 10 lines, 6 chunks of up to 2 lines"),
    ("review", "Chunk 7 of 12 sent: scenario/first.ks, lines 0 to 1, fake-review (fake-review-model)"),
    ("review", "Context: 0 lines before, 3 after, style guide off, prompt ~N tokens"),
    ("review", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("review", "Flagged #2"),
    ("review", "Chunk 8 of 12 sent: scenario/first.ks, lines 2 to 3, fake-review (fake-review-model)"),
    ("review", "Context: 2 lines before, 3 after, style guide off, prompt ~N tokens"),
    ("review", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("review", "Chunk 9 of 12 sent: scenario/first.ks, lines 4 to 5, fake-review (fake-review-model)"),
    ("review", "Context: 4 lines before, 1 after, style guide off, prompt ~N tokens"),
    ("review", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("review", "Chunk 10 of 12 sent: scenario/first.ks, lines 6 to 6, fake-review (fake-review-model)"),
    ("review", "Context: 6 lines before, 0 after, style guide off, prompt ~N tokens"),
    ("review", "Reply in 0.0 s: 1 lines, 100 tokens in, 20 out"),
    ("review", "Chunk 11 of 12 sent: nana_a_01.ks, lines 0 to 1, fake-review (fake-review-model)"),
    ("review", "Context: 0 lines before, 1 after, style guide off, prompt ~N tokens"),
    ("review", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("review", "Chunk 12 of 12 sent: nana_a_01.ks, lines 2 to 2, fake-review (fake-review-model)"),
    ("review", "Context: 2 lines before, 0 after, style guide off, prompt ~N tokens"),
    ("review", "Reply in 0.0 s: 1 lines, 100 tokens in, 20 out"),
    ("review", "Review: 10 lines, 9 kept, 0 rewritten, 0 restored, 1 flagged"),
    ("fluency", "Fluency: 9 lines, 5 chunks of up to 2 lines"),
    ("fluency", "Chunk 13 of 17 sent: scenario/first.ks, lines 0 to 2, fake-fluency (fake-fluency-model)"),
    ("fluency", "Context: 0 lines before, 4 after, style guide off, prompt ~N tokens"),
    ("fluency", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("fluency", "Chunk 14 of 17 sent: scenario/first.ks, lines 3 to 4, fake-fluency (fake-fluency-model)"),
    ("fluency", "Context: 3 lines before, 2 after, style guide off, prompt ~N tokens"),
    ("fluency", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("fluency", "Chunk 15 of 17 sent: scenario/first.ks, lines 5 to 6, fake-fluency (fake-fluency-model)"),
    ("fluency", "Context: 5 lines before, 0 after, style guide off, prompt ~N tokens"),
    ("fluency", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("fluency", "Chunk 16 of 17 sent: nana_a_01.ks, lines 0 to 1, fake-fluency (fake-fluency-model)"),
    ("fluency", "Context: 0 lines before, 1 after, style guide off, prompt ~N tokens"),
    ("fluency", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("fluency", "Rewrote #9"),
    ("fluency", "Chunk 17 of 17 sent: nana_a_01.ks, lines 2 to 2, fake-fluency (fake-fluency-model)"),
    ("fluency", "Context: 2 lines before, 0 after, style guide off, prompt ~N tokens"),
    ("fluency", "Reply in 0.0 s: 1 lines, 100 tokens in, 20 out"),
    ("fluency", "Fluency: 9 lines, 8 kept, 1 rewritten, 0 flagged"),
    ("autofix", "Auto-fix: 2 lines with QC issues, 1 chunk"),
    ("autofix", "Chunk 18 of 18 sent: 2 lines from 2 files, fake (fake-model)"),
    ("autofix", "Context: 2 lines before each line, style guide off, prompt ~N tokens"),
    ("autofix", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("autofix", "Kept #1 as it was"),
    ("autofix", "Repaired #10: Japanese left"),
    ("qc", "Checked 1 repaired lines: 1 clean, 0 still with issues"),
    ("autofix", "Auto-fix: 2 lines, 1 repaired (1 now clean), 1 kept as they were"),
    ("review", "Re-review: 2 lines, 1 chunk"),
    ("review", "Chunk 19 of 19 sent: nana_a_01.ks, lines 1 to 2, fake-review (fake-review-model)"),
    ("review", "Context: 1 lines before, 0 after, style guide off, prompt ~N tokens"),
    ("review", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("review", "Re-review: 2 lines, 2 kept, 0 rewritten, 0 restored, 0 flagged"),
    ("escalate", "Escalate: 2 lines, 1 chunk"),
    ("escalate", "Chunk 20 of 20 sent: scenario/first.ks, lines 0 to 1, fake-escalate (fake-escalate-model)"),
    ("escalate", "Context: 0 lines before, 5 after, style guide off, prompt ~N tokens"),
    ("escalate", "Reply in 0.0 s: 2 lines, 100 tokens in, 20 out"),
    ("escalate", "Flagged #1"),
    ("escalate", "Flagged #2"),
    ("escalate", "Escalate: 2 lines, 0 kept, 0 rewritten, 2 flagged, 0 blocked"),
    ("draft", "Accepted 8 lines"),
]
STRIP = [("draft", 10, 10), ("review", 10, 10), ("fluency", 9, 9), ("qc", 10, None), ("autofix", 2, 2),
         ("rereview", 2, 2), ("escalate", 2, 2)]


class DraftLeavingJapanese(Draft):
    """Line 10 comes back untranslated, so Auto-fix has something to repair."""

    def translate(self, req, on_retry=None):
        result = super().translate(req, on_retry)
        left = {10: Reply("終わり", None)} if 10 in req.line_ids else {}
        return replace(result, replies={**result.replies, **left})


@pytest.mark.parametrize("switch, has_routes", [(None, False), (False, True), (True, False)],
                         ids=["never set", "switch off", "no routes"])
def test_without_the_switch_or_without_routes_a_run_is_the_one_it_was(run, switch, has_routes):  # noqa: F811
    with run.ctx.Session() as db:
        add_script(db, "nana_a_01.ks", ["彼女は笑った。", "雨が降る。", "終わり。"])
        scripts = [file_id for (file_id,) in db.query(ScriptFile.id)]
    routes = [{"name": "Nana", "before": [], "scripts": scripts}] if has_routes else []
    if switch is not None:
        assert run.client.patch(f"/api/projects/{run.slug}", json={"route_review": switch, "routes": routes}).is_success
    fluency = Fluency({9: polish("It rains.")})
    calls = listed(run.use(draft=DraftLeavingJapanese(), review=Review({2: FLAG}), fluency=fluency))
    jid = run.start()
    assert calls == CALLS
    with run.ctx.Session() as db:
        events = db.query(JobEvent).order_by(JobEvent.id)
        assert [(e.stage, re.sub(r"~[\d,]+ tokens", "~N tokens", e.message)) for e in events] == LOG
    job = run.job(jid)
    assert job["status"] == "done"
    assert [(s["key"], s["done"], s["total"]) for s in job["stages"]] == STRIP


# --- the switch on ---


TURNED_OFF = "lines not read with the route: Read-through was turned off"


class Halting(Escalate):
    """No call gets an answer. For Auto-fix and Escalate."""

    def translate(self, req, on_retry=None):
        raise RunnerError("no answer", reason="failed")


class CodexReview(Review, CodexRunner):
    """The Review runner of a run with routes: Review and Re-review are answered as `Review` does, a route's session by
    the fake Codex."""

    def __init__(self, codex, actions=None):
        config = RunnerConfig(name="cx", type="codex", model="gpt-6.2-sol", timeout_s=600, max_concurrency=1)
        CodexRunner.__init__(self, config, "codex", clock=lambda: codex.now, guard=True, usage=lambda path: [])
        Review.__init__(self, actions)


class Play:
    """A project with the sample script, which is in no route, and the route Nana, whose script holds `done` accepted
    lines after the `count` to translate."""

    def __init__(self, run, codex, count=270, done=0):
        self.run, self.codex, self.ctx, self.plain = run, codex, run.ctx, run.ids
        with self.ctx.Session() as db:
            ids = add_script(db, "nana_01.ks", [f"ナナの{n}行目" for n in range(count + done)])
            self.nana = ids[:count]
            for n, line_id in enumerate(ids[count:]):
                line = db.get(Line, line_id)
                line.status, line.translation = "accepted", f"Nana's old line {n}."
            db.commit()
            self.script = db.get(Line, self.nana[0]).file_id
        self.set(route_review=True, routes=[{"name": "Nana", "before": [], "scripts": [self.script]}])
        self.use()

    def set(self, **fields):
        assert self.run.client.patch(f"/api/projects/{self.run.slug}", json=fields).is_success

    def use(self, actions=None, **runners):
        self.calls = listed(self.run.use(**{"review": CodexReview(self.codex, actions), **runners}))
        self.codex.calls.clear()
        return self

    def stop(self, *_):
        with self.ctx.Session() as db:
            db.query(Job).update({"status": "cancelled"})
            db.commit()

    def go_on(self, jid, **runners):
        """Continue with fresh runners, so only the calls after it are counted."""
        self.use(**runners)
        reply = self.run.go_on(jid)
        assert reply.status_code == 200, reply.text

    def asked(self, slot):
        return [i for name, ids in self.calls for i in ids if name == slot]

    def read(self, kind="message"):
        return [i for call in self.codex.calls for i in call.ids if call.kind == kind]

    def strip(self, jid):
        return {s["key"]: (s["done"], s["total"]) for s in self.run.job(jid)["stages"]}

    def log(self, jid, stage):
        with self.ctx.Session() as db:
            events = db.query(JobEvent).filter_by(job_id=jid, stage=stage, kind="info").order_by(JobEvent.id)
            return [(event.message, event.line_ids) for event in events]

    def statuses(self, ids):
        with self.ctx.Session() as db:
            return [db.get(Line, line_id).status for line_id in ids]

    def reviews(self, jid):
        """How often each line got a review in the run."""
        with self.ctx.Session() as db:
            return Counter(i for (i,) in db.query(AiResponse.line_id).filter_by(job_id=jid, stage="review"))

    def assert_all_done(self, jid):
        """Every line of the route was reviewed once and accepted, and nothing counts as a failure."""
        reviews = self.reviews(jid)
        assert [reviews[i] for i in self.nana] == [1] * len(self.nana)
        assert set(self.statuses(self.nana)) == {"accepted"}
        job = self.run.job(jid)
        assert job["status"] == "done" and job["log"] == [] and job["chunks_done"] == job["chunks_total"]


@pytest.fixture
def play(run, codex):  # noqa: F811
    return Play(run, codex)


def test_a_route_is_read_after_autofix_and_every_other_line_keeps_its_order(play, codex):  # noqa: F811
    plain, nana = play.plain, play.nana
    play.use({plain[1]: FLAG}, fluency=Fluency({plain[4]: polish("One."), nana[3]: polish("Two."), nana[4]: FLAG}))
    codex.changes = {nana[5]: rewrite("Three."), nana[6]: {"kind": "meaning", "note": NOTE}}
    jid = play.run.start()

    assert play.asked("draft")[2:] == [*plain, *nana] and play.asked("fluency")[-270:] == nana
    assert play.asked("review") == [*plain, plain[4]]  # Review, then the Re-review of what Fluency changed
    assert play.read() == nana and play.read("closing") == [nana[4], nana[6]]
    assert play.asked("escalate") == plain[:2]  # the closing message settled those of the route
    with play.ctx.Session() as db:
        begun = db.query(JobEvent.stage).filter(JobEvent.kind.like("%_queued")).order_by(JobEvent.id)
        assert [stage for (stage,) in begun] == ["review", "fluency", "autofix", "route_review", "review", "escalate"]
        assert db.get(Line, nana[5]).translation == "Three."
    play.assert_all_done(jid)
    assert play.strip(jid) == {
        "draft": (277, 277), "review": (7, 7), "fluency": (276, 276), "qc": (277, None), "autofix": (1, 1),
        "route_review": (270, 270), "rereview": (1, 1), "escalate": (2, 2),
    }


def test_a_run_accepts_the_route_lines_whose_wording_the_judge_allows(play, codex):  # noqa: F811
    with play.ctx.Session() as db:
        db.add(GlossaryEntry(source_term="夜学", target_term="night school", category="concept", kind="fixed"))
        for line_id in play.nana[:2]:
            db.get(Line, line_id).source_raw = "夜学は今日からだ。"
        project = db.query(Project).one()
        project.stage_runners = {**project.stage_runners, "judge": "judge"}
        db.commit()
    lessons = Fluency({line_id: polish("Night classes start today.") for line_id in play.nana[:2]})
    judge = Judge({"wording": "night classes", "when": "the lessons", "text": "Not the place."})
    jid = play.use(fluency=lessons, judge=judge).run.start()
    assert len(judge.requests) == 1 and play.read("closing") == play.nana[:2]
    assert not set(play.asked("escalate")) & set(play.nana)
    play.assert_all_done(jid)


class ApiReview(Review, ApiRunner):
    """As `CodexReview`, with a server that rewrites one line and keeps the others."""

    def __init__(self, fix):
        def server(request):
            answer = json.dumps(fix) if f"[{next(iter(fix))}, " in request_text(request) else "{}"
            return httpx.Response(200, json={"choices": [{"message": {"content": answer}}]})

        def request_text(request):
            return json.loads(request.content)["messages"][-1]["content"]
        config = RunnerConfig(name="ds", base_url="http://x/v1", model="deepseek", max_concurrency=1)
        ApiRunner.__init__(self, config, None, httpx.MockTransport(server), sleep=lambda s: None)
        Review.__init__(self)


class AgyReview(Review, AgyRunner):
    """As `CodexReview`, on the fake `agy acp`, which rewrites a line in its first answer."""

    def __init__(self, fix, folder, monkeypatch):
        real = route_agy_session._argv
        fake = [sys.executable, str(Path(__file__).parents[1] / "fake_agy_acp.py"), str(folder)]
        monkeypatch.setattr(route_agy_session, "_argv", lambda path: [*fake, *real(path)[1:]])
        (folder / "steps.json").write_text(json.dumps([{"reply": json.dumps(fix)}]), encoding="utf-8")
        AgyRunner.__init__(self, RunnerConfig(name="hy", type="agy", model="hydrogen", timeout_s=30), "agy")
        Review.__init__(self)


@pytest.mark.parametrize("kind", ["api", "agy"])
def test_another_review_runner_reads_the_route_and_its_lines_are_accepted(run, kind, tmp_path, monkeypatch):  # noqa: F811
    play = Play(run, SimpleNamespace(calls=[], now=0.0))
    plain, nana = play.plain, play.nana
    fix = {str(nana[5]): rewrite("Three.")}
    play.use(review=ApiReview(fix) if kind == "api" else AgyReview(fix, tmp_path, monkeypatch))
    jid = play.run.start()

    assert play.asked("review") == plain  # no Review and no Re-review of the route
    assert not set(play.asked("escalate")) & set(nana)
    with play.ctx.Session() as db:
        assert db.get(Line, nana[5]).translation == "Three."
    play.assert_all_done(jid)
    assert play.strip(jid)["route_review"] == (270, 270)
    with play.ctx.Session() as db:
        named = {stage: {a.line_id for a in answer_stages(db, [*plain, *nana]) if a.stage == stage}
                 for stage in ("review", "route_review")}
    assert named == {"review": set(plain), "route_review": set(nana)}


def test_lines_that_no_session_read_get_their_first_review_in_the_rereview(run, codex):  # noqa: F811
    """Nothing was repaired in this run, so without them there would be no Re-review."""
    play = Play(run, codex, count=40, done=60)
    jid = run.start()
    assert codex.calls == []
    assert play.asked("review") == [*play.plain, *play.nana]
    assert play.strip(jid)["route_review"] == (0, 40) and play.strip(jid)["rereview"] == (40, 40)
    states = {stage["key"]: stage["state"] for stage in run.job(jid)["stages"]}
    assert states.pop("route_review") == "skipped" and set(states.values()) == {"done"}
    play.assert_all_done(jid)
    with play.ctx.Session() as db:  # as History and Scripts name them
        ran = {(answer.line_id, answer.stage) for answer in answer_stages(db, [*play.plain, *play.nana])}
    assert {(i, "review") for i in play.plain} | {(i, "rereview") for i in play.nana} == {
        (i, stage) for i, stage in ran if stage != "escalate"}


def test_a_rereview_with_unread_lines_does_not_send_what_stands_around_a_copied_scene_as_one(run, codex):  # noqa: F811
    with run.ctx.Session() as db:
        add_script(db, "a.ks", SCENE)
        around = add_script(db, "b.ks", ["朝だ。", "起きた。", *SCENE, "夜だ。", "寝た。", *(f"昔の{n}" for n in range(5))])
        for line_id in around[-5:]:  # done before, so the run has only a few lines of the script and opens no session
            line = db.get(Line, line_id)
            line.status, line.translation = "accepted", "Long ago."
        db.commit()
        script = db.get(Line, around[0]).file_id
    play = Play(run, codex, count=1)
    play.set(routes=[{"name": "B", "before": [], "scripts": [script]}])
    run.start()
    assert [ids for slot, ids in play.calls if slot == "review"][-2:] == [around[:2], around[-7:-5]]


def test_a_rereview_of_repairs_alone_sends_them_as_it_always_did(run, codex):  # noqa: F811
    with run.ctx.Session() as db:
        add_script(db, "a.ks", SCENE)
        around = add_script(db, "b.ks", ["朝だ。", "起きた。", *SCENE, "夜だ。", "寝た。"])
    play = Play(run, codex)
    play.use(fluency=Fluency({around[1]: polish("Up."), around[-2]: polish("Night.")}))
    run.start()
    assert [ids for slot, ids in play.calls if slot == "review"][-1] == [around[1], around[-2]]


@pytest.fixture
def guarded(play):
    """The lines the content guard keeps out of a route of 300: an explicit one with 15 on either side, and an h-scene
    script."""
    assert play.run.client.put("/api/settings/cli-content-guard", json={"cli": "codex", "enabled": True}).is_success
    with play.ctx.Session() as db:
        db.get(Line, play.nana[100]).source_raw = "ナナの精液"
        scene = add_script(db, "nana_h01.ks", [f"夜の{n}行目" for n in range(30)])
        scripts = [play.script, db.get(Line, scene[0]).file_id]
    play.set(routes=[{"name": "Nana", "before": [], "scripts": scripts}])
    return [*play.nana[85:116], *scene]


STAY_OUT = ("61 lines of the routes stay out of the session because of the content guard: Review and Escalate take them "
            "as usual")


def test_the_log_names_the_route_lines_the_content_guard_keeps_out(play, codex, guarded):  # noqa: F811
    """First Review has read them by the time Route review starts, so no stage would take them any more."""
    jid = play.run.start()
    assert play.asked("review") == [*play.plain, *guarded]
    assert play.read() == [i for i in play.nana if i not in guarded] and len(play.read()) == 239
    assert [event for event in play.log(jid, "route_review") if "content guard" in event[0]] == [(STAY_OUT, guarded)]
    assert play.strip(jid)["route_review"] == (239, 239)
    play.assert_all_done(jid)


def test_continue_does_not_name_them_again(play, codex, guarded):  # noqa: F811
    codex.steps["message"] = [{"during": play.stop}]
    jid = play.run.start()
    play.go_on(jid)
    assert [event for event in play.log(jid, "route_review") if "content guard" in event[0]] == [(STAY_OUT, guarded)]
    play.assert_all_done(jid)


# --- Stop and Continue ---


def test_a_whole_run_stopped_in_the_middle_of_a_route_and_continued(play, codex):  # noqa: F811
    """The Stop button kills the message that is out, so its lines are the first ones asked after Continue."""
    jobs = f"/api/projects/{play.run.slug}/jobs"

    def press(call):
        jid = play.run.client.get(f"{jobs}/latest").json()["id"]
        assert play.run.client.post(f"{jobs}/{jid}/stop").is_success
    codex.steps["message"] = [{}, {"code": 1, "during": press}]
    jid = play.run.start()
    assert play.run.job(jid)["status"] == "cancelled"
    assert play.read() == play.nana[:180] and sorted(play.reviews(jid)) == [*play.plain, *play.nana[:90]]

    play.go_on(jid)
    assert play.read() == play.nana[90:]
    assert play.asked("draft") + play.asked("review") + play.asked("fluency") == []
    assert play.strip(jid)["route_review"] == (270, 270)
    play.assert_all_done(jid)


def test_a_run_a_server_restart_ended_in_the_middle_of_a_route_can_continue(play, codex):  # noqa: F811
    codex.steps["message"] = [{"during": play.stop}]
    jid = play.run.start()
    with play.ctx.Session() as db:
        job = db.get(Job, jid)
        job.status, job.finished_at = "running", None
        db.commit()
    _fail_interrupted_jobs(play.ctx.Session)
    assert play.run.job(jid)["status"] == "failed"
    play.go_on(jid)
    assert play.read() == play.nana[90:]
    play.assert_all_done(jid)


def test_a_line_whose_closing_message_a_stop_kept_back_goes_to_escalate(play, codex):  # noqa: F811
    doubted = play.nana[7]
    codex.changes = {doubted: {"kind": "meaning", "note": NOTE}}
    codex.steps["message"] = [{}, {}, {"during": play.stop}]
    jid = play.run.start()
    assert play.read() == play.nana and play.read("closing") == []
    play.go_on(jid, escalate=Escalate({doubted: {"action": "keep", "note": "She does."}}))
    assert codex.calls == [] and doubted in play.asked("escalate")
    play.assert_all_done(jid)


@pytest.mark.parametrize("last_call", [False, True])
def test_a_rereview_with_unread_lines_goes_on_where_it_was_stopped(run, codex, last_call):  # noqa: F811
    play = Play(run, codex, count=40, done=60)
    fluency = {} if last_call else {play.plain[4]: polish("One.")}
    review = CodexReview(codex)
    review.after = 3  # Review's only call, and two of the Re-review
    play.use(review=review, fluency=Fluency(fluency))
    jid = run.start()
    first = play.asked("review")[7:]
    assert run.job(jid)["status"] == "cancelled" and len(first) == (40 if last_call else 31)

    play.go_on(jid)
    assert sorted(first + play.asked("review")) == sorted([*fluency, *play.nana])
    assert play.strip(jid)["rereview"] == (40 + len(fluency), 40 + len(fluency))
    counts = f"Re-review: {40 + len(fluency)} lines, {40 + len(fluency)} kept"
    assert play.log(jid, "review")[-1][0].startswith(counts)
    play.assert_all_done(jid)


def test_with_the_switch_turned_off_continue_gives_the_rest_a_review(play, codex):  # noqa: F811
    codex.steps["message"] = [{"during": play.stop}]
    jid = play.run.start()
    play.set(route_review=False)
    play.go_on(jid, review=Review())  # a runner that is not Codex is fine then
    assert codex.calls == [] and play.asked("review") == play.nana[90:]
    assert play.strip(jid)["route_review"] == (90, 270) and play.strip(jid)["rereview"] == (180, 180)
    assert play.log(jid, "route_review")[-1] == (f"180 {TURNED_OFF}", play.nana[90:])
    play.assert_all_done(jid)


def test_a_switch_turned_off_before_review_still_leaves_the_routes_to_the_rereview(play, codex):  # noqa: F811
    draft = Draft()
    draft.after = 1
    play.use(draft=draft)
    jid = play.run.start()
    play.set(route_review=False)
    play.go_on(jid, review=Review())
    assert codex.calls == [] and play.asked("review") == [*play.plain, *play.nana]
    assert "route_review" not in play.strip(jid)
    assert play.log(jid, "route_review") == [(f"270 {TURNED_OFF}", play.nana)]
    play.assert_all_done(jid)


def test_a_switch_turned_on_since_the_start_changes_nothing_in_that_run(play, codex):  # noqa: F811
    play.set(route_review=False)
    draft = Draft()
    draft.after = 1
    play.use(draft=draft, review=Review())
    jid = play.run.start()
    play.set(route_review=True)
    play.go_on(jid, review=Review())
    assert codex.calls == [] and play.asked("review") == [*play.plain, *play.nana]
    assert "route_review" not in play.strip(jid) and "rereview" not in play.strip(jid)
    assert play.log(jid, "route_review") == []
    play.assert_all_done(jid)


@pytest.mark.parametrize("halts_in", [None, "autofix", "escalate"])
def test_with_review_off_too_the_unread_lines_wait_for_a_review(play, codex, monkeypatch, halts_in):  # noqa: F811
    review = CodexReview(codex)
    review.after = 1  # the plain lines have their Review
    play.use(review=review)
    jid = play.run.start()
    play.set(route_review=False)
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 1)
    play.go_on(jid, review=None, **({halts_in: Halting()} if halts_in else {}))
    assert play.run.job(jid)["status"] == ("failed" if halts_in else "done")
    assert set(play.statuses(play.nana)) == {"drafted"} and set(play.statuses(play.plain[1:])) == {"accepted"}
    assert play.log(jid, "draft")[-1][0] == "270 lines awaiting review"
    assert play.run.job(jid)["summary"]["unreviewed"] == 270


def test_with_review_off_too_the_lines_outside_the_routes_are_accepted_unreviewed_as_ever(play, codex):  # noqa: F811
    draft = Draft()
    draft.after = 1  # stopped before any Review
    play.use(draft=draft)
    jid = play.run.start()
    play.set(route_review=False)
    play.go_on(jid, review=None)
    assert play.asked("review") == [] and codex.calls == []
    assert set(play.statuses(play.plain[1:])) == {"accepted"} and set(play.statuses(play.nana)) == {"drafted"}


def test_an_unread_line_that_escalate_settled_is_accepted_and_one_it_flagged_is_not(play, codex):  # noqa: F811
    settled, doubted = play.nana[100], play.nana[101]
    play.use(fluency=Fluency({settled: FLAG, doubted: FLAG}))
    codex.steps["message"] = [{"during": play.stop}]
    jid = play.run.start()
    play.set(route_review=False)
    play.go_on(jid, review=None, escalate=Escalate({settled: {"action": "keep", "note": "She does."}, doubted: FLAG}))
    assert play.log(jid, "route_review")[-1] == (f"180 {TURNED_OFF}", play.nana[90:])  # those in doubt count too
    accepted = [i for i, status in zip(play.nana, play.statuses(play.nana)) if status == "accepted"]
    assert accepted == [*play.nana[:90], settled]
    assert play.log(jid, "draft")[-1][0] == "178 lines awaiting review"  # the flag of the other one is for Triage


def test_an_unread_line_that_no_longer_parses_waits_too(run, codex):  # noqa: F811
    play = Play(run, codex, count=2)
    review = CodexReview(codex)
    review.after = 1
    play.use(review=review)
    jid = run.start()
    play.set(route_review=False)
    with play.ctx.Session() as db:
        db.query(Line).filter(Line.id.in_(play.nana)).update({"source_raw": BROKEN})
        db.commit()
    play.go_on(jid, review=None, fluency=None)  # Fluency cannot read them either, and would hold them for a polish
    assert play.statuses(play.nana) == ["drafted"] * 2
    assert play.log(jid, "draft")[-1][0] == "2 lines awaiting review"


def test_a_run_without_routes_still_accepts_its_lines_when_review_is_off_since(play, codex):  # noqa: F811
    play.set(route_review=False)
    review = Review()
    review.after = 1
    play.use(review=review)
    jid = play.run.start()
    play.go_on(jid, review=None)
    assert set(play.statuses([*play.plain[1:], *play.nana])) == {"accepted"}
    assert play.log(jid, "draft")[-1][0] == "Accepted 276 lines" and play.log(jid, "route_review") == []


@pytest.mark.parametrize("others", [False, True])
def test_a_run_keeps_the_routes_it_started_with(play, codex, others):  # noqa: F811
    codex.steps["message"] = [{"during": play.stop}]
    jid = play.run.start()
    with play.ctx.Session() as db:
        first = db.query(ScriptFile.id).filter_by(relative_path="scenario/first.ks").scalar()
    play.set(routes=[{"name": "Other", "before": [], "scripts": [first]}] if others else [])
    play.go_on(jid)
    assert play.read() == play.nana[90:]
    play.assert_all_done(jid)


def test_continue_refuses_to_go_on_with_a_run_s_routes_when_review_is_off(play, codex):  # noqa: F811
    codex.steps["message"] = [{"during": play.stop}]
    jid = play.run.start()
    before = play.run.job(jid)
    play.set(routes=[])  # the run has its own copy
    play.use(review=None)
    reply = play.run.go_on(jid)
    assert (reply.status_code, reply.json()["detail"]) == (409, "Read-through needs a Review runner.")
    assert play.run.job(jid) == before and play.calls == []
    play.go_on(jid)
    play.assert_all_done(jid)


def test_a_run_whose_scope_holds_no_route_needs_no_review_runner(play, codex):  # noqa: F811
    with play.ctx.Session() as db:
        first = db.query(ScriptFile.id).filter_by(relative_path="scenario/first.ks").scalar()
    play.use(review=None)
    reply = play.run.client.post(f"/api/projects/{play.run.slug}/pipeline", json={"scope": {"file_ids": [first]}})
    assert reply.status_code == 201
    assert codex.calls == [] and set(play.asked("draft")) == set(play.plain)
    assert play.run.job(reply.json()["id"])["status"] == "done"
