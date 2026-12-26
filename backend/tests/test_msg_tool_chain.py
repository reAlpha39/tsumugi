"""The Kirikiri chain: GARbro's stricter rules, and msg-tool between GARbro and Cxdec_Tools."""
import json
from pathlib import Path

import pytest

from app import msg_tool
from app.core.tools import ToolMissing
from app.db.models import Job
from app.dumping import dump_dir
from tests.fakes import fake_scn
from tests.helpers.xp3 import write_xp3
from tests.test_cxdec_extract import KS, SCN, fake_tools, last_failed, messages, worker  # noqa: F401

CXDEC = {'files': {'data.xp3/from_cxdec.ks.scn': SCN}, 'restored_files': 1}


@pytest.fixture
def msg(tmp_path):
    """Sets what msg-tool does with each archive, by archive name."""
    return lambda **plan: (tmp_path / 'msg-plan.json').write_text(json.dumps(plan.get('plan', {})))


def dumped(ctx) -> list[str]:
    return sorted(p.name for p in dump_dir(ctx).iterdir())


def hidden_archive(path: Path, size: int = 1) -> None:
    write_xp3(path, {chr(0x5000 + n): b'x' * size for n in range(3)})


# GARbro exits 0 on every error, and an error ends the rest of that call.

def test_a_script_garbro_did_not_write_goes_on(worker, fake_tools):
    ctx, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'scn/a.scn': SCN, 'scn/b.scn': {'missing': True}, 'scn/c.scn': {'missing': True}}}})
    run(**CXDEC)
    _, events = result()
    assert messages(events, 'GARbro did not write 2 of 3 scripts from data.xp3, for example scn/b.scn')
    assert not messages(events, 'GARbro passed') and dumped(ctx) == ['from_cxdec.ks.scn']


def test_an_error_as_garbros_last_line_goes_on(worker, fake_tools):
    """The last script may be cut off then, and nothing else would tell."""
    ctx, _, run, result = worker
    fake_tools({'data.xp3': {'entries': {'scn/a.scn': SCN}, 'extract_error': 'Unexpected end of stream'}})
    run(**CXDEC)
    _, events = result()
    assert messages(events, 'GARbro could not extract from data.xp3')
    assert not messages(events, 'GARbro passed') and dumped(ctx) == ['from_cxdec.ks.scn']


def test_a_hidden_data_archive_beside_a_readable_one_goes_on(worker, fake_tools, sample_game):
    """GARbro-Mod opens some Hxv4 games without their real names: the readable archive must not pass as the game."""
    ctx, _, run, result = worker
    (sample_game / 'data2.xp3').touch()
    fake_tools({'data.xp3': {'entries': {'1f3a': SCN, '9b2c': SCN, 'startup.tjs': 'x'}},
                'data2.xp3': {'entries': {'scn/patch.scn': SCN}}})
    run(**CXDEC)
    _, events = result()
    assert messages(events, 'GARbro reads data.xp3 without its real names')
    assert not messages(events, 'GARbro passed') and dumped(ctx) == ['from_cxdec.ks.scn']


# msg-tool

def test_msg_tool_passes_before_cxdec(worker, msg):
    ctx, _, run, result = worker
    msg(plan={'data.xp3': {'entries': {'scn/a.ks.scn': SCN, 'main/menu.ks': KS}}})
    run(**CXDEC)
    job, events = result()
    assert job.status == 'done' and dumped(ctx) == ['a.ks.scn']
    assert 'msg-tool passed: 1 .scn' in messages(events)
    assert not messages(events, 'Trying Cxdec_Tools') and not messages(events, 'Copied')
    assert not (ctx.dir / 'cxdec-work').exists()


def test_hidden_names_come_from_the_list_and_from_the_scene_itself(worker, msg, monkeypatch):
    ctx, _, run, _ = worker
    monkeypatch.setattr('app.msg_tool.name_hashed_files', lambda settings, folder: [
        p.rename(p.with_name('listed.ks.scn')) for p in folder.rglob('a' * 64)] and 1)
    msg(plan={'data.xp3': {'entries': {'a' * 64: SCN}}})
    run(**CXDEC)
    assert dumped(ctx) == ['listed.ks.scn']


def test_ks_alone_does_not_pass(worker, msg):
    """With no scene the names are a guess: a few known menu scripts would import as the whole game."""
    ctx, _, run, result = worker
    msg(plan={'data.xp3': {'entries': {'main/menu.ks': KS}}})
    run(**CXDEC)
    assert messages(result()[1], 'msg-tool found no .scn with a real name')
    assert dumped(ctx) == ['from_cxdec.ks.scn']


def test_an_unnamed_scene_with_text_does_not_pass(worker, msg):
    ctx, _, run, result = worker
    msg(plan={'data.xp3': {'entries': {'scn/a.ks.scn': SCN, 'b' * 64: SCN}}})
    run(**CXDEC)
    assert messages(result()[1], 'msg-tool left 1 scenes with text without a name')
    assert dumped(ctx) == ['from_cxdec.ks.scn']


def test_an_unreadable_file_is_only_logged(worker, msg):
    ctx, _, run, result = worker
    msg(plan={'data.xp3': {'entries': {'scn/a.ks.scn': SCN, 'b' * 64: list(b'PSB\0broken'),
                                       'c' * 64: list(fake_scn([]))}}})
    run(**CXDEC)
    assert dumped(ctx) == ['a.ks.scn']
    guard = next(e for e in result()[1] if e.kind == 'guard')
    assert guard.message == '1 files without a name could not be read; any of them may be a scene'


def test_one_bad_archive_fails_the_group(worker, msg, sample_game):
    ctx, _, run, result = worker
    (sample_game / 'data2.xp3').touch()
    msg(plan={'data.xp3': {'entries': {'scn/a.ks.scn': SCN}}, 'data2.xp3': {'errors': 3}})
    run(**CXDEC)
    assert messages(result()[1], 'msg-tool could not unpack data2.xp3')
    assert dumped(ctx) == ['from_cxdec.ks.scn']


@pytest.mark.parametrize('error,said', [
    (ToolMissing('gone'), 'msg-tool is not installed, so its step is skipped'),
    (PermissionError(13, 'blocked by policy'), 'msg-tool could not run: [Errno 13] blocked by policy'),
])
def test_a_missing_or_blocked_exe_fails_only_its_step(worker, sample_game, monkeypatch, error, said):
    ctx, _, run, result = worker
    hidden_archive(sample_game / 'scr.xp3')

    def refuse(*args):
        raise error
    monkeypatch.setattr('app.msg_tool.unpack_command', refuse)
    run(files={'scr.xp3/a.ks.scn': SCN}, restored_files=1)
    job, events = result()
    assert job.status == 'done' and dumped(ctx) == ['a.ks.scn']
    assert len(messages(events, said)) == 1  # not tried again on the second group
    assert messages(events, 'Trying msg-tool') == ['Trying msg-tool on data.xp3']


def test_a_timeout_goes_on_and_msg_tool_is_not_tried_again(worker, msg, sample_game, monkeypatch):
    ctx, _, run, result = worker
    hidden_archive(sample_game / 'scr.xp3')
    monkeypatch.setattr(msg_tool, 'LIMIT_S', 0.5)
    msg(plan={'data.xp3': {'entries': {'scn/a.ks.scn': SCN}, 'sleep': 20}, 'scr.xp3': {'entries': {'b.ks.scn': SCN}}})
    run(files={'scr.xp3/from_cxdec.ks.scn': SCN}, restored_files=1)
    job, events = result()
    assert job.status == 'done' and dumped(ctx) == ['from_cxdec.ks.scn']
    assert messages(events, 'msg-tool timed out')
    assert messages(events, 'Trying msg-tool') == ['Trying msg-tool on data.xp3']


def test_the_limit_is_three_minutes():
    assert msg_tool.LIMIT_S == 180


def test_stop_during_msg_tool(worker, msg, monkeypatch):
    import app.cxdec_extract as cx
    ctx, job_id, run, result = worker
    msg(plan={'data.xp3': {'entries': {'scn/a.ks.scn': SCN}, 'sleep': 20}})
    original = cx._run_tool

    def stop_soon(*args, **kw):
        if kw['label'] == 'msg-tool':
            with ctx.Session() as db:
                db.get_one(Job, job_id).status = 'cancelled'
                db.commit()
        return original(*args, **kw)
    monkeypatch.setattr(cx, '_run_tool', stop_soon)
    run(**CXDEC)
    assert result()[0].status == 'cancelled'
    assert not messages(result()[1], 'Trying Cxdec_Tools')
    assert not dump_dir(ctx).exists() and not (ctx.dir / 'cxdec-work').exists()


def test_its_output_is_gone_before_cxdec_starts(worker, msg, monkeypatch):
    import app.cxdec_extract as cx
    ctx, _, run, _ = worker
    msg(plan={'data.xp3': {'entries': {'main/menu.ks': KS}}})
    seen, original = [], cx._copy_inputs

    def look(*args):
        seen.append(sorted(p.name for p in (ctx.dir / 'cxdec-work').iterdir()))
        return original(*args)
    monkeypatch.setattr(cx, '_copy_inputs', look)
    run(**CXDEC)
    assert seen[0] == []


def test_only_the_last_line_is_logged(worker, msg):
    _, _, run, result = worker
    msg(plan={'data.xp3': {'errors': 30}})
    run(**CXDEC)
    events = result()[1]
    assert not [e for e in events if e.kind == 'output' and 'made up' in e.message]
    assert messages(events, 'msg-tool could not unpack data.xp3') == [
        'msg-tool could not unpack data.xp3: OK: 1, Ignored: 0, Error: 30, Warning: 0']


def test_every_tool_failing_still_ends_with_the_final_message(worker, msg):
    _, _, run, result = worker
    run(restored_files=0)
    assert result()[0].status == 'done_with_errors'
    assert last_failed(result()[1]).message.endswith('Try Let an agent extract or Dump by playing.')


def test_a_missing_file_is_reported(worker, msg):
    _, _, run, result = worker
    msg(plan={'data.xp3': {'entries': {'scn/a.ks.scn': SCN}, 'no_summary': True,
                           'lines': ['OK: 5, Ignored: 0, Error: 0, Warning: 0']}})
    run(**CXDEC)
    guard = next(e for e in result()[1] if e.kind == 'guard')
    assert guard.message == 'msg-tool counted 4 files in data.xp3 and 1 are there; two names may differ only in case'
