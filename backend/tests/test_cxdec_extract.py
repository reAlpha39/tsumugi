from types import SimpleNamespace

import pytest

from app.db.models import Job, Project


@pytest.fixture
def ready(app, client, project_slug, tmp_path, monkeypatch):
    tool = tmp_path / 'tools' / 'Cxdec_Tools' / 'cxdec-tools.exe'
    tool.parent.mkdir(parents=True)
    tool.write_bytes(b'fake')
    app.state.settings = app.state.settings.model_copy(update={'tool_dir': tool.parent.parent})
    started = []
    monkeypatch.setattr('threading.Thread', lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    return f'/api/projects/{project_slug}/extract', started


def test_start_refuses_while_a_job_is_active(ready, client, project_slug, db_for):
    url, _ = ready
    with db_for(project_slug) as db:
        db.add(Job(stage='draft', status='paused', runner={}, scope={}, options={}, log=[]))
        db.commit()
    r = client.post(url + '/cxdec')
    assert (r.status_code, r.json()['detail']) == (409, 'a run is already active')


def test_start_refuses_while_a_dump_is_running(ready, client, project_slug, db_for):
    url, _ = ready
    with db_for(project_slug) as db:
        db.get_one(Project, project_slug).dump_state = {'started_at': 'now', 'preexisting': []}
        db.commit()
    assert client.post(url + '/cxdec').status_code == 409


def test_start_needs_the_game_exe(ready, client, project_slug, db_for):
    url, _ = ready
    with db_for(project_slug) as db:
        db.get_one(Project, project_slug).game_exe = None
        db.commit()
    r = client.post(url + '/cxdec')
    assert (r.status_code, r.json()['detail']) == (409, 'set the game exe first')


def test_start_needs_a_data_archive(ready, client, sample_game):
    url, _ = ready
    (sample_game / 'data.xp3').unlink()
    r = client.post(url + '/cxdec')
    assert (r.status_code, r.json()['detail']) == (409, 'no data*.xp3 in the game folder')


def test_start_needs_free_space(ready, client, sample_game, monkeypatch):
    url, _ = ready
    (sample_game / 'data.xp3').write_bytes(b'x' * (2 * 1024 * 1024))
    monkeypatch.setattr('app.cxdec_extract.shutil.disk_usage', lambda _: SimpleNamespace(free=1024 * 1024))
    r = client.post(url + '/cxdec')
    assert r.status_code == 409 and '1 MB' in r.json()['detail'] and '5 MB' in r.json()['detail']


def test_start_without_the_tool_is_424(ready, client, tmp_path, app):
    url, _ = ready
    app.state.settings = app.state.settings.model_copy(update={'tool_dir': tmp_path})
    assert client.post(url + '/cxdec').status_code == 424


def test_start_creates_the_job_and_its_thread(ready, client, lan_client, project_slug, db_for):
    from app.cxdec_extract import run_cxdec
    url, started = ready
    assert lan_client.post(url + '/cxdec').status_code == 403
    r = client.post(url + '/cxdec')
    assert r.status_code == 201
    job_id = r.json()['job_id']
    assert len(started) == 1 and started[0]['target'] is run_cxdec and started[0]['daemon']
    assert started[0]['args'][2] == job_id
    with db_for(project_slug) as db:
        job = db.get_one(Job, job_id)
        assert (job.stage, job.status, job.options) == ('extract', 'queued', {'extract': True, 'method': 'cxdec'})
    assert client.get(url).json() == {'job_id': job_id, 'method': 'cxdec'}
    run_cxdec(*started[0]['args'])
    with db_for(project_slug) as db:
        assert db.get_one(Job, job_id).status == 'done'


def test_data_archives_match_case_insensitively_in_load_order(tmp_path):
    from app.cxdec_extract import data_archives
    for name in ('DATA.XP3', 'data2.xp3', 'bgimage.xp3', 'patch.xp3'):
        (tmp_path / name).touch()
    assert [p.name for p in data_archives(tmp_path)] == ['DATA.XP3', 'data2.xp3']


@pytest.mark.parametrize('options,method', [({'extract': True, 'method': 'agent'}, 'agent'), ({'extract': True, 'method': 'cxdec'}, 'cxdec'), ({'extract': True}, 'agent')])
def test_get_extract_reports_the_method(ready, client, project_slug, db_for, options, method):
    url, _ = ready
    assert client.get(url).json() == {'job_id': None, 'method': None}
    with db_for(project_slug) as db:
        job = Job(stage='extract', status='running', runner={}, scope={}, options=options, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    assert client.get(url).json() == {'job_id': job_id, 'method': method}


def test_fake_tool_plan(tmp_path):
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps({'files': {'data.xp3/scn/a.scn': [0, 255]}, 'lines': ['working'],
                                'restored_files': 1, 'unrestored_files': 2, 'exit_code': 3}))
    out = tmp_path / 'out'
    fake = Path(__file__).parent / 'fake_cxdec.py'
    result = subprocess.run([sys.executable, str(fake), 'recover', 'xp3hnp', str(tmp_path / 'in'), str(out)],
                            env={**os.environ, 'FAKE_CXDEC_PLAN': str(plan)}, capture_output=True, text=True)
    assert result.returncode == 3
    assert (out / 'data.xp3/scn/a.scn').read_bytes() == b'\x00\xff'
    assert result.stdout.splitlines() == ['working', 'final summary game=Cxdec HxCrypt restored_files=1 unrestored_files=2']


def test_tool_command_uses_bundled_tool(ready, app, tmp_path):
    from app.cxdec_extract import tool_command
    work = tmp_path / 'work'
    assert tool_command(app.state.settings, work) == [str(app.state.settings.tool_dir / 'Cxdec_Tools/cxdec-tools.exe'),
                                                     'recover', 'xp3hnp', str(work / 'in'), str(work / 'out')]


def test_stub_preserves_stop(ready, client, project_slug, db_for):
    from app.cxdec_extract import run_cxdec
    url, started = ready
    job_id = client.post(url + '/cxdec').json()['job_id']
    client.post(f'/api/projects/{project_slug}/jobs/{job_id}/stop')
    run_cxdec(*started[0]['args'])
    with db_for(project_slug) as db:
        assert db.get_one(Job, job_id).status == 'cancelled'
