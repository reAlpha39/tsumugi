import pytest

from app.engines.kirikiri.ks_parser import ParserConfig
from app import semantic_macros


def test_semantic_instruction_only_when_enabled():
    assert semantic_macros.with_semantic_rules('system', ParserConfig()) == 'system'
    result = semantic_macros.with_semantic_rules('system', ParserConfig(semantic_macros={'一人称': 'first_person'}))
    assert result.startswith('system')
    assert 'SELF' in result and '[[Tn]]' in result


def test_context_line_uses_effective_engine_and_preserves_tag_indices():
    from app.db.models import Line
    from app.translation.chunker import context_line

    line = Line(id=1, line_type='dialogue', source_raw='[一人称]の[名前]', translation='[一人称]の[名前]')
    config = ParserConfig(semantic_macros={'一人称': 'first_person'})
    context = context_line(line, config, engine='hibiki')
    assert context.source == '⟪SELF0:first-person⟫の[[T1]]'
    assert context.translation == context.source
    assert context_line(line, config, engine='kirikiri').source == '[[T0]]の[[T1]]'


def test_draft_builder_uses_semantic_context(ctx_with_lines):
    from app.db.models import Line, Project
    from app.projects import parser_config
    from app.translation.pipeline import build_request

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, lines[1].id)
        line.line_type = 'dialogue'
        line.source_raw = '[一人称]の[名前]'
        db.flush()
        request = build_request(db, project, [line], parser_config(project))
        assert '⟪SELF0:first-person⟫の[[T1]]' in request.user
        assert 'SELF' in request.system


@pytest.mark.parametrize("change", ["mapping", "engine", "line_type"])
def test_pipeline_discards_reply_when_policy_changes(ctx_with_lines, make_job_ctx, change):
    from app.db.models import Line, Project, Revision, Job
    from app.translation.pipeline import run_job
    from tests.fakes import FakeRunner

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        db.query(Project).one().engine = 'hibiki'
        db.commit()
    class ChangingRunner(FakeRunner):
        def translate(self, request, on_retry=None):
            with ctx.Session() as db:
                if change == 'mapping':
                    db.query(Project).one().parser_config = {'semantic_macros': {'一人称': 'first_person'}}
                elif change == 'engine':
                    db.query(Project).one().engine = 'kirikiri'
                else:
                    db.get(Line, lines[1].id).line_type = 'choice'
                db.commit()
            return super().translate(request, on_retry)
    job_id = make_job_ctx(ctx, stage='draft', options={})
    run_job(ctx, job_id, ChangingRunner())
    with ctx.Session() as db:
        assert db.query(Revision).filter_by(job_id=job_id).count() == 0
        assert db.get(Line, lines[1].id).translation is None
        assert 'settings changed' in str(db.get(Job, job_id).log).lower()


def test_all_stage_builders_use_semantic_view(ctx_with_lines):
    from app.db.models import Line, Project
    from app.projects import parser_config
    from app.translation.review import build_review_request
    from app.translation.fluency import build_fluency_request
    from app.translation.autofix import build_autofix_request
    from app.translation.escalate import build_escalate_request
    from app.translation.judge import Ask, Option, build_judge_request

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, lines[1].id)
        line.line_type = 'dialogue'
        line.source_raw = '[一人称]の[名前]'
        line.translation = '[一人称]の[名前]'
        db.flush()
        config = parser_config(project)
        requests = [builder(db, project, [line], config) for builder in
                    (build_review_request, build_fluency_request, build_autofix_request, build_escalate_request)]
        requests.append(build_judge_request(db, project, [line], [Ask(line.id, 1, 'base', (Option('option', 'option', 'reason'),))], config))
        for request in requests:
            assert '⟪SELF0:first-person⟫の[[T1]]' in request.user
            assert 'SELF' in request.system


@pytest.mark.parametrize("action", ["retranslate", "autofix"])
@pytest.mark.parametrize("change", ["mapping", "engine", "line_type"])
def test_standalone_retranslate_rejects_stale_policy(ctx_with_lines, monkeypatch, action, change):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import pytest
    from app.api import lines as api
    from app.db.models import Line, Project, Revision
    from tests.fakes import FakeRunner

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        db.query(Project).one().engine = 'hibiki'
        line = db.get(Line, lines[1].id)
        line.translation = 'old'
        line.status = 'drafted'
        line.qc_status = 'error'
        line.qc_issues = [{'rule': 'BOX_OVERFLOW', 'message': 'too long', 'severity': 'error'}]
        db.commit()
    class ChangingRunner(FakeRunner):
        def translate(self, request, on_retry=None):
            with ctx.Session() as db:
                if change == 'mapping':
                    db.query(Project).one().parser_config = {'semantic_macros': {'一人称': 'first_person'}}
                elif change == 'engine':
                    db.query(Project).one().engine = 'kirikiri'
                else:
                    db.get(Line, lines[1].id).line_type = 'choice'
                db.commit()
            return super().translate(request, on_retry)
    monkeypatch.setattr(api, 'runner_for', lambda *args: ChangingRunner())
    with pytest.raises(HTTPException) as error:
        getattr(api, action + '_line')(lines[1].id, SimpleNamespace(state=SimpleNamespace(settings=None)), ctx)
    assert error.value.status_code == 409
    assert error.value.detail == 'settings changed while translating; try again'
    with ctx.Session() as db:
        assert db.query(Revision).count() == 0
        assert db.get(Line, lines[1].id).translation == 'old'


def test_judge_excludes_unresolved_options(db, project):
    from app.db.models import GlossaryEntry, Line
    from app.translation.judge import parse_ask
    from app.translation.runners import Reply

    project.engine = 'hibiki'
    project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
    config = ParserConfig(semantic_macros={'一人称': 'first_person'})
    entry = GlossaryEntry(source_term='猫', target_term='cat', kind='fixed')
    db.add(entry)
    db.flush()
    line = Line(id=10, line_type='dialogue', source_raw='[一人称]と猫')
    def ask(text):
        return Reply('', None, {'ask': {'entry': entry.id, 'options': [{'text': text, 'form': 'kitty', 'reason': 'context'}]}})
    assert parse_ask(db, line, ask('kitty came'), stage='fluency', baseline='cat came', config=config)
    assert parse_ask(db, line, ask('⟪SELF9:first-person⟫ kitty'), stage='fluency', baseline='cat came', config=config) is None
    assert parse_ask(db, line, ask('kitty came'), stage='fluency', baseline='[一人称] cat', config=config) is None


def test_draft_save_restores_names_and_flags_unknown_self(db, project, imported_lines):
    from app.db.models import Revision
    from app.projects import parser_config
    from app.translation.pipeline import save_translation
    from app.translation.runners import Reply

    project.engine = 'hibiki'
    project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
    line = imported_lines[0]
    line.line_type = 'dialogue'
    line.source_raw = '[一人称]の[名前]'
    config = parser_config(project)
    save_translation(db, line, Reply('My [[T1]]', None, {}), stage='draft', author='test', job_id=None, config=config)
    assert line.translation == 'My [名前]'
    assert line.qc_status == 'clean'
    save_translation(db, line, Reply('⟪SELF99:first-person⟫ [[T1]]', None, {}), stage='draft', author='test', job_id=None, config=config)
    assert '⟪SELF99:first-person⟫' in line.translation
    assert any(issue['rule'] == 'UNRESOLVED_MACRO' for issue in line.qc_issues)
    assert db.query(Revision).count() == 2


@pytest.mark.parametrize('stage,english', [('review', 'I met [[T1]]'), ('fluency', 'We met [[T1]]'),
                                           ('autofix', 'My [[T1]]'), ('escalate', 'They met us and [[T1]]')])
def test_stage_saves_semantic_realization(db, project, imported_lines, stage, english):
    from app.projects import parser_config
    from app.qc.rules import apply_qc
    from app.translation.autofix import apply_fix
    from app.translation.escalate_apply import apply_escalate
    from app.translation.fluency import apply_fluency
    from app.translation.review import apply_review
    from app.translation.runners import Reply

    project.engine = 'hibiki'
    project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
    line = imported_lines[0]
    line.line_type = 'dialogue'
    line.source_raw = '[一人称]と[名前]'
    line.translation = '[一人称] and [名前]'
    line.status = 'drafted'
    config = parser_config(project)
    apply_qc(line, config)
    selected = line.translation
    reply = Reply(english, 'fixed', {'action': 'rewrite'})
    if stage == 'review':
        outcome = apply_review(db, line, reply, selected=selected, author='test', job_id=None, config=config, include_accepted=False)
    elif stage == 'fluency':
        outcome = apply_fluency(db, line, reply, selected=selected, author='test', job_id=None, config=config,
                                include_accepted=False, glossary_targets=(), standalone_honorifics=True)
    elif stage == 'autofix':
        outcome = apply_fix(db, line, reply, author='test', job_id=None, config=config)
    else:
        outcome = apply_escalate(db, line, reply, selected=selected, author='test', job_id=None, config=config)
    assert outcome is not None
    assert line.translation == english.replace('[[T1]]', '[名前]')
    assert line.qc_status == 'clean'


def test_review_restore_retains_history_and_rechecks_macro(db, project, imported_lines):
    from app.projects import parser_config
    from app.translation.review import apply_review, build_review_request
    from app.translation.runners import Reply
    from tests.translation.test_earlier import history

    project.engine = 'hibiki'
    project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
    line = imported_lines[0]
    line.line_type = 'dialogue'
    line.source_raw = '[一人称]と[名前]'
    line.translation = 'I and [名前]'
    line.status = 'drafted'
    old = '[一人称] and [名前]'
    history(db, line, [(1, 'draft', old), (2, 'fluency', line.translation)])
    config = parser_config(project)
    request = build_review_request(db, project, [line], config)
    assert '⟪SELF0:first-person⟫ and [[T1]]' in request.user
    outcome = apply_review(db, line, Reply('', 'restore', {'action': 'restore'}), selected=line.translation,
                           author='test', job_id=None, config=config, include_accepted=False)
    assert outcome.action == 'restored'
    assert line.translation == old
    assert any(issue['rule'] == 'UNRESOLVED_MACRO' for issue in line.qc_issues)
    from app.db.models import Revision
    assert db.query(Revision).filter_by(line_id=line.id, stage='draft').one().text == old


def test_judge_reply_cannot_write_after_policy_change(ctx_with_lines, make_job_ctx):
    from app.db.models import GlossaryForm, Line, Project, Revision
    from tests.translation.test_pipeline_judge import _world, _fluency, _go, FakeJudgeRunner, PICK_ADD

    ctx, _ = ctx_with_lines
    entry_id, (line_id,) = _world(ctx)
    with ctx.Session() as db:
        db.query(Project).one().engine = 'hibiki'
        before = db.get(Line, line_id).translation
        db.commit()
    def change():
        with ctx.Session() as db:
            db.query(Project).one().parser_config = {'semantic_macros': {'一人称': 'first_person'}}
            db.commit()
    judge = FakeJudgeRunner(PICK_ADD, on_call=change)
    job_id, _ = _go(ctx, make_job_ctx, _fluency([line_id], entry_id), judge, 'fluency')
    assert len(judge.requests) == 1
    with ctx.Session() as db:
        assert db.query(GlossaryForm).filter_by(entry_id=entry_id).count() == 0
        assert db.query(Revision).filter_by(job_id=job_id).count() == 0
        assert db.get(Line, line_id).translation == before


def test_unknown_self_in_one_draft_does_not_block_sibling(ctx_with_lines, make_job_ctx):
    from dataclasses import replace
    from app.db.models import Line, Project
    from app.translation.pipeline import run_job
    from app.translation.runners import Reply
    from tests.fakes import FakeRunner

    ctx, lines = ctx_with_lines
    ids = [lines[1].id, lines[2].id]
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        for line in db.query(Line):
            if line.id in ids:
                line.line_type = 'dialogue'
                line.source_raw = '[一人称]と[名前]'
                line.status = 'untranslated'
                line.translation = None
            else:
                line.status = 'approved'
        db.commit()
    class Siblings(FakeRunner):
        def translate(self, request, on_retry=None):
            result = super().translate(request, on_retry)
            return replace(result, replies={ids[0]: Reply('⟪SELF99:first-person⟫ [[T1]]', None),
                                            ids[1]: Reply('I and [[T1]]', None)})
    job_id = make_job_ctx(ctx, stage='draft', options={})
    run_job(ctx, job_id, Siblings())
    with ctx.Session() as db:
        bad, good = (db.get(Line, i) for i in ids)
        assert bad.qc_status == 'error'
        assert any(issue['rule'] == 'UNRESOLVED_MACRO' for issue in bad.qc_issues)
        assert good.translation == 'I and [名前]' and good.qc_status == 'clean'


@pytest.mark.parametrize('stage', ['draft', 'review', 'fluency', 'autofix', 'escalate', 'judge'])
def test_studio_custom_template_includes_semantic_view(ctx_with_lines, stage):
    from app.db.models import Line, Project
    from app.translation.prompt import TemplateText
    from app.translation.studio import build_studio_request

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, lines[1].id)
        line.line_type = 'dialogue'
        line.source_raw = '[一人称]の[名前]'
        line.translation = '[一人称]の[名前]'
        line.qc_status = 'error'
        line.qc_issues = [{'rule': 'UNRESOLVED_MACRO', 'message': 'macro', 'severity': 'error'}]
        db.flush()
        request = build_studio_request(db, project, stage, line, TemplateText('custom', '{{lines}}'))
        assert request.system.startswith('custom') and 'SELF' in request.system
        assert '⟪SELF0:first-person⟫の[[T1]]' in request.user


@pytest.mark.parametrize('stage', ['review', 'fluency', 'autofix', 'escalate'])
def test_invalid_self_follows_each_rewrite_stage_qc_rule(db, project, imported_lines, stage):
    from app.projects import parser_config
    from app.qc.rules import apply_qc
    from app.translation.autofix import apply_fix
    from app.translation.escalate_apply import apply_escalate
    from app.translation.fluency import apply_fluency
    from app.translation.review import apply_review
    from app.translation.runners import Reply

    project.engine = 'hibiki'
    project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
    line = imported_lines[0]
    line.line_type = 'dialogue'
    line.source_raw = '[一人称]と[名前]'
    line.translation = 'I and [名前]' if stage != 'autofix' else 'I and [名前] ' + 'very long ' * 30
    line.status = 'drafted'
    config = parser_config(project)
    apply_qc(line, config)
    selected = line.translation
    reply = Reply('⟪SELF99:first-person⟫ [[T1]]', 'note', {'action': 'rewrite'})
    if stage == 'review':
        apply_review(db, line, reply, selected=selected, author='test', job_id=None, config=config, include_accepted=False)
        assert '⟪SELF99:first-person⟫' in line.translation
        assert any(issue['rule'] == 'UNRESOLVED_MACRO' for issue in line.qc_issues)
    elif stage == 'fluency':
        apply_fluency(db, line, reply, selected=selected, author='test', job_id=None, config=config,
                      include_accepted=False, glossary_targets=(), standalone_honorifics=True)
        assert line.translation == selected
    elif stage == 'autofix':
        apply_fix(db, line, reply, author='test', job_id=None, config=config)
        assert line.translation == selected
    else:
        apply_escalate(db, line, reply, selected=selected, author='test', job_id=None, config=config)
        assert line.translation == selected


def test_reduced_requests_keep_semantic_policy(ctx_with_lines):
    from app.db.models import Line, Project
    from app.projects import parser_config
    from app.translation.pipeline import (_build_draft_request, _build_review_request, _build_fluency_request,
                                          _build_autofix_request, _build_escalate_request)

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, lines[1].id)
        line.line_type, line.source_raw, line.translation = 'dialogue', '[一人称]の[名前]', '[一人称]の[名前]'
        db.flush()
        config = parser_config(project)
        for build in (_build_draft_request, _build_review_request, _build_fluency_request,
                      _build_autofix_request, _build_escalate_request):
            request = build(db, project, [line], config, 0, False)
            assert 'SELF' in request.system
            assert '⟪SELF0:first-person⟫の[[T1]]' in request.user


def test_invalid_judge_ask_is_excluded_while_valid_sibling_continues(db, project):
    from app.db.models import GlossaryEntry, Line
    from app.translation.judge import collect_asks
    from app.translation.runners import Reply, RunnerResult

    project.engine = 'hibiki'
    config = ParserConfig(semantic_macros={'一人称': 'first_person'})
    entry = GlossaryEntry(source_term='猫', target_term='cat', kind='fixed')
    db.add(entry)
    db.flush()
    lines = [Line(id=i, line_type='dialogue', source_raw='[一人称]と猫', translation='cat came') for i in (10, 11)]
    def reply(text):
        return Reply('cat came', None, {'action': 'rewrite', 'ask': {'entry': entry.id, 'options': [
            {'text': text, 'form': 'kitty', 'reason': 'context'}]}})
    result = RunnerResult({10: reply('⟪SELF99:first-person⟫ kitty'), 11: reply('kitty came')}, None, None, None, 'fake')
    asks = collect_asks(db, 'fluency', lines, [result], config)
    assert [ask.line_id for ask in asks] == [11]


def test_standalone_rejects_masking_context_change(ctx_with_lines, monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.api import lines as api
    from app.db.models import Line, Project, Revision
    from tests.fakes import FakeRunner

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, lines[1].id)
        line.line_type, line.translation, line.status = 'dialogue', 'old', 'drafted'
        db.commit()
    class ChangingRunner(FakeRunner):
        def translate(self, request, on_retry=None):
            with ctx.Session() as db:
                db.query(Project).one().parser_config = {'semantic_macros': {'一人称': 'first_person'}, 'skip_blocks': []}
                db.commit()
            return super().translate(request, on_retry)
    monkeypatch.setattr(api, 'runner_for', lambda *args: ChangingRunner())
    with pytest.raises(HTTPException) as error:
        api.retranslate_line(lines[1].id, SimpleNamespace(state=SimpleNamespace(settings=None)), ctx)
    assert error.value.status_code == 409
    with ctx.Session() as db:
        assert db.query(Revision).count() == 0
        assert db.get(Line, lines[1].id).translation == 'old'


def test_masking_context_key_uses_expanded_defaults_and_only_active_policy():
    defaults = ParserConfig.from_dict({'semantic_macros': {'一人称': 'first_person'}})
    explicit = ParserConfig.from_dict({'semantic_macros': {'一人称': 'first_person'}, 'skip_blocks': defaults.skip_blocks,
                                       'tag_classes': defaults.tag_classes})
    assert semantic_macros.masking_context_key(defaults) == semantic_macros.masking_context_key(explicit)
    assert semantic_macros.masking_context_key(ParserConfig.from_dict({'skip_blocks': []})) == ()
    changed = ParserConfig.from_dict({'semantic_macros': {'一人称': 'first_person'}, 'tag_classes': {'reflow': []}})
    assert semantic_macros.masking_context_key(defaults) != semantic_macros.masking_context_key(changed)


def test_stamp_ignores_masking_context_when_semantics_inactive():
    from app.translation.semantic_policy import _stamp
    a = ParserConfig.from_dict({'semantic_macros': {'一人称': 'first_person'}})
    b = ParserConfig.from_dict({'semantic_macros': {'一人称': 'first_person'}, 'skip_blocks': []})
    assert _stamp('hibiki', 'choice', a) == _stamp('hibiki', 'choice', b)
    assert _stamp('kirikiri', 'dialogue', a) == _stamp('kirikiri', 'dialogue', b)
    assert _stamp('hibiki', 'dialogue', a) != _stamp('hibiki', 'dialogue', b)


def _rejected_restore(db, line, candidate):
    """A re-review restore whose rejected Auto-fix candidate is still on record for the line's current text."""
    from app.db.models import AiResponse, Revision

    revision = Revision(line_id=line.id, stage='review', author='test', text=line.translation,
                        rejected_autofix={'source': line.source_raw, 'candidate': candidate})
    db.add(revision)
    db.flush()
    db.add(AiResponse(line_id=line.id, revision_id=revision.id, stage='review', author='test', action='restored', note='lost meaning'))
    db.flush()


def _stage_request(db, project, line, config, stage):
    from app.translation.autofix import build_autofix_request
    from app.translation.escalate import build_escalate_request
    from app.translation.fluency import build_fluency_request
    from app.translation.judge import Ask, Option, build_judge_request
    from app.translation.review import build_review_request

    if stage == 'judge':
        return build_judge_request(db, project, [line], [Ask(line.id, 1, 'base', (Option('option', 'option', 'reason'),))], config)
    builders = {'review': build_review_request, 'review-earlier': build_review_request, 'fluency': build_fluency_request,
                'autofix': build_autofix_request, 'autofix-restore': build_autofix_request,
                'escalate': build_escalate_request, 'escalate-restore': build_escalate_request}
    return builders[stage](db, project, [line], config)


@pytest.mark.parametrize('stage', ['review', 'review-earlier', 'fluency', 'autofix', 'autofix-restore',
                                   'escalate', 'escalate-restore', 'judge'])
def test_choice_line_requests_keep_the_macro_as_required_code(ctx_with_lines, stage):
    from app.db.models import Line, Project
    from app.projects import parser_config
    from tests.translation.test_earlier import history

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, lines[1].id)
        line.line_type, line.source_raw, line.translation = 'choice', '[一人称]の[名前]', '[一人称] and [名前]'
        db.flush()
        # The judge shows the source only; its baseline arrives already masked by collect_asks.
        expected = ['[[T0]]の[[T1]]'] if stage == 'judge' else ['[[T0]]の[[T1]]', '[[T0]] and [[T1]]']
        if stage == 'review-earlier':
            history(db, line, [(1, 'draft', '[一人称] with [名前]'), (2, 'fluency', line.translation)])
            expected.append('[[T0]] with [[T1]]')
        if stage.endswith('-restore'):
            _rejected_restore(db, line, '[一人称] near [名前]')
            expected.append('[[T0]] near [[T1]]')
        request = _stage_request(db, project, line, parser_config(project), stage)
        for text in expected:
            assert text in request.user
        assert '⟪SELF' not in request.user


@pytest.mark.parametrize('stage', ['autofix-restore', 'escalate-restore'])
def test_legacy_raw_macro_in_a_rejected_candidate_shows_as_self(ctx_with_lines, stage):
    from app.db.models import Line, Project
    from app.projects import parser_config

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        line = db.get(Line, lines[1].id)
        line.line_type, line.source_raw, line.translation = 'dialogue', '[一人称]の[名前]', 'My [名前]'
        db.flush()
        # Stored before the mapping existed, so the candidate still carries the raw macro.
        _rejected_restore(db, line, '[一人称] near [名前]')
        request = _stage_request(db, project, line, parser_config(project), stage)
        assert '"rejected_candidate": "⟪SELF0:first-person⟫ near [[T1]]"' in request.user


def test_choice_line_overflow_retry_candidate_keeps_the_macro_as_required_code(ctx_with_lines):
    from app.db.models import Line, Project
    from app.projects import parser_config
    from app.qc.rules import apply_qc
    from app.translation.autofix import overflow_feedback
    from app.translation.runners import Reply

    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.engine = 'hibiki'
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        project.chars_per_line, project.lines_per_box = 10, 1
        line = db.get(Line, lines[1].id)
        line.line_type, line.source_raw, line.status = 'choice', '[一人称]の[名前]', 'drafted'
        line.translation = '[一人称] and [名前] go somewhere far away'
        db.flush()
        config = parser_config(project)
        apply_qc(line, config)
        assert [issue['rule'] for issue in line.qc_issues] == ['BOX_OVERFLOW']
        feedback = overflow_feedback(db, line, Reply('[[T0]] and [[T1]] go somewhere else', None), config)
        assert feedback['rejected_candidate'] == '[[T0]] and [[T1]] go somewhere else'
