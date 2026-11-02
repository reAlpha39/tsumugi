from pathlib import Path

from app.core.config import load_settings
from app.engines.bgi.adapter import BgiAdapter, bgi_archives
from app.projects import create_project

ARC20_HEADER = b"BURIKO ARC20"


def test_identifies_a_bgi_game_with_archives_in_a_subfolder(tmp_path):
    # root holds the exe and system.arc; story archives are in Archive/
    (tmp_path / "game.exe").write_bytes(b"MZ")
    (tmp_path / "system.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    (tmp_path / "Archive").mkdir()
    (tmp_path / "Archive" / "data01000.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    assert BgiAdapter(load_settings()).identify(tmp_path) is True


def test_does_not_identify_a_folder_without_a_buriko_archive(tmp_path):
    (tmp_path / "game.exe").write_bytes(b"MZ")
    assert BgiAdapter(load_settings()).identify(tmp_path) is False


def test_does_not_identify_a_buriko_archive_with_no_exe(tmp_path):
    (tmp_path / "data01000.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    assert BgiAdapter(load_settings()).identify(tmp_path) is False


def test_kirikiri_still_wins_a_folder_with_both(tmp_path):
    # a .xp3 folder must keep detecting as kirikiri, whatever else is present
    from app.engines import detect

    (tmp_path / "game.exe").write_bytes(b"MZ")
    (tmp_path / "data.xp3").write_bytes(b"XP3\r\n \n\x1a\x8bg" + b"\x00" * 8)
    (tmp_path / "system.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    adapter = detect(load_settings(), tmp_path)
    assert adapter.engine_name() == "kirikiri"


def test_create_project_writes_the_detected_engine(tmp_path):
    settings = load_settings()

    bgi_game = tmp_path / "bgi-game"
    bgi_game.mkdir()
    (bgi_game / "game.exe").write_bytes(b"MZ")
    (bgi_game / "system.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)

    kirikiri_game = tmp_path / "kirikiri-game"
    kirikiri_game.mkdir()
    (kirikiri_game / "game.exe").write_bytes(b"MZ")
    (kirikiri_game / "data.xp3").write_bytes(b"XP3\r\n \n\x1a\x8bg" + b"\x00" * 8)

    bgi_ctx = create_project(settings, title="bgi", game_path=bgi_game, extracted_dir=None, game_exe=None)
    kirikiri_ctx = create_project(
        settings, title="kirikiri", game_path=kirikiri_game, extracted_dir=None, game_exe=None
    )

    with bgi_ctx.Session() as db:
        from app.db.models import Project

        assert db.get(Project, bgi_ctx.slug).engine == "bgi"
    with kirikiri_ctx.Session() as db:
        from app.db.models import Project

        assert db.get(Project, kirikiri_ctx.slug).engine == "kirikiri"


def test_bgi_archives_is_sorted_deterministically(tmp_path):
    # Task 3 resolves duplicate entry names by archive order, so a stable order is load-bearing.
    (tmp_path / "Archive").mkdir()
    (tmp_path / "system.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    (tmp_path / "Archive" / "data02000.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)
    (tmp_path / "Archive" / "data01000.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)

    found = bgi_archives(tmp_path)
    assert len(found) == 3
    assert found == sorted(found)  # sorted by full path, so subfolders precede root files
    assert [p.name for p in found] == ["data01000.arc", "data02000.arc", "system.arc"]


def test_an_arc_with_the_wrong_magic_is_not_a_bgi_archive(tmp_path):
    (tmp_path / "game.exe").write_bytes(b"MZ")
    (tmp_path / "data.arc").write_bytes(b"NOTABURIKO!!" + b"\x00" * 8)
    assert bgi_archives(tmp_path) == []
    assert BgiAdapter(load_settings()).identify(tmp_path) is False


def test_an_unreadable_archive_does_not_raise_out_of_identify(tmp_path, monkeypatch):
    # A locked or permission-denied .arc must read as "not this engine", not as a 500 from POST /api/projects.
    (tmp_path / "game.exe").write_bytes(b"MZ")
    (tmp_path / "system.arc").write_bytes(ARC20_HEADER + b"\x00" * 8)

    real_open = Path.open

    def denied(self, *args, **kwargs):
        if self.suffix == ".arc":
            raise PermissionError(13, "denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", denied)
    assert bgi_archives(tmp_path) == []
    assert BgiAdapter(load_settings()).identify(tmp_path) is False
