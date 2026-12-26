import shutil
import sys
import time
from pathlib import Path

import pytest

from app.extract_agent.paths import Roots
from app.extract_agent.tools import ToolContext, ToolError
from app.extract_agent.run_tool import OUTPUT_TAIL, execute_run, prepare_run


@pytest.fixture
def ctx(tmp_path):
    roots = Roots(*(tmp_path / name for name in ('work', 'dump', 'game', 'tools')), user_tools=None)
    for path in roots.readable:
        path.mkdir()
    roots.downloads.mkdir()
    shutil.copy(sys.executable, roots.downloads / 'python')
    return ToolContext(roots, {}, lambda *args: None)


def args(ctx, **kwargs):
    return {'program': str(ctx.roots.downloads / 'python'), 'args': [], 'reason': 'test', **kwargs}


def test_prepare_refuses_a_program_outside_tools_and_downloads(ctx):
    with pytest.raises(ToolError):
        prepare_run(ctx, args(ctx, program=str(ctx.roots.game / 'bad')))


def test_bundled_garbro_runs_without_a_card(ctx):
    garbro = ctx.roots.tools / 'GARbro' / 'GARbro.Console.exe'
    garbro.parent.mkdir()
    garbro.write_bytes(b'x')
    (ctx.roots.game / 'data.xp3').write_bytes(b'x')
    result = prepare_run(ctx, args(ctx, program=str(garbro), args=[str(ctx.roots.game / 'data.xp3'), 'scn\\a.ks.scn']))
    assert not result.asks


def test_prepare_marks_downloads_as_asking_with_sha_and_url(ctx):
    ctx.downloads['python'] = {'url': 'https://example.com/python'}
    result = prepare_run(ctx, args(ctx))
    assert result.asks and len(result.sha256) == 64
    assert result.source_url == 'https://example.com/python'


def test_prepare_refuses_non_string_args_and_missing_reason(ctx):
    for overrides in ({'args': [1]}, {'reason': '  '}):
        with pytest.raises(ToolError):
            prepare_run(ctx, args(ctx, **overrides))


def test_prepare_refuses_cwd_outside_work(ctx):
    with pytest.raises(ToolError):
        prepare_run(ctx, args(ctx, cwd=str(ctx.roots.dump)))


def test_execute_returns_exit_code_and_tail_of_output(ctx):
    prepared = prepare_run(ctx, args(ctx, args=['-c', f"print('x' * {OUTPUT_TAIL + 100}); raise SystemExit(3)"]))
    result = execute_run(prepared, lambda: False, time.monotonic() + 10)
    assert result == {'exit_code': 3, 'output': 'x' * (OUTPUT_TAIL - 1) + '\n', 'timed_out': False, 'stopped': False}


def test_execute_kills_on_its_timeout(ctx):
    prepared = prepare_run(ctx, args(ctx, args=['-c', 'import time; time.sleep(30)'], timeout_s=1))
    result = execute_run(prepared, lambda: False, time.monotonic() + 10)
    assert result['timed_out'] and not result['stopped']


def test_execute_kills_when_should_stop_turns_true(ctx):
    prepared = prepare_run(ctx, args(ctx, args=['-c', 'import time; time.sleep(30)']))
    start = time.monotonic()
    result = execute_run(prepared, lambda: time.monotonic() - start > .1, start + 10)
    assert result['stopped'] and not result['timed_out']


def test_execute_kills_on_deadline(ctx):
    prepared = prepare_run(ctx, args(ctx, args=['-c', 'import time; time.sleep(30)']))
    result = execute_run(prepared, lambda: False, time.monotonic() + .2)
    assert result['timed_out'] and not result['stopped']


def test_prepare_rejects_invalid_timeout_and_argument_path(ctx):
    for overrides in ({'timeout_s': 0}, {'timeout_s': 601}, {'timeout_s': float('nan')}, {'args': ['/etc/passwd']}):
        with pytest.raises(ToolError):
            prepare_run(ctx, args(ctx, **overrides))


@pytest.mark.parametrize('name', ['script.bat', 'script.CMD'])
def test_prepare_refuses_windows_batch_files(ctx, name):
    program = ctx.roots.downloads / name
    program.write_text('echo hello')
    with pytest.raises(ToolError, match='batch'):
        prepare_run(ctx, args(ctx, program=str(program)))


def test_execute_run_checks_stop_before_launch(monkeypatch, tmp_path):
    from app.extract_agent.run_tool import Prepared, execute_run
    prepared = Prepared(['tool'], tmp_path, 10, tmp_path / 'tool', None, False, None, 'reason')
    monkeypatch.setattr('app.extract_agent.run_tool.cxdec_process.launched', lambda *a, **k: pytest.fail('launched after Stop'))
    assert execute_run(prepared, lambda: True, time.monotonic() + 10)['stopped']


@pytest.fixture
def msg_tool(ctx):
    exe = ctx.roots.tools / 'msg-tool' / 'msg_tool.exe'
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b'')
    (ctx.roots.game / 'data.xp3').write_bytes(b'x')
    return lambda *arguments: prepare_run(ctx, args(ctx, program=str(exe), args=list(arguments)))


@pytest.mark.parametrize('arguments', [['pack', 'in', 'out'], ['export', 'a.xp3'], ['--xp3-no-mdf-decompress', 'unpack', 'a'], []])
def test_msg_tool_may_only_unpack(msg_tool, arguments):
    """`pack` and `create` write one file, which can be an existing one of the game."""
    with pytest.raises(ToolError, match='msg_tool.exe may only unpack'):
        msg_tool(*arguments)


def test_msg_tool_must_be_told_to_unpack_into_the_working_folder(ctx, msg_tool):
    """It drops the last extension of its output, so an existing `data.xp3` means the folder `data` beside it, and
    without an output it unpacks beside the archive."""
    game, archive = ctx.roots.game, str(ctx.roots.game / 'data.xp3')
    out = str(ctx.roots.work / 'msgtool-out' / 'data.xp3.x')
    bundled = str(ctx.roots.tools / 'msg-tool' / 'msg_tool.exe')
    for arguments in ([archive, archive], [archive, bundled], [archive, str(game / 'new.x')], [archive],
                      [archive, '--xp3-no-simple-crypt'], [archive, '--xp3-game-title', out],
                      ['--xp3-no-simple-crypt', archive], []):
        with pytest.raises(ToolError, match='needs an output folder under the working folder'):
            msg_tool('unpack', *arguments)


def test_msg_tool_runs_as_the_agent_is_told_to(ctx, msg_tool):
    archive, out = str(ctx.roots.game / 'data.xp3'), str(ctx.roots.work / 'msgtool-out' / 'data.xp3.x')
    msg_tool('unpack', '--help')
    msg_tool('unpack', '--xp3-no-mdf-decompress', '--xp3-no-simple-crypt', archive, out)
    msg_tool('unpack', '--xp3-no-mdf-decompress', '--xp3-no-simple-crypt', '--xp3-game-title', 'A title', archive, out)
