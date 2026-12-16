import time
from threading import Event

import pytest
from sqlalchemy import inspect

from app.core.agy import AgyPathError, NO_AGY
from app.db.models import AiResponse, Job, JobEvent, Line, Revision
from tests.fakes import FakeRunner

TEMPLATE = {"system": "x", "user": "{{lines}}"}


def wait(client, url):
    for _ in range(200):
        result = client.get(url).json()
        if result['done']:
            return result
        time.sleep(.01)
    pytest.fail('try did not finish')


def test_try_and_isolation(client, project_slug, db_for, monkeypatch):
    from app.api import prompts
    runner = FakeRunner()
    monkeypatch.setattr(prompts, 'runner_named', lambda settings, name: runner, raising=False)
    url = f'/api/projects/{project_slug}/prompts/draft/try'
    with db_for(project_slug) as db:
        lines = db.query(Line).limit(2).all()
        ids = [line.id for line in lines]
        before = [[getattr(line, c.key) for c in inspect(Line).columns] for line in lines]
        counts = [db.query(model).count() for model in (Revision, AiResponse, JobEvent, Job)]
        db.add(Job(stage='draft', options={'pipeline': True}, status='running'))
        db.commit()
        counts[-1] += 1
    r = client.post(url, json={'line_ids': [ids[0], ids[0], ids[1]], 'runner': 'fake', 'templates': [TEMPLATE, TEMPLATE]})
    assert r.status_code == 200
    try_url = url + '/' + r.json()['id']
    result = wait(client, try_url)
    assert len(result['cells']) == 4 and all(c['status'] == 'done' for c in result['cells'])
    assert client.get(try_url.replace('/draft/', '/review/')).status_code == 404
    with db_for(project_slug) as db:
        assert [db.query(model).count() for model in (Revision, AiResponse, JobEvent, Job)] == counts
        assert [[getattr(db.get(Line, i), c.key) for c in inspect(Line).columns] for i in ids] == before


def test_validation(client, project_slug, db_for, monkeypatch):
    from app.api import prompts
    monkeypatch.setattr(prompts, 'runner_named', lambda settings, name: FakeRunner(), raising=False)
    url = f'/api/projects/{project_slug}/prompts/draft/try'
    with db_for(project_slug) as db:
        line = db.query(Line).first().id
    body = {'line_ids': [line], 'runner': 'fake', 'templates': [TEMPLATE]}
    for changes in ({'line_ids': []}, {'line_ids': list(range(1, 22))}, {'templates': []}, {'templates': [TEMPLATE]*3}, {'templates': [{'system': '', 'user': '{{lines}}'}]}):
        assert client.post(url, json={**body, **changes}).status_code == 422
    r = client.post(url, json={**body, 'line_ids': [999999]})
    assert (r.status_code, r.json()['detail']) == (404, 'line not found')
    for stage in ('review', 'fluency', 'autofix', 'escalate', 'judge'):
        r = client.post(url.replace('/draft/', f'/{stage}/'), json=body)
        assert (r.status_code, r.json()['detail']) == (409, f'#{line}: line has no translation')
    def missing(settings, name):
        raise LookupError(f'no runner named {name}')
    monkeypatch.setattr(prompts, 'runner_named', missing)
    r = client.post(url, json=body)
    assert (r.status_code, r.json()['detail']) == (404, 'no runner named fake')
    def no_agy(settings, name):
        raise AgyPathError(NO_AGY)
    monkeypatch.setattr(prompts, 'runner_named', no_agy)
    r = client.post(url, json=body)
    assert (r.status_code, r.json()['detail']) == (409, NO_AGY)
    from app.core.codex import NO_CODEX, CodexPathError
    def no_codex(settings, name):
        raise CodexPathError(NO_CODEX)
    monkeypatch.setattr(prompts, 'runner_named', no_codex)
    r = client.post(url, json=body)
    assert (r.status_code, r.json()['detail']) == (409, NO_CODEX)


def test_a_line_with_no_source_is_named(client, project_slug, db_for, monkeypatch):
    from app.api import prompts
    monkeypatch.setattr(prompts, 'runner_named', lambda settings, name: FakeRunner(), raising=False)
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.source_raw = ''
        db.commit()
        line_id = line.id
    r = client.post(f'/api/projects/{project_slug}/prompts/draft/try',
                    json={'line_ids': [line_id], 'runner': 'fake', 'templates': [TEMPLATE]})
    assert (r.status_code, r.json()['detail']) == (409, f'#{line_id}: line has no source')


@pytest.mark.parametrize('line_ids', [[0], [2**63], [1, 2**63]])
def test_try_refuses_an_id_outside_the_line_range(client, project_slug, line_ids):
    r = client.post(f'/api/projects/{project_slug}/prompts/draft/try',
                    json={'line_ids': line_ids, 'runner': 'fake', 'templates': [TEMPLATE]})
    assert r.status_code == 422


def test_stop_and_project_isolation(client, project_slug, db_for, monkeypatch, sample_game):
    from app.api import prompts
    from app.core.config import load_settings
    from app.projects import create_project
    entered, release = Event(), Event()
    class Slow(FakeRunner):
        def translate(self, req, on_retry=None):
            entered.set()
            release.wait(5)
            return super().translate(req, on_retry)
    monkeypatch.setattr(prompts, 'runner_named', lambda settings, name: Slow(), raising=False)
    with db_for(project_slug) as db:
        line = db.query(Line).first().id
    url = f'/api/projects/{project_slug}/prompts/draft/try'
    r = client.post(url, json={'line_ids': [line], 'runner': 'fake', 'templates': [TEMPLATE]})
    try_url = url + '/' + r.json()['id']
    assert entered.wait(5)
    other = create_project(load_settings(), title='other', game_path=sample_game, extracted_dir=None, game_exe=None)
    foreign = try_url.replace(project_slug, other.slug)
    assert client.get(foreign).status_code == 404
    assert client.post(foreign + '/stop').status_code == 404
    assert client.post(try_url + '/stop').json() == {'stopped': True}
    release.set()
    assert wait(client, try_url)['cells'][0]['status'] == 'cancelled'
    assert client.post(url + '/missing/stop').status_code == 404
