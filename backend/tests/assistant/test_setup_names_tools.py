import pytest

from app.api.characters import CharacterPatch
from app.api.glossary import GlossaryBody, GlossaryPatch
from app.api.setup import ProposalEditIn
from app.assistant.registry import default_registry
from app.assistant.store import pending_card
from app.core.config import Settings
from app.db.models import Character, GlossaryEntry, Job, JobEvent, Line, Project, Proposal
from app.vndb import VndbCharacter
from tests.assistant.fakes import invoke
from tests.fakes import FakeRunner
from tests.prepare_helpers import add_character, glossary_proposal

NAMES = ['name_speakers', 'accept_proposal', 'reject_proposal', 'restore_proposal', 'rollback_proposal', 'accept_all_proposals', 'reject_remaining_proposals',
         'add_glossary_entry', 'edit_glossary_entry', 'delete_glossary_entry', 'add_character', 'edit_style_guide', 'edit_character', 'vndb_import']
BAD_IDS = [0, -1, 2**63, True, '1', None, 1.5]


@pytest.fixture
def setup(app, project_slug, ctx_for):
    return app, ctx_for(project_slug)


def add(ctx, *rows):
    with ctx.Session() as db:
        for row in rows:
            db.add(row)
        db.commit()
        return [row.id for row in rows]


def card_of(ctx):
    """The pending card; it is then declined, so the next approval makes a new one."""
    with ctx.Session() as db:
        row = pending_card(db)
        card = row.card
        row.card = {**card, 'state': 'declined'}
        db.commit()
        return card


def test_name_speakers_returns_job_id_and_card_in_approval(setup, monkeypatch):
    app, ctx = setup
    monkeypatch.setattr('app.api.setup.runner_for', lambda *a: FakeRunner())
    monkeypatch.setattr('app.api.setup.unnamed_tags', lambda lines: ['シロウ'])
    monkeypatch.setattr('app.api.setup.run_name_speakers', lambda *a: None)
    assert invoke(app, ctx, 'name_speakers', {'reason': 'name them'}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Name speakers'
    with ctx.Session() as db:
        assert db.query(Job).filter(Job.stage == 'names').count() == 0
    result, _, ok = invoke(app, ctx, 'name_speakers', {'reason': 'name them'})
    assert ok is None and result == {'job_id': result['job_id']}
    with ctx.Session() as db:
        job = db.get(Job, result['job_id'])
        assert job.stage == 'names' and job.options == {'name_speakers': True}
        assert db.query(JobEvent).filter(JobEvent.job_id == job.id, JobEvent.kind == 'assistant').count() == 1


def test_name_speakers_without_a_runner_or_speakers_is_the_routes_409(setup, monkeypatch):
    app, ctx = setup
    assert invoke(app, ctx, 'name_speakers', {'reason': 'x'})[0] == {'error': '409: no draft runner'}
    monkeypatch.setattr('app.api.setup.runner_for', lambda *a: FakeRunner())
    monkeypatch.setattr('app.api.setup.unnamed_tags', lambda lines: [])
    assert invoke(app, ctx, 'name_speakers', {'reason': 'x'})[0] == {'error': '409: no speakers to name'}


def test_accept_proposal_with_edits_writes_the_glossary_entry_and_rechecks(setup):
    app, ctx = setup
    with ctx.Session() as db:
        proposal = glossary_proposal(db, '戦う', english='Battle')
        db.query(Line).filter(Line.source_raw == '戦う').update({'status': 'accepted', 'translation': 'Fight'})
        db.commit()
        proposal_id = proposal.id
    args = {'reason': 'common term', 'proposal_id': proposal_id, 'edits': {'english': 'Fight on', 'category': 'concept'}}
    assert invoke(app, ctx, 'accept_proposal', args, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == "Accept glossary proposal %d: 戦う, with edits: english='Fight on', category='concept'" % proposal_id
    result, _, ok = invoke(app, ctx, 'accept_proposal', args)
    assert ok is None and result['status'] == 'accepted' and result['key'] == '戦う'
    with ctx.Session() as db:
        entry = db.query(GlossaryEntry).one()
        assert (entry.source_term, entry.target_term, entry.category) == ('戦う', 'Fight on', 'concept')
        assert db.query(Line).filter(Line.source_raw == '戦う').one().status == 'drafted'  # the route's re-check sent it back
        assert db.query(Project).one().last_qc_recheck['sent_back'] == 1


def test_accept_conflict_is_the_routes_409_as_a_tool_error(setup):
    app, ctx = setup
    with ctx.Session() as db:
        db.add(GlossaryEntry(source_term='戦う', target_term='Battle', category='other', notes=''))
        proposal = glossary_proposal(db, '戦う')
        db.commit()
        proposal_id = proposal.id
    result, _, ok = invoke(app, ctx, 'accept_proposal', {'reason': 'x', 'proposal_id': proposal_id})
    assert ok is False and result == {'error': '409: "戦う" is already in the glossary as "Battle"'}
    with ctx.Session() as db:
        assert db.get(Proposal, proposal_id).status == 'pending' and db.query(GlossaryEntry).count() == 1


def test_accept_with_unusable_edits_is_the_routes_422_and_unknown_keys_are_refused(setup):
    app, ctx = setup
    with ctx.Session() as db:
        proposal_id = glossary_proposal(db, '戦う').id
        db.commit()
    for edits, text in [({'english': '  '}, '422: english must not be empty'), ({'category': 'bogus'}, '422: unknown category: bogus')]:
        result, _, ok = invoke(app, ctx, 'accept_proposal', {'reason': 'x', 'proposal_id': proposal_id, 'edits': edits})
        assert ok is False and result == {'error': text}
    for edits in [{'bogus': 'x'}, 'english', [], {'english': 5}]:
        for mode in ('yolo', 'approval'):
            assert invoke(app, ctx, 'accept_proposal', {'reason': 'x', 'proposal_id': proposal_id, 'edits': edits}, mode)[2] is False
    with ctx.Session() as db:
        assert db.get(Proposal, proposal_id).status == 'pending' and db.query(GlossaryEntry).count() == 0


def test_reject_accept_all_and_reject_remaining(setup):
    app, ctx = setup
    with ctx.Session() as db:
        one, two, three = (glossary_proposal(db, key) for key in ('甲', '乙', '丙'))
        db.commit()
        ids = (one.id, two.id, three.id)
    assert invoke(app, ctx, 'reject_proposal', {'reason': 'noise', 'proposal_id': ids[0]})[0]['status'] == 'rejected'
    assert invoke(app, ctx, 'reject_proposal', {'reason': 'noise', 'proposal_id': ids[0]})[0] == {'error': '409: proposal is already rejected'}
    assert invoke(app, ctx, 'accept_all_proposals', {'reason': 'all fine'}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Accept all pending glossary and character proposals (2)'
    assert invoke(app, ctx, 'accept_all_proposals', {'reason': 'all fine'})[0] == {'accepted': 2, 'skipped': 0}
    with ctx.Session() as db:
        pending = glossary_proposal(db, '丁')
        db.commit()
    assert invoke(app, ctx, 'reject_remaining_proposals', {'reason': 'enough'}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Reject all 1 pending proposals'
    assert invoke(app, ctx, 'reject_remaining_proposals', {'reason': 'enough'})[0] == {'rejected': 1}
    with ctx.Session() as db:
        assert db.query(Proposal).filter(Proposal.status == 'pending').count() == 0 and db.query(GlossaryEntry).count() == 2


def test_restore_and_rollback_proposal(setup):
    app, ctx = setup
    with ctx.Session() as db:
        proposal_id = glossary_proposal(db, '戦う', english='Battle').id
        db.commit()
    assert invoke(app, ctx, 'reject_proposal', {'reason': 'x', 'proposal_id': proposal_id})[0]['status'] == 'rejected'
    assert invoke(app, ctx, 'restore_proposal', {'reason': 'x', 'proposal_id': proposal_id}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == f'Restore glossary proposal {proposal_id}: 戦う'
    assert invoke(app, ctx, 'restore_proposal', {'reason': 'second look', 'proposal_id': proposal_id})[0]['status'] == 'pending'
    invoke(app, ctx, 'accept_proposal', {'reason': 'x', 'proposal_id': proposal_id})
    assert invoke(app, ctx, 'rollback_proposal', {'reason': 'x', 'proposal_id': proposal_id}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == f'Roll back glossary proposal {proposal_id}: 戦う'
    result, _, ok = invoke(app, ctx, 'rollback_proposal', {'reason': 'wrong term', 'proposal_id': proposal_id})
    assert ok is None and result['status'] == 'pending'
    with ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0
    assert invoke(app, ctx, 'rollback_proposal', {'reason': 'x', 'proposal_id': proposal_id})[0] == {
        'error': '409: proposal is not accepted (status is pending)'}


def test_missing_proposal_is_a_404_and_makes_no_card(setup):
    app, ctx = setup
    for name in ('accept_proposal', 'reject_proposal', 'restore_proposal', 'rollback_proposal'):
        for mode in ('yolo', 'approval'):
            result, _, ok = invoke(app, ctx, name, {'reason': 'x', 'proposal_id': 999}, mode)
            assert ok is False and '404' in result['error']
    with ctx.Session() as db:
        assert pending_card(db) is None


def test_add_glossary_duplicate_is_409_tool_error_and_writes_nothing(setup):
    app, ctx = setup
    args = {'reason': 'new term', 'source_term': '聖杯', 'target_term': 'Grail', 'category': 'item', 'notes': 'the cup'}
    assert invoke(app, ctx, 'add_glossary_entry', args, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Add glossary entry: 聖杯 -> Grail (item)'
    with ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0
    result, _, ok = invoke(app, ctx, 'add_glossary_entry', args)
    assert ok is None and result['source_term'] == '聖杯'
    result, _, ok = invoke(app, ctx, 'add_glossary_entry', {**args, 'target_term': 'Other'})
    assert ok is False and result == {'error': '409: "聖杯" is already in the glossary'}
    with ctx.Session() as db:
        entry = db.query(GlossaryEntry).one()
        assert (entry.target_term, entry.category, entry.notes) == ('Grail', 'item', 'the cup')


def test_add_glossary_bad_arguments_never_make_a_card(setup):
    app, ctx = setup
    base = {'reason': 'x', 'source_term': '聖杯', 'target_term': 'Grail'}
    for args in [{'source_term': '  '}, {'target_term': ''}, {'category': 'bogus'}, {'notes': 5}, {'source_term': None}, {'bogus': 1}]:
        for mode in ('yolo', 'approval'):
            assert invoke(app, ctx, 'add_glossary_entry', {**base, **args}, mode)[2] is False, args
    for key in ('source_term', 'target_term'):
        assert invoke(app, ctx, 'add_glossary_entry', {k: v for k, v in base.items() if k != key}, 'approval')[2] is False
    with ctx.Session() as db:
        assert pending_card(db) is None and db.query(GlossaryEntry).count() == 0


def test_edit_glossary_entry_changes_only_the_given_fields(setup):
    app, ctx = setup
    entry_id = add(ctx, GlossaryEntry(source_term='聖杯', target_term='Grail', category='item', notes='n'))[0]
    args = {'reason': 'fix', 'entry_id': entry_id, 'target_term': ' Holy Grail '}
    assert invoke(app, ctx, 'edit_glossary_entry', args, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == "Edit glossary entry %d (聖杯 -> Grail): target_term='Holy Grail'" % entry_id
    result, _, ok = invoke(app, ctx, 'edit_glossary_entry', args)
    assert ok is None and result['target_term'] == 'Holy Grail'
    with ctx.Session() as db:
        entry = db.get(GlossaryEntry, entry_id)
        assert (entry.source_term, entry.target_term, entry.category, entry.notes) == ('聖杯', 'Holy Grail', 'item', 'n')


def test_edit_glossary_duplicate_term_is_409(setup):
    app, ctx = setup
    first, second = add(ctx, GlossaryEntry(source_term='甲', target_term='A', category='other', notes=''),
                        GlossaryEntry(source_term='乙', target_term='B', category='other', notes=''))
    result, _, ok = invoke(app, ctx, 'edit_glossary_entry', {'reason': 'x', 'entry_id': second, 'source_term': '甲'})
    assert ok is False and result == {'error': '409: "甲" is already in the glossary'}
    with ctx.Session() as db:
        assert db.get(GlossaryEntry, second).source_term == '乙'


def test_delete_glossary_entry_asks_in_approval_runs_in_yolo(setup):
    app, ctx = setup
    entry_id = add(ctx, GlossaryEntry(source_term='聖杯', target_term='Grail', category='item', notes=''))[0]
    args = {'reason': 'wrong', 'entry_id': entry_id}
    assert invoke(app, ctx, 'delete_glossary_entry', args, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Delete glossary entry %d: 聖杯 -> Grail' % entry_id
    with ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 1
    result, _, ok = invoke(app, ctx, 'delete_glossary_entry', args)
    assert ok is None and result == {'deleted': entry_id}
    with ctx.Session() as db:
        assert db.query(GlossaryEntry).count() == 0
    result, _, ok = invoke(app, ctx, 'delete_glossary_entry', args, 'approval')
    assert ok is False and '404' in result['error']


def test_edit_character_changes_given_fields_and_marks_them_edited(setup):
    app, ctx = setup
    with ctx.Session() as db:
        char = add_character(db, 'シロウ', name_en='Shirou')
        db.commit()
        char_id = char.id
    args = {'reason': 'style', 'character_id': char_id, 'personality_prompt': ' Calm. ', 'aliases': ['士郎']}
    assert invoke(app, ctx, 'edit_character', args, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == "Edit character %d (シロウ / Shirou): aliases=['士郎'], personality_prompt='Calm.'" % char_id
    result, _, ok = invoke(app, ctx, 'edit_character', args)
    assert ok is None and result['personality_prompt'] == 'Calm.' and result['aliases'] == ['士郎']
    with ctx.Session() as db:
        char = db.get(Character, char_id)
        assert char.name_en == 'Shirou' and 'personality_prompt' in char.user_edited_fields


@pytest.mark.parametrize('tool, status', [('accept_proposal', 'pending'), ('reject_proposal', 'pending'), ('restore_proposal', 'rejected')])
def test_family_name_proposals_are_left_to_the_owner(setup, tool, status):
    app, ctx = setup
    with ctx.Session() as db:
        char_id = add_character(db, '一登', given_en='Ichito').id
        proposal = Proposal(kind='family_name', key='常坂一登', status=status, payload={
            'character_id': char_id, 'name_jp': '一登', 'family_jp': '常坂', 'family_en': 'Tokisaka', 'line_count': 5, 'sample_line_ids': []})
        db.add(proposal)
        db.commit()
        proposal_id = proposal.id
    for mode in ('yolo', 'approval'):
        result, _, ok = invoke(app, ctx, tool, {'reason': 'x', 'proposal_id': proposal_id}, mode)
        assert ok is False and result['error'] == 'family name proposals are settled on the Characters page'
    with ctx.Session() as db:
        assert db.get(Proposal, proposal_id).status == status and db.get(Character, char_id).name_jp == '一登'
        assert pending_card(db) is None


def test_edit_character_refuses_update_rows_and_writes_nothing(setup):
    app, ctx = setup
    with ctx.Session() as db:
        char_id = add_character(db, 'シロウ', given_en='Shirou').id
        entry = GlossaryEntry(source_term='シロウ', target_term='Shirou', category='person')
        db.add(entry)
        db.commit()
        entry_id = entry.id
    assert 'update_rows' not in default_registry().get('edit_character').parameters['properties']
    args = {'reason': 'x', 'character_id': char_id, 'given_en': 'Shiro', 'update_rows': [entry_id]}
    for mode in ('yolo', 'approval'):
        result, _, ok = invoke(app, ctx, 'edit_character', args, mode)
        assert ok is False and 'update_rows' in result['error']
    with ctx.Session() as db:
        assert db.get(Character, char_id).given_en == 'Shirou' and db.get(GlossaryEntry, entry_id).target_term == 'Shirou'
        assert pending_card(db) is None


def test_edit_character_conflicting_alias_is_409(setup):
    app, ctx = setup
    with ctx.Session() as db:
        first, second = add_character(db, 'シロウ'), add_character(db, 'リン')
        db.commit()
        second_id = second.id
    result, _, ok = invoke(app, ctx, 'edit_character', {'reason': 'x', 'character_id': second_id, 'aliases': ['シロウ']})
    assert ok is False and '409' in result['error'] and 'シロウ' in result['error']
    with ctx.Session() as db:
        assert db.get(Character, second_id).aliases == []


def test_empty_patch_body_for_edit_is_a_tool_error_not_a_crash(setup):
    app, ctx = setup
    with ctx.Session() as db:
        char_id = add_character(db, 'シロウ').id
        db.commit()
    entry_id = add(ctx, GlossaryEntry(source_term='聖杯', target_term='Grail', category='item', notes=''))[0]
    for name, args in [('edit_glossary_entry', {'entry_id': entry_id}), ('edit_character', {'character_id': char_id})]:
        for mode in ('yolo', 'approval'):
            result, _, ok = invoke(app, ctx, name, {'reason': 'x', **args}, mode)
            assert ok is False and result == {'error': '422: nothing to change'}
    with ctx.Session() as db:
        assert pending_card(db) is None


def test_patch_nulls_and_bad_values_are_tool_errors(setup):
    app, ctx = setup
    with ctx.Session() as db:
        char_id = add_character(db, 'シロウ').id
        db.commit()
    entry_id = add(ctx, GlossaryEntry(source_term='聖杯', target_term='Grail', category='item', notes=''))[0]
    for name, args in [('edit_glossary_entry', {'entry_id': entry_id, 'notes': None}), ('edit_glossary_entry', {'entry_id': entry_id, 'category': 'x'}),
                       ('edit_character', {'character_id': char_id, 'name_jp': ''}), ('edit_character', {'character_id': char_id, 'aliases': 'x'}),
                       ('edit_character', {'character_id': char_id, 'name_en': 'A[B]'})]:
        for mode in ('yolo', 'approval'):
            assert invoke(app, ctx, name, {'reason': 'x', **args}, mode)[2] is False, args
    with ctx.Session() as db:
        assert pending_card(db) is None


@pytest.mark.parametrize('name,key', [('accept_proposal', 'proposal_id'), ('reject_proposal', 'proposal_id'), ('restore_proposal', 'proposal_id'),
                                      ('rollback_proposal', 'proposal_id'), ('delete_glossary_entry', 'entry_id'),
                                      ('edit_glossary_entry', 'entry_id'), ('edit_character', 'character_id')])
@pytest.mark.parametrize('bad', BAD_IDS)
def test_ids_are_bounded_and_never_crash(setup, name, key, bad):
    extra = {'notes': 'x'} if name.startswith('edit') else {}
    for mode in ('yolo', 'approval'):
        result, _, ok = invoke(*setup, name, {'reason': 'x', key: bad, **extra}, mode)
        assert ok is False and 'error' in result


def test_vndb_import_uses_the_patched_vndb_module(setup, monkeypatch):
    app, ctx = setup
    asked = []

    def fetch(vndb_id):
        asked.append(vndb_id)
        return [VndbCharacter(id='c1', name='Rin Tohsaka', original='凛', aliases=(), description='A magus.', gender='female')]

    monkeypatch.setattr('app.vndb.fetch_characters', fetch)
    args = {'reason': 'names', 'vndb_id': 'v17'}
    result, _, ok = invoke(app, ctx, 'vndb_import', args)
    assert ok is None and asked == ['v17'] and result['vndb_id'] == 'v17' and result['added'] == 1
    with ctx.Session() as db:
        assert db.query(Character).one().name_jp == '凛' and db.get(Project, ctx.slug).vndb_id == 'v17'
    result, _, ok = invoke(app, ctx, 'vndb_import', {'reason': 'again'})  # the linked novel
    assert ok is None and asked == ['v17', 'v17']


def test_vndb_import_card_names_the_novel_and_bad_ids_never_reach_vndb(setup, monkeypatch):
    app, ctx = setup
    asked = []
    monkeypatch.setattr('app.vndb.fetch_characters', lambda vndb_id: asked.append(vndb_id) or [])
    assert invoke(app, ctx, 'vndb_import', {'reason': 'x', 'vndb_id': 'v17'}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Import characters from VNDB v17'
    for bad in ('17', 'v1x', 'V17', 17, '', None, 'v17\n'):
        for mode in ('yolo', 'approval'):
            assert invoke(app, ctx, 'vndb_import', {'reason': 'x', 'vndb_id': bad}, mode)[2] is False, bad
    assert asked == []


def test_vndb_import_without_a_novel_is_the_routes_409_and_a_vndb_failure_is_a_tool_error(setup, monkeypatch):
    app, ctx = setup
    assert invoke(app, ctx, 'vndb_import', {'reason': 'x'})[0] == {'error': '409: no novel is linked'}
    from app.vndb import VndbError

    def boom(vndb_id):
        raise VndbError('VNDB is down')

    monkeypatch.setattr('app.vndb.fetch_characters', boom)
    result, _, ok = invoke(app, ctx, 'vndb_import', {'reason': 'x', 'vndb_id': 'v17'})
    assert ok is False and result == {'error': '502: VNDB is down'}


def test_group_off_hides_every_setup_tool(setup):
    app, ctx = setup
    assert [t.name for t in default_registry().offered(app.state.settings) if t.group == 'setup_names'] == NAMES
    app.state.settings.assistant.groups.setup_names = False
    offered = [t.name for t in default_registry().offered(app.state.settings)]
    assert not set(NAMES) & set(offered)
    for name in NAMES:
        result, _, ok = invoke(app, ctx, name, {'reason': 'x'})
        assert ok is False and result == {'error': 'Unknown or disabled tool.'}


def test_every_setup_tool_requires_a_reason(setup):
    app, ctx = setup
    registry = default_registry()
    for name in NAMES:
        tool = registry.get(name)
        assert tool.writes and 'reason' in tool.parameters['required'] and tool.parameters['additionalProperties'] is False
        assert tool.route is not None and tool.needs is None
        result, _, ok = invoke(app, ctx, name, {})
        assert ok is False and result['error'].startswith('Missing required argument')


def test_schemas_follow_the_routes_own_models():
    registry = default_registry()
    for name, model, extra in [('edit_character', CharacterPatch, {'character_id'}), ('edit_glossary_entry', GlossaryPatch, {'entry_id'}),
                               ('add_glossary_entry', GlossaryBody, set())]:
        properties = registry.get(name).parameters['properties']
        left_out = {'update_rows'} if name == 'edit_character' else set()  # only the owner's form renames glossary rows
        assert properties.keys() == {'reason', *extra, *(model.model_fields.keys() - left_out)}
        assert not any('null' in str(p) or 'default' in p for p in properties.values())
    edits = registry.get('accept_proposal').parameters['properties']['edits']
    assert edits['properties'].keys() == ProposalEditIn.model_fields.keys() - {'family_en'} and edits['additionalProperties'] is False  # family names are the owner's
    assert registry.get('add_glossary_entry').parameters['required'] == ['reason', 'source_term', 'target_term']
    assert registry.get('add_glossary_entry').parameters['properties']['category']['enum'] == ['location', 'item', 'concept', 'other', 'person']


def test_no_token_or_key_reaches_a_setup_tool_schema():
    for tool in default_registry().offered(Settings()):
        if tool.group == 'setup_names':
            assert 'token' not in str(tool.parameters).lower() and 'api_key' not in str(tool.parameters).lower()


def test_add_character_asks_then_adds_it_and_refuses_a_held_tag(setup):
    app, ctx = setup
    args = {'reason': 'new speaker', 'name_jp': '少女', 'name_en': 'Girl'}
    assert invoke(app, ctx, 'add_character', args, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Add character 少女 (Girl)'
    result, _, ok = invoke(app, ctx, 'add_character', args)
    assert ok is None and result['name_jp'] == '少女' and result['name_en'] == 'Girl'
    again, _, ok = invoke(app, ctx, 'add_character', args)
    assert ok is False and '409' in again['error']
    with ctx.Session() as db:
        assert [c.name_jp for c in db.query(Character)] == ['少女']


def test_edit_style_guide_shows_the_lengths_and_replaces_the_guide(setup):
    app, ctx = setup
    with ctx.Session() as db:
        db.get(Project, ctx.slug).style_guide = 'Old.'
        db.commit()
    args = {'reason': 'add a tense rule', 'text': ' Old. Past tense. '}
    assert invoke(app, ctx, 'edit_style_guide', args, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Replace the style guide (4 -> 16 characters)'
    result, _, ok = invoke(app, ctx, 'edit_style_guide', args)
    assert ok is None and result == {'characters': 16}
    for bad in ('  ', 7):
        assert invoke(app, ctx, 'edit_style_guide', {'reason': 'x', 'text': bad})[2] is False
    with ctx.Session() as db:
        assert db.get(Project, ctx.slug).style_guide == 'Old. Past tense.'


def test_bulk_cards_do_not_count_person_name_proposals(setup):
    app, ctx = setup
    with ctx.Session() as db:
        glossary_proposal(db, '甲')
        glossary_proposal(db, '乙', category='person')
        db.commit()
    assert invoke(app, ctx, 'accept_all_proposals', {'reason': 'all fine'}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Accept all pending glossary and character proposals (1)'
    assert invoke(app, ctx, 'reject_remaining_proposals', {'reason': 'enough'}, 'approval')[2] == 'card'
    assert card_of(ctx)['summary'] == 'Reject all 1 pending proposals'


@pytest.mark.parametrize('tool, status', [('accept_proposal', 'pending'), ('reject_proposal', 'pending'), ('restore_proposal', 'rejected'), ('rollback_proposal', 'accepted')])
def test_assistant_refuses_context_proposals(setup, tool, status):
    app, ctx = setup
    with ctx.Session() as db:
        proposal = Proposal(kind='context', key='context', status=status, payload={'text': 'New.', 'replaces': 'Old.', 'sample_line_ids': []})
        db.add(proposal)
        db.commit()
        proposal_id = proposal.id
    for mode in ('yolo', 'approval'):
        result, _, ok = invoke(app, ctx, tool, {'reason': 'x', 'proposal_id': proposal_id}, mode)
        assert ok is False and result['error'] == 'Context proposals are settled on the Style guide page'
    with ctx.Session() as db:
        assert db.get(Proposal, proposal_id).status == status
        assert pending_card(db) is None
