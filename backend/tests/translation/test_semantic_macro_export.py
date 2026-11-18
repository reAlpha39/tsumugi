"""Production save and packed Hibiki export using a disposable synthetic game."""
import hashlib

from app.core.config import load_settings
from app.db.models import Line, Project, Revision
from app.engines.base import promote_source
from app.engines.hibiki.adapter import HibikiAdapter
from app.importer import apply_import
from app.patching import collect_exports
from app.projects import create_project, parser_config
from app.qc.rules import apply_qc
from app.translation.autofix import apply_fix
from app.translation.escalate_apply import apply_escalate
from app.translation.fluency import apply_fluency
from app.translation.pipeline import save_translation
from app.translation.review import apply_review
from app.translation.runners import Reply
from tests.engines.hibiki.test_adapter import read_patch, write_game


def test_semantics_survive_stage_saves_and_real_hibiki_pack(tmp_path):
    raw = ''.join(f'@nm t="愛子"\n[一人称]は[名前]と[謎]{i}[np]\n' for i in range(6))
    archives = [('arc/system.dat', {'common.ks': raw}, True)]
    game = write_game(tmp_path / 'game', archives=archives, init_text='@addarc path="arc/system.dat"\n')
    ctx = create_project(load_settings(), title='proof', game_path=game, extracted_dir=None,
                         game_exe='bride.exe', engine='hibiki')
    adapter = HibikiAdapter(load_settings())
    with ctx.Session() as db:
        apply_import(db, adapter.import_scripts(game, None, ctx.dir, {}, frozenset(), None))
        db.commit()
    promote_source(ctx.dir)
    source = ctx.dir / 'source/common.ks'
    original = source.read_bytes()
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        project.chars_per_line = 20
        config = parser_config(project)
        lines = db.query(Line).order_by(Line.ordinal).all()
        assert len(lines) == 6
        baseline = [(l.source_raw, l.source_hash, l.ordinal) for l in lines]
        for line in lines:
            save_translation(db, line, Reply('I saw [[T1]] and [[T2]]', None, {}),
                             stage='draft', author='test', job_id=None, config=config)
        def reply(text):
            return Reply(text, 'proof', {'action': 'rewrite'})
        apply_review(db, lines[0], reply('I met [[T1]] and [[T2]]'), selected=lines[0].translation,
                     author='test', job_id=None, config=config, include_accepted=False)
        apply_fluency(db, lines[1], reply('They told me a very long story about [[T1]] and [[T2]]'), selected=lines[1].translation,
                      author='test', job_id=None, config=config, include_accepted=False,
                      glossary_targets=(), standalone_honorifics=True)
        save_translation(db, lines[2], Reply('⟪SELF0:first-person⟫ [[T1]] [[T2]]', None, {}),
                         stage='draft', author='test', job_id=None, config=config)
        assert apply_fix(db, lines[2], reply('My friend [[T1]] and [[T2]]'),
                         author='test', job_id=None, config=config).action == 'fixed'
        apply_escalate(db, lines[3], reply('We saw [[T1]] and [[T2]]'), selected=lines[3].translation,
                       author='test', job_id=None, config=config)
        apply_fluency(db, lines[4], reply('We saw [[T1]] and [[T2]]'), selected=lines[4].translation,
                      author='test', job_id=None, config=config, include_accepted=False,
                      glossary_targets=(), standalone_honorifics=True)
        seeded = [(r.id, r.text, r.stage) for r in db.query(Revision).filter_by(line_id=lines[4].id).all()]
        assert apply_review(db, lines[4], Reply('', 'restore', {'action': 'restore'}), selected=lines[4].translation,
                            author='test', job_id=None, config=config, include_accepted=False).action == 'restored'
        assert [line.translation for line in lines[:5]] == [
            'I met [名前] and [謎]', 'They told me a very long story about [名前] and [謎]',
            'My friend [名前] and [謎]', 'We saw [名前] and [謎]', 'I saw [名前] and [謎]',
        ]
        lines[5].translation = '[一人称] and [名前] and [謎]'
        lines[5].status = 'accepted'  # simulate stale stored QC and acceptance
        apply_qc(lines[5], config)
        assert any(i['rule'] == 'UNRESOLVED_MACRO' for i in lines[5].qc_issues)
        for line in lines[:5]:
            apply_qc(line, config)
            assert line.qc_status == 'clean'
            line.status = 'accepted'
        db.flush()
        exports = collect_exports(db, project, adapter)
        assert [m.ordinal for m in exports['common.ks']] == list(range(5))
        scripts = ctx.dir / 'build/scripts'
        adapter.export_scripts(ctx.dir, {}, exports, scripts)
        patch = adapter.build_patch(scripts, ctx.dir / 'build', ctx.dir)
        result = read_patch(patch)['common.ks']
        for message in exports['common.ks']:
            assert message.body in result
            assert '[名前]' in message.body and '[謎]' in message.body
        assert 'They told me a very[r]long story about [名前][r]and [謎][np]' in result
        assert '[一人称]は[名前]と[謎]5' in result
        assert source.read_bytes() == original
        assert hashlib.sha256(source.read_bytes()).digest() == hashlib.sha256(original).digest()
        assert [(l.source_raw, l.source_hash, l.ordinal) for l in lines] == baseline
        assert [(r.id, r.text, r.stage) for r in db.query(Revision).filter(Revision.id.in_([x[0] for x in seeded])).all()] == seeded


def test_pipeline_semantics_reach_real_hibiki_patch(tmp_path, make_job_ctx):
    from app.db.models import Job
    from app.translation.pipeline import run_pipeline
    from app.translation.runners import RunnerResult
    from app.translation.speakers import SYSTEM_PREFIX
    from tests.fakes import FakeRunner

    raw = ('@nm t="愛子"\n[一人称]は[名前]と[謎]会った[np]\n'
           '@nm t="愛子"\n[一人称]は[名前]と[謎]待つ[np]\n')
    game = write_game(tmp_path / 'game', archives=[('arc/system.dat', {'common.ks': raw}, True)],
                      init_text='@addarc path="arc/system.dat"\n')
    ctx = create_project(load_settings(), title='pipeline proof', game_path=game, extracted_dir=None,
                         game_exe='bride.exe', engine='hibiki')
    adapter = HibikiAdapter(load_settings())
    with ctx.Session() as db:
        apply_import(db, adapter.import_scripts(game, None, ctx.dir, {}, frozenset(), None))
        db.commit()
    promote_source(ctx.dir)
    staged = ctx.dir / 'source/common.ks'
    original = staged.read_bytes()
    with ctx.Session() as db:
        project = db.query(Project).one()
        project.parser_config = {'semantic_macros': {'一人称': 'first_person'}}
        lines = db.query(Line).order_by(Line.ordinal).all()
        good, bad = [line.id for line in lines]
        identities = [(line.source_raw, line.source_hash, line.ordinal) for line in lines]
        prior = Revision(line_id=good, stage='draft', author='test', text='Earlier history')
        db.add(prior)
        db.commit()
        prior_id = prior.id

    class SemanticRunner(FakeRunner):
        def translate(self, req, on_retry=None):
            if req.system.startswith(SYSTEM_PREFIX):
                return super().translate(req, on_retry)
            self.requests.append(req)
            answers = {good: 'I met [[T1]] and [[T2]]', bad: '⟪SELF0:first-person⟫ [[T1]] [[T2]]'}
            return RunnerResult({i: Reply(answers[i], None, {}) for i in req.line_ids}, 100, 20, 5, 'fake-model')

    runner = SemanticRunner()
    job_id = make_job_ctx(ctx, stage='draft', options={'pipeline': True})
    run_pipeline(ctx, job_id, runner)
    draft = runner.requests[0]
    assert set(draft.line_ids) == {good, bad}
    assert any(set(request.line_ids) == {bad} for request in runner.requests[1:])
    assert '⟪SELF0:first-person⟫' in draft.user
    assert '[[T1]]' in draft.user and '[[T2]]' in draft.user
    assert 'Translate their meaning naturally in context' in draft.system
    with ctx.Session() as db:
        project = db.query(Project).one()
        lines = db.query(Line).order_by(Line.ordinal).all()
        assert db.get(Job, job_id).status in ('done', 'done_with_errors')
        assert (lines[0].status, lines[0].translation, lines[0].qc_status) == ('accepted', 'I met [名前] and [謎]', 'clean')
        assert lines[1].status != 'accepted'
        assert any(issue['rule'] == 'UNRESOLVED_MACRO' for issue in lines[1].qc_issues)
        assert (db.get(Revision, prior_id).stage, db.get(Revision, prior_id).author,
                db.get(Revision, prior_id).text) == ('draft', 'test', 'Earlier history')
        assert [(line.source_raw, line.source_hash, line.ordinal) for line in lines] == identities
        exports = collect_exports(db, project, adapter)
        assert [message.ordinal for message in exports['common.ks']] == [0]
        scripts = ctx.dir / 'build/scripts'
        adapter.export_scripts(ctx.dir, {}, exports, scripts)
        packed = read_patch(adapter.build_patch(scripts, ctx.dir / 'build', ctx.dir))['common.ks']
        assert 'I met [名前] and [謎]' in packed
        assert '[一人称]は[名前]と[謎]待つ' in packed
        assert staged.read_bytes() == original
