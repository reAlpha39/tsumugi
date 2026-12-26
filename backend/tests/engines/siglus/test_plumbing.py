"""The Siglus engine's plumbing: detection, the registry, the extraction refusal, the const-profile key and the
part-2 refusals. Install and uninstall arrive in a later task."""

import sys

import pytest

from app.core.config import load_settings
from app.core.tools import ToolMissing
from app.engines import ADAPTERS, BY_ENGINE, detect, extraction_refusal
from app.engines.artemis.adapter import ArtemisAdapter
from app.engines.bgi.adapter import NOTHING_TO_EXTRACT as BGI_NOTHING_TO_EXTRACT
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.siglus import tool
from app.engines.siglus.adapter import NOTHING_TO_EXTRACT, SiglusAdapter, siglus_files
from app.engines.yuris.adapter import NOTHING_TO_EXTRACT as YURIS_NOTHING_TO_EXTRACT
from tests.conftest import _kirikiri_game
from tests.engines.siglus.helpers import siglus_game
from tests.fixtures import SAMPLE_KS

SETTINGS = load_settings()


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"SiglusEngine.exe": b"MZ", "Scene.pck": b"PCK"}, True),  # exe and Scene.pck at the root
        ({"StartData/GameData/SiglusEngine.exe": b"MZ", "StartData/GameData/Scene.pck": b"PCK"}, True),
        ({"SiglusEngine.exe.org": b"MZ", "Scene.pck": b"PCK"}, True),  # a backed-up exe still names the engine
        ({"siglusengine.EXE": b"MZ", "SCENE.PCK": b"PCK"}, True),  # names compare case-insensitively
        ({"SiglusEngine.exe": b"MZ"}, False),  # the exe alone is not a Siglus game
        ({"Scene.pck": b"PCK"}, False),
        ({}, False),
    ],
    ids=["root", "subfolder", "exe.org", "case", "exe only", "pck only", "empty"],
)
def test_identify(tmp_path, files, expected):
    game = tmp_path / "g"
    for rel, data in files.items():
        (game / rel).parent.mkdir(parents=True, exist_ok=True)
        (game / rel).write_bytes(data)
    game.mkdir(exist_ok=True)
    assert SiglusAdapter(SETTINGS).identify(game) is expected


def test_scene_pck_beside_the_exe_wins(tmp_path):
    # the exe's folder sorts after the root, so the first by sorted path is the one the game does not read
    game = siglus_game(tmp_path / "g", sub="zzz")
    (game / "Scene.pck").write_bytes(b"PCK")
    assert siglus_files(game) == (game / "zzz/SiglusEngine.exe", game / "zzz/Scene.pck")
    empty = tmp_path / "empty"
    empty.mkdir()
    assert siglus_files(empty) is None


def test_the_first_scene_pck_by_path_wins_when_none_is_beside_the_exe(tmp_path):
    game = tmp_path / "g"
    (game / "aaa").mkdir(parents=True)
    (game / "bbb").mkdir()
    (game / "SiglusEngine.exe").write_bytes(b"MZ")
    (game / "bbb/Scene.pck").write_bytes(b"PCK")
    (game / "aaa/Scene.pck").write_bytes(b"PCK")
    assert siglus_files(game) == (game / "SiglusEngine.exe", game / "aaa/Scene.pck")


def test_adapter_facts():
    adapter = SiglusAdapter(SETTINGS)
    assert adapter.engine_name() == "siglus"
    assert adapter.writes_cp932() is True  # a `.ss` script is cp932 text
    assert adapter.patch_filename() == "Scene.pck"
    assert adapter.is_sidecar("a.ss") is True
    assert adapter.is_sidecar("A.SS") is True
    assert adapter.is_sidecar("a.dat.csv") is False
    assert adapter.is_sidecar("a.inc") is False


def test_registered_last(tmp_path):
    # after Artemis, so no earlier engine's folder is claimed; only AdvHD, the loosest check, comes later
    assert ADAPTERS.index(SiglusAdapter) == ADAPTERS.index(ArtemisAdapter) + 1
    assert BY_ENGINE["siglus"] is SiglusAdapter
    # a folder holding both a .xp3 and a Siglus exe keeps the earlier engine
    both = _kirikiri_game(tmp_path / "both", SAMPLE_KS)
    (both / "SiglusEngine.exe").write_bytes(b"MZ")
    (both / "Scene.pck").write_bytes(b"PCK")
    assert isinstance(detect(SETTINGS, both), KirikiriAdapter)
    assert isinstance(detect(SETTINGS, siglus_game(tmp_path / "siglus")), SiglusAdapter)


def test_refusal():
    assert extraction_refusal("siglus") == NOTHING_TO_EXTRACT
    assert "Siglus" in NOTHING_TO_EXTRACT
    assert "Extract with bundled tools" in NOTHING_TO_EXTRACT
    assert extraction_refusal("kirikiri") is None
    assert extraction_refusal("bgi") == BGI_NOTHING_TO_EXTRACT
    assert extraction_refusal("yuris") == YURIS_NOTHING_TO_EXTRACT
    assert extraction_refusal("nope") is None  # an unknown engine reads as Kirikiri, as the registry does


def test_command_and_ensure_installed(monkeypatch):
    assert tool.command("x") == [sys.executable, "-X", "utf8", "-m", "siglus_ssu", "x"]
    monkeypatch.setattr(tool.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(ToolMissing, match="siglus-ssu is not installed"):
        tool.ensure_installed()
    monkeypatch.setattr(tool.importlib.util, "find_spec", lambda name: object())
    assert tool.ensure_installed() is None
    monkeypatch.setattr(tool.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(tool, "PREFIX", ["fake"])  # a test's fake CLI needs no installed package
    assert tool.ensure_installed() is None


def test_scrub_drops_the_key_lines():
    assert tool.scrub(["a", "key source try: 00ff", "  Key Source accepted: 00ff", "b"]) == ["a", "b"]


def test_scrub_drops_the_angou_key_lines_and_their_continuation():
    lines = ["a", "path=x inner=暗号.dat angou=00ff exe_el=0x1", "0x10 0x20 0x30", "b"]
    assert tool.scrub(lines) == ["a", "b"]


def test_parser_config_profile():
    assert ParserConfig.from_dict({"siglus_const_profile": 2}).siglus_const_profile == 2
    assert ParserConfig.from_dict({"siglus_const_profile": 0}).siglus_const_profile == 0
    assert ParserConfig.from_dict({"siglus_const_profile": 18}).siglus_const_profile == 18  # the highest of 0.6.1
    assert "siglus_const_profile" not in ParserConfig().to_dict()  # the default is omitted, not written as null
    assert ParserConfig.from_dict({"siglus_const_profile": 2}).to_dict()["siglus_const_profile"] == 2
    for bad in (True, "2", -1, 19):
        with pytest.raises(ValueError, match="invalid value for parser_config key: siglus_const_profile"):
            ParserConfig.from_dict({"siglus_const_profile": bad})
    with pytest.raises(ValueError, match="unknown parser_config key"):
        ParserConfig.from_dict({"nope": 1})


def test_scrub_keeps_a_payload_row_that_starts_with_an_offset():
    row = "0x00094417 0x00095488 4210 0x00094417 0x00095488 4210 same name.ss"
    assert tool.scrub(["path=x angou=00ff", "0x10, 0x20", row, "0x30"]) == [row, "0x30"]


def test_parser_config_fonts_round_trip_and_are_omitted_when_unset():
    for key, font in (("siglus_font", "ＭＳ ゴシック"), ("siglus_game_font", "Noto Sans CJK JP DemiLight")):
        assert ParserConfig.from_dict({key: font}).to_dict()[key] == font
        assert getattr(ParserConfig.from_dict({key: font}), key) == font
        assert key not in ParserConfig().to_dict()


@pytest.mark.parametrize("bad", ["", "  ", 'a"b', "a\nb", "a\rb", 3, None])
def test_parser_config_siglus_font_refuses_a_name_the_gameexe_cannot_hold(bad):
    with pytest.raises(ValueError, match="invalid value for parser_config key: siglus_font"):
        ParserConfig.from_dict({"siglus_font": bad})


def test_parser_config_game_font_may_be_none_but_not_blank():
    assert ParserConfig.from_dict({"siglus_game_font": None}).siglus_game_font is None
    for bad in ("", 'a"b', 3):
        with pytest.raises(ValueError, match="invalid value for parser_config key: siglus_game_font"):
            ParserConfig.from_dict({"siglus_game_font": bad})
