import json
from pathlib import Path

import httpx
import pytest

from app.core.config import RunnerConfig
from app.translation.openrouter_batch import BatchClient, BatchError, BatchState, Submitted
from app.translation.runners import ApiRunner, ChunkRequest

DATA = Path(__file__).resolve().parents[1] / "data" / "openrouter_batch"
KEY = "sk-or-secret-1234567890"


def _fixture(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _cfg(**kw):
    kw.setdefault("model", "deepseek/deepseek-v4.1-flash")
    return RunnerConfig(name="x", base_url="https://openrouter.ai/api/v1", **kw)


def _client(handler, key=KEY, **cfg_kw):
    return BatchClient(_cfg(**cfg_kw), key, httpx.MockTransport(handler), sleep=lambda s: None)


def _chat_body(cfg, line_id):
    return ApiRunner(cfg, None)._payload(ChunkRequest("sys", f"user {line_id}", (line_id,)))


def test_submit_body_shape():
    seen = {}

    def handler(req):
        seen["url"], seen["auth"] = str(req.url), req.headers["authorization"]
        seen["raw"] = req.content.decode()
        return httpx.Response(202, json=_fixture("create.json"))

    cfg = _cfg(reasoning="low")
    bodies = [("1", _chat_body(cfg, 1)), ("3", _chat_body(cfg, 3))]
    out = _client(handler, reasoning="low").submit(bodies)
    sent = json.loads(seen["raw"])
    assert list(sent) == ["endpoint", "model", "requests"]
    assert sent["endpoint"] == "/v1/chat/completions"
    assert sent["model"] == "deepseek/deepseek-v4.1-flash:batch"
    assert [r["custom_id"] for r in sent["requests"]] == ["1", "3"]
    # the probe's accepted create used the :batch id as each request's body.model too
    expected = {**bodies[0][1], "model": "deepseek/deepseek-v4.1-flash:batch"}
    assert sent["requests"][0]["body"] == expected
    assert sent["requests"][0]["body"]["reasoning"] == {"effort": "low"}
    assert "response_format" in sent["requests"][0]["body"]
    assert seen["url"] == "https://openrouter.ai/api/v1/batches" and seen["auth"] == f"Bearer {KEY}"
    assert out == [Submitted("batch-1793260180-QMDg1Gf5Q3gQp19v6sX6", ("1", "3"))]


def test_submit_keeps_an_existing_batch_suffix():
    seen = {}

    def handler(req):
        sent = json.loads(req.content)
        seen["model"], seen["body_model"] = sent["model"], sent["requests"][0]["body"]["model"]
        return httpx.Response(202, json=_fixture("create.json"))

    cfg = _cfg(model="a/b:batch")
    _client(handler, model="a/b:batch").submit([("1", _chat_body(cfg, 1))])
    assert seen["model"] == "a/b:batch" and seen["body_model"] == "a/b:batch"


def test_submit_splits_on_413():
    posts = []

    def handler(req):
        ids = [r["custom_id"] for r in json.loads(req.content)["requests"]]
        posts.append(ids)
        if len(posts) == 1:
            return httpx.Response(413, text="too large")
        return httpx.Response(202, json={"id": f"batch-{len(posts)}"})

    out = _client(handler).submit([(str(i), {"messages": []}) for i in range(1, 6)])
    assert posts == [["1", "2", "3", "4", "5"], ["1", "2"], ["3", "4", "5"]]
    assert out == [Submitted("batch-2", ("1", "2")), Submitted("batch-3", ("3", "4", "5"))]


def test_a_failed_split_carries_the_batches_already_created():
    posts = []

    def handler(req):
        posts.append(1)
        if len(posts) == 1:
            return httpx.Response(413, text="too large")
        if len(posts) == 2:
            return httpx.Response(202, json={"id": "batch-a"})
        return httpx.Response(402, text="no credits")

    with pytest.raises(BatchError, match="no credits") as e:
        _client(handler).submit([(str(i), {"messages": []}) for i in range(1, 5)])
    assert e.value.submitted == (Submitted("batch-a", ("1", "2")),)


def test_a_plain_submit_failure_carries_no_batches():
    with pytest.raises(BatchError) as e:
        _client(lambda req: httpx.Response(402, text="no credits")).submit([("1", {})])
    assert e.value.submitted == ()


def test_submit_413_on_one_request_is_fatal():
    with pytest.raises(BatchError) as e:
        _client(lambda req: httpx.Response(413, text="too large")).submit([("1", {"messages": []})])
    assert e.value.fatal


def test_submit_402_is_fatal_with_message():
    with pytest.raises(BatchError, match="insufficient credits") as e:
        _client(lambda req: httpx.Response(402, text=f"insufficient credits for {KEY}")).submit([("1", {})])
    assert e.value.fatal and KEY not in str(e.value) and "***" in str(e.value)


def test_submit_retries_429_then_succeeds():
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "7"})
        return httpx.Response(202, json=_fixture("create.json"))

    client = BatchClient(_cfg(), KEY, httpx.MockTransport(handler), sleep=sleeps.append)
    assert client.submit([("1", {})])[0].id.startswith("batch-")
    assert len(calls) == 2 and sleeps == [7.0]


def test_submit_gives_up_not_fatal_after_server_errors():
    with pytest.raises(BatchError, match="gave up") as e:
        _client(lambda req: httpx.Response(503)).submit([("1", {})])
    assert not e.value.fatal


def test_get_parses_progress_in_flight():
    seen = {}

    def handler(req):
        seen["url"], seen["method"] = str(req.url), req.method
        return httpx.Response(200, json=_fixture("in_progress.json"))

    state = _client(handler).get("batch-1")
    assert seen == {"url": "https://openrouter.ai/api/v1/batches/batch-1", "method": "GET"}
    assert state == BatchState("in_progress", 0, 3, None, None, None)


def test_get_parses_progress_and_results():
    # synthesized: replace with the recorded completed.json when the probe batch finishes
    completion = {"choices": [{"message": {"content": '{"1": "hi"}'}}], "usage": {"prompt_tokens": 5, "cost": 1e-6}}
    body = {
        **_fixture("in_progress.json"),
        "status": "completed",
        "request_counts": {"total": 2, "completed": 1, "failed": 1},
        "usage": {"cost": 0.0042},
        "results": [
            {"custom_id": "1", "response": completion},
            {
                "custom_id": "3",
                "response": None,
                "error": {"code": "invalid_request_error", "message": "max_tokens is greater than the model limit"},
            },
        ],
    }
    state = _client(lambda req: httpx.Response(200, json=body)).get("b")
    assert (state.status, state.done, state.total, state.cost, state.error) == ("completed", 2, 2, 0.0042, None)
    assert state.results == body["results"]


@pytest.mark.parametrize("cost", [-1, "x", True, None])
def test_get_ignores_a_bad_cost(cost):
    body = {"status": "completed", "request_counts": {"total": 1, "completed": 1, "failed": 0}, "results": [], "usage": {"cost": cost}}
    assert _client(lambda req: httpx.Response(200, json=body)).get("b").cost is None


@pytest.mark.parametrize("status", ["failed", "expired", "cancelled"])
def test_get_terminal_statuses(status):
    body = {**_fixture("in_progress.json"), "status": status, "error": {"code": "x", "message": f"{status} by provider"}}
    state = _client(lambda req: httpx.Response(200, json=body)).get("b")
    assert state.status == status and state.error == f"{status} by provider" and state.results is None


def test_get_error_given_as_text():
    body = {**_fixture("in_progress.json"), "status": "failed", "error": "boom"}
    assert _client(lambda req: httpx.Response(200, json=body)).get("b").error == "boom"


def test_get_404_is_fatal():
    with pytest.raises(BatchError) as e:
        _client(lambda req: httpx.Response(404, text="no such batch")).get("b")
    assert e.value.fatal


def test_get_unreadable_reply_raises():
    with pytest.raises(BatchError, match="unreadable"):
        _client(lambda req: httpx.Response(200, text="<html>")).get("b")


def test_delete_ok():
    seen = {}

    def handler(req):
        seen["method"], seen["url"] = req.method, str(req.url)
        return httpx.Response(200, json={"id": "b", "deleted": True})

    assert _client(handler).delete("b") is None
    assert seen == {"method": "DELETE", "url": "https://openrouter.ai/api/v1/batches/b"}


def test_delete_409_raises_not_fatal():
    with pytest.raises(BatchError, match="Wait for the batch") as e:
        _client(lambda req: httpx.Response(409, json=_fixture("delete.json"))).delete("b")
    assert not e.value.fatal


def test_key_never_in_errors():
    with pytest.raises(BatchError) as e:
        _client(lambda req: httpx.Response(400, text=f"bad request, key {KEY}")).submit([("1", {})])
    assert KEY not in str(e.value) and "***" in str(e.value)
    with pytest.raises(BatchError) as e2:
        _client(lambda req: httpx.Response(200, text=f"not json {KEY}")).get("b")
    assert KEY not in str(e2.value)
