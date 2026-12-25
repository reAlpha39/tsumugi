"""Whether a game's exe checks its `app.asar`."""

import pytest

from app.engines.tyranoscript.electron import checks_archive
from tests.engines.test_pe import make_pe
from tests.engines.tyranoscript.helpers import SWITCH_TEXT, make_electron_exe


@pytest.mark.parametrize(("exe", "checks"), [
    pytest.param(make_electron_exe(), True, id="on"),
    pytest.param(make_electron_exe(b"10110001"), False, id="off"),
    pytest.param(make_electron_exe(b"1011r001"), False, id="removed"),
    pytest.param(make_electron_exe(b"1011"), False, id="a list without it"),
    pytest.param(make_electron_exe(version=2), False, id="another version"),
    pytest.param(make_electron_exe(resources={}), False, id="no hash of the table"),
    pytest.param(make_pe({("INTEGRITY", "ELECTRONASAR"): b"[]"}), False, id="no switches"),
    pytest.param(make_electron_exe().partition(SWITCH_TEXT)[0] + SWITCH_TEXT, False, id="cut off"),
    pytest.param(b"", False, id="empty"),
])
def test_an_exe(tmp_path, exe, checks):
    (tmp_path / "game.exe").write_bytes(exe)
    assert checks_archive(tmp_path) is checks


def test_every_exe_in_the_folder_is_looked_at(tmp_path):
    (tmp_path / "a folder.exe").mkdir()
    (tmp_path / "Uninstall.exe").write_bytes(make_pe({}))
    (tmp_path / "GAME.EXE").write_bytes(make_electron_exe())
    assert checks_archive(tmp_path)


def test_a_folder_without_an_exe(tmp_path):
    assert not checks_archive(tmp_path)
