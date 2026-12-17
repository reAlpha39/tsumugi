import json
from pathlib import Path

import httpx
import pytest

from app.core.config import RunnerConfig
from app.translation.runners import ApiRunner, ChunkRequest, InvalidReply, Reply, RunnerError, parse_reply, result_from_completion


def _runner(handler, key=None, **kw):
    cfg = RunnerConfig(name="x", base_url="http://l/v1", model="m")
    return ApiRunner(cfg, key, httpx.MockTransport(handler), **kw)


def _ok(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def _captured_body(base_url, **cfg_kw):  # _runner() fixes the base URL; these tests vary it
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return _ok('{"1": "A"}')

    cfg = RunnerConfig(name="x", base_url=base_url, model="m", **cfg_kw)
    ApiRunner(cfg, None, httpx.MockTransport(handler)).translate(ChunkRequest("s", "u", (1,)))
    return seen["body"]


@pytest.mark.parametrize("base_url", ["https://openrouter.ai/api/v1", "http://127.0.0.1:11434/v1"])
def test_default_reasoning_sends_no_field(base_url):
    body = _captured_body(base_url)
    assert "reasoning" not in body and "reasoning_effort" not in body


@pytest.mark.parametrize("level,effort", [("off", "none"), ("low", "low"), ("medium", "medium"), ("high", "high"), ("xhigh", "xhigh"), ("max", "max")])
def test_openrouter_reasoning_object(level, effort):
    body = _captured_body("https://openrouter.ai/api/v1", reasoning=level)
    assert body["reasoning"] == {"effort": effort} and "reasoning_effort" not in body


def test_openrouter_subdomain_counts():
    body = _captured_body("https://eu.openrouter.ai/api/v1", reasoning="low")
    assert body["reasoning"] == {"effort": "low"} and "reasoning_effort" not in body


@pytest.mark.parametrize("level,effort", [("off", "none"), ("low", "low"), ("medium", "medium"), ("high", "high"), ("xhigh", "xhigh"), ("max", "max")])
@pytest.mark.parametrize("base_url", ["https://notopenrouter.ai/v1", "https://openrouter.ai.evil.example/v1"])
def test_other_host_reasoning_effort(level, effort, base_url):
    body = _captured_body(base_url, reasoning=level)
    assert body["reasoning_effort"] == effort and "reasoning" not in body


def test_payload_strips_batch_suffix():
    # a model saved as "x:batch" is for /batches only; normal chat calls get the plain id
    for model in ("a/b:batch", "a/b"):
        cfg = RunnerConfig(name="x", base_url="https://openrouter.ai/api/v1", model=model)
        assert ApiRunner(cfg, None)._payload(ChunkRequest("s", "u", (1,)))["model"] == "a/b"
    cfg = RunnerConfig(name="x", base_url="https://openrouter.ai/api/v1", model="a/b:batch:batch")
    assert ApiRunner(cfg, None)._payload(ChunkRequest("s", "u", (1,)))["model"] == "a/b:batch"


def test_parse_reply_tolerates_fences_and_prose():  # Review Focus 1
    assert parse_reply('```json\n{"1": "A", "2": "B"}\n```', (1, 2)) == {1: Reply("A", None), 2: Reply("B", None)}
    assert parse_reply('Sure! {"1": "A", "9": "x", "2": "", "id": "y"}', (1, 2)) == {1: Reply("A", None)}
    with pytest.raises(RunnerError):
        parse_reply("no json here", (1,))
    with pytest.raises(InvalidReply):
        parse_reply("{broken", (1,))


def test_parse_reply_object_form_with_note():
    content = '{"1": {"text": "Ren-senpai!", "note": "Kept -senpai per style guide."}, "2": {"text": "Yes.", "note": " "}, "3": {"note": "no text"}}'
    assert parse_reply(content, (1, 2, 3)) == {1: Reply("Ren-senpai!", "Kept -senpai per style guide."), 2: Reply("Yes.", None)}


def test_parse_reply_keeps_extra_keys():  # test_runners.py
    replies = parse_reply('{"1": {"text": "A", "note": "n", "category": "location"}, "2": "B"}', [1, 2])
    assert replies[1].extra == {"category": "location"} and replies[1].note == "n"
    assert replies[2].extra == {} and replies[2] == Reply("B", None)


def test_parse_reply_reads_entries_that_carry_their_id():
    # Index-Translate mirrors the request's list shape: one {"id": ...} object per line, a bare sequence or a list
    one = '{"id": "30", "text": "Kako-chan\'s smiling!", "note": "Kept -chan."}'
    assert parse_reply(one, (30,)) == {30: Reply("Kako-chan's smiling!", "Kept -chan.")}
    assert parse_reply(one, (30,))[30].extra == {}
    seq = '{"id": "30", "text": "A"}\n{"id": 31, "text": "B", "note": "n"}, {"id": "32", "text": "C"}'
    assert parse_reply(seq, (30, 31, 32)) == {30: Reply("A", None), 31: Reply("B", "n"), 32: Reply("C", None)}
    assert parse_reply('[{"id": "30", "text": "A"}, {"id": "31", "text": "B"}]', (30, 31)) == {
        30: Reply("A", None),
        31: Reply("B", None),
    }
    assert parse_reply('{"id": "30", "action": "flag", "note": "n"}', (30,), review=True)[30].note == "n"


def test_parse_reply_entry_form_skips_unknown_ids_and_keeps_the_first_answer():
    content = '{"id": "99", "text": "x"} {"id": "y", "text": "x"} {"id": "30", "text": "A"} {"id": "30", "text": "B"}'
    assert parse_reply(content, (30,)) == {30: Reply("A", None)}
    assert parse_reply('{"30": "A"} {"30": "B", "31": "C"}', (30, 31)) == {30: Reply("A", None), 31: Reply("C", None)}


def test_parse_reply_keeps_newlines_and_reflow_tags_for_downstream_unmask():
    assert parse_reply('{"1": "a\\nb[r]c"}', (1,)) == {1: Reply("a\nb[r]c", None)}


def test_translate_parses_a_review_request_in_review_mode():
    content = '{"1": {"action": "keep"}, "2": {"text": "Draft-shaped"}, "3": "bare"}'
    r = _runner(lambda req: _ok(content))
    review = r.translate(ChunkRequest("s", "u", (1, 2, 3), review=True))
    assert review.replies == {1: Reply("", None, {"action": "keep"})}
    draft = r.translate(ChunkRequest("s", "u", (1, 2, 3)))
    assert draft.replies == {2: Reply("Draft-shaped", None), 3: Reply("bare", None)}


def test_translate_passes_note_optional_to_the_review_parser():
    r = _runner(lambda req: _ok('{"1": {"action": "flag"}}'))
    wanted = r.translate(ChunkRequest("s", "u", (1,), review=True, note_optional=True))
    assert wanted.replies == {1: Reply("", None, {"action": "flag"})}
    assert r.translate(ChunkRequest("s", "u", (1,), review=True)).replies == {}


def test_translate_sends_json_mode_and_key():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        seen["auth"] = req.headers.get("authorization")
        seen["url"] = str(req.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"7": "Hello"}'}}],
                                         "usage": {"prompt_tokens": 120, "completion_tokens": 9}})
    r = _runner(handler, "sk-1", clock=iter([10.0, 10.25]).__next__)
    res = r.translate(ChunkRequest("s", "u", (7,)))
    assert res.replies == {7: Reply("Hello", None)} and (res.tokens_in, res.tokens_out, res.model) == (120, 9, "m")
    assert res.latency_ms == 250
    assert seen["body"]["response_format"] == {"type": "json_object"} and seen["auth"] == "Bearer sk-1"
    assert seen["body"]["messages"] == [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    assert seen["url"] == "http://l/v1/chat/completions"
    assert (r.author, r.name, r.model, r.max_concurrency) == ("api:m", "x", "m", 2)


def test_no_key_no_auth_header_and_no_json_mode():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        seen["auth"] = req.headers.get("authorization")
        return _ok('{"1": "A"}')
    cfg = RunnerConfig(name="x", base_url="http://l/v1/", model="m", json_mode=False)
    ApiRunner(cfg, None, httpx.MockTransport(handler)).translate(ChunkRequest("s", "u", (1,)))
    assert "response_format" not in seen["body"] and seen["auth"] is None


def test_sends_the_app_user_agent():
    # bilibili's Index-Translate WAF answers 412 to any User-Agent naming python (httpx's default included)
    seen = {}

    def handler(req):
        seen["ua"] = req.headers.get("user-agent")
        return _ok('{"1": "A"}')
    _runner(handler).translate(ChunkRequest("s", "u", (1,)))
    assert seen["ua"] == "Tsumugi/1.0"


def test_unparseable_reply_returns_no_replies():
    assert _runner(lambda req: _ok("Sorry, I can't.")).translate(ChunkRequest("s", "u", (1, 2))).replies == {}


def test_malformed_envelope_returns_no_replies():
    r = _runner(lambda req: httpx.Response(200, json={"error": "weird"}))
    assert r.translate(ChunkRequest("s", "u", (1,))).replies == {}


def test_retries_429_with_retry_after_then_succeeds():
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, headers={"retry-after": "3"})
        return _ok('{"1": "A"}')
    r = _runner(handler, sleep=sleeps.append)
    hooks = []
    res = r.translate(ChunkRequest("s", "u", (1,)), on_retry=lambda a, w, why: hooks.append((a, w, why)))
    assert res.replies == {1: Reply("A", None)} and res.tokens_in is None and sleeps == [3, 3]
    assert hooks == [(1, 3, "429"), (2, 3, "429")]


OPENROUTER_429 = {"error": {"message": "Provider returned error", "code": 429, "metadata": {
    "raw": "google/gemini-4-hydrogen is temporarily rate-limited upstream.\n  Please retry shortly.",
    "provider_name": "Google"}}}


def test_429_reason_carries_the_providers_error_text():
    calls, hooks = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, json=OPENROUTER_429) if len(calls) == 1 else _ok('{"1": "A"}')
    _runner(handler, sleep=lambda s: None).translate(
        ChunkRequest("s", "u", (1,)), on_retry=lambda a, w, why: hooks.append(why))
    assert hooks == ["429 (Google: google/gemini-4-hydrogen is temporarily rate-limited upstream. Please retry shortly.)"]


def test_given_up_error_names_the_last_error_text_without_the_key():
    key = "sk-SECRET-0123456789"
    r = _runner(lambda req: httpx.Response(503, text=f"overloaded, key {key}"), key, sleep=lambda s: None)
    with pytest.raises(RunnerError) as caught:
        r.translate(ChunkRequest("s", "u", (1,)))
    assert str(caught.value).endswith("gave up after 5 attempts: 503 (overloaded, key ***)")


def test_long_error_text_is_cut():
    hooks = []
    r = _runner(lambda req: httpx.Response(429, json={"error": {"message": "m" * 500}}), sleep=lambda s: None)
    with pytest.raises(RunnerError):
        r.translate(ChunkRequest("s", "u", (1,)), on_retry=lambda a, w, why: hooks.append(why))
    assert hooks[0] == "429 (" + "m" * 200 + "...)"


@pytest.mark.parametrize("status", [503, 520])  # spec 5.4: any 5xx is retried
def test_gives_up_after_five_attempts(status):
    sleeps, hooks = [], []
    r = _runner(lambda req: httpx.Response(status), sleep=sleeps.append)
    with pytest.raises(RunnerError, match="gave up after 5 attempts"):
        r.translate(ChunkRequest("s", "u", (1,)), on_retry=lambda a, w, why: hooks.append((a, w, why)))
    assert sleeps == [10, 30, 60, 120] and [h[0] for h in hooks] == [1, 2, 3, 4] and hooks[0][2] == str(status)


@pytest.mark.parametrize("exc,reason", [(httpx.ReadTimeout("t"), "timeout"), (httpx.ConnectError("c"), "network")])
def test_retries_timeouts_and_network_errors(exc, reason):
    calls, sleeps, hooks = [], [], []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            raise exc
        return _ok('{"1": "A"}')
    r = _runner(handler, sleep=sleeps.append)
    res = r.translate(ChunkRequest("s", "u", (1,)), on_retry=lambda a, w, why: hooks.append((a, w, why)))
    assert res.replies == {1: Reply("A", None)} and sleeps == [10] and hooks == [(1, 10, reason)]


def test_bad_retry_after_falls_back_to_backoff():
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"})
        return _ok("{}")
    _runner(handler, sleep=sleeps.append).translate(ChunkRequest("s", "u", (1,)))
    assert sleeps == [10]


@pytest.mark.parametrize("header,expected", [("inf", 10), ("nan", 10), ("-5", 10), ("3600", 60)])
def test_retry_after_is_finite_and_capped(header, expected):
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, headers={"retry-after": header}) if len(calls) == 1 else _ok("{}")
    _runner(handler, sleep=sleeps.append).translate(ChunkRequest("s", "u", (1,)))
    assert sleeps == [expected]


def test_error_never_contains_key_prefix_when_echoed_across_truncation_boundary():
    key = "sk-SECRET-0123456789"
    body = "x" * 290 + key  # the key straddles character 300: a 10-char prefix sits before the cut
    r = _runner(lambda req: httpx.Response(401, text=body), key)
    with pytest.raises(RunnerError) as e:
        r.translate(ChunkRequest("s", "u", (1,)))
    msg = str(e.value)
    assert not any(key[:n] in msg for n in range(8, len(key) + 1))


def test_other_4xx_fails_immediately():
    sleeps = []
    r = _runner(lambda req: httpx.Response(400, text="bad request"), sleep=sleeps.append)
    with pytest.raises(RunnerError, match="HTTP 400: bad request"):
        r.translate(ChunkRequest("s", "u", (1,)))
    assert sleeps == []


def test_error_never_contains_key():
    r = _runner(lambda req: httpx.Response(401, text="bad key"), "sk-SECRET")
    with pytest.raises(RunnerError) as e:
        r.translate(ChunkRequest("s", "u", (1,)))
    assert "sk-SECRET" not in str(e.value)


def test_error_redacts_key_echoed_by_server():
    r = _runner(lambda req: httpx.Response(401, text="invalid key sk-SECRET"), "sk-SECRET")
    with pytest.raises(RunnerError) as e:
        r.translate(ChunkRequest("s", "u", (1,)))
    assert "sk-SECRET" not in str(e.value) and "HTTP 401" in str(e.value)


def test_runner_error_defaults_to_no_reason():
    err = RunnerError("x")
    assert str(err) == "x"
    assert err.reason is None
    assert err.detail is None


def test_runner_error_keeps_reason_and_detail():
    err = RunnerError("x", reason="blocked", detail="raw")
    assert str(err) == "x"
    assert err.reason == "blocked"
    assert err.detail == "raw"


def test_invalid_reply_is_still_a_runner_error_without_a_reason():
    err = InvalidReply("bad json")
    assert isinstance(err, RunnerError)
    assert str(err) == "bad json"
    assert err.reason is None
    assert err.detail is None


def test_prompt_chars_counts_the_joined_prompt():
    req = ChunkRequest("ab", "cde", (1,))
    assert req.prompt_chars == 7


@pytest.mark.parametrize(("system", "user", "expected"), [
    ("abcd", "efgh", 3),
    ("日本語", "こんにちは", 9),
    ("abcd", "日本語", 5),
])
def test_prompt_token_estimate_accounts_for_japanese(system, user, expected):
    assert ChunkRequest(system, user, (1,)).estimated_prompt_tokens == expected



def _cost_result(base_url, cost):
    usage = {"prompt_tokens": 10, "completion_tokens": 5, **({} if cost is _MISSING else {"cost": cost})}
    body = {"choices": [{"message": {"content": '{"1": "A"}'}}], "usage": usage}
    raw = json.dumps(body).replace('"cost": "NaN"', '"cost": NaN')

    def handler(req):
        return httpx.Response(200, content=raw, headers={"content-type": "application/json"})

    cfg = RunnerConfig(name="x", base_url=base_url, model="m")
    return ApiRunner(cfg, None, httpx.MockTransport(handler)).translate(ChunkRequest("s", "u", (1,)))


_MISSING = object()


def test_cost_read_from_openrouter_usage():
    assert _cost_result("https://openrouter.ai/api/v1", 0.0042).cost == 0.0042


def test_cost_none_for_other_hosts():
    assert _cost_result("http://localhost:11434/v1", 0.0042).cost is None


@pytest.mark.parametrize("bad", ["0.1", -1, "NaN", True, _MISSING])
def test_cost_ignores_bad_values(bad):
    assert _cost_result("https://openrouter.ai/api/v1", bad).cost is None


def test_result_from_completion_reads_the_recorded_openrouter_reply():
    data = json.loads((Path(__file__).parents[1] / "data" / "openrouter_batch" / "chat_reply.json").read_text())
    result = result_from_completion(
        data, ChunkRequest("s", "u", (1,)), model="m", latency_ms=None, openrouter=True
    )
    assert result.replies[1].text == "hi" and result.cost == 2.693592e-05
    assert (result.tokens_in, result.tokens_out, result.latency_ms) == (1041, 8, None)


def test_api_result_keeps_a_bounded_scrubbed_diagnostic_without_changing_parsed_replies():
    secret = "sk-private"
    content = '{"1":"hello","2":"partial"} ' + secret + "x" * 2500
    result = _runner(lambda req: _ok(content), key=secret).translate(ChunkRequest("s", "u", (1, 2)))
    assert set(result.replies) == {1, 2}
    assert result.diagnostic_response is not None
    assert secret not in result.diagnostic_response
    assert len(result.diagnostic_response) <= 2000


def test_api_result_keeps_empty_diagnostic_text_as_empty_string():
    result = _runner(lambda req: _ok("")).translate(ChunkRequest("s", "u", (1,)))
    assert result.diagnostic_response == ""


def test_api_result_preserves_the_parser_rejection_reason():
    result = _runner(lambda req: _ok("not json")).translate(ChunkRequest("s", "u", (1,)))
    assert result.diagnostic_reason == "reply is not JSON"


def test_api_runner_carries_chunk_size():
    assert ApiRunner(RunnerConfig(name="x", base_url="http://h", model="m", chunk_size=8), None).chunk_size == 8


CUT_MAP = '{\n "2309": {"action": "keep", "note": ""},\n "2310": {"action": "keep", "note": ""},\n "2311": {"action": "rewr'


def test_a_map_cut_inside_the_third_entry_keeps_the_first_two():
    assert set(parse_reply(CUT_MAP, [2309, 2310, 2311], review=True)) == {2309, 2310}


def test_a_map_cut_inside_a_key_keeps_the_entries_before_it():
    assert set(parse_reply('{"1": {"text": "a"}, "2": {"text": "b"}, "3', [1, 2, 3])) == {1, 2}


def test_a_list_cut_inside_the_third_object_keeps_two():
    text = '[{"id": 1, "text": "a"}, {"id": 2, "text": "b"}, {"id": 3, "te'
    assert set(parse_reply(text, [1, 2, 3])) == {1, 2}


def test_a_complete_entry_that_fails_the_stage_check_is_skipped_and_the_walk_goes_on():
    text = '{"1": {"action": "rewrite", "text": ""}, "2": {"action": "keep"}, "3": {"act'
    assert set(parse_reply(text, [1, 2, 3], review=True, note_optional=True)) == {2}


def test_a_cut_reply_inside_a_code_fence_is_walked_too():
    assert set(parse_reply('```json\n{"1": {"text": "a"}, "2": {"te', [1, 2])) == {1}


def test_a_stray_fragment_before_the_reply_does_not_hide_it():
    text = 'Note {"a": 1, oops} below:\n{"1": {"text": "a"}}'
    assert set(parse_reply(text, [1])) == {1}


def test_a_stray_unclosed_fragment_before_a_fenced_reply_does_not_hide_it():
    text = '{"x": 1 stray\n```json\n{"1": {"text": "a"}}\n```'
    assert set(parse_reply(text, [1])) == {1}


def test_a_cut_entry_holding_an_id_is_not_read_as_a_line_of_its_own():
    text = '{"1": {"text": "a"}, "2": {"id": 3, "text": "b", "no'
    assert set(parse_reply(text, [1, 2, 3])) == {1}


def test_a_cut_review_entry_holding_an_id_is_not_read_as_a_line_of_its_own():
    text = '{"1": {"action": "keep", "note": ""}, "2": {"action": "keep", "note": "x", "id": 3, "te'
    assert set(parse_reply(text, [1, 2, 3], review=True)) == {1}


def test_a_closed_stray_fragment_with_a_bad_value_does_not_hide_the_reply():
    assert set(parse_reply('Draft {"note": {x}} then:\n{"1": {"text": "a"}}', [1])) == {1}


def test_an_unterminated_stray_string_does_not_hide_the_reply():
    assert set(parse_reply('Draft {"note": "oops then:\n{"1": {"text": "a"}}', [1])) == {1}


def test_a_stray_fragment_with_a_bare_word_value_does_not_hide_the_reply():
    text = 'Draft {"a": "b", "c": nope, "d": 1} then:\n{"1": {"text": "a"}}'
    assert set(parse_reply(text, [1])) == {1}


def _structured_body(base_url="http://l/v1", req=None, **cfg_kw):
    from app.translation.response_schemas import typed

    seen = {}

    def handler(r):
        seen["body"] = json.loads(r.content)
        return _ok('{"1": {"text": "A", "note": ""}, "2": {"text": "B", "note": ""}}')

    cfg = RunnerConfig(name="x", base_url=base_url, model="m", **cfg_kw)
    req = req or typed(ChunkRequest("s", "u", (1, 2)), {"type": "object", "properties": {"text": {"type": "string"}}})
    ApiRunner(cfg, None, httpx.MockTransport(handler)).translate(req)
    return seen["body"], req


def test_structured_output_sends_the_schema():
    body, req = _structured_body(structured_output=True)
    assert body["response_format"] == {
        "type": "json_schema", "json_schema": {"name": "reply", "schema": json.loads(req.response_schema)},
    }
    assert "provider" not in body


def test_structured_output_on_openrouter_requires_parameters():
    body, _ = _structured_body("https://openrouter.ai/api/v1", structured_output=True)
    assert body["response_format"]["type"] == "json_schema"
    assert body["provider"] == {"require_parameters": True}


def test_setting_off_ignores_the_schema():
    from dataclasses import replace

    body, req = _structured_body("https://openrouter.ai/api/v1")
    plain, _ = _structured_body("https://openrouter.ai/api/v1", req=replace(req, response_schema=None))
    assert body == plain and body["response_format"] == {"type": "json_object"} and "provider" not in body


def test_setting_on_without_schema_sends_json_object():
    body, _ = _structured_body("https://openrouter.ai/api/v1", req=ChunkRequest("s", "u", (1, 2)), structured_output=True)
    assert body["response_format"] == {"type": "json_object"} and "provider" not in body


def test_schema_keys_must_match_line_ids():
    from app.translation.response_schemas import numbered_schema, schema_text

    calls = []

    def handler(r):
        calls.append(r)
        return _ok('{"1": "A"}')

    cfg = RunnerConfig(name="x", base_url="http://l/v1", model="m", structured_output=True)
    req = ChunkRequest("s", "u", (1, 2), response_schema=schema_text(numbered_schema([1], {"type": "string"})))
    with pytest.raises(RunnerError):
        ApiRunner(cfg, None, httpx.MockTransport(handler)).translate(req)
    assert calls == []


STRUCTURED_HINT = " (structured output is on for this runner; turn it off if the provider refuses the schema)"


@pytest.mark.parametrize("status", [400, 404])  # 404: OpenRouter finds no provider honouring every parameter
@pytest.mark.parametrize("structured", [True, False])
def test_a_refusal_names_the_setting_only_when_a_schema_was_sent(structured, status):
    from app.translation.response_schemas import typed

    cfg = RunnerConfig(name="x", base_url="http://l/v1", model="m", structured_output=structured)
    runner = ApiRunner(cfg, None, httpx.MockTransport(lambda r: httpx.Response(status, text="bad schema")))
    with pytest.raises(RunnerError) as caught:
        runner.translate(typed(ChunkRequest("s", "u", (1,)), {"type": "string"}))
    assert str(caught.value).endswith(STRUCTURED_HINT) is structured
