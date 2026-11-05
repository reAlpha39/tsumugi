from app.db.models import Job, Project
from app.core.config import load_settings
from app.projects import create_project
import asyncio

from app.project_requests import ProjectRequests


def test_delete_removes_workspace_but_leaves_game_and_patch(client, project_ctx, tmp_path):
    game = tmp_path / 'g'
    patch = game / 'patch.xp3'
    patch.write_bytes(b'patch')
    (project_ctx.dir / 'translation.txt').write_text('translation')
    response = client.delete(f'/api/projects/{project_ctx.slug}')
    assert response.status_code == 204
    assert not project_ctx.dir.exists()
    assert patch.read_bytes() == b'patch'
    assert client.get(f'/api/projects/{project_ctx.slug}').status_code == 404


def test_delete_refuses_live_job_and_unfinished_dump(client, project_ctx):
    with project_ctx.Session() as db:
        job = Job(stage='draft', status='cancelled', runner={}, scope={}, options={}, log=[])
        db.add(job)
        db.commit()
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 409
    with project_ctx.Session() as db:
        db.delete(db.get(Job, job.id))
        db.get(Project, project_ctx.slug).dump_state = {'started_at': 'now'}
        db.commit()
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 409
    assert project_ctx.dir.exists()


def test_delete_is_a_host_action(lan_client, project_ctx):
    assert lan_client.delete(f'/api/projects/{project_ctx.slug}').status_code == 403
    assert project_ctx.dir.exists()


def test_delete_unlinks_external_symlink_without_touching_target(client, project_ctx, tmp_path):
    external = tmp_path / 'outside'
    external.mkdir()
    (external / 'keep').write_text('safe')
    (project_ctx.dir / 'link').symlink_to(external, target_is_directory=True)
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 204
    assert (external / 'keep').read_text() == 'safe'


def test_recreated_slug_uses_new_database(client, project_ctx, tmp_path):
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 204
    new = create_project(load_settings(), title='t', game_path=tmp_path / 'g', extracted_dir=None, game_exe=None)
    assert new.slug == project_ctx.slug
    assert client.get('/api/projects/t').json()['title'] == 't'


def test_delete_refuses_assistant_that_is_running_or_winding_down(client, app, project_ctx):
    turns = app.state.assistant_turns
    handle = turns.start(project_ctx.slug)
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 409
    turns.stop(project_ctx.slug)
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 409
    turns.finish(project_ctx.slug, handle)
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 204


def test_delete_refuses_game_inside_workspace(client, project_ctx):
    inside = project_ctx.dir / 'game'
    inside.mkdir()
    with project_ctx.Session() as db:
        db.get(Project, project_ctx.slug).game_path = str(inside)
        db.commit()
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 409
    assert inside.exists()


def test_delete_removes_project_owned_dump(client, project_ctx):
    dump = project_ctx.dir / 'dump'
    dump.mkdir()
    (dump / 'script.ks').write_text('generated')
    with project_ctx.Session() as db:
        db.get(Project, project_ctx.slug).extracted_dir = str(dump)
        db.commit()
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 204
    assert not project_ctx.dir.exists()


def test_delete_refuses_other_extracted_folder_inside_workspace(client, project_ctx):
    inside = project_ctx.dir / 'my-scripts'
    inside.mkdir()
    with project_ctx.Session() as db:
        db.get(Project, project_ctx.slug).extracted_dir = str(inside)
        db.commit()
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 409
    assert inside.exists()


def test_delete_refuses_workspace_inside_game_folder(client, project_ctx):
    with project_ctx.Session() as db:
        db.get(Project, project_ctx.slug).game_path = str(project_ctx.dir.parent)
        db.commit()
    assert client.delete(f'/api/projects/{project_ctx.slug}').status_code == 409
    assert project_ctx.dir.exists()


def test_delete_cleanup_failure_keeps_project_database(client, project_ctx, monkeypatch):
    import app.api.projects as api_projects
    (project_ctx.dir / 'generated').mkdir()
    def fail(path):
        (path / 'project.db').unlink(missing_ok=True)
        raise PermissionError('locked')
    monkeypatch.setattr(api_projects.shutil, 'rmtree', fail)
    response = client.delete(f'/api/projects/{project_ctx.slug}')
    assert response.status_code == 500
    assert 'locked' in response.json()['detail']
    assert client.get(f'/api/projects/{project_ctx.slug}').status_code == 200


def test_concurrent_requests_cannot_enter_a_deleting_project():
    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()
        async def app(scope, receive, send):
            entered.set()
            await release.wait()
        middleware = ProjectRequests(app)
        messages = []
        async def send(message):
            messages.append(message)
        async def receive():
            return {'type': 'http.request', 'body': b''}
        scope = {'type': 'http', 'method': 'DELETE', 'path': '/api/projects/t'}
        task = asyncio.create_task(middleware(scope, receive, send))
        await entered.wait()
        await asyncio.wait_for(middleware(scope, receive, send), timeout=1)
        await middleware({**scope, 'method': 'GET'}, receive, send)
        assert [m['status'] for m in messages if m['type'] == 'http.response.start'] == [409, 409]
        release.set()
        await task
    asyncio.run(scenario())
