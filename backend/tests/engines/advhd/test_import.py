"""AdvHD import: the `.ws2` scripts an extraction job left in dump/, read by `ws2` without a tool call."""

import hashlib
import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd.adapter import NOTHING_TO_EXTRACT, AdvhdAdapter
from app.engines.base import ImportFailed, NeedsExtraction
from app.engines.kirikiri import scn
from tests.engines.advhd.helpers import advhd_game, build_arc, build_ws2, message, name, op_raw

SCENE_A = build_ws2(name("少女"), message("「おはよう」"), message("朝の光が窓から差し込んでいた。"), name("少女"),
                    message("「今日は早いのね」"))
DAMAGED = SCENE_A[:-9]  # cut short
UNKNOWN_OPCODE = build_ws2(op_raw(0x8D))
MARKUP = build_ws2(message("[r]知らない記法"))


def dump(tmp_path, scripts):
    """An extracted folder as the job writes it: `<archive stem>/<name>.ws2`."""
    folder = tmp_path / "dump"
    folder.mkdir(exist_ok=True)
    for rel, data in scripts.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)
    return folder


def run(game, folder, work, config=None):
    return AdvhdAdapter(load_settings()).import_scripts(game, folder, work, config or {}, frozenset(), None)


def imported(tmp_path, scripts, config=None):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": b"script"}})
    return run(game, dump(tmp_path, scripts), tmp_path / "w", config)


def test_a_script_becomes_one_file_with_its_messages(tmp_path):
    got = imported(tmp_path, {"Rio1/01_00.ws2": SCENE_A})
    (file,) = got.files
    assert file.relative_path == "Rio1/01_00.ws2"
    assert file.source_sha256 == hashlib.sha256(SCENE_A).hexdigest()
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in file.messages] == [
        (0, "dialogue", "少女", "「おはよう」"),
        (1, "narration", None, "朝の光が窓から差し込んでいた。"),
        (2, "dialogue", "少女", "「今日は早いのね」"),
    ]
    assert file.messages[1].source_hash == scn.entry_hash(None, "朝の光が窓から差し込んでいた。")
    assert got.unreadable == []
    assert (tmp_path / "w/source.new/Rio1/01_00.ws2").read_bytes() == SCENE_A


def test_an_old_json_beside_a_script_is_ignored(tmp_path):
    folder = dump(tmp_path, {"Rio1/01_00.ws2": SCENE_A})
    (folder / "Rio1/01_00.ws2.json").write_text('[{"message": "something else"}]', encoding="utf-8")
    (file,) = run(advhd_game(tmp_path, {}), folder, tmp_path / "w").files
    assert [m.source_raw for m in file.messages][0] == "「おはよう」"


def test_no_json_is_staged(tmp_path):
    imported(tmp_path, {"Rio1/01_00.ws2": SCENE_A})
    assert not list((tmp_path / "w/source.new").rglob("*.json"))


def test_the_import_picks_the_reader_and_hands_it_back(tmp_path):
    wide = build_ws2(name("少女"), message("「おはよう」"), reader="utf16-3")
    got = imported(tmp_path, {"Rio1/01_00.ws2": wide})
    assert got.parser_keys == {"advhd_reader": "utf16-3"}
    assert got.parser_note == "The game's script reader is utf16-3."
    assert imported(tmp_path / "again", {"Rio1/01_00.ws2": wide}, {"advhd_reader": "utf16-3"}).parser_note is None
    other = imported(tmp_path / "other", {"Rio1/01_00.ws2": wide}, {"advhd_reader": "cp932-3"})
    assert other.parser_note == "The game's script reader is utf16-3."


def test_the_import_hands_back_the_symbols_of_the_games_own_text(tmp_path):
    wide = build_ws2(name("少女❤"), message("「☃あっ❤」"), message("❤○—é"), reader="utf16-3")
    got = imported(tmp_path, {"Rio1/01_00.ws2": wide})
    assert got.parser_keys == {"advhd_reader": "utf16-3", "game_symbols": "☃❤"}  # sorted, message text only
    assert got.parser_note == "The game's script reader is utf16-3. Symbols of its own: ☃ ❤."
    again = imported(tmp_path / "again", {"Rio1/01_00.ws2": wide}, got.parser_keys)
    assert (again.parser_keys, again.parser_note) == (got.parser_keys, None)


def test_a_private_heart_is_shown_as_a_heart_and_the_line_keeps_its_hash(tmp_path):
    got = imported(tmp_path, {"Rio1/01_00.ws2": build_ws2(name("少女"), message("「あっ\ue63e」"))})
    (line,) = got.files[0].messages
    assert (line.source_raw, line.source_hash) == ("「あっ❤」", scn.entry_hash("少女", "「あっ\ue63e」"))
    assert got.parser_keys == {"advhd_reader": "cp932-3", "game_symbols": "❤"}


def test_a_set_that_became_empty_is_stored_empty_and_no_set_is_not_stored(tmp_path):
    scripts = {"Rio1/01_00.ws2": SCENE_A}
    assert "game_symbols" not in imported(tmp_path, scripts).parser_keys
    assert imported(tmp_path / "b", scripts, {"game_symbols": "❤"}).parser_keys["game_symbols"] == ""


def test_only_advhd_hands_out_the_stored_symbols():
    from app.engines import ADAPTERS

    given = {cls.engine_name(): cls.game_symbols({"game_symbols": "❤"}) for cls in ADAPTERS}
    assert {engine for engine, symbols in given.items() if symbols} == {"advhd"} and given["advhd"] == "❤"
    assert AdvhdAdapter.game_symbols({}) == ""


def test_unreadable_scripts_are_listed_with_their_reasons(tmp_path):
    got = imported(tmp_path, {
        "Rio1/01_00.ws2": SCENE_A, "Rio1/02_00.ws2": DAMAGED, "Rio1/03_00.ws2": MARKUP, "loose.ws2": SCENE_A,
    })
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == sorted(got.unreadable_reasons) == ["Rio1/02_00.ws2", "Rio1/03_00.ws2", "loose.ws2"]
    assert "unknown AdvHD markup" in got.unreadable_reasons["Rio1/03_00.ws2"]
    assert got.unreadable_reasons["loose.ws2"] == "it is not inside an archive folder"


def test_a_game_whose_every_script_has_an_unknown_opcode_says_so(tmp_path):
    with pytest.raises(ImportFailed) as failed:
        imported(tmp_path, {"Scn/a.ws2": UNKNOWN_OPCODE, "Scn/b.ws2": UNKNOWN_OPCODE})
    assert failed.value.reason == ("none of the 2 scripts gave any text. "
                                   "Scn/a.ws2: Opcode 0x8D at 0x0 is not in the operand table")


def test_scripts_with_no_text_are_an_import_failure(tmp_path):
    with pytest.raises(ImportFailed, match="no script with any text"):
        imported(tmp_path, {"Rio1/01_00.ws2": build_ws2()})


def test_a_macro_name_is_dialogue_with_no_speaker(tmp_path):
    """`<@FIRNAME>` is the game's own player-name substitution: no character to name, so auto naming must not see it."""
    data = build_ws2(name("<@FIRNAME>"), message("「行こう」"), name("少女"), message("「うん」"))
    (file,) = imported(tmp_path, {"Rio1/01_00.ws2": data}).files
    assert [(m.line_type, m.speaker_raw) for m in file.messages] == [("dialogue", None), ("dialogue", "少女")]
    assert file.messages[0].source_hash == scn.entry_hash("<@FIRNAME>", "「行こう」")  # the export still sees the macro


def test_markup_is_masked_and_the_hash_stays_over_the_raw_message(tmp_path):
    """The view is what the pipeline sees; the hash stays over the raw entry for the export."""
    data = build_ws2(name("少女"), message("%XS20「{茜:あかね}色！」"))
    (file,) = imported(tmp_path, {"Rio1/01_00.ws2": data}).files
    assert file.messages[0].source_raw == "[T0]「茜《あかね》色！」"
    assert file.messages[0].source_hash == scn.entry_hash("少女", "%XS20「{茜:あかね}色！」")


def test_the_same_name_in_two_archive_folders_imports_twice(tmp_path):
    got = imported(tmp_path, {"Rio/CG.ws2": SCENE_A, "Rio1/CG.ws2": SCENE_A})
    assert [f.relative_path for f in got.files] == ["Rio/CG.ws2", "Rio1/CG.ws2"]


def test_the_import_stages_the_archives_and_the_manifest(tmp_path):
    """The build repacks each archive from a byte copy of the original, so both travel with the imported scripts."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    folder = dump(tmp_path, {"Rio1/01_00.ws2": SCENE_A})
    manifest = {"archives": [{"path": str(game / "Rio1.arc"), "folder": "Rio1", "rel": "Rio1.arc",
                              "sha256": hashlib.sha256(SCENE_A).hexdigest()}]}
    (folder / "archives.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "Rio1.arc").write_bytes(SCENE_A)
    run(game, folder, tmp_path / "w")
    assert (tmp_path / "w/source.new/Rio1.arc").read_bytes() == SCENE_A
    assert json.loads((tmp_path / "w/source.new/archives.json").read_text()) == manifest


def test_a_part_one_dump_still_imports(tmp_path):
    """A dump made before this part has no archive copies: the scripts import, and the build refuses the dump."""
    got = imported(tmp_path, {"Rio1/01_00.ws2": SCENE_A})
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert not (tmp_path / "w/source.new/Rio1.arc").exists()
    assert not (tmp_path / "w/source.new/archives.json").exists()


def test_a_folder_with_no_ws2_needs_extraction(tmp_path):
    empty = tmp_path / "dump"
    empty.mkdir()
    with pytest.raises(NeedsExtraction):
        run(advhd_game(tmp_path, {}), empty, tmp_path / "w")


def test_identify_needs_an_exe_and_an_arc(tmp_path):
    adapter = AdvhdAdapter(load_settings())
    assert adapter.identify(advhd_game(tmp_path / "a", {"Rio1.arc": {"x.ws2": b"s"}})) is True
    assert adapter.identify(advhd_game(tmp_path / "b", {"Rio1.arc": {"x.ws2": b"s"}}, exe=False)) is False
    assert adapter.identify(advhd_game(tmp_path / "c", {})) is False


def test_a_kirikiri_folder_is_not_advhd(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    (game / "data.xp3").write_bytes(b"XP3\r\n \x20\x1a\x8b\x67\x01")
    assert AdvhdAdapter(load_settings()).identify(game) is False


def test_a_ws2_script_is_a_plain_text_sidecar_and_the_engine_writes_cp932():
    adapter = AdvhdAdapter(load_settings())
    assert adapter.is_sidecar("01_00.WS2") is True
    assert adapter.is_sidecar("01_00.ks") is False
    assert adapter.writes_cp932() is True
    assert adapter.plain_text() is True
    assert adapter.nothing_to_extract() == NOTHING_TO_EXTRACT
    assert adapter.patch_filename() == ""


def test_advhd_is_registered_last(tmp_path):
    """Its `.exe` + `.arc` check is the loosest, so every folder an earlier engine claims keeps that engine."""
    from app.engines import ADAPTERS, detect
    from app.engines.siglus.adapter import SiglusAdapter
    from tests.engines.siglus.helpers import siglus_game

    assert ADAPTERS[-1] is AdvhdAdapter
    game = siglus_game(tmp_path / "siglus")
    (game / "Rio1.arc").write_bytes(build_arc({"01_00.ws2": b"script"}))  # a parseable AdvHD archive too
    assert isinstance(detect(load_settings(), game), SiglusAdapter)
