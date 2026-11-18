import pytest

from app.db.models import Job, Line, Project
from tests.api.test_projects_api import session_for

MAPPING = {'semantic_macros': {'一人称': 'first_person'}}


def test_non_hibiki_activation_rejected(client, project_slug):
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING})
    assert response.status_code == 422
    with session_for(project_slug) as db:
        assert not db.get(Project, project_slug).parser_config.get('semantic_macros')


@pytest.mark.parametrize('status', ['queued', 'running', 'paused', 'stopping'])
def test_mapping_change_refused_during_job(client, project_slug, status):
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        db.add(Job(stage='draft', status=status, runner={}, scope={}, options={}, log=[]))
        db.commit()
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING})
    assert response.status_code == 409


def test_activation_rechecks_translations(client, project_slug):
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        line = db.query(Line).first()
        line.source_raw = '[一人称]は'
        line.translation = '[一人称] is'
        line.status = 'accepted'
        db.commit()
        line_id = line.id
    assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING}).status_code == 200
    with session_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == 'drafted'
        assert line.qc_status == 'error'
        assert line.translation == '[一人称] is'


def test_activation_refuses_collision_without_changes(client, project_slug):
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        line = db.query(Line).first()
        line.source_raw = '@一人称\n'
        db.commit()
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING})
    assert response.status_code == 422
    assert '一人称' in response.text
    with session_for(project_slug) as db:
        assert not db.get(Project, project_slug).parser_config.get('semantic_macros')


def test_activation_refuses_reserved_self_marker_in_source(client, project_slug):
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        db.query(Line).first().source_raw = '⟪SELF0:first-person⟫は'
        db.commit()
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING})
    assert response.status_code == 422
    assert 'SELF' in response.text
    with session_for(project_slug) as db:
        assert not db.get(Project, project_slug).parser_config.get('semantic_macros')


def test_activation_skips_a_source_that_no_longer_parses(client, project_slug):
    # Such a line already waits for a re-import and is never masked or exported; it must not 500 the save.
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        db.query(Line).first().source_raw = '[一人称]は[broken'
        db.commit()
    assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING}).status_code == 200


def test_active_try_blocks_mapping_change(client, project_slug, monkeypatch):
    import app.api.projects as projects
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        db.commit()
    monkeypatch.setattr(projects, 'has_active_try', lambda slug: True)
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING})
    assert response.status_code == 409


def test_switch_away_requires_clearing_mapping(client, project_slug, sample_game):
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.engine = 'hibiki'
        project.parser_config = MAPPING
        db.commit()
    response = client.patch(f'/api/projects/{project_slug}/game', json={'game_path': str(sample_game)})
    assert response.status_code == 422
    with session_for(project_slug) as db:
        assert db.get(Project, project_slug).parser_config == MAPPING
        assert db.get(Project, project_slug).engine == 'hibiki'


def test_staged_collision_leaves_source_and_database_unchanged(client, project_slug, monkeypatch):
    import app.api.projects as projects
    from app.engines.base import ExtractedFile, ExtractedMessage, ImportResult
    from app.core.config import load_settings
    from app.projects import open_project

    ctx = open_project(load_settings(), project_slug)
    with ctx.Session() as db:
        project = db.get(Project, project_slug)
        project.engine = 'hibiki'
        project.parser_config = MAPPING
        before = [(line.id, line.source_raw, line.source_hash) for line in db.query(Line)]
        db.commit()
    source = ctx.dir / 'source/scenario/first.ks'
    old = source.read_bytes()

    class Adapter:
        def engine_name(self): return 'hibiki'
        def import_scripts(self, *args, **kwargs):
            (ctx.dir / 'source.new').mkdir()
            return ImportResult([ExtractedFile('collision.ks', 'hash', [
                ExtractedMessage(1, 'dialogue', None, '@一人称\ntext', 'hash')])], False)

    monkeypatch.setattr(projects, '_checked_adapter', lambda *args: Adapter())
    response = client.post(f'/api/projects/{project_slug}/import', json={})
    assert response.status_code == 422
    assert 'collision.ks' in response.text and '一人称' in response.text
    assert source.read_bytes() == old and not (ctx.dir / 'source.new').exists()
    with ctx.Session() as db:
        assert [(line.id, line.source_raw, line.source_hash) for line in db.query(Line)] == before


def test_try_registration_uses_project_lock(project_slug):
    from fastapi import HTTPException
    from app.api.projects import _project_lock
    from app.core.config import load_settings
    from app.projects import open_project
    from app.translation.studio_try import start_try
    from tests.fakes import FakeRunner

    ctx = open_project(load_settings(), project_slug)
    with _project_lock(ctx), pytest.raises(HTTPException) as error:
        start_try(ctx, 'draft', [], FakeRunner(), [])
    assert error.value.status_code == 409


def test_unrelated_settings_allowed_during_job(client, project_slug):
    with session_for(project_slug) as db:
        db.add(Job(stage='draft', status='running', runner={}, scope={}, options={}, log=[]))
        db.commit()
    assert client.patch(f'/api/projects/{project_slug}', json={'chars_per_line': 42}).status_code == 200


def test_start_cannot_enter_while_mapping_change_is_committing(client, project_slug, monkeypatch):
    from threading import Event, Thread
    from fastapi import HTTPException
    import app.api.projects as projects
    from app.core.config import load_settings
    from app.projects import open_project
    from app.translation.studio_try import start_try
    from tests.fakes import FakeRunner

    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        db.commit()
    entered, release = Event(), Event()
    original = projects.recheck_lines
    def blocked(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return original(*args, **kwargs)
    monkeypatch.setattr(projects, 'recheck_lines', blocked)
    results = []
    thread = Thread(target=lambda: results.append(client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING})))
    thread.start()
    try:
        assert entered.wait(5)
        assert client.post(f'/api/projects/{project_slug}/jobs', json={'stage': 'draft', 'scope': {}, 'options': {}}).status_code == 409
        ctx = open_project(load_settings(), project_slug)
        with pytest.raises(HTTPException) as error:
            start_try(ctx, 'draft', [], FakeRunner(), [])
        assert error.value.status_code == 409
    finally:
        release.set()
        thread.join(5)
    assert results[0].status_code == 200


def test_unrelated_parser_update_succeeds_while_project_lock_busy(client, project_slug):
    from app.api.projects import _project_lock
    from app.core.config import load_settings
    from app.projects import open_project
    ctx = open_project(load_settings(), project_slug)
    with _project_lock(ctx):
        response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': {'speaker_tag_export': False}})
    assert response.status_code == 200


def test_same_engine_game_update_succeeds_while_project_lock_busy(client, project_slug, sample_game):
    from app.api.projects import _project_lock
    from app.core.config import load_settings
    from app.projects import open_project
    ctx = open_project(load_settings(), project_slug)
    with _project_lock(ctx):
        response = client.patch(f'/api/projects/{project_slug}/game', json={'game_path': str(sample_game)})
    assert response.status_code == 200


def test_mapping_recheck_and_removal_preserve_source_and_history(client, project_slug):
    from app.db.models import Revision, ScriptFile
    from sqlalchemy import inspect
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        line = db.query(Line).first()
        line.source_raw, line.translation, line.status = '[一人称]は', '[一人称] is', 'accepted'
        db.add(Revision(line_id=line.id, stage='human', author='owner', text='old [一人称]'))
        db.commit()
        line_id = line.id
        sources = [(x.id, x.file_id, x.ordinal, x.source_raw, x.source_hash) for x in db.query(Line).order_by(Line.id)]
        files = [(x.id, x.relative_path, x.source_sha256) for x in db.query(ScriptFile).order_by(ScriptFile.id)]
        history = [tuple(getattr(x, c.key) for c in inspect(Revision).columns) for x in db.query(Revision).order_by(Revision.id)]
    assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING}).status_code == 200
    with session_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == 'drafted' and line.qc_status == 'error'
        assert any(issue['rule'] == 'UNRESOLVED_MACRO' for issue in line.qc_issues)
    assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': {}}).status_code == 200
    with session_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == 'drafted' and line.qc_status == 'clean'
        assert line.translation == '[一人称] is'
        assert [(x.id, x.file_id, x.ordinal, x.source_raw, x.source_hash) for x in db.query(Line).order_by(Line.id)] == sources
        assert [(x.id, x.relative_path, x.source_sha256) for x in db.query(ScriptFile).order_by(ScriptFile.id)] == files
        assert [tuple(getattr(x, c.key) for c in inspect(Revision).columns) for x in db.query(Revision).order_by(Revision.id)] == history


def test_import_detection_away_from_hibiki_stops_before_staging(client, project_slug, monkeypatch):
    import app.api.projects as projects
    from app.core.config import load_settings
    from app.projects import open_project
    ctx = open_project(load_settings(), project_slug)
    with ctx.Session() as db:
        project = db.get(Project, project_slug)
        project.engine, project.parser_config = 'hibiki', MAPPING
        db.commit()
    class Adapter:
        def engine_name(self): return 'kirikiri'
        def import_scripts(self, *args, **kwargs): pytest.fail('must not stage')
    monkeypatch.setattr(projects, '_checked_adapter', lambda *args: Adapter())
    before = (ctx.dir / 'source/scenario/first.ks').read_bytes()
    assert client.post(f'/api/projects/{project_slug}/import', json={}).status_code == 422
    assert (ctx.dir / 'source/scenario/first.ks').read_bytes() == before
    assert not (ctx.dir / 'source.new').exists()
    with ctx.Session() as db:
        assert db.get(Project, project_slug).engine == 'hibiki'
        assert db.get(Project, project_slug).parser_config == MAPPING


def test_job_registration_first_blocks_mapping_update(client, project_slug, monkeypatch):
    from threading import Event
    from tests.fakes import FakeRunner
    entered, release = Event(), Event()
    def hold(*args, **kwargs):
        entered.set()
        release.wait(5)
    monkeypatch.setattr('app.api.jobs.runner_for', lambda *a: FakeRunner())
    monkeypatch.setattr('app.api.jobs.run_job', hold)
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        db.commit()
    try:
        assert client.post(f'/api/projects/{project_slug}/jobs', json={'stage': 'draft', 'scope': {}, 'options': {}}).status_code == 201
        assert entered.wait(5)
        assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING}).status_code == 409
    finally:
        release.set()


def test_try_registration_first_blocks_mapping_update(client, project_slug, monkeypatch):
    from threading import Event
    from tests.fakes import FakeRunner
    entered, release = Event(), Event()
    class Slow(FakeRunner):
        def translate(self, request, on_retry=None):
            entered.set()
            release.wait(5)
            return super().translate(request, on_retry)
    monkeypatch.setattr('app.api.prompts.runner_named', lambda *args: Slow())
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = 'hibiki'
        line_id = db.query(Line).first().id
        db.commit()
    try:
        response = client.post(f'/api/projects/{project_slug}/prompts/draft/try', json={
            'line_ids': [line_id], 'runner': 'fake', 'templates': [{'system': 'x', 'user': '{{lines}}'}]})
        assert response.status_code == 200
        assert entered.wait(5)
        assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING}).status_code == 409
    finally:
        release.set()


def test_stale_full_config_is_compared_after_current_writer_commits(client, project_slug):
    from threading import Event, Thread
    from sqlalchemy import update
    started = Event()
    results = []
    with session_for(project_slug) as db:
        db.execute(update(Project).where(Project.id == project_slug).values(engine='hibiki', parser_config=MAPPING))
        db.add(Job(stage='draft', status='queued', runner={}, scope={}, options={}, log=[]))
        db.flush()
        def patch():
            started.set()
            results.append(client.patch(f'/api/projects/{project_slug}', json={'parser_config': {}}))
        thread = Thread(target=patch)
        thread.start()
        assert started.wait(5)
        db.commit()
    thread.join(5)
    assert results and results[0].status_code == 409
    with session_for(project_slug) as db:
        assert db.get(Project, project_slug).parser_config == MAPPING


def test_removing_skip_block_refuses_newly_exposed_collision(client, project_slug):
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.engine = 'hibiki'
        line = db.query(Line).first()
        line.source_raw = '[iscript]\n@一人称\n[endscript]'
        db.commit()
        line_id = line.id
    assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': MAPPING}).status_code == 200
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': {**MAPPING, 'skip_blocks': []}})
    assert response.status_code == 422
    assert '一人称' in response.text
    with session_for(project_slug) as db:
        assert db.get(Project, project_slug).parser_config == MAPPING
        assert db.get(Line, line_id).source_raw == '[iscript]\n@一人称\n[endscript]'


def test_masking_context_change_refused_during_active_job(client, project_slug):
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.engine, project.parser_config = 'hibiki', MAPPING
        db.add(Job(stage='draft', status='running', runner={}, scope={}, options={}, log=[]))
        db.commit()
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': {**MAPPING, 'skip_blocks': []}})
    assert response.status_code == 409


def test_unrelated_parser_change_allowed_during_job_with_active_mapping(client, project_slug):
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.engine, project.parser_config = 'hibiki', MAPPING
        db.add(Job(stage='draft', status='running', runner={}, scope={}, options={}, log=[]))
        db.commit()
    assert client.patch(f'/api/projects/{project_slug}', json={'parser_config': {**MAPPING, 'speaker_tag_export': False}}).status_code == 200


def test_default_explicit_masking_context_allowed_during_job(client, project_slug):
    from app.engines.kirikiri.ks_parser import ParserConfig
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.engine, project.parser_config = 'hibiki', MAPPING
        db.add(Job(stage='draft', status='running', runner={}, scope={}, options={}, log=[]))
        db.commit()
    defaults = ParserConfig.from_dict(MAPPING)
    response = client.patch(f'/api/projects/{project_slug}', json={'parser_config': {**MAPPING, 'skip_blocks': defaults.skip_blocks, 'tag_classes': defaults.tag_classes}})
    assert response.status_code == 200
