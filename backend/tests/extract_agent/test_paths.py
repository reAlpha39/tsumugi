import os

import pytest

from app.extract_agent.paths import PathRefused, Roots, check_args, resolve, runnable


@pytest.fixture
def roots(tmp_path):
    paths = [tmp_path / name for name in ('work', 'dump', 'game', 'tools', 'user_tools')]
    for path in paths:
        path.mkdir()
    return Roots(*paths)


def test_relative_path_resolves_under_work(roots):
    assert resolve(roots, 'a/b') == roots.work / 'a' / 'b'


def test_write_outside_work_and_dump_is_refused(roots):
    with pytest.raises(PathRefused):
        resolve(roots, str(roots.game / 'x'), write=True)


def test_read_in_game_folder_is_allowed(roots):
    assert resolve(roots, str(roots.game / 'x')) == roots.game / 'x'


def test_dotdot_escape_is_refused(roots):
    with pytest.raises(PathRefused):
        resolve(roots, '../../outside')


def test_drive_relative_and_unc_paths_are_refused(roots):
    for path in ('E:foo', r'\\host\share\x'):
        with pytest.raises(PathRefused):
            resolve(roots, path)


def test_link_below_a_root_is_refused(roots, tmp_path):
    try:
        os.symlink(tmp_path / 'outside', roots.work / 'link', target_is_directory=True)
    except OSError:
        pytest.skip('symlinks unavailable')
    with pytest.raises(PathRefused):
        resolve(roots, 'link/file')


def test_runnable_downloads_asks_and_tools_do_not(roots):
    roots.downloads.mkdir()
    for folder, asks in ((roots.downloads, True), (roots.tools, False), (roots.user_tools, False)):
        program = folder / 'program.exe'
        program.touch()
        assert runnable(roots, str(program)) == (program, asks)


def test_runnable_outside_allowed_roots_is_refused(roots):
    program = roots.game / 'program.exe'
    program.touch()
    with pytest.raises(PathRefused):
        runnable(roots, str(program))


def test_check_args_allows_flags_and_inputs(roots):
    (roots.game / 'data.xp3').touch()
    check_args(roots, ['-x', str(roots.game / 'data.xp3')])


def test_check_args_refuses_an_output_in_the_game_folder(roots):
    for arg in ('-o=' + str(roots.game / 'out'), '/out:' + str(roots.game / 'out')):
        with pytest.raises(PathRefused, match='out'):
            check_args(roots, [arg])


def test_check_args_refuses_dotdot(roots):
    with pytest.raises(PathRefused):
        check_args(roots, [r'..\..\x'])


def test_link_followed_by_dotdot_is_refused(roots, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    try:
        os.symlink(outside, roots.work / 'link', target_is_directory=True)
    except OSError:
        pytest.skip('symlinks unavailable')
    with pytest.raises(PathRefused):
        resolve(roots, 'link/../work/file')


@pytest.mark.parametrize('suffix', ['file=foo', 'file:foo'])
def test_check_args_refuses_absolute_path_with_switch_delimiters(roots, tmp_path, suffix):
    arg = str(tmp_path / 'outside' / suffix)
    with pytest.raises(PathRefused, match='Argument refused'):
        check_args(roots, [arg])


def test_check_args_refuses_windows_root_relative_path(roots):
    with pytest.raises(PathRefused, match='Argument refused'):
        check_args(roots, [r'\outside\file'])


@pytest.mark.parametrize('arg', ['/file=foo', '/file:foo'])
def test_check_args_refuses_ambiguous_root_path(roots, arg):
    with pytest.raises(PathRefused, match='Argument refused'):
        check_args(roots, [arg])


def test_check_args_allows_out_switch_with_writable_path(roots):
    check_args(roots, ['/out:' + str(roots.work / 'output')])


def test_check_args_refuses_an_existing_folder_it_may_not_write(roots):
    """An unpacker writes into the folder it is given: from an archive, that would replace a bundled program."""
    (roots.tools / 'GARbro').mkdir(parents=True, exist_ok=True)
    (roots.game / 'data.xp3').touch()
    for folder in (roots.tools / 'GARbro', roots.tools, roots.game):
        for arg in (str(folder), f'-o={folder}'):
            with pytest.raises(PathRefused, match='Argument refused'):
                check_args(roots, ['unpack', str(roots.game / 'data.xp3'), arg])


def test_check_args_allows_an_existing_folder_in_the_working_folder(roots):
    (roots.work / 'msgtool-out').mkdir(parents=True, exist_ok=True)
    check_args(roots, ['unpack', str(roots.work / 'msgtool-out')])
