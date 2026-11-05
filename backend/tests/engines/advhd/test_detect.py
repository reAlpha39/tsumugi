"""Detection: an .exe at the root plus an ARC archive that parses, and the script archives among them."""

from pathlib import Path

import pytest

from app.engines.advhd.adapter import advhd_archives, has_exe, script_archives
from tests.engines.advhd.helpers import advhd_game, build_arc


def test_the_script_archive_is_the_one_holding_a_ws2(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": b"script"}, "Chip0.arc": {"a.png": b"png"}})
    assert [p.name for p in script_archives(game)] == ["Rio1.arc"]


def test_media_archives_are_listed_but_are_not_script_archives(tmp_path):
    game = advhd_game(tmp_path, {"Chip5.arc": {"a.png": b"png"}})
    assert [p.name for p in advhd_archives(game)] == ["Chip5.arc"]
    assert script_archives(game) == []


def test_an_archive_one_level_down_is_found(tmp_path):
    game = advhd_game(tmp_path, {})
    (game / "data").mkdir()
    (game / "data" / "Scn.arc").write_bytes(build_arc({"T01.ws2": b"script"}))
    assert [p.name for p in script_archives(game)] == ["Scn.arc"]


def test_a_file_named_arc_that_is_not_one_is_ignored(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"a.ws2": b"script"}})
    (game / "junk.arc").write_bytes(b"\x89PNG" + b"\x00" * 20)
    assert [p.name for p in advhd_archives(game)] == ["Rio1.arc"]


def test_has_exe_looks_only_at_the_root(tmp_path):
    game = advhd_game(tmp_path, {})
    assert has_exe(game) is True
    (game / "AdvHD.exe").unlink()
    assert has_exe(game) is False
    (game / "sub").mkdir()
    (game / "sub" / "AdvHD.exe").write_bytes(b"MZ")
    assert has_exe(game) is False


def test_archives_come_back_sorted(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"b.ws2": b"s"}, "Rio.arc": {"a.ws2": b"s"}})
    assert [p.name for p in script_archives(game)] == ["Rio.arc", "Rio1.arc"]


def test_finding_script_archives_never_reads_a_whole_archive(tmp_path, monkeypatch):
    """A real game's Voice.arc is hundreds of MB; asking what it holds must cost its index only."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": b"script"}, "Voice.arc": {"v.ogg": b"o" * 10_000}})
    monkeypatch.setattr(Path, "read_bytes", lambda self: pytest.fail(f"read all of {self.name}"))
    assert [p.name for p in script_archives(game)] == ["Rio1.arc"]
