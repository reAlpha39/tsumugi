"""The Route review stage on an API runner and on agy: the same routes, messages and answers as on Codex."""

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import RunnerConfig
from app.db.models import Project
from app.translation import route_agy_session
from app.translation.agy_runner import AgyRunner
from app.translation.runners import ApiRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.translation.route_world import World, rewrite
from tests.translation.test_route_select import FLAG, change

FAKE = Path(__file__).parents[1] / "fake_agy_acp.py"


class Model:
    """Answers by the ids it is asked about. `trouble` holds what happens to a call instead, by its number."""

    def __init__(self):
        self.asked, self.changes, self.trouble = [], {}, {}

    def __call__(self, text):
        self.asked.append(text)
        if (trouble := self.trouble.get(len(self.asked))) is not None:
            return trouble() if callable(trouble) else trouble
        ids = [int(i) for i in re.findall(r"^\[{1,2}(\d+), ", text, re.M)]
        if "The route is done." in text:
            return json.dumps(dict.fromkeys(map(str, ids), "keep"))
        return json.dumps({str(i): self.changes[i] for i in ids if i in self.changes})

    def ids(self):
        return [[int(i) for i in re.findall(r"^\[{1,2}(\d+), ", text, re.M)] for text in self.asked]


@pytest.fixture
def model():
    return Model()


@pytest.fixture
def world(project_ctx, db, model):
    db.query(Project).one().parser_config = SAMPLE_CONFIG.to_dict()
    db.commit()
    made = World(project_ctx, db, SimpleNamespace(now=0.0, calls=[]))
    made.bodies = []

    def server(request):
        body = json.loads(request.content)
        made.bodies.append(body["messages"])
        answer = model(body["messages"][-1]["content"])
        if isinstance(answer, int):
            return httpx.Response(answer, text="no")
        return httpx.Response(200, json={"choices": [{"message": {"content": answer}}], "usage": {"prompt_tokens": 9}})

    def runner(workers=1, guard=True):
        config = RunnerConfig(name="ds", base_url="http://x/v1", model="deepseek", max_concurrency=workers)
        return ApiRunner(config, None, httpx.MockTransport(server), sleep=lambda s: None)
    made.runner = runner
    return made


@pytest.fixture
def on_agy(world, tmp_path, monkeypatch):
    """Puts the stage on agy, whose steps a test writes down in advance. Returns that function, and the prompts."""
    real = route_agy_session._argv
    monkeypatch.setattr(route_agy_session, "_argv", lambda path: [sys.executable, str(FAKE), str(tmp_path), *real(path)[1:]])
    config = RunnerConfig(name="hy", type="agy", model="gemini-4-hydrogen-medium", timeout_s=30)
    world.runner = lambda workers=1, guard=True: AgyRunner(config, "agy", guard=guard)

    def prompts():
        lines = map(json.loads, (tmp_path / "seen.jsonl").read_text(encoding="utf-8").splitlines())
        return [m["params"]["prompt"][0]["text"] for m in lines if m.get("method") == "session/prompt"]
    return SimpleNamespace(
        steps=lambda *steps: (tmp_path / "steps.json").write_text(json.dumps(steps), encoding="utf-8"), prompts=prompts)


def test_an_api_runner_reads_routes_in_order_and_settles_the_doubts(world, model):
    opening, nana = world.script("op_01.ks"), world.script("nana_01.ks", 270)
    world.route("Nana", nana, before=["Opening"])
    world.route("Opening", opening)
    change(world.db, nana[0], flags=FLAG)
    model.changes = {opening[3]: rewrite("As read now."), nana[200]: rewrite("He left.")}
    assert world.run() == "done"
    assert model.ids() == [opening, nana[:90], nana[90:180], nana[180:], [nana[0]]]
    start = world.bodies[1][0]
    assert start["role"] == "system" and "As read now." in start["content"]
    assert [len(messages) for messages in world.bodies] == [2, 2, 4, 6, 8]  # each with all that was said before
    assert world.line(nana[200]).translation == "He left."
    assert world.accounted([*opening, *nana]) == []


def test_the_start_of_an_api_session_is_not_counted_with_codex_s_own_tokens(world, model):
    from app.translation.route_prompt import tokens

    world.route("Nana", world.script("nana_01.ks"))
    world.run()
    [told] = [m for m in world.log() if "a session for" in m]
    assert told.endswith(f"start ~{tokens(world.bodies[0][0]['content']):,} tokens")


def test_an_api_message_that_fails_once_goes_out_again(world, model):
    nana = world.script("nana_01.ks", 270)
    world.route("Nana", nana)
    model.trouble = {2: "I would rather talk about the weather."}
    assert world.run() == "done"
    assert model.ids() == [nana[:90], nana[90:180], nana[90:180], nana[180:]]
    assert world.accounted(nana) == [] and len(world.events("retry")) == 1


def test_an_api_runner_that_goes_on_failing_leaves_the_rest_to_the_other_stages(world, model):
    nana = world.script("nana_01.ks", 270)
    world.route("Nana", nana)
    model.trouble = {2: 400, 3: 400}
    assert world.run() == "done"
    assert world.accounted(nana) == nana[90:]
    assert any("180 lines not read with the route: the message failed twice (HTTP 400" in m for m in world.log())


def test_a_stop_ends_an_api_route_after_the_answer_that_is_out(world, model):
    nana = world.script("nana_01.ks", 270)
    world.route("Nana", nana)

    def stop():
        world.set(status="cancelled")
        return "{}"
    model.trouble = {2: stop}
    assert world.run() == "cancelled"
    assert len(model.asked) == 2
    model.trouble = {}
    assert world.run() == "done"
    assert world.accounted(nana) == []


def test_agy_reads_a_route_in_one_conversation(world, on_agy):
    nana = world.script("nana_01.ks", 270)
    world.route("Nana", nana)
    on_agy.steps({"reply": json.dumps({nana[0]: rewrite("He left.")})})
    assert world.run() == "done"
    first, second, third = on_agy.prompts()
    assert first.startswith("Style guide:") and "You are the reviewer" in first
    assert second.startswith("File nana_01.ks, from line 91:") and third.startswith("File nana_01.ks, from line 181:")
    assert world.line(nana[0]).translation == "He left." and world.accounted(nana) == []


@pytest.mark.parametrize("step", [{"exit": True}, {"reply": "I cannot help with that."}])
def test_an_agy_that_is_lost_goes_on_with_the_story_so_far(world, on_agy, step):
    nana = world.script("nana_01.ks", 360)
    world.route("Nana", nana)
    on_agy.steps({"reply": json.dumps({nana[0]: rewrite("He left.")})}, step)
    assert world.run() == "done"
    prompts = on_agy.prompts()
    again = prompts[2]
    assert again.startswith("Style guide:") and "He left." in again and "You are the reviewer" in again
    assert "Nana: agy lost the conversation, so the rest needs a new one" in world.log()
    unread = [] if "exit" in step else nana[90:180]  # what a model refuses is not sent again
    assert world.accounted(nana) == unread


def test_an_agy_that_never_answers_ends_the_route_after_two_tries(world, on_agy):
    nana = world.script("nana_01.ks", 270)
    world.route("Nana", nana)
    on_agy.steps(*[{"exit": True}] * 9)
    assert world.run() == "done"
    assert len(on_agy.prompts()) == 2 and world.accounted(nana) == nana
