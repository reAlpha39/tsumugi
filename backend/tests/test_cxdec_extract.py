import json
import sys
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import pytest

from app import xp3brute
from app.db.models import Job, Project
from tests.fakes import fake_scn


UNPACK_COMMAND = xp3brute.unpack_command  # the real one; `fake_tools` replaces it


@pytest.fixture
def ready(app, client, project_slug, tmp_path, monkeypatch):
    tools = tmp_path / 'tools'
    for name in ('Cxdec_Tools/cxdec-tools.exe', 'GARbro/GARbro.Console.exe', 'KirikiriDescrambler.exe'):
        (tools / name).parent.mkdir(parents=True, exist_ok=True)
        (tools / name).write_bytes(b'fake')
    app.state.settings = app.state.settings.model_copy(update={'tool_dir': tools})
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


@pytest.mark.parametrize('tool', ['GARbro/GARbro.Console.exe', 'KirikiriDescrambler.exe'])
def test_start_needs_every_bundled_tool(ready, client, app, tool):
    url, _ = ready
    (app.state.settings.tool_dir / tool).unlink()
    assert client.post(url + '/cxdec').status_code == 424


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
    assert client.get(url).json() == {'job_id': job_id, 'method': 'cxdec', 'mode': 'approval', 'runner': None, 'approval': None}


def test_data_archives_match_case_insensitively_in_load_order(tmp_path):
    from app.cxdec_extract import data_archives
    for name in ('DATA.XP3', 'data2.xp3', 'bgimage.xp3', 'patch.xp3'):
        (tmp_path / name).touch()
    assert [p.name for p in data_archives(tmp_path)] == ['DATA.XP3', 'data2.xp3']


@pytest.mark.parametrize('options,method', [({'extract': True, 'method': 'agent'}, 'agent'), ({'extract': True, 'method': 'cxdec'}, 'cxdec'), ({'extract': True}, 'agent')])
def test_get_extract_reports_the_method(ready, client, project_slug, db_for, options, method):
    url, _ = ready
    assert client.get(url).json() == {'job_id': None, 'method': None, 'mode': 'approval', 'runner': None, 'approval': None}
    with db_for(project_slug) as db:
        job = Job(stage='extract', status='running', runner={}, scope={}, options=options, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    assert client.get(url).json() == {'job_id': job_id, 'method': method, 'mode': 'approval', 'runner': None, 'approval': None}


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


def test_tool_command_dump_mode(ready, app, tmp_path):
    from app.cxdec_extract import tool_command
    work = tmp_path / 'work'
    assert tool_command(app.state.settings, work, 'dump')[1:] == ['dump', str(work / 'in'), str(work / 'out')]


def test_stub_preserves_stop(ready, client, project_slug, db_for):
    from app.cxdec_extract import run_cxdec
    url, started = ready
    job_id = client.post(url + '/cxdec').json()['job_id']
    client.post(f'/api/projects/{project_slug}/jobs/{job_id}/stop')
    run_cxdec(*started[0]['args'])
    with db_for(project_slug) as db:
        assert db.get_one(Job, job_id).status == 'cancelled'

FAKE_CXDEC = Path(__file__).parent / 'fake_cxdec.py'
FAKE_GARBRO = Path(__file__).parent / 'fake_garbro.py'
FAKE_MSG_TOOL = Path(__file__).parent / 'fake_msg_tool.py'


def cxdec_output(events):
    """What the tools printed, without GARbro's unknown-format line."""
    return [e.message for e in events if e.kind == 'output' and not e.message.endswith('unknown format') and not e.message.startswith('summary total=')]


def last_failed(events):
    return [e for e in events if e.kind == 'failed'][-1]


def fake_cxdec_command(settings, work, mode='recover'):
    head = ['recover', 'xp3hnp'] if mode == 'recover' else ['dump']
    return [sys.executable, str(FAKE_CXDEC), *head, str(work / 'in'), str(work / 'out')]


@pytest.fixture
def fake_tools(tmp_path, monkeypatch):
    """GARbro, msg-tool, Cxdec_Tools and xp3-brute replaced by fakes; returns a setter for GARbro's plan (default: unknown
    format). msg-tool's plan is `tmp_path / 'msg-plan.json'` (default: an error for every archive)."""
    garbro_plan = tmp_path / 'garbro-plan.json'
    garbro_plan.write_text('{}')
    monkeypatch.setenv('FAKE_GARBRO_PLAN', str(garbro_plan))
    monkeypatch.setattr('app.garbro.list_command', lambda settings, archive: [sys.executable, str(FAKE_GARBRO), str(archive)])
    monkeypatch.setattr('app.cxdec_extract.tool_command', fake_cxdec_command)
    msg_plan = tmp_path / 'msg-plan.json'
    msg_plan.write_text('{}')
    monkeypatch.setenv('FAKE_MSG_TOOL_PLAN', str(msg_plan))
    monkeypatch.setattr('app.msg_tool.unpack_command', lambda settings, archive, folder, *flags: [
        sys.executable, str(FAKE_MSG_TOOL), 'unpack', *flags, str(archive), f'{folder}.x'])
    brute_plan = tmp_path / 'brute-plan.json'
    brute_plan.write_text('{}')
    monkeypatch.setenv('FAKE_XP3BRUTE_PLAN', str(brute_plan))
    monkeypatch.setattr('app.xp3brute.unpack_command', lambda settings, archive, out, exe, modules: [sys.executable, str(Path(__file__).parent / 'fake_xp3brute.py'), 'unpack', str(archive), str(out), '--exe', str(exe), '--filter-exe', str(modules), '--no-hx-name-bootstrap', '--no-progress'])
    monkeypatch.setattr('app.cxdec_extract.POLL_S', 0.02)
    return lambda plan: garbro_plan.write_text(json.dumps(plan))


@pytest.fixture
def worker(sample_game, tmp_path, monkeypatch, fake_tools):
    from app.core.config import load_settings
    from app.projects import create_project
    from app.cxdec_extract import run_cxdec

    ctx = create_project(load_settings(), title='Cxdec worker', game_path=sample_game, extracted_dir=None, game_exe='game.exe')
    with ctx.Session() as db:
        job = Job(stage='extract', runner={}, scope={}, options={'extract': True, 'method': 'cxdec'}, log=[])
        db.add(job)
        db.commit()
        job_id = job.id
    plan = tmp_path / 'plan.json'
    def run(**options):
        plan.write_text(json.dumps(options))
        monkeypatch.setenv('FAKE_CXDEC_PLAN', str(plan))
        run_cxdec(ctx, load_settings(), job_id)
    def result():
        from app.db.models import JobEvent
        with ctx.Session() as db:
            return db.get_one(Job, job_id), db.query(JobEvent).filter_by(job_id=job_id).order_by(JobEvent.id).all()
    return ctx, job_id, run, result


def test_copy_logs_what_it_copied(worker):
    ctx, _, run, result = worker
    run(restored_files=1)
    assert any(e.message.startswith('Copied game.exe and data.xp3 (') and e.message.endswith(' MB) into the work folder; other archives are not read') for e in result()[1])
    assert not (ctx.dir / 'cxdec-work').exists()


def test_copy_log_names_only_what_it_copied(worker, sample_game):
    ctx, _, run, result = worker
    (sample_game / 'data.xp3').unlink()
    run(restored_files=1)
    assert any(e.message.startswith('Copied game.exe (') for e in result()[1])


def test_stop_during_the_copy(worker, monkeypatch):
    ctx, job_id, run, result = worker
    import app.cxdec_extract as cx
    original_status, original_copy, original_run = cx._status, cx._copy_inputs, cx._run_tool
    copying, calls = False, 0
    def copy(*args):
        nonlocal copying
        copying = True
        return original_copy(*args)
    def stop(ctx, job_id):
        nonlocal calls
        if copying:
            calls += 1
            if calls == 3:
                with ctx.Session() as db:
                    db.get_one(Job, job_id).status = 'cancelled'
                    db.commit()
        return original_status(ctx, job_id)
    def tool(*args, **kw):
        assert kw['label'] in ('GARbro', 'msg-tool'), 'Cxdec_Tools started'
        return original_run(*args, **kw)
    monkeypatch.setattr(cx, 'COPY_CHUNK', 1)
    monkeypatch.setattr(cx, '_status', stop)
    monkeypatch.setattr(cx, '_copy_inputs', copy)
    monkeypatch.setattr(cx, '_run_tool', tool)
    run(restored_files=1)
    assert result()[0].status == 'cancelled'
    assert not (ctx.dir / 'cxdec-work').exists()


def test_a_full_disk_ends_the_run_with_its_reason(worker, monkeypatch):
    import app.cxdec_extract as cx
    def fail(*args):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(cx, '_copy_inputs', fail)
    _, _, run, result = worker
    run()
    job, events = result()
    assert job.status == 'done_with_errors'
    assert any(e.kind == 'failed' and 'No space left on device' in e.message and 'Internal error' not in e.message for e in events)


def test_tool_output_is_logged_without_colour_codes(worker):
    _, _, run, result = worker
    run(lines=['\x1b[32m INFO\x1b[0m stage done', 'a\rb'], restored_files=1)
    output = [e.message for e in result()[1] if e.kind == 'output']
    assert ' INFO stage done' in output and 'a' in output and 'b' in output
    assert all('\x1b' not in line for line in output)


def test_output_is_capped(worker, monkeypatch):
    monkeypatch.setattr('app.cxdec_extract.OUTPUT_CAP', 3)
    _, _, run, result = worker
    run(lines=['one', 'two', 'three', 'four', 'warn five', 'six'], summary=False, dump={'lines': []})
    output = cxdec_output(result()[1])
    assert output == ['one', 'two', 'three', 'warn five']
    assert any(e.message == '2 more lines not shown' for e in result()[1])


def test_summary_becomes_an_info_event(worker):
    _, _, run, result = worker
    run(restored_files=1219, unrestored_files=1342)
    assert any(e.message == 'Cxdec_Tools named 1219 of 2561 entries' for e in result()[1])


def test_deadline_kills_the_tool(worker, monkeypatch):
    from app import cxdec_process
    original = cxdec_process.kill
    killed = []
    def kill(p, job):
        killed.append(p)
        original(p, job)
    monkeypatch.setattr(cxdec_process, 'kill', kill)
    monkeypatch.setattr('app.cxdec_extract.CXDEC_TIMEOUT_S', 1)
    _, _, run, result = worker
    run(lines=['before timeout'], sleep=30)
    assert next(e for e in result()[1] if e.message.startswith('Cxdec_Tools timed out')).data['detail'] == 'before timeout'
    assert killed and killed[0].poll() is not None and result()[0].status == 'failed'
    assert any(e.kind == 'failed' and e.message.startswith('Cxdec_Tools timed out after') for e in result()[1])


def test_stop_kills_the_tool(worker, monkeypatch):
    import threading
    import time
    from app import cxdec_process
    ctx, job_id, run, result = worker
    original = cxdec_process.kill
    killed = []
    def kill(p, job):
        killed.append(p)
        original(p, job)
    monkeypatch.setattr(cxdec_process, 'kill', kill)
    thread = threading.Thread(target=lambda: run(lines=['started'], sleep=30))
    thread.start()
    for _ in range(200):
        if any(e.message == 'started' for e in result()[1]):
            break
        time.sleep(0.02)
    with ctx.Session() as db:
        db.get_one(Job, job_id).status = 'cancelled'
        db.commit()
    thread.join(5)
    assert not thread.is_alive() and killed and killed[0].poll() is not None
    assert result()[0].status == 'cancelled' and not (ctx.dir / 'cxdec-work').exists()


def test_a_failed_tool_quotes_its_last_lines(worker):
    _, _, run, result = worker
    run(lines=[f'line {n}' for n in range(12)], exit_code=1, summary=False)
    job, events = result()
    failed = next(e for e in events if e.message == 'Cxdec_Tools could not extract the archive.')
    assert job.status == 'done_with_errors' and last_failed(events).message.endswith('Try Let an agent extract or Dump by playing.')
    assert failed.data['detail'] == '\n'.join(f'line {n}' for n in range(2, 12))


def test_nothing_restored_is_a_failure(worker):
    _, _, run, result = worker
    run(restored_files=0)
    job, events = result()
    assert job.status == 'done_with_errors'
    assert last_failed(events).message.endswith('Try Let an agent extract or Dump by playing.')


def test_failed_kill_does_not_remove_a_live_tool_work_folder(worker, monkeypatch):
    from app import cxdec_process
    from app.core import proc
    processes = []
    def fail(p, job):
        processes.append(p)
        raise OSError('kill failed')
    monkeypatch.setattr(cxdec_process, 'kill', fail)
    monkeypatch.setattr('app.cxdec_extract.CXDEC_TIMEOUT_S', 0.1)
    ctx, _, run, _ = worker
    try:
        with pytest.raises(OSError, match='kill failed'):
            run(sleep=30)
        assert processes
        assert (ctx.dir / 'cxdec-work').exists()
    finally:
        if processes:
            if processes[0].poll() is None:
                proc.kill_tree(processes[0])
            processes[0].wait()


def test_all_important_lines_are_kept_after_output_cap(worker, monkeypatch):
    monkeypatch.setattr('app.cxdec_extract.OUTPUT_CAP', 2)
    _, _, run, result = worker
    important = ['ERROR disk', 'Warn one', 'warn two', 'WARN three', 'failed step', 'SUMMARY progress']
    run(lines=['first', 'second', 'ignored', *important], summary=False, dump={'lines': []})
    output = cxdec_output(result()[1])
    assert output == ['first', 'second', *important]
    assert any(e.message == '1 more lines not shown' for e in result()[1])


def test_deadline_includes_inherited_stdout_after_parent_exits(worker, monkeypatch):
    import threading
    from app.core import proc
    from app import cxdec_process
    original = cxdec_process.kill
    killed = []
    def kill(p, job):
        killed.append(p.poll())
        original(p, job)
    monkeypatch.setattr(cxdec_process, 'kill', kill)
    monkeypatch.setattr('app.cxdec_extract.CXDEC_TIMEOUT_S', 0.25)
    ctx, _, run, result = worker
    thread = threading.Thread(target=lambda: run(hold_stdout=30, restored_files=1), daemon=True)
    thread.start()
    thread.join(2)
    try:
        assert not thread.is_alive()
        assert killed == [0] and result()[0].status == 'failed'
        assert any(e.message.startswith('Cxdec_Tools timed out after') for e in result()[1])
        assert not (ctx.dir / 'cxdec-work').exists()
    finally:
        if thread.is_alive():
            from app.core import proc as procs
            for process in list(procs._live):
                procs.kill_tree(process)
            thread.join(3)


def test_stop_kills_descendant_after_parent_exits(worker, monkeypatch):
    import threading
    import time
    from app.core import proc
    from app import cxdec_process
    original = cxdec_process.kill
    killed = []
    def kill(p, job):
        killed.append(p.poll())
        original(p, job)
    monkeypatch.setattr(cxdec_process, 'kill', kill)
    ctx, job_id, run, result = worker
    earlier = set(proc._live)
    thread = threading.Thread(target=lambda: run(hold_stdout=30, restored_files=1), daemon=True)
    thread.start()
    try:
        for _ in range(500):
            if any(e.message.startswith('Trying Cxdec_Tools recover') for e in result()[1]):
                break
            time.sleep(.01)
        for _ in range(200):
            if any(p.poll() is not None for p in set(proc._live) - earlier):
                break
            time.sleep(.01)
        with ctx.Session() as db:
            db.get_one(Job, job_id).status = 'cancelled'
            db.commit()
        thread.join(3)
        assert not thread.is_alive() and killed == [0]
        assert result()[0].status == 'cancelled' and not (ctx.dir / 'cxdec-work').exists()
    finally:
        if thread.is_alive():
            for process in list(proc._live):
                proc.kill_tree(process)
            thread.join(3)


def test_happy_path_takes_scn_and_imports(worker):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    scn = list(fake_scn([{'message': 'あ'}]))
    run(files={'data.xp3/scn/a.ks.scn': scn, 'data.xp3/scn/b.ks.scn': scn,
               'data.xp3/main/custom.ks': [65]}, restored_files=3)
    job, events = result()
    assert job.status == 'done'
    assert any(e.message == '2 .scn taken; 1 .ks left out (a game with .scn keeps its story there)' for e in events)
    assert any(e.message.startswith('Imported:') for e in events)
    assert sorted(p.name for p in dump_dir(ctx).iterdir()) == ['a.ks.scn', 'b.ks.scn']
    with ctx.Session() as db:
        assert db.get_one(Project, ctx.slug).extracted_dir == str(dump_dir(ctx))


KS = list('あ[p]'.encode('utf-16'))


def test_ks_only_takes_ks(worker):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    run(files={'data.xp3/main/a.ks': KS}, restored_files=1)
    assert (dump_dir(ctx) / 'a.ks').exists()
    assert any(e.message == '1 .ks taken' for e in result()[1])


def test_later_archive_wins(worker, sample_game):
    from app.dumping import dump_dir
    ctx, _, run, _ = worker
    (sample_game / 'data2.xp3').touch()
    first, second = list(fake_scn([{'message': 'い'}])), list(fake_scn([{'message': 'う'}]))
    run(files={'data.xp3/scn/a.ks.scn': first, 'DATA2.XP3/scn/a.ks.scn': second}, restored_files=2)
    assert (dump_dir(ctx) / 'a.ks.scn').read_bytes() == bytes(second)


def test_dump_keeps_earlier_scripts(worker):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    dump_dir(ctx).mkdir(parents=True)
    (dump_dir(ctx) / 'old.ks.scn').write_bytes(b'old')
    run(files={'data.xp3/scn/new.ks.scn': list(fake_scn([{'message': 'あ'}]))}, restored_files=1)
    assert (dump_dir(ctx) / 'old.ks.scn').read_bytes() == b'old'
    assert any('1 script' in e.message and 'already in dump' in e.message for e in result()[1])


def test_no_scripts_is_a_failure(worker, monkeypatch):
    monkeypatch.setattr('app.cxdec_extract._import_dump', lambda *a: pytest.fail('imported'))
    _, _, run, result = worker
    run(files={'data.xp3/image.png': [1]}, restored_files=1)
    assert result()[0].status == 'done_with_errors'
    assert last_failed(result()[1]).message.endswith('Try Let an agent extract or Dump by playing.')


def test_unnamed_scenes_are_reported_by_dump(worker):
    _, _, run, result = worker
    run(files={'data.xp3/123': list(b'PSB\0')}, restored_files=1)
    assert any(e.kind == 'guard' and e.message == 'Cxdec_Tools dump: the key works; 1 possible scenes without names' for e in result()[1])


def test_a_link_in_the_work_folder_is_not_followed(tmp_path):
    from app.cxdec_extract import _select_scripts
    out = tmp_path / 'out'
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'a.ks').write_bytes(b'outside')
    archive = out / 'data.xp3'
    archive.mkdir(parents=True)
    (archive / 'linked').symlink_to(outside, target_is_directory=True)
    assert _select_scripts(out, [tmp_path / 'data.xp3'])[0] == {}
    assert (outside / 'a.ks').read_bytes() == b'outside'


def test_a_work_folder_that_cannot_be_removed_fails_with_its_reason(worker, monkeypatch):
    import app.cxdec_extract as cx
    ctx, _, run, result = worker
    (ctx.dir / 'cxdec-work').mkdir()
    monkeypatch.setattr(cx, 'remove_leftover', lambda parent, name: ('guard', f'could not remove {name}', {'left': str(parent / name)}))
    monkeypatch.setattr(cx, '_run_tool', lambda *args, **kw: pytest.fail('tool started'))
    run()
    job, events = result()
    assert job.status == 'failed'
    assert any(e.kind == 'failed' and e.message == 'could not remove cxdec-work' for e in events)
    assert not any('could not extract the archive' in e.message for e in events)


def test_the_tool_reports_a_timeout_as_timed_out(worker, monkeypatch, tmp_path):
    import json
    import sys
    from pathlib import Path
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, _ = worker
    plan = tmp_path / 'slow.json'
    plan.write_text(json.dumps({'lines': ['working'], 'sleep': 30}))
    monkeypatch.setenv('FAKE_CXDEC_PLAN', str(plan))
    monkeypatch.setattr(cx, 'CXDEC_TIMEOUT_S', 0.2)
    command = [sys.executable, str(Path(__file__).parent / 'fake_cxdec.py'), 'recover', 'xp3hnp',
               str(ctx.dir / 'cxdec-work' / 'in'), str(ctx.dir / 'cxdec-work' / 'out')]
    run = cx._run_tool(ctx, job_id, command, label='Cxdec_Tools', deadline=time.monotonic() + 1800)
    assert run.outcome == 'timed_out'


def test_a_timed_out_tool_ends_the_run_failed(worker, monkeypatch):
    import app.cxdec_extract as cx
    ctx, _, run, result = worker
    monkeypatch.setattr(cx, '_run_tool', lambda *args, **kw: cx.ToolRun('timed_out', [], None, []))
    monkeypatch.setattr(cx, '_import_dump', lambda *a: pytest.fail('imported'))
    run(restored_files=1)
    assert result()[0].status == 'failed'


def test_the_same_name_in_two_archives_is_taken_once(tmp_path):
    from app.cxdec_extract import _select_scripts
    out = tmp_path / 'out'
    for archive in ('data.xp3', 'data2.xp3'):
        (out / archive / 'scn').mkdir(parents=True)
        (out / archive / 'scn' / 'a.ks.scn').write_bytes(archive.encode())
    taken, kind, left = _select_scripts(out, [tmp_path / 'data.xp3', tmp_path / 'data2.xp3'])
    assert (list(taken), kind, left) == (['a.ks.scn'], '.scn', 0)
    assert taken['a.ks.scn'].read_bytes() == b'data2.xp3'


def test_removal_retries_then_warns(worker, monkeypatch):
    import app.cxdec_extract as cx
    ctx, _, run, result = worker
    original = cx.remove_leftover
    calls = []
    def refuse(parent, name):
        if (parent / name).exists():
            calls.append(name)
            return ('guard', 'could not remove', {'left': str(parent / name)})
        return original(parent, name)
    monkeypatch.setattr(cx, 'remove_leftover', refuse)
    monkeypatch.setattr(cx, '_import_dump', lambda *a: 'done')
    run(files={'data.xp3/a.ks': KS}, restored_files=1)
    assert len(calls) == cx.REMOVE_TRIES and result()[0].status == 'done'
    assert any(e.message == 'could not remove' for e in result()[1])


def test_leftover_work_folder_is_removed_first(worker):
    ctx, _, run, result = worker
    (ctx.dir / 'cxdec-work').mkdir()
    (ctx.dir / 'cxdec-work' / 'old').touch()
    run(restored_files=0)
    assert not (ctx.dir / 'cxdec-work').exists()
    assert sum('The app removed cxdec-work' in e.message for e in result()[1]) == 2


def test_cleanup_does_not_follow_nested_link(worker, tmp_path, monkeypatch):
    import app.cxdec_extract as cx
    ctx, _, run, result = worker
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'keep').write_bytes(b'keep')
    original = cx._run_tool
    def link(*args, **kw):
        work_in = ctx.dir / 'cxdec-work' / 'in'
        if kw['label'] == 'Cxdec_Tools' and not work_in.is_symlink():
            import shutil
            shutil.rmtree(work_in)
            work_in.symlink_to(outside, target_is_directory=True)
        return original(*args, **kw)
    monkeypatch.setattr(cx, '_run_tool', link)
    run(restored_files=0)
    assert (outside / 'keep').read_bytes() == b'keep'
    assert not (ctx.dir / 'cxdec-work').exists()
    assert any('The app removed cxdec-work' in e.message for e in result()[1])


def test_stop_after_tool_does_not_import(worker, monkeypatch):
    import app.cxdec_extract as cx
    ctx, job_id, run, result = worker
    original = cx._run_tool
    def stop(*args, **kw):
        answer = original(*args, **kw)
        with ctx.Session() as db:
            db.get_one(Job, job_id).status = 'cancelled'
            db.commit()
        return answer
    monkeypatch.setattr(cx, '_run_tool', stop)
    monkeypatch.setattr(cx, '_import_dump', lambda *a: pytest.fail('imported'))
    run(files={'data.xp3/a.ks': KS}, restored_files=1)
    assert result()[0].status == 'cancelled'
    assert not (ctx.dir / 'cxdec-work').exists()


def test_no_scripts_failure_keeps_the_tool_tail(worker):
    _, _, run, result = worker
    run(lines=['first', 'last'], restored_files=1, summary=False)
    failed = next(e for e in result()[1] if e.message == 'Cxdec_Tools recover: no scripts with a real name')
    assert failed.data['detail'] == 'first\nlast'


def test_cancelled_worker_owns_extract_resources_until_finished(ready, fake_tools, client, project_slug, monkeypatch, tmp_path, db_for):
    import threading
    import time
    from app import cxdec_extract as cx

    url, started = ready
    plan = tmp_path / 'held-plan.json'
    plan.write_text(json.dumps({'lines': ['started'], 'sleep': 30}))
    monkeypatch.setenv('FAKE_CXDEC_PLAN', str(plan))
    monkeypatch.setattr(cx, 'POLL_S', 0.02)
    monkeypatch.setattr('app.extracting.resolve_agy', lambda _: 'fake-agy')
    original = cx._run_tool
    held, release = threading.Event(), threading.Event()
    def hold(*args, **kw):
        result = original(*args, **kw)
        if kw['label'] == 'Cxdec_Tools':
            held.set()
            assert release.wait(10)
        return result
    monkeypatch.setattr(cx, '_run_tool', hold)
    job_id = client.post(url + '/cxdec').json()['job_id']
    monkeypatch.setattr(threading, 'Thread', Thread)
    thread = Thread(target=cx.run_cxdec, args=started[0]['args'])
    thread.start()
    try:
        for _ in range(200):
            from app.db.models import JobEvent
            with db_for(project_slug) as db:
                if db.query(JobEvent).filter_by(job_id=job_id, message='started').first():
                    break
            time.sleep(0.02)
        assert client.post(f'/api/projects/{project_slug}/jobs/{job_id}/stop').status_code == 200
        assert held.wait(5)
        assert client.post(url + '/cxdec').status_code == 409
        assert client.post(url).status_code == 409
        assert client.post(f'/api/projects/{project_slug}/dump/start').status_code == 409
    finally:
        release.set()
        thread.join(10)
    assert not thread.is_alive()
    monkeypatch.setattr(threading, 'Thread', lambda **kw: SimpleNamespace(start=lambda: started.append(kw)))
    monkeypatch.setattr('app.dumping.dll_to_place', lambda *args: None)
    monkeypatch.setattr('app.dumping.patching.launch', lambda *args, **kwargs: None)
    assert client.post(f'/api/projects/{project_slug}/dump/start').status_code == 200
    with db_for(project_slug) as db:
        db.get_one(Project, project_slug).dump_state = None
        db.commit()
    agent = client.post(url)
    assert agent.status_code == 201
    from datetime import UTC, datetime
    with db_for(project_slug) as db:
        job = db.get_one(Job, agent.json()['job_id'])
        job.status, job.finished_at = 'done', datetime.now(UTC)
        db.commit()
    assert client.post(url + '/cxdec').status_code == 201


def test_restart_finalizes_cancelled_unfinished_extract(worker):
    from app.db.session import _fail_interrupted_jobs
    ctx, job_id, _, _ = worker
    with ctx.Session() as db:
        db.get_one(Job, job_id).status = 'cancelled'
        db.commit()
    _fail_interrupted_jobs(ctx.Session)
    with ctx.Session() as db:
        job = db.get_one(Job, job_id)
        assert job.status == 'cancelled' and job.finished_at is not None


def test_cxdec_launched_passes_cwd(tmp_path):
    from pathlib import Path

    import sys
    from app import cxdec_process

    with cxdec_process.launched([sys.executable, '-c', 'import os; print(os.getcwd())'], cwd=tmp_path) as (proc, job):
        output, _ = proc.communicate(timeout=10)
    assert Path(output.strip()).resolve() == tmp_path.resolve()


def _garbro(tmp_path, monkeypatch, plan, *args):
    import json
    import sys
    from pathlib import Path
    file = tmp_path / 'garbro-plan.json'
    file.write_text(json.dumps(plan))
    monkeypatch.setenv('FAKE_GARBRO_PLAN', str(file))
    return [sys.executable, str(Path(__file__).parent / 'fake_garbro.py'), *args]


def test_run_tool_labels_its_messages(worker, monkeypatch, tmp_path):
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, result = worker
    monkeypatch.setattr(cx, 'CXDEC_TIMEOUT_S', 0.2)
    command = _garbro(tmp_path, monkeypatch, {'data.xp3': {'entries': {}, 'sleep': 5}}, 'data.xp3')
    run = cx._run_tool(ctx, job_id, command, label='GARbro', deadline=time.monotonic() + 1800)
    assert run.outcome == 'timed_out'
    assert any(e.kind == 'failed' and e.message.startswith('GARbro timed out after') for e in result()[1])


def test_run_tool_stops_at_the_job_deadline(worker, monkeypatch, tmp_path):
    import time
    from app import cxdec_process
    import app.cxdec_extract as cx
    ctx, job_id, _, _ = worker
    original = cxdec_process.kill
    killed = []
    def kill(p, job):
        killed.append(p)
        original(p, job)
    monkeypatch.setattr(cxdec_process, 'kill', kill)
    command = _garbro(tmp_path, monkeypatch, {'data.xp3': {'entries': {}, 'sleep': 5}}, 'data.xp3')
    run = cx._run_tool(ctx, job_id, command, label='GARbro', deadline=time.monotonic() + 0.2)
    assert run.outcome == 'deadline'
    assert killed and killed[0].poll() is not None


def test_garbro_unknown_format_fails_with_exit_0(worker, monkeypatch, tmp_path):
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, _ = worker
    command = _garbro(tmp_path, monkeypatch, {}, 'data.xp3')
    run = cx._run_tool(ctx, job_id, command, label='GARbro', deadline=time.monotonic() + 60, fails=cx.garbro_fails)
    assert run.outcome == 'failed'
    assert any('unknown format' in line for line in run.tail)


def test_garbro_listing_is_kept_in_lines(worker, monkeypatch, tmp_path):
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, _ = worker
    command = _garbro(tmp_path, monkeypatch, {'data.xp3': {'entries': {'scn/a.scn': 'x'}}}, 'data.xp3')
    run = cx._run_tool(ctx, job_id, command, label='GARbro', deadline=time.monotonic() + 60, fails=cx.garbro_fails)
    assert run.outcome is None and run.lines == ['        1 [00000000] scn/a.scn']


def test_run_tool_runs_in_cwd(worker, monkeypatch, tmp_path):
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, _ = worker
    out = tmp_path / 'x'
    out.mkdir()
    command = _garbro(tmp_path, monkeypatch, {'data.xp3': {'entries': {'scn/a.scn': 'x'}}}, 'data.xp3', 'scn/a.scn')
    run = cx._run_tool(ctx, job_id, command, label='GARbro', cwd=out, deadline=time.monotonic() + 60)
    assert run.outcome is None
    assert (out / 'scn' / 'a.scn').read_bytes() == b'x'


def test_salt_pointer_panic_reads_as_unknown_encryption():
    from app.cxdec_extract import cxdec_failure_message
    panic = ["thread 'main' panicked at src/x.rs:1: salt pointer pattern not found"]
    assert cxdec_failure_message(panic) == "Cxdec_Tools does not know this game's encryption (not Hxv4)"
    assert cxdec_failure_message(['something else']) == 'Cxdec_Tools could not extract the archive.'


# The attempt chain: GARbro, Cxdec_Tools recover, dump, then other archives that hide their names.

SCN = list(fake_scn([{'message': 'あ'}]))


def messages(events, start=''):
    return [e.message for e in events if e.message.startswith(start)]


def test_garbro_passes_first_and_cxdec_never_runs(worker, fake_tools):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'scn/a.scn': SCN, 'scn/b.scn': SCN, 'image/x.png': [1]}}})
    run(files={'data.xp3/c.scn': SCN})
    job, events = result()
    assert job.status == 'done'
    assert sorted(p.name for p in dump_dir(ctx).iterdir()) == ['a.scn', 'b.scn']
    assert not messages(events, 'Copied') and not messages(events, 'Trying Cxdec_Tools')
    assert messages(events, 'Imported:')
    names = messages(events)
    assert names.index('Trying GARbro on data.xp3') < names.index('GARbro passed: 2 .scn')
    assert not (ctx.dir / 'cxdec-work').exists()


def test_a_script_listed_after_20000_entries_is_still_found(worker, fake_tools, monkeypatch):
    from app import cxdec_extract as cx
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    assert cx.OUTPUT_LINES_KEPT == 20_000
    entries = {f'image/{n}.png': [1] for n in range(cx.OUTPUT_LINES_KEPT + 50)}
    entries['scn/last.scn'] = SCN
    fake_tools({'data.xp3': {'entries': entries}})
    run(files={'data.xp3/c.scn': SCN})
    job, events = result()
    assert job.status == 'done'
    assert [p.name for p in dump_dir(ctx).iterdir()] == ['last.scn']
    assert not messages(events, 'Trying Cxdec_Tools')
    assert 'GARbro listed 20051 entries in data.xp3' in messages(events)
    assert len([e for e in events if e.kind == 'output']) < 50


def test_garbro_runs_inside_the_work_folder(worker, fake_tools, monkeypatch):
    from app import cxdec_extract as cx
    ctx, _, run, result = worker
    cwds = []
    original = cx._run_tool
    def spy(*args, **kw):
        if kw['label'] == 'GARbro':
            cwds.append(kw.get('cwd') and kw['cwd'].is_dir() and kw['cwd'])
        return original(*args, **kw)
    monkeypatch.setattr(cx, '_run_tool', spy)
    fake_tools({'data.xp3': {'entries': {'scn/a.scn': SCN}}})
    run(files={})
    assert result()[0].status == 'done'
    assert cwds and all(c and (ctx.dir / 'cxdec-work') in c.parents for c in cwds)


def test_garbro_unknown_then_cxdec_recover_passes(worker):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    run(files={'data.xp3/a.ks.scn': SCN}, restored_files=1)
    job, events = result()
    assert job.status == 'done'
    assert messages(events, 'GARbro could not read data.xp3')
    assert 'Cxdec_Tools recover passed: 1 .scn' in messages(events)
    assert not messages(events, 'Trying xp3-brute')
    assert [p.name for p in dump_dir(ctx).iterdir()] == ['a.ks.scn']


def test_garbro_garbage_fails_the_check_and_nothing_reaches_dump(worker, fake_tools):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'scn/g.scn': 'not a psb'}}})
    run(files={'data.xp3/c.ks.scn': SCN}, restored_files=1)
    job, events = result()
    assert job.status == 'done'
    assert 'GARbro: 1 .scn, 0 start with PSB (wrong scheme?)' in messages(events)
    assert [p.name for p in dump_dir(ctx).iterdir()] == ['c.ks.scn']


def test_unsafe_entry_fails_garbro_before_extracting(worker, fake_tools):
    ctx, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'../evil.ks': 'x', 'a.ks': 'x'}}})
    run(files={'data.xp3/c.ks.scn': SCN}, restored_files=1)
    job, events = result()
    assert messages(events, 'GARbro: unsafe entry name ../evil.ks')
    assert not messages(events, 'Extracting') and job.status == 'done'
    assert not (ctx.dir / 'cxdec-work').exists()


def test_recover_fails_then_dump_runs_and_reports(worker):
    ctx, _, run, result = worker
    unnamed = {f'data.xp3/{n}': list(b'PSB\0') for n in (1, 2, 3)}
    run(exit_code=1, dump={'exit_code': 0, 'files': unnamed})
    job, events = result()
    assert job.status == 'done_with_errors'
    assert 'Cxdec_Tools dump: the key works; 3 possible scenes without names' in messages(events)
    assert last_failed(events).message.endswith('Try Let an agent extract or Dump by playing.')
    assert not (ctx.dir / 'dump').exists()


def test_other_hidden_archives_tried_smallest_first_and_skips_media(worker, sample_game):
    from tests.helpers.xp3 import write_xp3
    ctx, _, run, result = worker
    hidden = lambda size: {chr(0x5000 + n): b'x' * size for n in range(3)}
    for name, size in (('scr.xp3', 1), ('big.xp3', 500), ('voice.xp3', 5), ('patch.xp3', 5)):
        write_xp3(sample_game / name, hidden(size))
    run()
    job, events = result()
    assert job.status == 'done_with_errors'
    assert messages(events, 'Trying') == [
        'Trying GARbro on data.xp3',
        *(f'Trying {tool} on {archive}' for archive in ('data.xp3', 'scr.xp3', 'big.xp3')
          for tool in ('msg-tool', 'Cxdec_Tools recover', 'Cxdec_Tools dump')),
        'Trying xp3-brute on data.xp3']


def test_a_later_group_can_pass(worker, sample_game):
    from app.dumping import dump_dir
    from tests.helpers.xp3 import write_xp3
    ctx, _, run, result = worker
    write_xp3(sample_game / 'scr.xp3', {chr(0x5000): b'x'})
    run(files={'scr.xp3/a.ks.scn': SCN}, restored_files=1)  # data.xp3 has no folder in the fake's output
    assert result()[0].status == 'done'
    assert 'Cxdec_Tools recover passed: 1 .scn' in messages(result()[1])
    assert [p.name for p in dump_dir(ctx).iterdir()] == ['a.ks.scn']


def test_every_attempt_failing_keeps_old_dump(worker):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    dump_dir(ctx).mkdir(parents=True)
    (dump_dir(ctx) / 'old.scn').write_bytes(b'old')
    run(restored_files=0)
    assert result()[0].status == 'done_with_errors'
    assert [p.name for p in dump_dir(ctx).iterdir()] == ['old.scn']
    assert (dump_dir(ctx) / 'old.scn').read_bytes() == b'old'


def test_no_disk_check_when_garbro_passes(worker, fake_tools, monkeypatch):
    _, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'a.scn': SCN}}})
    monkeypatch.setattr('app.cxdec_extract.shutil.disk_usage', lambda _: SimpleNamespace(free=1024 * 1024))
    run()
    assert result()[0].status == 'done' and messages(result()[1], 'Imported:')


def test_disk_check_before_cxdec(worker, sample_game, monkeypatch):
    ctx, _, run, result = worker
    (sample_game / 'data.xp3').write_bytes(b'x' * (2 * 1024 * 1024))
    monkeypatch.setattr('app.cxdec_extract.shutil.disk_usage', lambda _: SimpleNamespace(free=1024 * 1024))
    run(files={'data.xp3/a.ks.scn': SCN})
    job, events = result()
    assert job.status == 'done_with_errors'
    assert last_failed(events).message == 'need 5 MB free; 1 MB available'
    assert not messages(events, 'Copied') and not messages(events, 'Trying Cxdec_Tools')


def test_stop_during_the_check(worker, fake_tools, monkeypatch):
    from app import script_check
    from app.dumping import dump_dir
    ctx, job_id, run, result = worker
    fake_tools({'data.xp3': {'entries': {'a.scn': SCN}}})
    original = script_check.check_scripts
    checks = []
    def stop_then_check(*args):
        with ctx.Session() as db:
            db.get_one(Job, job_id).status = 'cancelled'
            db.commit()
        checks.append(original(*args))
        return checks[-1]
    monkeypatch.setattr(script_check, 'check_scripts', stop_then_check)
    monkeypatch.setattr('app.cxdec_extract._import_dump', lambda *a: pytest.fail('imported'))
    run()
    assert [check.passed for check in checks] == [True]
    assert result()[0].status == 'cancelled'
    assert not (ctx.dir / 'cxdec-work').exists() and not dump_dir(ctx).exists()


def test_job_deadline_fails_without_import(worker, fake_tools, monkeypatch):
    ctx, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'a.scn': SCN}, 'sleep': 5}})
    monkeypatch.setattr('app.cxdec_extract.JOB_TIMEOUT_S', 0.3)
    monkeypatch.setattr('app.cxdec_extract._import_dump', lambda *a: pytest.fail('imported'))
    run()
    job, events = result()
    assert job.status == 'failed'
    assert last_failed(events).message == 'Extract with bundled tools timed out after 30 minutes'
    assert not (ctx.dir / 'cxdec-work').exists()


def test_a_partially_named_recover_still_reports_unnamed_scenes(worker):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    run(files={'data.xp3/a.ks.scn': SCN, 'data.xp3/123': list(b'PSB\0'), 'data.xp3/456': list(b'mdf\0')}, restored_files=1)
    job, events = result()
    assert job.status == 'done'
    guard = next(e for e in events if e.kind == 'guard')
    assert guard.message == '2 possible scenes were left without a name in cxdec-work' and guard.data == {'unnamed_scenes': 2}
    assert messages(events, 'Imported:') and [p.name for p in dump_dir(ctx).iterdir()] == ['a.ks.scn']


def test_unnamed_scenes_are_reported_when_recover_fails(worker):
    _, _, run, result = worker
    run(files={'data.xp3/123': list(b'PSB\0')}, exit_code=1)
    assert 'guard' in [e.kind for e in result()[1] if e.message.startswith('1 possible scenes were left')]


@pytest.mark.parametrize('target_kind', ['file', 'folder'])
def test_a_link_in_garbro_output_fails_the_attempt(worker, fake_tools, tmp_path, target_kind):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    outside = tmp_path / 'outside'
    if target_kind == 'file':
        outside.write_bytes(b'keep')
    else:
        outside.mkdir()
        (outside / 'keep').write_bytes(b'keep')
    fake_tools({'data.xp3': {'entries': {'a.scn': SCN, 'lnk.scn': {'symlink': str(outside)}}}})
    run(restored_files=0)
    job, events = result()
    assert messages(events, 'GARbro: its output holds a link: lnk.scn')
    assert not messages(events, 'GARbro passed') and job.status == 'done_with_errors'
    assert outside.read_bytes() == b'keep' if target_kind == 'file' else (outside / 'keep').read_bytes() == b'keep'
    assert not dump_dir(ctx).exists() and not (ctx.dir / 'cxdec-work').exists()


def test_garbro_extraction_failure_is_logged_and_the_chain_goes_on(worker, fake_tools):
    ctx, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'a.scn': SCN}, 'extract_exit': 3}})
    run(files={'data.xp3/c.ks.scn': SCN}, restored_files=1)
    job, events = result()
    assert messages(events, 'GARbro could not extract from data.xp3')
    assert not messages(events, 'GARbro passed') and 'Cxdec_Tools recover passed: 1 .scn' in messages(events)
    assert job.status == 'done'


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks require privileges on Windows")
def test_xp3brute_fallback_and_modules(worker, sample_game, tmp_path):
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    (sample_game / 'plugin').mkdir()
    (sample_game / 'plugin' / 'filter.tpm').write_bytes(b'plugin')
    (sample_game / 'top.dll').write_bytes(b'module')
    (sample_game / 'plugin' / 'sub').mkdir()
    (sample_game / 'plugin' / 'sub' / 'skip.dll').write_bytes(b'skip')
    (sample_game / 'plugin' / 'link.dll').symlink_to(sample_game / 'top.dll')
    before = {str(p.relative_to(sample_game)): p.read_bytes() for p in sample_game.rglob('*') if p.is_file()}
    argv = tmp_path / 'argv.json'
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'argv_file': str(argv), 'data.xp3': {'entries': {'a.ks': '[s]\nHello'}}}))
    run(exit_code=1)
    job, events = result()
    assert job.status == 'done'
    names = messages(events)
    assert names.index('Trying Cxdec_Tools dump on data.xp3') < names.index('Trying xp3-brute on data.xp3')
    assert 'xp3-brute solved 1 of 1 entries in data.xp3' in names
    assert 'xp3-brute passed: 1 .ks' in names
    assert [p.name for p in dump_dir(ctx).iterdir()] == ['a.ks']
    assert '--no-hx-name-bootstrap' in json.loads(argv.read_text())
    assert before == {str(p.relative_to(sample_game)): p.read_bytes() for p in sample_game.rglob('*') if p.is_file()}


def test_a_missing_xp3brute_ends_its_attempt_and_not_the_job_thread(worker, monkeypatch):
    from app.extract_attempts import FINAL_FAILURE
    _, _, run, result = worker
    monkeypatch.setattr(xp3brute, 'unpack_command', UNPACK_COMMAND)
    monkeypatch.setattr(xp3brute, 'XP3BRUTE', 'xp3-brute/missing.exe')
    run(exit_code=1)
    job, events = result()
    assert job.status == 'done_with_errors'
    assert 'xp3-brute is not installed, so its step is skipped (optional: see tools/README.md)' in messages(events)
    assert last_failed(events).message.startswith(FINAL_FAILURE)


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks require privileges on Windows")
def test_xp3brute_modules_copy_and_space(worker, sample_game, tmp_path):
    import time
    from app.extract_attempts import Run, copy_modules, _space_problem
    from app.core.config import load_settings
    ctx, job_id, _, _ = worker
    (sample_game / 'plugin').mkdir()
    (sample_game / 'plugin' / 'filter.tpm').write_bytes(b'plugin')
    (sample_game / 'plugin' / 'sub').mkdir()
    (sample_game / 'plugin' / 'sub' / 'skip.dll').touch()
    (sample_game / 'top.dll').write_bytes(b'top')
    (sample_game / 'link.dll').symlink_to(sample_game / 'top.dll')
    r = Run(ctx, load_settings(), job_id, time.monotonic() + 60, tmp_path)
    assert copy_modules(r, sample_game, tmp_path / 'copy')
    assert sorted(str(p.relative_to(tmp_path / 'copy')) for p in (tmp_path / 'copy').rglob('*') if p.is_file()) == ['plugin/filter.tpm', 'top.dll']


def test_xp3brute_unresolved_and_deadline(worker, tmp_path, monkeypatch):
    from app import cxdec_extract as cx
    _, _, run, result = worker
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'data.xp3': {'entries': {'a.ks': '[s]\nHello', 'b.ks': '[s]\nWorld'}, 'solved': 1}}))
    original = cx._run_tool
    timeouts = []
    def spy(*args, **kwargs):
        if kwargs['label'] == 'xp3-brute':
            timeouts.append(kwargs['timeout_s'])
        return original(*args, **kwargs)
    monkeypatch.setattr(cx, '_run_tool', spy)
    run(exit_code=1)
    job, events = result()
    assert job.status == 'done'
    assert 'xp3-brute left 1 of 2 entries unresolved in data.xp3' in messages(events)
    assert timeouts and timeouts[0] > 600


def test_xp3brute_nameless_output_fails_check(worker, tmp_path):
    _, _, run, result = worker
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'data.xp3': {'entries': {'123': 'stuff'}}}))
    run(exit_code=1)
    job, events = result()
    assert job.status == 'done_with_errors'
    assert 'xp3-brute: no scripts with a real name' in messages(events)
    assert last_failed(events).message.endswith('Try Let an agent extract or Dump by playing.')


def test_xp3brute_reclaims_cxdec_space_before_disk_check(worker, sample_game, tmp_path, monkeypatch):
    from app import extract_attempts as attempts
    ctx, _, run, result = worker
    (sample_game / 'data.xp3').write_bytes(b'x' * 100)
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'data.xp3': {'entries': {'a.ks': '[s]\nHello'}}}))
    work = ctx.dir / 'cxdec-work'
    # Model a disk with enough free space only after Cxdec's input and output are removed.
    def disk_usage(_):
        occupied = sum(p.stat().st_size for name in ('in', 'out')
                       for p in (work / name).rglob('*') if p.is_file())
        return SimpleNamespace(free=max(0, 300 - occupied))
    monkeypatch.setattr(attempts.shutil, 'disk_usage', disk_usage)
    run(files={'data.xp3/123': list(b'PSB\0')}, exit_code=1)
    job, events = result()
    assert job.status == 'done'
    assert 'xp3-brute passed: 1 .ks' in messages(events)


def test_xp3brute_space_check_counts_modules(worker, sample_game, monkeypatch):
    from app import extract_attempts as attempts
    _, _, run, result = worker
    module = sample_game / 'filter.tpm'
    module.write_bytes(b'abc')
    original = attempts._space_problem
    checked = []
    def spy(r, paths):
        checked.append(paths)
        return original(r, paths)
    monkeypatch.setattr(attempts, '_space_problem', spy)
    run(exit_code=1)
    assert len(checked) >= 2 and module in checked[-1]
    monkeypatch.setattr(attempts.shutil, 'disk_usage', lambda _: SimpleNamespace(free=6))
    import time
    from app.core.config import load_settings
    r = attempts.Run(worker[0], load_settings(), worker[1], time.monotonic() + 60, sample_game)
    assert attempts._space_problem(r, [module]) is not None


def test_stop_during_xp3brute(worker, tmp_path):
    import threading
    import time
    ctx, job_id, run, result = worker
    argv = tmp_path / 'brute-started.json'
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'argv_file': str(argv), 'data.xp3': {'sleep': 30}}))
    thread = threading.Thread(target=lambda: run(exit_code=1), daemon=True)
    thread.start()
    end = time.monotonic() + 20
    while time.monotonic() < end and not argv.exists():
        time.sleep(0.05)
    assert argv.exists()
    with ctx.Session() as db:
        db.get_one(Job, job_id).status = 'cancelled'
        db.commit()
    thread.join(10)
    assert not thread.is_alive()
    assert result()[0].status == 'cancelled'
    assert not (ctx.dir / 'cxdec-work').exists()


def test_xp3brute_nested_exe_copies_modules_from_game_folder(worker, sample_game, tmp_path, monkeypatch):
    from app import xp3brute
    ctx, _, run, result = worker
    nested = sample_game / 'bin'
    nested.mkdir()
    (nested / 'game.exe').write_bytes((sample_game / 'game.exe').read_bytes())
    (nested / 'wrong.dll').write_bytes(b'nested module')
    (sample_game / 'root.dll').write_bytes(b'root module')
    (sample_game / 'plugin').mkdir()
    (sample_game / 'plugin' / 'filter.tpm').write_bytes(b'plugin module')
    with ctx.Session() as db:
        db.get_one(Project, ctx.slug).game_exe = 'bin/game.exe'
        db.commit()
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'data.xp3': {'entries': {'a.ks': '[s]\nHello'}}}))
    original = xp3brute.unpack_command
    copied = []
    def inspect(settings, archive, out, exe, modules):
        copied.extend(p.relative_to(modules).as_posix() for p in modules.rglob('*') if p.is_file())
        return original(settings, archive, out, exe, modules)
    monkeypatch.setattr(xp3brute, 'unpack_command', inspect)
    run(exit_code=1)
    assert result()[0].status == 'done'
    assert 'root.dll' in copied and 'plugin/filter.tpm' in copied
    assert 'wrong.dll' not in copied


def test_other_script_archive_reached_by_garbro_and_xp3brute(worker, sample_game, tmp_path):
    from tests.helpers.xp3 import write_xp3
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    write_xp3(sample_game / 'k_scenario.xp3', {'s01.ks': b'[s]\nHello'})
    (tmp_path / 'brute-plan.json').write_text(json.dumps({
        'data.xp3': {'entries': {'init.tjs': '1'}},
    }))
    run(exit_code=1)
    job, events = result()
    assert job.status == 'done'
    assert 'Trying GARbro on data.xp3, k_scenario.xp3' in messages(events)
    assert 'Trying xp3-brute on data.xp3, k_scenario.xp3' in messages(events)
    assert [p.name for p in dump_dir(ctx).iterdir()] == ['s01.ks']


def test_single_byte_xor_scripts_skip_the_emulation(worker, sample_game, tmp_path):
    """Daunya-san: data.xp3's names are visible and every script is XORed with one byte (0x76)."""
    from tests.helpers.xp3 import write_xp3
    from app.dumping import dump_dir
    ctx, _, run, result = worker
    plain = '@Talk name=心の声\r\n雨は好きじゃない。\r\n'.encode('cp932')
    write_xp3(sample_game / 'data.xp3', {
        'scenario/01_01.ks': bytes(b ^ 0x76 for b in plain),
        'system/charData.csv': bytes(b ^ 0x76 for b in b'index,name\r\n'),
    })
    argv = tmp_path / 'argv.json'
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'argv_file': str(argv)}))
    run(exit_code=1)
    job, events = result()
    assert job.status == 'done'
    assert 'Scripts in data.xp3 are XORed with 0x76' in messages(events)
    assert not argv.exists()  # the emulation never ran
    assert (dump_dir(ctx) / '01_01.ks').read_bytes() == plain


def test_scripts_no_single_byte_key_reads_go_to_the_emulation(worker, sample_game, tmp_path):
    from tests.helpers.xp3 import write_xp3
    ctx, _, run, result = worker
    write_xp3(sample_game / 'data.xp3', {'scenario/a.ks': bytes(range(256)) * 4})
    argv = tmp_path / 'argv.json'
    (tmp_path / 'brute-plan.json').write_text(json.dumps({'argv_file': str(argv), 'data.xp3': {'entries': {'a.ks': '[s]\nHello'}}}))
    run(exit_code=1)
    job, events = result()
    assert job.status == 'done' and argv.exists()
    assert not messages(events, 'Scripts in data.xp3 are XORed')


def _python(code):
    return [sys.executable, '-c', code]


def test_a_quiet_call_records_no_output_events(worker):
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, result = worker
    run = cx._run_tool(ctx, job_id, _python("print('a'); print('b')"), label='GARbro', deadline=time.monotonic() + 60, quiet=True)
    assert run.lines == ['a', 'b'] and run.tail == ['a', 'b']
    assert not [e for e in result()[1] if e.kind == 'output']


def test_a_noisy_call_is_logged_when_not_quiet(worker):
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, result = worker
    cx._run_tool(ctx, job_id, _python("print('a'); print('b')"), label='GARbro', deadline=time.monotonic() + 60)
    assert [e.message for e in result()[1] if e.kind == 'output'] == ['a', 'b']


def test_a_quiet_call_printing_more_than_the_queue_holds_completes(worker, monkeypatch):
    import time
    import app.cxdec_extract as cx
    monkeypatch.setattr(cx, 'OUTPUT_CAP', 3)
    ctx, job_id, _, result = worker
    start = time.monotonic()
    run = cx._run_tool(ctx, job_id, _python("[print(i) for i in range(1000)]"), label='GARbro',
                       deadline=time.monotonic() + 60, timeout_s=20, quiet=True)
    assert run.outcome is None and len(run.lines) == 1000
    assert time.monotonic() - start < 15
    events = result()[1]
    assert not [e for e in events if e.kind == 'output' or e.message.endswith('more lines not shown')]


def test_the_return_code_is_reported(worker):
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, _ = worker
    run = cx._run_tool(ctx, job_id, _python("raise SystemExit(3)"), label='GARbro',
                       deadline=time.monotonic() + 60, fails=lambda *a: False)
    assert run.outcome is None and run.returncode == 3


def test_a_call_that_ends_at_once_is_not_held_for_poll_s(worker, monkeypatch):
    import time
    import app.cxdec_extract as cx
    monkeypatch.setattr(cx, 'POLL_S', 30)
    ctx, job_id, _, _ = worker
    start = time.monotonic()
    run = cx._run_tool(ctx, job_id, _python("print('x')"), label='GARbro', deadline=time.monotonic() + 60)
    assert run.outcome is None
    assert time.monotonic() - start < 5


def test_a_decode_hook_reads_cp932_output(worker):
    import time
    import app.cxdec_extract as cx
    from app.engines.bgi.extract import _decode
    ctx, job_id, _, _ = worker
    code = "import sys; sys.stdout.buffer.write('シーン\\n'.encode('cp932'))"
    run = cx._run_tool(ctx, job_id, _python(code), label='GARbro', deadline=time.monotonic() + 60, decode=_decode)
    assert run.lines == ['シーン']


def test_the_last_line_of_msg_tool_is_kept_past_the_line_cap(worker, monkeypatch, tmp_path):
    """It reports each entry it cannot read (2,688 lines on one game), and only its last line says how it went."""
    import time
    import app.cxdec_extract as cx
    ctx, job_id, _, _ = worker
    monkeypatch.setattr(cx, 'OUTPUT_LINES_KEPT', 3)
    last = 'OK: 1, Ignored: 0, Error: 5, Warning: 0'
    code = f"[print('line', n) for n in range(9)]; print({last!r})"
    done = cx._run_tool(ctx, job_id, [sys.executable, '-c', code], label='msg-tool', cwd=tmp_path, deadline=time.monotonic() + 30)
    assert done.lines == ['line 0', 'line 1', 'line 2', last]
