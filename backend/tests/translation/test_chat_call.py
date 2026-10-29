import json
import httpx
import pytest
from app.core.config import RunnerConfig
from app.translation.chat import ChatRequest
from app.translation.runners import ApiRunner, RunnerError

REQUEST = ChatRequest('system', [{'role': 'user', 'content': 'hello'}], [{'type': 'function', 'function': {'name': 'lookup'}}])

def runner(handler, *, base_url='https://example.test/v1', key=None, **kwargs):
    config = RunnerConfig(name='test', base_url=base_url, model='model:batch', **kwargs)
    return ApiRunner(config, key, httpx.MockTransport(handler), sleep=lambda _: None)

def answer(message, usage=None):
    return httpx.Response(200, json={'choices': [{'message': message}], 'usage': usage or {}})

def test_payload_has_system_tools_and_tool_choice():
    def handler(request):
        body = json.loads(request.content)
        assert body['model'] == 'model'
        assert body['messages'] == [{'role': 'system', 'content': 'system'}, {'role': 'user', 'content': 'hello'}]
        assert body['tools'] == REQUEST.tools and body['tool_choice'] == 'auto'
        return answer({'content': 'ok'})
    runner(handler).chat(REQUEST)

def test_payload_has_no_response_format_even_with_json_mode():
    def handler(request):
        assert 'response_format' not in json.loads(request.content)
        return answer({'content': 'ok'})
    runner(handler, json_mode=True).chat(REQUEST)

def test_payload_without_tools_omits_tools_and_tool_choice():
    def handler(request):
        body = json.loads(request.content)
        assert 'tools' not in body and 'tool_choice' not in body
        return answer({'content': 'ok'})
    runner(handler).chat(ChatRequest('s', [], []))

@pytest.mark.parametrize(('url', 'level', 'expected'), [
    ('https://openrouter.ai/api/v1', 'off', {'reasoning': {'effort': 'none'}}),
    ('https://eu.openrouter.ai/api/v1', 'high', {'reasoning': {'effort': 'high'}}),
    ('https://example.test/v1', 'low', {'reasoning_effort': 'low'}),
    ('https://example.test/v1', 'default', {}),
])
def test_reasoning_fields_match_translate(url, level, expected):
    def handler(request):
        body = json.loads(request.content)
        assert {k: body[k] for k in ('reasoning', 'reasoning_effort') if k in body} == expected
        return answer({'content': 'ok'})
    runner(handler, base_url=url, reasoning=level).chat(REQUEST)

def test_sends_user_agent_and_bearer_key():
    def handler(request):
        assert request.headers['user-agent'] == 'Tsumugi/1.0'
        assert request.headers['authorization'] == 'Bearer fake-key'
        return answer({'content': 'ok'})
    runner(handler, key='fake-key').chat(REQUEST)

def test_text_answer():
    result = runner(lambda _: answer({'content': 'hello'})).chat(REQUEST)
    assert result.text == 'hello' and result.tool_calls == ()
    assert result.model == 'model:batch' and isinstance(result.latency_ms, int)

def call(arguments):
    return {'id': 'call-1', 'type': 'function', 'function': {'name': 'lookup', 'arguments': arguments}}

def test_tool_calls_parsed_with_json_arguments():
    result = runner(lambda _: answer({'content': None, 'tool_calls': [call('{"id": 2}')]})).chat(REQUEST)
    assert result.text is None
    assert (result.tool_calls[0].id, result.tool_calls[0].name, result.tool_calls[0].arguments, result.tool_calls[0].raw) == ('call-1', 'lookup', {'id': 2}, '{"id": 2}')

def test_tool_call_with_invalid_json_keeps_raw_and_none_arguments():
    result = runner(lambda _: answer({'tool_calls': [call('{bad')]})).chat(REQUEST)
    assert result.tool_calls[0].arguments is None and result.tool_calls[0].raw == '{bad'

@pytest.mark.parametrize('raw', ['[]', 'null', '"text"', '3'])
def test_tool_call_with_non_object_json_arguments_is_none(raw):
    result = runner(lambda _: answer({'tool_calls': [call(raw)]})).chat(REQUEST)
    assert result.tool_calls[0].arguments is None and result.tool_calls[0].raw == raw

def test_text_and_calls_together_both_returned():
    result = runner(lambda _: answer({'content': 'checking', 'tool_calls': [call('{}')]})).chat(REQUEST)
    assert result.text == 'checking' and len(result.tool_calls) == 1

@pytest.mark.parametrize('data', [{}, {'choices': []}, {'choices': [{'message': {}}]}, {'choices': [{'message': {'content': ''}}]}])
def test_no_choices_or_empty_message_raises(data):
    with pytest.raises(RunnerError, match='the model sent no answer'):
        runner(lambda _: httpx.Response(200, json=data)).chat(REQUEST)

@pytest.mark.parametrize(('url', 'cost'), [('https://openrouter.ai/api/v1', 0.03), ('https://example.test/v1', None)])
def test_usage_tokens_and_openrouter_cost_only(url, cost):
    result = runner(lambda _: answer({'content': 'ok'}, {'prompt_tokens': 12, 'completion_tokens': 4, 'cost': 0.03}), base_url=url).chat(REQUEST)
    assert (result.tokens_in, result.tokens_out, result.cost) == (12, 4, cost)

def test_429_retries_then_answers():
    attempts = []
    retries = []
    def handler(request):
        attempts.append(request)
        return httpx.Response(429) if len(attempts) == 1 else answer({'content': 'ok'})
    assert runner(handler).chat(REQUEST, on_retry=lambda *args: retries.append(args)).text == 'ok'
    assert len(attempts) == 2 and retries == [(1, 1.0, '429')]

def test_400_error_redacts_the_key():
    with pytest.raises(RunnerError) as error:
        runner(lambda _: httpx.Response(400, text='bad fake-key'), key='fake-key').chat(REQUEST)
    assert 'fake-key' not in str(error.value) and '***' in str(error.value)

def test_one_call_per_chat_on_a_200():
    calls = []
    def handler(request):
        calls.append(request)
        return answer({'content': 'ok'})
    runner(handler).chat(REQUEST)
    assert len(calls) == 1


def test_usable_text_survives_malformed_tool_call():
    result = runner(lambda _: answer({'content': 'usable answer', 'tool_calls': [{}]})).chat(REQUEST)
    assert result.text == 'usable answer' and result.tool_calls == ()


def test_valid_call_survives_malformed_sibling():
    result = runner(lambda _: answer({'tool_calls': [call('{}'), {}]})).chat(REQUEST)
    assert len(result.tool_calls) == 1 and result.tool_calls[0].name == 'lookup'


def test_non_list_tool_calls_preserves_text():
    result = runner(lambda _: answer({'content': 'usable', 'tool_calls': {'invalid': True}})).chat(REQUEST)
    assert result.text == 'usable' and result.tool_calls == ()


@pytest.mark.parametrize('bad_call', [
    None,
    {'id': None, 'function': {'name': 'lookup', 'arguments': '{}'}},
    {'id': 'id', 'function': {'name': ['lookup'], 'arguments': '{}'}},
    {'id': 'id', 'function': {'name': 'lookup', 'arguments': {'id': 2}}},
    {'id': 'id', 'function': None},
])
def test_invalid_tool_call_fields_are_not_returned(bad_call):
    result = runner(lambda _: answer({'content': 'usable', 'tool_calls': [bad_call]})).chat(REQUEST)
    assert result.text == 'usable' and result.tool_calls == ()
