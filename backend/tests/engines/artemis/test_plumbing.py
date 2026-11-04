"""Detection, the adapter's facts and the registry entry: what makes an Artemis game an Artemis project."""

from pathlib import Path

import pytest

from app import dumping
from app.core.config import load_settings
from app.engines import ADAPTERS, BY_ENGINE, detect
from app.engines.artemis.adapter import ArtemisAdapter, entry_hash, pfs_archives, slots
from app.engines.yuris.adapter import YurisAdapter
from tests.conftest import _kirikiri_game
from tests.engines.artemis.helpers import artemis_game
from tests.fixtures import SAMPLE_KS


@pytest.mark.parametrize(
    "archive, magic, sub, exe, expected",
    [
        ("game.pfs", b"pf8", "", True, True),
        ("game.pfs", b"pf6", "", True, True),
        ("game.pfs", b"pf8", "data", True, True),  # one level down counts
        ("game.pfs", b"pf8", "data/more", True, False),  # two levels down does not
        ("GAME.PFS", b"pf8", "", True, True),
        ("game.pfs", b"pf2", "", True, False),  # an older archive holds media, not scripts
        ("game.pfs.000", b"pf8", "", True, True),  # a numbered split holds scripts when the magic says so
        ("game.pfs.000", b"pf2", "", True, False),  # a `pf2` media split stays undetected
        ("game.pfs", b"pf8", "", False, False),
    ],
)
def test_identify(tmp_path, archive, magic, sub, exe, expected):
    game = artemis_game(tmp_path / "game", archive=archive, magic=magic, sub=sub)
    if not exe:
        (game / "game.exe").unlink()
    assert ArtemisAdapter(load_settings()).identify(game) is expected


def test_identify_needs_an_exe(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    (game / "game.pfs").write_bytes(b"pf8" + b"\x00" * 8)
    assert ArtemisAdapter(load_settings()).identify(game) is False


def test_identify_needs_a_pfs(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    assert ArtemisAdapter(load_settings()).identify(game) is False


def test_pfs_archives_sorted_and_magic_checked(tmp_path):
    (tmp_path / "b.pfs").write_bytes(b"pf8" + b"\x00" * 8)
    (tmp_path / "a.pfs").write_bytes(b"pf8" + b"\x00" * 8)
    (tmp_path / "c.pfs").write_bytes(b"xyz" + b"\x00" * 8)
    assert pfs_archives(tmp_path) == [tmp_path / "a.pfs", tmp_path / "b.pfs"]


def test_a_split_archive_is_found(tmp_path):
    # A 2018 build splits its archives: every scenario is in `root.pfs.002`, so the numeric suffix must not hide it.
    (tmp_path / "root.pfs").write_bytes(b"pf6" + b"\x00" * 8)
    (tmp_path / "root.pfs.000").write_bytes(b"pf6" + b"\x00" * 8)
    (tmp_path / "root.pfs.002").write_bytes(b"pf6" + b"\x00" * 8)
    assert pfs_archives(tmp_path) == [
        tmp_path / "root.pfs",
        tmp_path / "root.pfs.000",
        tmp_path / "root.pfs.002",
    ]


def test_a_pf2_split_is_not_a_script_archive(tmp_path):
    (tmp_path / "root.pfs.000").write_bytes(b"pf2" + b"\x00" * 8)
    assert pfs_archives(tmp_path) == []


def test_a_pfs_name_without_the_magic_is_not_returned(tmp_path):
    (tmp_path / "notes.pfs").write_bytes(b"not an archive")
    (tmp_path / "notes.pfs.000").write_bytes(b"not an archive")
    assert pfs_archives(tmp_path) == []


def test_a_single_pfs_game_is_unchanged(tmp_path):
    # Aibeya 3 and Toshiue Kanojo 2: one archive named exactly `*.pfs`, which still answers as before.
    game = artemis_game(tmp_path / "game", archive="aibeya3.pfs")
    assert pfs_archives(game) == [game / "aibeya3.pfs"]


def test_an_unreadable_pfs_is_not_evidence_of_artemis(tmp_path, monkeypatch):
    # A locked archive must read as "not this engine", not as a 500 out of POST /api/projects.
    game = artemis_game(tmp_path / "game")

    real_open = Path.open

    def denied(self, *args, **kwargs):
        if self.suffix == ".pfs":
            raise PermissionError(13, "denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", denied)
    assert pfs_archives(game) == []
    assert ArtemisAdapter(load_settings()).identify(game) is False


def test_adapter_facts():
    adapter = ArtemisAdapter(load_settings())
    assert ArtemisAdapter.engine_name() == "artemis"
    assert ArtemisAdapter.writes_cp932() is False  # a `.ast` script stores UTF-8
    assert adapter.patch_filename() == ""
    assert adapter.is_sidecar("script/a.ast") is True
    assert adapter.is_sidecar("A.AST") is True
    assert adapter.is_sidecar("a.ast.json") is False
    assert adapter.is_sidecar("system/ui.asb") is False
    assert adapter.is_sidecar("scenario/01/a.lua") is True
    assert adapter.is_sidecar("system/csv.lua") is False  # the engine's own script is never one of ours


def test_registered_after_yuris():
    assert ADAPTERS.index(ArtemisAdapter) == ADAPTERS.index(YurisAdapter) + 1  # no earlier engine's folder is claimed
    assert BY_ENGINE["artemis"] is ArtemisAdapter


def test_kirikiri_still_wins_a_folder_with_both(tmp_path):
    game = _kirikiri_game(tmp_path / "both", SAMPLE_KS)
    (game / "game.pfs").write_bytes(b"pf8" + b"\x00" * 8)  # the exe `_kirikiri_game` wrote serves both
    assert detect(load_settings(), game).engine_name() == "kirikiri"


def test_an_artemis_only_folder_detects_as_artemis(tmp_path):
    game = artemis_game(tmp_path / "game")
    assert type(detect(load_settings(), game)) is ArtemisAdapter


def test_slots_and_hash():
    assert slots({"message": "a"}) == []
    assert slots({"name": "鈴", "message": "a"}) == ["鈴"]
    assert slots({"names": ["鈴", "少女"], "message": "a"}) == ["鈴", "少女"]
    hashes = {
        entry_hash({"message": "a"}),
        entry_hash({"name": "鈴", "message": "a"}),
        entry_hash({"names": ["鈴", "少女"], "message": "a"}),
        entry_hash({"message": "b"}),
    }
    assert len(hashes) == 4  # the slots and the message both count
    assert entry_hash({"name": "鈴", "message": "a"}) == entry_hash({"name": "鈴", "message": "a"})


def test_dump_counts_ast(tmp_path):
    (tmp_path / "script").mkdir()
    (tmp_path / "script" / "a.ast").write_bytes(b"astver = 2.0\r\n")
    (tmp_path / "script" / "a.ast.json").write_text("[]", encoding="utf-8")
    assert dumping.count_scripts(tmp_path) == 1  # the sidecar is not a second script
