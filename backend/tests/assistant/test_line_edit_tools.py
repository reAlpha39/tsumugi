import pytest
from sqlalchemy import exc as sa_exc

from app.api import lines
from app.assistant import cards, store
from app.assistant.engine import TurnHandle
from app.assistant.registry import default_registry
from app.assistant.store import pending_card
from app.assistant.tools.base import Caller, ToolEnv, ToolError
from app.assistant.tools.line_edit import ASSISTANT_EDIT_NOTE
from app.db.models import AiResponse, JobEvent, Line, Project, Revision
from app.importer import ORPHANED
from app.projects import parser_config
from app.translation.pipeline import run_pipeline
from tests.assistant.fakes import invoke
from tests.fakes import FakeRunner

NAMES = ['edit_line', 'approve_line']
BAD_IDS = [None, 0, -1, 2**63, True, '1', 1.5, [], {}]
STALE = 'The line changed since this card was made. Ask again.'


@pytest.fixture
def setup(app, project_slug, ctx_for, client):
    ctx = ctx_for(project_slug)
    with ctx.Session() as db:
        line_id = db.query(Line).order_by(Line.id).all()[1].id
    return app, ctx, client, project_slug, line_id


def args_for(name, line_id, **extra):
    base = {'reason': 'owner asked', 'line_id': line_id}
    return {**base, **({'translation': 'Night falls.'} if name == 'edit_line' else {}), **extra}


def set_line(ctx, line_id, status='drafted', translation='Night'):
    with ctx.Session() as db:
        line = db.get(Line, line_id)
        line.status, line.translation = status, translation
        db.commit()


def state(ctx, line_id):
    with ctx.Session() as db:
        line = db.get(Line, line_id)
        return line.status, line.translation


def counts(ctx, line_id):
    with ctx.Session() as db:
        return (db.query(Revision).filter_by(line_id=line_id).count(), db.query(AiResponse).filter_by(line_id=line_id).count())


def pending_id(ctx):
    with ctx.Session() as db:
        return pending_card(db).id


def answer(app, ctx, card_id=None):
    with ctx.Session() as db:
        row = pending_card(db)
        assert card_id is None or row.id == card_id
        db.expunge(row)
    cards.answer_card(app, ctx, Caller(True), TurnHandle(), row, 'run', default_registry())


def history(client, slug, line_id):
    return client.get(f'/api/projects/{slug}/lines/{line_id}/history').json()['entries']


def last_tool_result(ctx):
    with ctx.Session() as db:
        return [m for m in store.history(db) if m.role == 'tool'][-1].result


def test_registry_has_both_tools_always_ask_in_line_edit():
    for name in NAMES:
        tool = default_registry().get(name)
        assert tool.group == 'line_edit' and tool.writes and tool.ask == 'always'
        assert not tool.protects_person_lines
    assert default_registry().get('edit_line').parameters['required'] == ['reason', 'line_id', 'translation']
    assert default_registry().get('approve_line').parameters['required'] == ['reason', 'line_id']


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('mode', ['approval', 'yolo'])
def test_always_asks_even_in_yolo_and_writes_nothing(setup, name, mode):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    before = counts(ctx, line_id)
    assert invoke(app, ctx, name, args_for(name, line_id), mode)[2] == 'card'
    with ctx.Session() as db:
        card = pending_card(db).card
    assert card['ask'] == 'always' and 'Line edits always ask, even in Yolo' in card['notice']
    assert card['snapshot'] == {'status': 'drafted', 'translation': 'Night'}
    assert state(ctx, line_id) == ('drafted', 'Night') and counts(ctx, line_id) == before
    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(kind='assistant').count() == 0


def test_assistant_edit_stores_the_owners_edit_with_the_reason_note(setup):
    app, ctx, client, slug, line_id = setup
    set_line(ctx, line_id)
    invoke(app, ctx, 'edit_line', args_for('edit_line', line_id, reason='fix the tense'))
    answer(app, ctx)
    assert state(ctx, line_id) == ('reviewed', 'Night falls.')
    with ctx.Session() as db:
        rev = db.query(Revision).filter_by(line_id=line_id).one()
        assert (rev.stage, rev.author, rev.text) == ('human', 'human', 'Night falls.')
        response = db.query(AiResponse).filter_by(line_id=line_id).one()
        assert (response.stage, response.author, response.action, response.revision_id) == ('human', 'human', 'edited', rev.id)
        assert db.query(JobEvent).filter_by(kind='assistant').one().data['tool'] == 'edit_line'
    entry = history(client, slug, line_id)[0]
    assert (entry['author'], entry['action'], entry['stage']) == ('human', 'edited', 'human')
    assert entry['note'] == ASSISTANT_EDIT_NOTE.format(reason='fix the tense') == 'Edited with the assistant. Reason: fix the tense'
    assert len(history(client, slug, line_id)) == 1


def test_assistant_edit_is_not_overwritten_by_a_run(setup, make_job_ctx):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    invoke(app, ctx, 'edit_line', args_for('edit_line', line_id))
    answer(app, ctx)
    run_pipeline(ctx, make_job_ctx(ctx, stage='draft', options={'pipeline': True}), FakeRunner())
    assert state(ctx, line_id) == ('reviewed', 'Night falls.')


def test_approve_asks_and_writes_no_history_row_only_an_event(setup, client):
    app, ctx, _, slug, line_id = setup
    set_line(ctx, line_id)
    before = counts(ctx, line_id)
    assert invoke(app, ctx, 'approve_line', args_for('approve_line', line_id, reason='reads well'), 'yolo')[2] == 'card'
    assert state(ctx, line_id) == ('drafted', 'Night')
    answer(app, ctx)
    assert state(ctx, line_id) == ('approved', 'Night')
    assert counts(ctx, line_id) == before
    with ctx.Session() as db:
        event = db.query(JobEvent).filter_by(kind='assistant').one()
        assert event.data['tool'] == 'approve_line' and event.data['note'] == 'reads well' and event.line_ids == [line_id]
    assert last_tool_result(ctx)['status'] == 'approved'


def test_card_shows_japanese_current_and_proposed(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    invoke(app, ctx, 'edit_line', args_for('edit_line', line_id))
    with ctx.Session() as db:
        card = pending_card(db).card
        line = db.get(Line, line_id)
        project = db.get(Project, ctx.slug)
        source, current = lines._views(line, parser_config(project), project.engine)
    assert card['diff'] == {'japanese': source, 'current': current, 'proposed': 'Night falls.'}
    assert source and current == 'Night'
    assert card['summary'] == f'Edit line #{line_id} (now drafted)'


def test_edit_in_a_spot_check_sample_has_the_notice(setup):
    app, ctx, _, _, line_id = setup
    with ctx.Session() as db:
        for line in db.query(Line).all():
            line.status, line.translation = 'accepted', f'EN{line.id}'
        db.commit()
    assert invoke(app, ctx, 'draw_spot_check_sample', {'reason': 'audit'}, 'yolo')[2] is None
    invoke(app, ctx, 'edit_line', args_for('edit_line', line_id))
    with ctx.Session() as db:
        notice = pending_card(db).card['notice']
    assert 'In a Spot-check sample, editing drops it from the sample' in notice
    assert notice.count('In a Spot-check sample') == 1


def test_edit_on_orphaned_line_is_409_tool_error(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, ORPHANED, None)
    invoke(app, ctx, 'edit_line', args_for('edit_line', line_id))
    answer(app, ctx)
    assert last_tool_result(ctx) == {'error': '409: an orphaned line can only have its translation discarded'}
    assert state(ctx, line_id) == (ORPHANED, None) and counts(ctx, line_id) == (0, 0)


def test_edit_when_the_source_no_longer_parses_is_the_routes_error(setup):
    app, ctx, client, slug, line_id = setup
    config = client.get(f'/api/projects/{slug}').json()['parser_config']
    client.patch(f'/api/projects/{slug}', json={'parser_config': {**config, 'skip_blocks': [['voice', 'endvoice']]}})
    first = client.get(f'/api/projects/{slug}/lines').json()['items'][0]['id']
    set_line(ctx, first)
    invoke(app, ctx, 'edit_line', args_for('edit_line', first))
    answer(app, ctx)
    assert last_tool_result(ctx) == {'error': f'409: {lines.REIMPORT_DETAIL}'}
    assert state(ctx, first) == ('drafted', 'Night')


def test_edit_text_is_unmasked_like_the_route(setup, client):
    app, ctx, _, slug, _ = setup
    first = client.get(f'/api/projects/{slug}/lines').json()['items'][0]['id']
    set_line(ctx, first)
    invoke(app, ctx, 'edit_line', args_for('edit_line', first, translation='[[T0]]"Back!" [[T9]]'))
    answer(app, ctx)
    with ctx.Session() as db:
        line = db.get(Line, first)
        project = db.get(Project, ctx.slug)
        masked = lines._masked(line, parser_config(project), project.engine)
        assert line.translation == lines.unmask('[[T0]]"Back!" [[T9]]', masked)
        assert line.translation.startswith('[voice storage="s01"]"Back!"')


def test_edit_empty_text_follows_the_routes_untranslated_rule(setup):
    app, ctx, client, slug, line_id = setup
    set_line(ctx, line_id)
    invoke(app, ctx, 'edit_line', args_for('edit_line', line_id, translation=' \n[r] '))
    answer(app, ctx)
    assert state(ctx, line_id) == ('untranslated', None)
    with ctx.Session() as db:
        assert [r.text for r in db.query(Revision).filter_by(line_id=line_id)] == ['']
        assert db.query(AiResponse).filter_by(line_id=line_id).one().note.startswith('Edited with the assistant')
    assert history(client, slug, line_id)[0]['action'] == 'edited'


def test_approve_without_translation_is_the_routes_409(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, 'untranslated', None)
    invoke(app, ctx, 'approve_line', args_for('approve_line', line_id))
    answer(app, ctx)
    assert last_tool_result(ctx) == {'error': '409: line has no translation'}
    assert state(ctx, line_id) == ('untranslated', None)


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('human', ['edit', 'approve'])
def test_card_answered_after_the_line_changed_is_refused_and_writes_nothing(setup, name, human):
    app, ctx, client, slug, line_id = setup
    set_line(ctx, line_id)
    invoke(app, ctx, name, args_for(name, line_id), 'approval')
    card_id = pending_id(ctx)
    url = f'/api/projects/{slug}/lines/{line_id}'
    if human == 'edit':
        assert client.patch(url, json={'translation': 'Mine now.'}).status_code == 200
    else:
        assert client.post(f'{url}/approve').status_code == 200
    before = (state(ctx, line_id), counts(ctx, line_id))
    answer(app, ctx, card_id)
    assert (state(ctx, line_id), counts(ctx, line_id)) == before
    assert last_tool_result(ctx) == {'error': STALE}
    with ctx.Session() as db:
        assert db.query(JobEvent).filter_by(kind='assistant').count() == 0


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('current,snapshot', [
    (('reviewed', 'Night'), {'status': 'drafted', 'translation': 'Night'}),
    (('drafted', 'Night'), {'status': 'reviewed', 'translation': 'Night'}),
    (('drafted', 'Night'), {'status': 'drafted', 'translation': 'Day'}),
])
def test_tool_run_refuses_when_the_line_differs_from_the_given_snapshot(setup, name, current, snapshot):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id, *current)
    before = (state(ctx, line_id), counts(ctx, line_id))
    env = ToolEnv(app, ctx, Caller(True), approval_snapshot=snapshot)
    with pytest.raises(ToolError, match='409: the line changed while the assistant worked'):
        default_registry().get(name).run(env, args_for(name, line_id))
    assert (state(ctx, line_id), counts(ctx, line_id)) == before


@pytest.mark.parametrize('name', NAMES)
def test_tool_run_with_a_matching_snapshot_writes(setup, name):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    env = ToolEnv(app, ctx, Caller(True), approval_snapshot={'status': 'drafted', 'translation': 'Night'})
    default_registry().get(name).run(env, args_for(name, line_id))
    assert state(ctx, line_id)[0] == ('reviewed' if name == 'edit_line' else 'approved')


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('mode', ['approval', 'yolo'])
def test_bad_arguments_make_no_card_and_run_nothing(setup, recwarn, name, mode):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    for bad in BAD_IDS:
        result, _, ok = invoke(app, ctx, name, args_for(name, bad), mode)
        assert (ok, result) == (False, {'error': '422: invalid line_id'}), bad
    bad_args = [{'reason': 'x'}, {'reason': 'x', 'line_id': line_id, 'bogus': 1}, {'line_id': line_id}]
    if name == 'edit_line':
        bad_args += [args_for(name, line_id, translation=5), args_for(name, line_id, translation=None),
                     {'reason': 'x', 'line_id': line_id}]
    for args in bad_args:
        assert invoke(app, ctx, name, args, mode)[2] is False, args
    with ctx.Session() as db:
        assert pending_card(db) is None
    assert state(ctx, line_id) == ('drafted', 'Night') and counts(ctx, line_id) == (0, 0)
    assert not [w for w in recwarn if issubclass(w.category, sa_exc.SAWarning)]


def test_unknown_line_is_a_404_tool_error_without_a_card(setup):
    app, ctx, _, _, _ = setup
    for name in NAMES:
        result, _, ok = invoke(app, ctx, name, args_for(name, 999999), 'yolo')
        assert ok is False and '404' in result['error']
    with ctx.Session() as db:
        assert pending_card(db) is None


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('snapshot', [{}, {'status': 'drafted'}, {'translation': 'Night'}])
def test_an_empty_or_incomplete_snapshot_is_refused_not_ignored(setup, name, snapshot):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    before = (state(ctx, line_id), counts(ctx, line_id))
    env = ToolEnv(app, ctx, Caller(True), approval_snapshot=snapshot)
    with pytest.raises(ToolError, match='409'):
        default_registry().get(name).run(env, args_for(name, line_id))
    assert (state(ctx, line_id), counts(ctx, line_id)) == before


def test_a_token_and_key_in_the_reason_and_text_reach_no_stored_row(setup, monkeypatch):
    from app.assistant.engine import advance
    from tests.assistant.fakes import ScriptedChat, calls, text
    app, ctx, _, _, line_id = setup
    token, key = app.state.settings.access_token, 'fixture-runner-key'
    set_line(ctx, line_id)
    runner = ScriptedChat([calls(('edit_line', args_for('edit_line', line_id, reason=f'because {token} and {key}',
                                                        translation=f'Night {token} {key}'))), text('done')])
    runner._api_key = key
    monkeypatch.setattr('app.assistant.engine.resolve_chat_runner', lambda settings: runner)
    advance(app, ctx, Caller(True), TurnHandle())
    advance(app, ctx, Caller(True), TurnHandle(), answer=(pending_id(ctx), 'run'))
    with ctx.Session() as db:
        stored = [str((m.role, m.text, m.tool_calls, m.card, m.result, m.summary)) for m in db.query(store.AssistantMessage)]
        stored += [str((e.message, e.data)) for e in db.query(JobEvent)]
        stored += [str(r.note) for r in db.query(AiResponse)]
        stored += [str(db.get(Line, line_id).translation)]
    assert any('***' in row for row in stored) and state(ctx, line_id)[0] == 'reviewed'
    assert not [row for row in stored if token in row or key in row]


def test_switching_the_line_edit_group_off_hides_both_tools_and_refuses_a_pending_card(setup):
    app, ctx, _, _, line_id = setup
    set_line(ctx, line_id)
    registry = default_registry()
    assert {'edit_line', 'approve_line'} <= {t.name for t in registry.offered(app.state.settings)}
    invoke(app, ctx, 'edit_line', args_for('edit_line', line_id), 'approval')
    card_id = pending_id(ctx)
    app.state.settings.assistant.groups.line_edit = False
    try:
        assert not {'edit_line', 'approve_line'} & {t.name for t in registry.offered(app.state.settings)}
        assert not {'edit_line', 'approve_line'} & {w['function']['name'] for w in registry.wire(app.state.settings)}
        answer(app, ctx, card_id)
    finally:
        app.state.settings.assistant.groups.line_edit = True
    assert state(ctx, line_id) == ('drafted', 'Night')
    assert last_tool_result(ctx) == {'error': 'Unknown or disabled tool.'}


def test_edit_card_uses_hibiki_semantic_view(setup):
    app, ctx, _, _, line_id = setup
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, line_id)
        line.line_type = 'dialogue'
        line.source_raw = '[一人称]と[名前]'
        line.translation = 'I and [名前]'
        line.status = 'drafted'
        db.commit()
    assert invoke(app, ctx, 'edit_line', args_for('edit_line', line_id))[2] == 'card'
    with ctx.Session() as db:
        diff = pending_card(db).card['diff']
    assert diff['japanese'] == '⟪SELF0:first-person⟫と[[T1]]'
    assert diff['current'] == 'I and [[T1]]'
