import json
from types import SimpleNamespace
import pytest
from app.assistant.engine import TurnHandle, _call, advance
from app.assistant.registry import default_registry
from app.assistant.store import add_message, history
from app.assistant.tools.base import Caller
from app.core.config import Settings
from app.assistant.tools.read import _count_summary
from app.db.models import Job, Line, Project, Revision
from app.translation.chat import ToolCall
from tests.assistant.fakes import ScriptedChat, calls, text


def invoke(ctx, name, args, mode='approval'):
    settings = Settings()
    settings.access_token = 'fixture-access-secret'
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    with ctx.Session() as db:
        db.get(Project, ctx.slug).assistant_mode = mode
        db.commit()
    return _call(app, ctx, Caller(True), default_registry(), ToolCall('c', name, args, '{}'), TurnHandle(), (settings.access_token, 'fixture-key-secret'))


def test_search_lines_caps_the_page_at_20_and_cuts_long_text(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        original = db.get(Line, lines[1].id)
        original.source_raw = 'a' * 300
        original.translation = 'b' * 300
        for i in range(25):
            db.add(Line(file_id=original.file_id, ordinal=100+i, line_type='narration', source_hash=str(i), source_raw='test', status='untranslated'))
        db.commit()
    result, _, _ = invoke(ctx, 'search_lines', {'limit': 100})
    assert len(result['items']) == 20
    item = next(x for x in result['items'] if x['id'] == lines[1].id)
    assert len(item['source']) == 240 and len(item['translation']) == 240


def test_search_by_hash_id_finds_exactly_that_line(ctx_with_lines):
    ctx, lines = ctx_with_lines
    result, _, _ = invoke(ctx, 'search_lines', {'q': f'#{lines[1].id}'})
    assert [x['id'] for x in result['items']] == [lines[1].id]


def test_needs_you_unknown_reason_is_a_tool_error_422(ctx_with_lines):
    result, _, ok = invoke(ctx_with_lines[0], 'needs_you', {'reason': 'not-a-reason'})
    assert ok is False and '422' in result['error']


def test_explain_line_returns_history_and_reasons(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.flags = [{'stage': 'review', 'note': 'check this'}]
        db.add(Revision(line_id=line.id, stage='human', author='human', text='previous'))
        db.commit()
    result, _, _ = invoke(ctx, 'explain_line', {'line_id': lines[1].id})
    assert result['reasons'] and result['history']['entries']


def test_get_run_without_job_is_a_tool_error_404(ctx_with_lines):
    result, _, ok = invoke(ctx_with_lines[0], 'get_run', {'job_id': 999})
    assert ok is False and '404' in result['error']


def test_list_proposals_rejects_an_unknown_kind(ctx_with_lines):
    result, _, ok = invoke(ctx_with_lines[0], 'list_proposals', {'kind': 'bad'})
    assert ok is False and '422' in result['error']


@pytest.mark.parametrize('mode', ['approval', 'yolo'])
def test_every_read_tool_runs_in_both_modes_without_a_card(ctx_with_lines, mode):
    ctx, lines = ctx_with_lines
    args = {'explain_line': {'line_id': lines[0].id}, 'get_run': {'job_id': 999}, 'list_proposals': {'kind': 'glossary'}}
    names = [t.name for t in default_registry().offered(Settings()) if t.group == 'read']
    assert len(names) == 13
    for name in names:
        result, _, ok = invoke(ctx, name, args.get(name, {}), mode)
        assert ok != 'card'
        if name != 'get_run':
            assert ok is None, (name, result)
        assert 'fixture-access-secret' not in json.dumps(result)
        assert 'fixture-key-secret' not in json.dumps(result)
        assert 'settings' not in result


def test_end_to_end_search_through_the_engine(ctx_with_lines, monkeypatch):
    ctx, lines = ctx_with_lines
    runner = ScriptedChat([calls(('search_lines', {'q': f'#{lines[0].id}'})), text('found')])
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    app = SimpleNamespace(state=SimpleNamespace(settings=Settings()))
    with ctx.Session() as db:
        add_message(db, 'user', text='find it')
        db.commit()
    advance(app, ctx, Caller(True), TurnHandle())
    with ctx.Session() as db:
        rows = history(db)
        assert rows[-1].text == 'found'
        assert rows[-2].result['items'][0]['id'] == lines[0].id


def test_invalid_argument_types_are_tool_errors(ctx_with_lines):
    for name, args in [('search_lines', {'q': 7}), ('search_lines', {'limit': 0}), ('needs_you', {'offset': -1}), ('explain_line', {'line_id': True})]:
        result, _, ok = invoke(ctx_with_lines[0], name, args)
        assert ok is False and '422' in result['error']


def test_explain_line_returns_newest_eight_history_entries(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for i in range(10):
            db.add(Revision(line_id=lines[1].id, stage='human', author='human', text=str(i)))
        db.commit()
    result, _, _ = invoke(ctx, 'explain_line', {'line_id': lines[1].id})
    assert [e['text'] for e in result['history']['entries']] == list(map(str, range(9, 1, -1)))


def test_get_run_returns_last_fifteen_decisions_across_pages(ctx_with_lines, make_job_ctx):
    from app.db.models import JobEvent
    ctx, _ = ctx_with_lines
    job_id = make_job_ctx(ctx, stage='draft', options={}, status='done')
    with ctx.Session() as db:
        for i in range(505):
            db.add(JobEvent(job_id=job_id, stage='draft', kind='kept', decision=True, message=str(i)))
        db.add(JobEvent(job_id=job_id, stage='draft', kind='info', decision=False, message='ignored'))
        db.commit()
    result, _, _ = invoke(ctx, 'get_run', {'job_id': job_id})
    assert [e['message'] for e in result['decisions']] == list(map(str, range(490, 505)))
    assert {'stages', 'stats', 'summary', 'log'} <= result.keys()


def test_list_proposals_limits_items_and_sample_text(ctx_with_lines):
    from app.db.models import Proposal
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        db.get(Line, lines[1].id).source_raw = 'x' * 300
        for i in range(25):
            db.add(Proposal(kind='glossary', key=f'term{i}', payload={'sample_line_ids': [lines[1].id] if i == 0 else []}))
        db.commit()
    result, _, _ = invoke(ctx, 'list_proposals', {'kind': 'glossary'})
    assert len(result['items']) == 20
    assert len(result['items'][0]['samples'][0]['source']) == 240


def test_read_tools_return_no_key_token_or_settings(ctx_with_lines, monkeypatch, make_job_ctx):
    from app.core.secrets import set_key
    secrets = {}
    monkeypatch.setattr('app.core.secrets.keyring.set_password', lambda service, name, value: secrets.update({name: value}))
    set_key('fixture', 'https://example.invalid', 'fixture-key-secret')
    ctx, lines = ctx_with_lines
    job_id = make_job_ctx(ctx, stage='draft', options={}, status='done')
    with ctx.Session() as db:
        db.get(Project, ctx.slug).game_path = 'fixture-access-secret'
        db.commit()
    args = {'explain_line': {'line_id': lines[0].id}, 'get_run': {'job_id': job_id}, 'list_proposals': {'kind': 'glossary'}}
    for tool in (t for t in default_registry().offered(Settings()) if t.group == 'read'):
        result, _, ok = invoke(ctx, tool.name, args.get(tool.name, {}))
        assert ok is None
        serialized = json.dumps(result)
        assert 'fixture-access-secret' not in serialized and 'fixture-key-secret' not in serialized
        assert 'settings' not in result


def test_proposal_sample_lines_are_capped_across_items(ctx_with_lines):
    from app.db.models import Proposal
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        for i in range(10):
            db.add(Proposal(kind='glossary', key=f'term{i}', payload={'sample_line_ids': [line.id for line in lines]}))
        db.commit()
    result, _, _ = invoke(ctx, 'list_proposals', {'kind': 'glossary'})
    assert sum(len(item['samples']) for item in result['items']) == 20


@pytest.mark.parametrize('name,args', [
    ('search_lines', {'file_id': 1208925819614629174706176}),
    ('search_lines', {'file_id': -(2**63)-1}),
    ('search_lines', {'offset': 1208925819614629174706176}),
    ('needs_you', {'offset': 1208925819614629174706176}),
    ('explain_line', {'line_id': 1208925819614629174706176}),
    ('get_run', {'job_id': 1208925819614629174706176}),
])
def test_sqlite_integer_overflow_returns_tool_error(ctx_with_lines, name, args):
    result, _, ok = invoke(ctx_with_lines[0], name, args)
    assert ok is False and '422' in result['error']


def test_integer_boundaries_and_large_limit(ctx_with_lines):
    ctx, lines = ctx_with_lines
    for args in ({'file_id': -(2**63)}, {'file_id': 2**63-1}, {'offset': 2**63-1}, {'offset': 0}, {'limit': 2**80}):
        _, _, ok = invoke(ctx, 'search_lines', args)
        assert ok is None
    for name, key in [('explain_line', 'line_id'), ('get_run', 'job_id')]:
        result, _, ok = invoke(ctx, name, {key: 0})
        assert ok is False and '422' in result['error']
        result, _, ok = invoke(ctx, name, {key: 2**63-1})
        assert ok is False and '404' in result['error']
    result, _, ok = invoke(ctx, 'explain_line', {'line_id': lines[0].id})
    assert ok is None and result['line']['id'] == lines[0].id


def test_read_tool_summary_is_a_count(ctx_with_lines):
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        for i, tag in enumerate(('A', 'B')):
            db.add(Line(file_id=db.query(Line).first().file_id, ordinal=100 + i, line_type='dialogue', source_hash=tag,
                        source_raw='x', speaker_raw=tag, status='untranslated'))
        db.commit()
    result, summary, _ = invoke(ctx, 'speakers_without_character', {})
    assert len(result['items']) >= 2 and summary == f"{len(result['items'])} found"
    assert invoke(ctx, 'project_status', {})[1] == 'Done'
    assert invoke(ctx, 'search_lines', {})[1].endswith(' found')


def test_read_tool_summary_counts_a_list_or_an_items_key_only(ctx_with_lines):
    ctx, lines = ctx_with_lines
    # get_run holds lists (files, decisions) beside its own fields: not a count of anything
    with ctx.Session() as db:
        job = Job(stage='draft', status='done', options={'pipeline': True})
        db.add(job)
        db.commit()
        job_id = job.id
    assert invoke(ctx, 'get_run', {'job_id': job_id})[1] == 'Done'
    # explain_line holds a history dict and a line dict, never a count
    assert invoke(ctx, 'explain_line', {'line_id': lines[0].id})[1] == 'Done'
    # a dict counts only through `items`
    assert _count_summary({'other': [1, 2, 3]}) == 'Done'
    assert _count_summary({'items': [1, 2, 3]}) == '3 found'
    assert _count_summary([1, 2]) == '2 found'
    assert _count_summary({'items': 'x'}) == 'Done'


def test_get_style_guide_returns_the_whole_stacked_base_guide(ctx_with_lines):
    # The assistant's edit_style_guide writes back what it read: a cut-off read would drop the guide's tail.
    from app.translation.prepare_style import BASE_STYLE_GUIDE
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        db.get(Project, ctx.slug).style_guide = BASE_STYLE_GUIDE
        db.commit()
    result, _, _ = invoke(ctx, 'get_style_guide', {})
    assert 'truncated' not in result and result['style_guide'] == BASE_STYLE_GUIDE


def test_a_style_guide_far_over_its_limit_is_still_marked_truncated(ctx_with_lines):
    from app.assistant.tools.read import STYLE_RESULT_CHARS
    ctx, _ = ctx_with_lines
    with ctx.Session() as db:
        db.get(Project, ctx.slug).style_guide = 'a' * (STYLE_RESULT_CHARS + 1000)
        db.commit()
    result, _, _ = invoke(ctx, 'get_style_guide', {})
    assert result['truncated'] and len(json.dumps(result)) <= STYLE_RESULT_CHARS
