import json
import pytest

from app.assistant.agy_protocol import AGY_RESULT_CHARS, TOO_LONG_CHAT, parse_agy_reply, render_prompt, render_tools
from app.assistant.registry import default_registry
from app.core.config import Settings
from app.translation.chat import ChatRequest
from app.translation.runners import RunnerError


def request(messages, tools=None):
    return ChatRequest('SYSTEM', messages, tools or [])


def test_render_tools_is_compact_and_marks_optional_args():
    wire = [{'type': 'function', 'function': {'name': 'search_lines', 'description': 'Find lines',
        'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'},
        'status': {'type': 'string', 'enum': ['drafted', 'accepted']},
        'ids': {'type': 'array', 'items': {'type': 'integer'}}}, 'required': ['query']}}}]
    assert render_tools(wire) == 'search_lines(query: string, status?: drafted|accepted, ids?: integer[]) - Find lines'


def test_registered_tools_fit():
    assert len(render_tools(default_registry().wire(Settings()))) < 8_000


def test_prompt_order_and_protocol():
    tool = [{'function': {'name': 'find', 'description': 'Find', 'parameters': {}}}]
    prompt = render_prompt(request([{'role': 'user', 'content': 'Hello'}], tool))
    assert prompt.startswith('SYSTEM')
    assert prompt.index('You have no tools of your own in this session') < prompt.index('find() - Find') < prompt.index('user: Hello')
    assert prompt.endswith('Reply with one JSON object.')


def test_transcript_renders_calls_and_results():
    messages = [{'role': 'user', 'content': 'find Hakarigoto'},
        {'role': 'assistant', 'content': 'Searching', 'tool_calls': [{'id': '1', 'function': {'name': 'search_lines', 'arguments': '{"query": "Hakarigoto"}'}}]},
        {'role': 'tool', 'tool_call_id': '1', 'content': '{"items": []}'}]
    prompt = render_prompt(request(messages))
    for part in ['user: find Hakarigoto', 'you: Searching', 'you called search_lines {"query": "Hakarigoto"}', 'result of search_lines: {"items": []}']:
        assert part in prompt


def test_tool_result_is_cut():
    messages = [{'role': 'user', 'content': 'x'}, {'role': 'assistant', 'tool_calls': [{'id': '1', 'function': {'name': 'x', 'arguments': '{}'}}]},
        {'role': 'tool', 'tool_call_id': '1', 'content': 'z' * 10_000}]
    assert 'z' * AGY_RESULT_CHARS + ' …(cut)' in render_prompt(request(messages))


def test_oldest_turns_dropped_to_fit():
    messages = [{'role': 'user', 'content': c * 5_000} for c in 'abc']
    prompt = render_prompt(request(messages), budget=14_000)
    assert 'a' * 5_000 not in prompt
    assert 'b' * 5_000 in prompt and 'c' * 5_000 in prompt


def test_one_turn_over_budget_raises():
    with pytest.raises(RunnerError) as exc:
        render_prompt(request([{'role': 'user', 'content': 'x' * 40_000}]))
    assert str(exc.value) == TOO_LONG_CHAT and exc.value.reason == 'too_long'


def test_parse_answer():
    assert parse_agy_reply('{"kind":"answer","text":"Hi"}') == ('Hi', None)


def test_parse_tool_call():
    text = '{"kind":"tool","tool":"search_lines","args":{"query":"x"}}'
    answer, call = parse_agy_reply(text)
    assert answer is None and call.name == 'search_lines' and call.arguments == {'query': 'x'}
    assert call.raw == '{"query": "x"}' and call.id.startswith('agy-')
    assert parse_agy_reply(text)[1].id != call.id


@pytest.mark.parametrize('text', ['```json\n{"kind":"answer","text":"A"}\n```', '{"kind":"answer","text":"A"}\n{"kind":"answer","text":"B"}'])
def test_parse_first_object(text):
    assert parse_agy_reply(text) == ('A', None)


def test_parse_non_object_args():
    assert parse_agy_reply('{"kind":"tool","tool":"x","args":[1]}')[1].arguments is None


@pytest.mark.parametrize('text', ['', 'hello', '{"kind":"other"}', '{"kind":"answer","text":""}', '{"kind":"tool"}', '[1]'])
def test_parse_refuses_unusable_replies(text):
    with pytest.raises(RunnerError, match='agy sent no usable answer'):
        parse_agy_reply(text)


def test_explicit_budget_cannot_exceed_runner_limit():
    with pytest.raises(RunnerError) as exc:
        render_prompt(request([{'role': 'user', 'content': 'x' * 31_000}]), budget=50_000)
    assert exc.value.reason == 'too_long'


def test_a_reply_object_nested_in_the_answer_text_is_unwrapped():
    # Field check 2026-11-03: Gemini put the whole reply inside "text", and the chat showed the raw JSON.
    nested = json.dumps({'kind': 'answer', 'text': json.dumps({'kind': 'answer', 'text': 'Nothing was added.'})})
    assert parse_agy_reply(nested) == ('Nothing was added.', None)
    wrapped_call = json.dumps({'kind': 'answer', 'text': json.dumps({'kind': 'tool', 'tool': 'list_glossary', 'args': {}})})
    text, call = parse_agy_reply(wrapped_call)
    assert text is None and call.name == 'list_glossary'


def test_answer_text_that_only_mentions_json_stays_text():
    reply = json.dumps({'kind': 'answer', 'text': 'Use {"kind": "x"} style keys.'})
    assert parse_agy_reply(reply) == ('Use {"kind": "x"} style keys.', None)


def test_schema_asks_for_args_as_a_json_string():
    # agy's structured output drops the contents of a free-form object, so args come as a string.
    from app.assistant.agy_protocol import REPLY_SCHEMA
    assert json.loads(REPLY_SCHEMA)['properties']['args']['type'] == 'string'


def test_parse_tool_call_with_args_as_a_string():
    answer, call = parse_agy_reply('{"kind":"tool","tool":"explain_line","args":"{\\"line_id\\": 1499}"}')
    assert answer is None and call.name == 'explain_line' and call.arguments == {'line_id': 1499}
    assert call.raw == '{"line_id": 1499}'


def test_parse_args_string_that_is_not_an_object():
    for args in ('"[1]"', '"not json"'):
        assert parse_agy_reply('{"kind":"tool","tool":"x","args":' + args + '}')[1].arguments is None


def test_the_call_nested_in_text_wins_over_emptied_args():
    # Field check 2026-11-03: agy sent args {} and the real call, with its args, inside text.
    reply = json.dumps({'args': {}, 'kind': 'tool', 'tool': 'needs_you',
                        'text': json.dumps({'kind': 'tool', 'tool': 'needs_you', 'args': {'limit': 100}})})
    assert parse_agy_reply(reply)[1].arguments == {'limit': 100}


def test_prompt_shows_args_as_a_string():
    req = ChatRequest('SYS', [{'role': 'user', 'content': 'hi'}], [])
    assert '"args":"{...}"' in render_prompt(req)


def _one_long_turn(results):
    messages = [{'role': 'user', 'content': 'who says it most?'}]
    for i in range(results):
        messages += [{'role': 'assistant', 'content': None, 'tool_calls': [
                         {'id': f'c{i}', 'type': 'function', 'function': {'name': 'search_lines', 'arguments': '{}'}}]},
                     {'role': 'tool', 'tool_call_id': f'c{i}', 'content': f'result {i} ' + 'x' * 3_500}]
    return messages


def test_a_turn_too_long_on_its_own_keeps_its_last_two_results_whole():
    # Field check 2026-11-03: seven search_lines results in one turn ran past the budget, and Clear cannot help.
    from app.assistant.agy_protocol import AGY_OLD_RESULT_CHARS
    prompt = render_prompt(request(_one_long_turn(7)), budget=16_000)
    assert len(prompt) <= 16_000
    assert prompt.count('x' * (AGY_RESULT_CHARS - 9)) == 2
    assert 'result 0 ' + 'x' * (AGY_OLD_RESULT_CHARS - 9) + ' …(cut)' in prompt
    assert 'result 6 ' in prompt and 'who says it most?' in prompt


def test_results_stay_whole_while_the_turn_fits():
    prompt = render_prompt(request(_one_long_turn(3)), budget=30_000)
    assert prompt.count('x' * (AGY_RESULT_CHARS - 9)) == 3


def test_a_turn_still_too_long_after_shortening_fails():
    with pytest.raises(RunnerError) as exc:
        render_prompt(request(_one_long_turn(7)), budget=7_000)
    assert exc.value.reason == 'too_long'
