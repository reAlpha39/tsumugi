import json
import random
from datetime import datetime, timedelta

import pytest

from app.db.models import AiResponse, GlossaryEntry, Revision
from app.translation.prompt import TemplateText
from app.translation.studio import STUDIO_STAGES, NeedsFluencyChange, NotRenderable, build_studio_request, random_line_ids


@pytest.fixture
def template():
    return TemplateText('system', '{{lines}}')


@pytest.mark.parametrize('stage', [s for s in STUDIO_STAGES if s not in ('escalate_group', 'rereview_check', 'rereview_check_group')])  # grouped and Verify tabs need more
def test_one_line_and_no_pending_changes(stage, db, project, imported_lines, template):
    line = imported_lines[0]
    line.translation = 'Hello'
    db.flush()
    request = build_studio_request(db, project, stage, line, template)
    assert request.line_ids == (line.id,)
    assert not db.dirty and not db.new


@pytest.mark.parametrize('stage', STUDIO_STAGES)
def test_missing_source_is_refused(stage, db, project, imported_lines, template):
    line = imported_lines[0]
    line.source_raw = ''
    line.translation = 'Hello'
    with pytest.raises(NotRenderable, match='line has no source'):
        build_studio_request(db, project, stage, line, template)


@pytest.mark.parametrize('stage', STUDIO_STAGES[1:])
def test_missing_translation_is_refused(stage, db, project, imported_lines, template):
    with pytest.raises(NotRenderable, match='line has no translation'):
        build_studio_request(db, project, stage, imported_lines[0], template)


def _fluency_changed(db, line):
    t = datetime(2026, 1, 1)
    line.translation = 'B'
    db.add_all([Revision(line_id=line.id, stage='draft', author='test', text='A', created_at=t),
                Revision(line_id=line.id, stage='fluency', author='test', text='B', created_at=t + timedelta(seconds=1)),
                AiResponse(line_id=line.id, stage='review', author='test', action='kept', created_at=t + timedelta(seconds=2))])
    db.flush()


def test_the_check_renders_a_fluency_changed_line_even_after_a_review_answer(db, project, imported_lines):
    line = imported_lines[0]
    _fluency_changed(db, line)
    request = build_studio_request(db, project, 'rereview_check', line, TemplateText('system', '{{lines}}'))
    assert 'Earlier English: A' in request.user and 'Fluency rewrite: B' in request.user
    assert not db.dirty and not db.new
    assert random_line_ids(db, 'rereview_check', count=20) == [line.id]


def test_the_check_refuses_a_line_fluency_did_not_change(db, project, imported_lines):
    imported_lines[0].translation = 'Hello'
    db.flush()
    with pytest.raises(NotRenderable, match='Fluency-changed line'):
        build_studio_request(db, project, 'rereview_check', imported_lines[0], TemplateText('system', '{{lines}}'))


def test_draft_allows_missing_translation(db, project, imported_lines, template):
    assert build_studio_request(db, project, 'draft', imported_lines[0], template).line_ids == (imported_lines[0].id,)


def test_review_ignores_review_answers(db, project, imported_lines, template):
    line = imported_lines[0]
    line.translation = 'B'
    t = datetime(2026, 1, 1)
    db.add_all([Revision(line_id=line.id, stage='draft', author='test', text='A', created_at=t),
                Revision(line_id=line.id, stage='fluency', author='test', text='B', created_at=t + timedelta(seconds=1)),
                AiResponse(line_id=line.id, stage='review', author='test', action='kept', created_at=t + timedelta(seconds=2))])
    db.flush()
    request = build_studio_request(db, project, 'review', line, template)
    assert '"earlier": "A"' in request.user
    assert '"changed_by": "Fluency"' in request.user


@pytest.mark.parametrize('stage,indices', [
    ('draft', {0, 1, 2, 3, 4}), ('review', {0, 1, 2, 3}),
    ('fluency', {0, 1, 2, 3}), ('autofix', {1, 3}), ('escalate', {1, 2}), ('judge', {0, 1, 2, 3}),
])
def test_random_pools(stage, indices, db, imported_lines):
    for line in imported_lines:
        line.source_raw, line.translation, line.status, line.qc_status, line.flags = 'source', None, 'untranslated', 'clean', []
    for i in range(4):
        imported_lines[i].translation = 'text'
    imported_lines[1].qc_status = 'warning'
    imported_lines[1].status = 'drafted'
    imported_lines[2].status, imported_lines[2].flags = 'drafted', [{'stage': 'review'}]
    imported_lines[3].qc_status = 'warning'
    imported_lines[4].status, imported_lines[4].flags = 'drafted', [{'stage': 'review'}]
    imported_lines[5].source_raw = ''
    imported_lines[6].source_raw, imported_lines[6].translation = '', 'text'
    db.flush()
    expected = {imported_lines[i].id for i in indices}
    assert set(random_line_ids(db, stage, count=20, rng=random.Random(1))) == expected
    assert len(random_line_ids(db, stage, rng=random.Random(1))) == min(5, len(expected))


def test_random_takes_at_most_five_from_a_larger_pool(db, imported_lines):
    for line in imported_lines:
        line.source_raw = 'source'
    db.flush()
    assert len(imported_lines) >= 6
    for count in (20, 5):
        ids = random_line_ids(db, 'draft', count=count, rng=random.Random(1))
        assert len(ids) == 5 and len(set(ids)) == 5 and set(ids) <= {line.id for line in imported_lines}
    assert len(random_line_ids(db, 'draft', count=3, rng=random.Random(1))) == 3


def test_random_empty_pool(db, imported_lines):
    for line in imported_lines:
        line.translation = None
    db.flush()
    assert random_line_ids(db, 'autofix') == []


@pytest.mark.parametrize('stage', ('review', 'fluency', 'escalate'))
def test_the_studio_renders_the_ask_rule_only_when_the_project_has_a_judge(stage, db, project, imported_lines):
    line = imported_lines[0]
    line.translation = 'Hello'
    template = TemplateText('system', '{{term_rule}} {{lines}}')
    off = build_studio_request(db, project, stage, line, template)
    project.stage_runners = {**(project.stage_runners or {}), 'judge': 'some-runner'}
    on = build_studio_request(db, project, stage, line, template)
    assert '"ask"' not in off.user and '"ask"' in on.user


def test_the_studio_never_renders_ask_for_stages_that_do_not_ask(db, project, imported_lines):
    line = imported_lines[0]
    line.translation = 'Hello'
    project.stage_runners = {'judge': 'some-runner'}
    for stage in ('draft', 'autofix'):
        assert '"ask"' not in build_studio_request(db, project, stage, line, TemplateText('s', '{{lines}}')).user


def _judge_template():
    return TemplateText('{{glossary}}|{{evidence}}', '{{lines}}')


def test_the_judge_studio_asks_about_the_first_entry_in_the_line(db, project, imported_lines):
    line = imported_lines[1]
    line.translation = 'Hello'
    other = GlossaryEntry(source_term='zzz-not-here', target_term='Nope', kind='fixed')
    entry = GlossaryEntry(source_term='戦争', target_term='Hi', kind='fixed')
    db.add_all([other, entry])
    db.flush()
    request = build_studio_request(db, project, 'judge', line, _judge_template())
    (item,) = json.loads(request.user)
    assert item['entry'] == entry.id and item['baseline'] == 'Hello'
    assert item['options'][0]['text'] == 'Hello' and item['options'][0]['reason'] == 'sample question'
    assert entry.source_term in request.system and 'zzz-not-here' not in request.system
    assert not db.dirty and not db.new


def test_the_judge_studio_renders_a_line_with_no_glossary_entry(db, project, imported_lines):
    line = imported_lines[0]
    line.translation = 'Hello'
    db.query(GlossaryEntry).delete()
    db.flush()
    request = build_studio_request(db, project, 'judge', line, _judge_template())
    (item,) = json.loads(request.user)
    assert item['entry'] == 0 and request.system == '(no entry in this line)|(none)'


def test_the_judge_studio_renders_the_template_being_edited_not_the_active_one(db, project, imported_lines):
    line = imported_lines[0]
    line.translation = 'Hello'
    request = build_studio_request(db, project, 'judge', line, TemplateText('EDITED', '{{lines}}'))
    assert request.system == 'EDITED'


def test_a_studio_fluency_try_shows_the_source(db, project, imported_lines):
    line = imported_lines[0]
    line.source_raw, line.translation = "日本語の原文", "Draft text"
    db.flush()
    req = build_studio_request(db, project, 'fluency', line, TemplateText('system', '{{lines}}'))
    assert '"source": "日本語の原文"' in req.user


def test_judge_studio_masks_baseline_and_option(db, project, imported_lines):
    project.engine = 'hibiki'
    project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
    line = imported_lines[0]
    line.line_type = 'dialogue'
    line.source_raw = '[一人称]と[名前]'
    line.translation = '[一人称] and [名前]'
    db.flush()
    request = build_studio_request(db, project, 'judge', line, _judge_template())
    (item,) = json.loads(request.user)
    assert item['text'] == '⟪SELF0:first-person⟫と[[T1]]'
    assert item['baseline'] == '⟪SELF0:first-person⟫ and [[T1]]'
    assert item['options'][0]['text'] == item['baseline']


@pytest.mark.parametrize('engine,line_type,mapping', [
    ('hibiki', 'dialogue', {}),
    ('hibiki', 'choice', {'一人称': 'first_person'}),
    ('kirikiri', 'dialogue', {'一人称': 'first_person'}),
])
def test_judge_studio_keeps_raw_baseline_when_semantics_inactive(db, project, imported_lines, engine, line_type, mapping):
    project.engine = engine
    project.parser_config = {'semantic_macros': mapping} if mapping else {}
    line = imported_lines[0]
    line.line_type = line_type
    line.source_raw = '[名前]と[一人称]'
    line.translation = '[名前] and [[literal]'
    db.flush()
    request = build_studio_request(db, project, 'judge', line, _judge_template())
    (item,) = json.loads(request.user)
    assert item['baseline'] == line.translation
    assert item['options'][0]['text'] == line.translation
    assert item['options'][0]['form'] == line.translation
    expected = [{'id': str(line.id), 'speaker': line.speaker_raw, 'text': '[[T0]]と[[T1]]',
                 'baseline': line.translation, 'options': [{'letter': 'A', 'text': line.translation,
                 'form': line.translation, 'reason': 'sample question', 'make_flexible': False}],
                 'entry': 0, 'draft_notes': ''}]
    assert request.user == json.dumps(expected, ensure_ascii=False)
    if not mapping:
        assert request.system == '(no entry in this line)|(none)'


def _flagged_file(db, ordinals, name='g.ks'):
    from app.db.models import Line, ScriptFile
    script = ScriptFile(relative_path=name, source_sha256='x')
    db.add(script)
    db.flush()
    lines = [Line(file_id=script.id, ordinal=i, line_type='narration', source_raw=f'行{i:03d}', source_hash=f'h{name}{i}',
                  status='drafted', translation=f'T{i:03d}', flags=[{'stage': 'review'}] if i in ordinals else [])
             for i in range(max(ordinals) + 10)]
    db.add_all(lines)
    db.flush()
    return lines


def test_grouped_tab_renders_the_lines_group(db, project):
    lines = _flagged_file(db, {10, 15})
    request = build_studio_request(db, project, 'escalate_group', lines[10], TemplateText('GROUPMARK', 'U {{span}}\n{{lines}}'))
    assert set(request.line_ids) == {lines[10].id, lines[15].id}
    assert request.system == 'GROUPMARK' and request.user.startswith('U ')
    assert not db.dirty and not db.new


def test_grouped_tab_refuses_a_line_without_a_neighbour(db, project):
    from app.translation.studio import GROUP_NOT_RENDERABLE
    lines = _flagged_file(db, {10, 35})
    with pytest.raises(NotRenderable, match=GROUP_NOT_RENDERABLE):
        build_studio_request(db, project, 'escalate_group', lines[10], TemplateText('s', '{{span}} {{lines}}'))


def test_grouped_tab_says_so_when_lines_per_call_is_one(db, project):
    lines = _flagged_file(db, {10, 15})
    project.escalate_group_size = 1
    with pytest.raises(NotRenderable, match=r'Escalate lines per call is 1\.'):
        build_studio_request(db, project, 'escalate_group', lines[10], TemplateText('s', '{{span}} {{lines}}'))


def test_grouped_tab_message_names_the_span(db, project):
    from app.translation.escalate import ESCALATE_GROUP_SPAN
    lines = _flagged_file(db, {10, 35})
    with pytest.raises(NotRenderable) as caught:
        build_studio_request(db, project, 'escalate_group', lines[10], TemplateText('s', '{{span}} {{lines}}'))
    assert str(caught.value) == f'No other Escalate line within {ESCALATE_GROUP_SPAN} lines.'


def test_grouped_random_pool_picks_grouped_lines(db):
    pair = _flagged_file(db, {10, 15}, 'a.ks')
    alone = _flagged_file(db, {10}, 'b.ks')
    ids = random_line_ids(db, 'escalate_group', count=20, rng=random.Random(1))
    assert set(ids) == {pair[10].id, pair[15].id}
    assert alone[10].id not in ids


def _file(db, n, name='v.ks'):
    from app.db.models import Line, ScriptFile
    script = ScriptFile(relative_path=name, source_sha256='x')
    db.add(script)
    db.flush()
    lines = [Line(file_id=script.id, ordinal=i, line_type='narration', source_raw=f'行{i:03d}', source_hash=f'h{name}{i}',
                  status='drafted', translation=f'T{i:03d}') for i in range(n)]
    db.add_all(lines)
    db.flush()
    return lines


def _grouped_verify(db, project, changed, chosen=30):
    lines = _file(db, 100)
    for i in changed:
        _fluency_changed(db, lines[i])
    request = build_studio_request(db, project, 'rereview_check_group', lines[chosen], TemplateText('s', '{{lines}}'))
    return request, lines


def test_grouped_verify_renders_the_nearest_three(db, project):
    request, lines = _grouped_verify(db, project, (10, 20, 30, 40, 90))
    assert request.line_ids == tuple(lines[i].id for i in (10, 20, 30, 40))
    assert not db.dirty and not db.new


def test_grouped_verify_takes_the_earlier_line_on_a_tie(db, project):
    request, lines = _grouped_verify(db, project, (10, 20, 30, 40, 50))
    assert request.line_ids == tuple(lines[i].id for i in (10, 20, 30, 40))


def test_grouped_verify_renders_two_when_one_neighbour_exists(db, project):
    request, _ = _grouped_verify(db, project, (10, 30))
    assert len(request.line_ids) == 2


def test_grouped_verify_refuses_a_lone_line(db, project):
    with pytest.raises(NotRenderable, match='No other line Fluency changed within 80 lines.'):
        _grouped_verify(db, project, (10, 91), chosen=10)


def test_grouped_verify_refuses_a_line_fluency_did_not_change(db, project):
    with pytest.raises(NeedsFluencyChange):
        _grouped_verify(db, project, (10, 40))


def test_grouped_verify_random_pool_holds_only_lines_that_render(db):
    pair, alone, orphaned = (_file(db, 30, name) for name in ('a.ks', 'b.ks', 'c.ks'))
    for line in (pair[10], pair[20], alone[10], orphaned[10], orphaned[20]):
        _fluency_changed(db, line)
    orphaned[20].status = 'orphaned'
    db.flush()
    assert set(random_line_ids(db, 'rereview_check_group', count=20)) == {pair[10].id, pair[20].id}
