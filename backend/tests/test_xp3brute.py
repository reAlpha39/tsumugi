from pathlib import Path

from app import xp3brute
from app.core.config import Settings


def test_command(tmp_path):
    (tmp_path / "xp3-brute").mkdir()
    (tmp_path / "xp3-brute/xp3brute.exe").touch()
    settings = Settings(tool_dir=tmp_path)
    assert xp3brute.unpack_command(settings, Path('a'), Path('b'), Path('c'), Path('d')) == [
        str(tmp_path / 'xp3-brute/xp3brute.exe'), 'unpack', 'a', 'b', '--exe', 'c',
        '--filter-exe', 'd', '--no-hx-name-bootstrap', '--no-progress']


def test_summary_and_failures():
    line = 'summary total=2686 solved=2686 unresolved=0 ignored=0 reconstruct_failed=0'
    assert xp3brute.parse_summary([line]) == (2686, 2686, 0)
    assert xp3brute.parse_summary(['nothing']) is None
    assert xp3brute.fails(1, [line], None)
    assert xp3brute.fails(0, ['summary total=3 solved=0 unresolved=3'], None)
    assert xp3brute.fails(0, [], None)
    assert not xp3brute.fails(0, [line], None)
