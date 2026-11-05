"""AdvHD import: the pairs an extraction job left in dump/, read without a tool call."""

import hashlib
import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd.adapter import NOTHING_TO_EXTRACT, AdvhdAdapter
from app.engines.base import ImportFailed, NeedsExtraction
from app.engines.kirikiri import scn
from tests.engines.advhd.helpers import advhd_game, build_arc

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"
SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))


def dump(tmp_path, pairs):
    """An extracted folder as the job writes it: `<archive stem>/<name>.ws2` and its `.json` beside it."""
    folder = tmp_path / "dump"
    folder.mkdir(exist_ok=True)
    for rel, (data, entries) in pairs.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)
        if entries is not None:
            (folder / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return folder


def run(game, folder, work):
    return AdvhdAdapter(load_settings()).import_scripts(game, folder, work, {}, frozenset(), None)


def test_a_pair_becomes_one_file_with_its_messages(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A)}), tmp_path / "w")
    (file,) = got.files
    assert file.relative_path == "Rio1/01_00.ws2"
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in file.messages] == [
        (0, "dialogue", "少女", "「おはよう」"),
        (1, "narration", None, "朝の光が窓から差し込んでいた。"),
        (2, "dialogue", "少女", "「今日は早いのね」"),
    ]
    assert got.unreadable == []


def test_a_missing_json_is_named_and_skipped(tmp_path):
    """One bad pair costs only itself: the good one still imports, and the bad one is named."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A), "Rio1/02_00.ws2": (b"\x16\x00\x00\x64B", None)}),
              tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["Rio1/02_00.ws2"]


def test_a_json_that_is_not_a_list_of_entries_is_unreadable(tmp_path):
    folder = dump(tmp_path, {"Rio1/00_ok.ws2": (SCENE_A, ENTRIES_A), "Rio1/01_00.ws2": (SCENE_A, None)})
    (folder / "Rio1/01_00.ws2.json").write_text('{"not": "a list"}', encoding="utf-8")
    got = run(advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}}), folder, tmp_path / "w")
    assert got.unreadable == ["Rio1/01_00.ws2"]


def test_an_entry_with_no_message_is_unreadable(tmp_path):
    folder = dump(tmp_path, {"Rio1/00_ok.ws2": (SCENE_A, ENTRIES_A), "Rio1/01_00.ws2": (SCENE_A, None)})
    (folder / "Rio1/01_00.ws2.json").write_text('[{"name": "x"}]', encoding="utf-8")
    got = run(advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}}), folder, tmp_path / "w")
    assert got.unreadable == ["Rio1/01_00.ws2"]


def test_a_macro_name_is_dialogue_with_no_speaker(tmp_path):
    """`<@FIRNAME>` is the game's own player-name substitution: no character to name, so auto naming must not see it."""
    entries = [{"name": "<@FIRNAME>", "message": "「行こう」"}, {"name": "少女", "message": "「うん」"}]
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    (file,) = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, entries)}), tmp_path / "w").files
    assert [(m.line_type, m.speaker_raw) for m in file.messages] == [("dialogue", None), ("dialogue", "少女")]
    assert file.messages[0].source_hash == scn.entry_hash("<@FIRNAME>", "「行こう」")  # the export still sees the macro
    staged = json.loads((tmp_path / "w/source.new/Rio1/01_00.ws2.json").read_text(encoding="utf-8"))
    assert staged[0]["name"] == "<@FIRNAME>"


def test_markup_is_masked_and_the_hash_stays_over_the_raw_message(tmp_path):
    """The view is what the pipeline sees; the hash and the sidecar keep the raw entry for part 2's export."""
    entries = [{"name": "少女", "message": "%XS20「{茜:あかね}色！」"}]
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    (file,) = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, entries)}), tmp_path / "w").files
    assert file.messages[0].source_raw == "[T0]「茜《あかね》色！」"
    assert file.messages[0].source_hash == scn.entry_hash("少女", "%XS20「{茜:あかね}色！」")
    staged = json.loads((tmp_path / "w/source.new/Rio1/01_00.ws2.json").read_text(encoding="utf-8"))
    assert staged[0]["message"] == "%XS20「{茜:あかね}色！」"


def test_unknown_markup_names_the_script_and_the_rest_imports(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {
        "Rio1/01_00.ws2": (SCENE_A, ENTRIES_A),
        "Rio1/02_00.ws2": (SCENE_A, [{"message": "[r]知らない記法"}]),
    }), tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["Rio1/02_00.ws2"]


def test_the_same_name_in_two_archive_folders_imports_twice(tmp_path):
    game = advhd_game(tmp_path, {"Rio.arc": {"CG.ws2": SCENE_A}, "Rio1.arc": {"CG.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio/CG.ws2": (SCENE_A, ENTRIES_A), "Rio1/CG.ws2": (SCENE_A, ENTRIES_A)}),
              tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio/CG.ws2", "Rio1/CG.ws2"]


def test_a_script_outside_an_archive_folder_is_unreadable(tmp_path):
    """Part 2 repacks by archive, so a script whose archive is unknown cannot be patched."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A), "loose.ws2": (SCENE_A, ENTRIES_A)}),
              tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["loose.ws2"]


def test_the_import_stages_the_archives_and_the_manifest(tmp_path):
    """The build repacks each archive from a byte copy of the original, so both travel with the imported scripts."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    folder = dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A)})
    manifest = {"archives": [{"path": str(game / "Rio1.arc"), "folder": "Rio1", "rel": "Rio1.arc",
                              "sha256": hashlib.sha256(SCENE_A).hexdigest()}]}
    (folder / "archives.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "Rio1.arc").write_bytes(SCENE_A)
    run(game, folder, tmp_path / "w")
    assert (tmp_path / "w/source.new/Rio1.arc").read_bytes() == SCENE_A
    assert json.loads((tmp_path / "w/source.new/archives.json").read_text()) == manifest


def test_a_part_one_dump_still_imports(tmp_path):
    """A dump made before this part has no archive copies: the scripts import, and the build refuses the dump."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, ENTRIES_A)}), tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert not (tmp_path / "w/source.new/Rio1.arc").exists()
    assert not (tmp_path / "w/source.new/archives.json").exists()


def test_a_folder_with_no_ws2_needs_extraction(tmp_path):
    empty = tmp_path / "dump"
    empty.mkdir()
    with pytest.raises(NeedsExtraction):
        run(advhd_game(tmp_path, {}), empty, tmp_path / "w")


def test_every_pair_failing_is_an_import_failure(tmp_path):
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    with pytest.raises(ImportFailed, match="could not read"):
        run(game, dump(tmp_path, {"Rio1/01_00.ws2": (SCENE_A, None)}), tmp_path / "w")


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


def test_part_two_refusals_use_the_exception_each_route_reads(tmp_path):
    """The build route reads a ValueError as "nothing to export"; the install routes read a RuntimeError as a 500."""
    adapter = AdvhdAdapter(load_settings())
    with pytest.raises(RuntimeError, match="not built yet"):
        adapter.export_scripts(tmp_path, {}, {}, tmp_path / "out")
    with pytest.raises(RuntimeError, match="not built yet"):
        adapter.build_patch(tmp_path, tmp_path, tmp_path)
    with pytest.raises(ValueError, match="not built yet"):
        adapter.install_patch(tmp_path, tmp_path, False, None, None)
    with pytest.raises(ValueError, match="not built yet"):
        adapter.uninstall_patch(tmp_path, None, None, False)


def test_advhd_is_registered_last(tmp_path):
    """Its `.exe` + `.arc` check is the loosest, so every folder an earlier engine claims keeps that engine."""
    from app.engines import ADAPTERS, detect
    from app.engines.siglus.adapter import SiglusAdapter
    from tests.engines.siglus.helpers import siglus_game

    assert ADAPTERS[-1] is AdvhdAdapter
    game = siglus_game(tmp_path / "siglus")
    (game / "Rio1.arc").write_bytes(build_arc({"01_00.ws2": b"script"}))  # a parseable AdvHD archive too
    assert isinstance(detect(load_settings(), game), SiglusAdapter)


@pytest.mark.parametrize("name", [["x"], 7, {"a": "b"}, True])
def test_a_name_that_is_not_a_string_makes_the_pair_unreadable(tmp_path, name):
    """The sidecar is a file on disk, so a name of the wrong type is a bad pair, not an AttributeError mid-import."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A}})
    got = run(game, dump(tmp_path, {
        "Rio1/01_00.ws2": (SCENE_A, ENTRIES_A),
        "Rio1/02_00.ws2": (SCENE_A, [{"name": name, "message": "m"}]),
    }), tmp_path / "w")
    assert [f.relative_path for f in got.files] == ["Rio1/01_00.ws2"]
    assert got.unreadable == ["Rio1/02_00.ws2"]
