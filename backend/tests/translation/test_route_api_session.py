"""A route's conversation on an API runner: held here and sent again whole with each message."""

import json

import httpx
import pytest

from app.core.config import RunnerConfig
from app.translation.route_api_session import ApiRouteSession
from app.translation.runners import ApiRunner, ChunkRequest, Reply, RunnerError

START = "GUIDE, STORY SO FAR"
KEY = "sk-very-secret"


def parse(reply, ids):
    if not reply.startswith("{"):
        raise RunnerError("no usable answer")
    return {i: Reply(json.loads(reply).get(str(i), "kept"), "why") for i in ids}


def ask(text="ROWS", system=""):
    return ChunkRequest(system=system, user=text, line_ids=(1, 2), parse=parse)


class Server:
    """Answers with the next of `answers`: a text, or a status code."""

    def __init__(self, *answers, base_url="https://openrouter.ai/api/v1", **config):
        self.answers, self.bodies = list(answers), []
        self.config = RunnerConfig(name="ds", base_url=base_url, model="deepseek", **config)

    def __call__(self, request):
        self.bodies.append(json.loads(request.content))
        answer = self.answers.pop(0) if self.answers else "{}"
        if isinstance(answer, int):
            return httpx.Response(answer, text=f"no, {KEY}")
        usage = {"prompt_tokens": 100, "completion_tokens": 7, "cost": 0.002, "prompt_tokens_details": {"cached_tokens": 80}}
        message = {"role": "assistant", "content": answer, "reasoning": "long thoughts"}
        return httpx.Response(200, json={"choices": [{"message": message}], "usage": usage})

    def session(self):
        runner = ApiRunner(self.config, KEY, httpx.MockTransport(self), sleep=lambda s: None)
        return ApiRouteSession(runner, START)

    def said(self, at=-1):
        return [(m["role"], m["content"]) for m in self.bodies[at]["messages"]]


def test_each_message_carries_the_conversation_so_far():
    server = Server('{"1": "He left."}', "{}")
    session = server.session()
    first = session.translate(ask("ROWS 1", system="RULES"))
    session.translate(ask("ROWS 2"))
    assert server.said(0) == [("system", START), ("user", "RULES\n\nROWS 1")]
    assert server.said(1) == [*server.said(0), ("assistant", '{"1": "He left."}'), ("user", "ROWS 2")]
    assert {i: r.text for i, r in first.replies.items()} == {1: "He left.", 2: "kept"}
    assert all(m.keys() == {"role", "content"} for m in server.bodies[1]["messages"])  # never the reasoning


def test_the_tokens_the_cache_and_the_cost_are_those_of_the_call():
    result = Server("{}").session().translate(ask())
    assert (result.tokens_in, result.tokens_cached, result.tokens_out, result.cost) == (100, 80, 7, 0.002)
    assert result.model == "deepseek" and result.diagnostic_response == "{}" and result.diagnostic_reason is None


@pytest.mark.parametrize("bad", ["no JSON here", "", None, 400])
def test_a_message_without_a_usable_answer_leaves_the_conversation_as_it_was(bad):
    server = Server("{}", bad, "{}")
    session = server.session()
    session.translate(ask("ROWS 1"))
    with pytest.raises(RunnerError) as info:
        session.translate(ask("ROWS 2"))
    assert KEY not in f"{info.value} {info.value.detail} {info.value.diagnostic_response}"
    session.translate(ask("ROWS 2"))
    assert server.said(2) == server.said(1) == [("system", START), ("user", "ROWS 1"), ("assistant", "{}"), ("user", "ROWS 2")]


def test_an_unusable_answer_is_a_failure_that_shows_what_came_back():
    with pytest.raises(RunnerError) as info:
        Server("no JSON here").session().translate(ask())
    assert (info.value.reason, info.value.diagnostic_response) == ("failed", "no JSON here")


def test_openrouter_keeps_a_conversation_with_one_provider():
    server = Server()
    one, other = server.session(), server.session()
    for session in (one, one, other):
        session.translate(ask())
    first, again, second = (body["session_id"] for body in server.bodies)
    assert first == again != second


def test_another_server_gets_no_field_it_may_not_know():
    server = Server(base_url="http://localhost:1234/v1")
    server.session().translate(ask())
    assert server.bodies[0].keys() == {"model", "messages", "response_format"}


def test_the_runner_s_json_and_reasoning_settings_apply():
    server = Server(json_mode=False, reasoning="high")
    server.session().translate(ask())
    assert "response_format" not in server.bodies[0] and server.bodies[0]["reasoning"] == {"effort": "high"}
