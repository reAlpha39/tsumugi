"""The Siglus import: each `.ss` scene in the extracted folder becomes lines, and its text map is staged beside it.

The line set comes from the `.ss`; the `.dat.csv` only says which rows hold each message (part 2 writes the
translations there). A scene whose dialogue or speaker rows are not all claimed by a message is unreadable: importing
the rest would ship Japanese lines with nothing saying so. Everything the build reads is staged with the scenes, so
`source/` is self-contained.
"""

import csv
import hashlib
import io
import json
import subprocess

import pytest

from app.core.config import load_settings
from app.engines.base import ImportFailed, NeedsExtraction
from app.engines.siglus.adapter import SiglusAdapter

SANA = 'KOE(000100020,001)@T("【サナ】「さむっ…」")R'
NARRATION = '@T("地の文")R'
SANA_ROWS = [(0, 3, "_00ef_ny", ""), (1, 3, "【サナ】「さむっ…」", ""), (2, 3, "地の文", "")]
GOOD = (SANA, SANA_ROWS)


def adapter():
    return SiglusAdapter(load_settings())


def rows_text(rows):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["index", "kind", "original", "replacement"])
    writer.writerows(rows)
    return out.getvalue()


def scenes(tmp_path, spec, *, build_inputs=True):
    """The folder the extraction job leaves: `<stem>.ss` in cp932 and `<stem>.dat.csv` in UTF-8 for every stem.

    A spec value is `(ss, rows)`: `ss` is the scene's text (written cp932) or its bytes as they are, `rows` a list of
    CSV rows, the CSV's whole text, or None for no text map at all. `x.dat`, `x.inc`, `Gameexe.ini`, `暗号.dat` and
    `Scene.original.pck` are written beside them unless `build_inputs` is off.
    """
    folder = tmp_path / "extracted"
    folder.mkdir(parents=True, exist_ok=True)
    for stem, (ss, rows) in spec.items():
        scene = folder / f"{stem}.ss"
        scene.parent.mkdir(parents=True, exist_ok=True)
        scene.write_bytes(ss.encode("cp932") if isinstance(ss, str) else ss)
        if rows is not None:
            text = rows if isinstance(rows, str) else rows_text(rows)
            (folder / f"{stem}.dat.csv").write_bytes(text.encode("utf-8"))
    if build_inputs:
        (folder / "x.dat").write_bytes(b"DAT")
        (folder / "x.inc").write_bytes(b"INC")
        (folder / "Gameexe.ini").write_bytes(b"INI")
        (folder / "暗号.dat").write_bytes(b"KEY")
        (folder / "Scene.original.pck").write_bytes(b"PCK")
        (folder / "Gameexe.original.dat").write_bytes(b"GEI")
    return folder


def import_folder(folder, tmp_path):
    return adapter().import_scripts(tmp_path / "game", folder, tmp_path / "w", {}, frozenset(), None)


def stage(tmp_path):
    return tmp_path / "w/source.new"


def test_sana_scene(tmp_path):
    folder = scenes(tmp_path, {"sana": (f"{SANA}\n{NARRATION}\n", SANA_ROWS)})
    res = import_folder(folder, tmp_path)
    (scene,) = res.files
    assert scene.relative_path == "sana.ss"
    assert scene.source_sha256 == hashlib.sha256((folder / "sana.ss").read_bytes()).hexdigest()
    dialogue, narration = scene.messages
    assert (dialogue.ordinal, dialogue.line_type, dialogue.speaker_raw, dialogue.source_raw) == (
        0, "dialogue", "サナ", "「さむっ…」")
    assert (narration.ordinal, narration.line_type, narration.speaker_raw, narration.source_raw) == (
        1, "narration", None, "地の文")
    assert res.needs_unencrypted_dll is False and res.blank_lines is None and res.unreadable == []
    staged = stage(tmp_path)
    for rel in ("sana.ss", "sana.dat.csv", "x.dat", "x.inc", "暗号.dat", "Scene.original.pck",
                "Gameexe.original.dat"):
        assert (staged / rel).read_bytes() == (folder / rel).read_bytes(), rel
    assert not (staged / "Gameexe.ini").exists()


def test_build_inputs_are_optional(tmp_path):
    folder = scenes(tmp_path, {"sana": GOOD})
    (folder / "Scene.original.pck").unlink()
    (folder / "暗号.dat").unlink()
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["sana.ss"] and res.unreadable == []
    staged = stage(tmp_path)
    assert (staged / "x.dat").is_file() and (staged / "x.inc").is_file()
    assert not (staged / "Scene.original.pck").exists() and not (staged / "暗号.dat").exists()
    assert (staged / "Gameexe.original.dat").is_file()  # staged when `dump/` holds it, as the archive is
    (folder / "Gameexe.original.dat").unlink()
    import_folder(folder, tmp_path)
    assert not (stage(tmp_path) / "Gameexe.original.dat").exists()


def test_anemoi_scene(tmp_path):
    """Kind 2 rows hold the bare name, kind 1 rows the text, one row per occurrence."""
    ss = ('KOE(000400009,005)【六花】「おはようございます、兄さん」R\n'
          '【麦】「ふぁぁ」R\n'
          '【麦】「ふぁぁ」R\n')
    rows = [(0, 2, "六花", ""), (1, 1, "「おはようございます、兄さん」", ""),
            (2, 2, "麦", ""), (3, 1, "「ふぁぁ」", ""), (4, 2, "麦", ""), (5, 1, "「ふぁぁ」", "")]
    res = import_folder(scenes(tmp_path / "own", {"anemoi": (ss, rows)}), tmp_path / "own")
    (scene,) = res.files
    assert [(m.speaker_raw, m.source_raw) for m in scene.messages] == [
        ("六花", "「おはようございます、兄さん」"),
        ("麦", "「ふぁぁ」"),
        ("麦", "「ふぁぁ」"),
    ]
    assert res.unreadable == []
    # one pair of rows for two identical messages: the repeat shares the row instead of failing
    shared = [(0, 2, "麦", ""), (1, 1, "「ふぁぁ」", "")]
    res = import_folder(scenes(tmp_path / "shared", {"anemoi": ('【麦】「ふぁぁ」R\n' * 2, shared)}),
                        tmp_path / "shared")
    assert [len(f.messages) for f in res.files] == [2] and res.unreadable == []


def test_source_hash_is_the_yuris_formula(tmp_path):
    (scene,) = import_folder(scenes(tmp_path, {"sana": GOOD}), tmp_path).files
    for message in scene.messages:
        expected = hashlib.sha1(
            json.dumps([message.speaker_raw, message.source_raw], ensure_ascii=False).encode()).hexdigest()
        assert message.source_hash == expected


def test_nli_is_a_newline_in_source_raw(tmp_path):
    text = "駅前でしゃがみ込んで、NLIブルッと震える。"
    folder = scenes(tmp_path, {"nli": (f'@T("{text}")R\n', [(0, 3, text, "")])})
    (scene,) = import_folder(folder, tmp_path).files
    (message,) = scene.messages
    assert message.source_raw == "駅前でしゃがみ込んで、\nブルッと震える。"


def test_an_unclaimed_dialogue_row_makes_the_scene_unreadable(tmp_path):
    """Its `.ss` is not staged (that would import lines no row maps), but its text map is: the build needs one beside
    every `.dat` it repacks, and a map is not line data."""
    extra = SANA_ROWS + [(3, 1, "「これは読めない」", "")]
    res = import_folder(scenes(tmp_path, {"good": GOOD, "bad": (SANA + "\n", extra)}), tmp_path)
    assert [f.relative_path for f in res.files] == ["good.ss"]
    assert res.unreadable == ["bad.ss"]
    assert not (stage(tmp_path) / "bad.ss").exists() and (stage(tmp_path) / "bad.dat.csv").is_file()


def test_an_unclaimed_asset_row_is_ignored(tmp_path):
    rows = SANA_ROWS + [(3, 3, "_00ef_ny_2", "")]
    res = import_folder(scenes(tmp_path, {"sana": (f"{SANA}\n{NARRATION}\n", rows)}), tmp_path)
    assert [len(f.messages) for f in res.files] == [2] and res.unreadable == []


def test_a_scene_with_no_messages_is_staged_but_adds_no_lines(tmp_path):
    """Its `.dat` is a build input, and the build needs a text map beside every `.dat`: staging only the scenes with
    messages left 41 of Sana-chan's 86 `.dat` files without one, so no real project could build."""
    folder = scenes(tmp_path, {"good": GOOD, "empty": ("//c\n//d\n", [(0, 3, "_00ef_ny", "")])})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["good.ss"]
    assert res.unreadable == []
    staged = stage(tmp_path)
    for rel in ("empty.ss", "empty.dat.csv"):
        assert (staged / rel).read_bytes() == (folder / rel).read_bytes(), rel


@pytest.mark.parametrize("which", ["none", "missing", "empty", "no scenes"])
def test_needs_extraction(tmp_path, which):
    folder = None if which == "none" else tmp_path / "extracted"
    if which in ("empty", "no scenes"):
        folder.mkdir()
    if which == "no scenes":
        (folder / "x.dat").write_bytes(b"DAT")
        (folder / "x.inc").write_bytes(b"INC")
        (folder / "Gameexe.ini").write_bytes(b"INI")
    with pytest.raises(NeedsExtraction):
        import_folder(folder, tmp_path)


def over_the_field_limit():
    """A text map the csv reader refuses: a field over its 128 KB limit, which is a `csv.Error` and not a
    `ValueError`, so the import has to catch it by name."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["index", "kind", "original", "replacement"])
    writer.writerow([0, 3, "x" * 200_000, ""])
    return out.getvalue()


BAD_SCENES = {
    "not cp932": (b'@T("\x81")R', SANA_ROWS),
    "csv field too long": (SANA, over_the_field_limit()),
    "unreadable call": ('@T("abc)R', SANA_ROWS),
    "no csv": (SANA, None),
    "wrong header": (SANA, "id,kind,original,replacement\n0,3,【サナ】「さむっ…」,\n"),
    "unmatched message": (SANA, [(0, 3, "_00ef_ny", "")]),
    "extra dialogue row": (SANA, SANA_ROWS + [(3, 1, "「これは読めない」", "")]),
    "extra speaker row": (SANA, SANA_ROWS + [(3, 2, "サナ", "")]),
}


@pytest.mark.parametrize("bad", BAD_SCENES.values(), ids=BAD_SCENES.keys())
def test_a_bad_scene_is_unreadable_and_the_rest_import(tmp_path, bad):
    res = import_folder(scenes(tmp_path, {"good": GOOD, "bad": bad}), tmp_path)
    assert res.unreadable == ["bad.ss"]
    assert [f.relative_path for f in res.files] == ["good.ss"]
    assert not (stage(tmp_path) / "bad.ss").exists()


def test_an_unreadable_scene_still_gets_its_text_map_staged(tmp_path):
    """The build repacks every `.dat` and `-m --apply` needs a `.dat.csv` beside each, so an unreadable scene's map is
    still a build input: measured, 1 of Sana-chan's 86 and 4 of anemoi's 104 scenes are unreadable, and without their
    maps the build refuses the whole project. The scene itself adds no lines and no `.ss`."""
    res = import_folder(scenes(tmp_path, {"good": GOOD, "bad": BAD_SCENES["unmatched message"]}), tmp_path)
    assert res.unreadable == ["bad.ss"] and [f.relative_path for f in res.files] == ["good.ss"]
    staged = stage(tmp_path)
    assert not (staged / "bad.ss").exists() and (staged / "bad.dat.csv").is_file()


@pytest.mark.parametrize("bad", ["no csv", "wrong header", "csv field too long"])
def test_a_scene_whose_text_map_cannot_be_read_stages_no_ss_and_keeps_its_map(tmp_path, bad):
    """The scene is refused (its lines cannot be trusted), so its `.ss` is not staged; its `.dat.csv` is, because the
    build repacks its `.dat` and `-m --apply` refuses the whole stage over one `.dat` with no map. `no csv` writes
    none, so the build is the one that names that scene."""
    res = import_folder(scenes(tmp_path, {"good": GOOD, "bad": BAD_SCENES[bad]}), tmp_path)
    assert res.unreadable == ["bad.ss"] and [f.relative_path for f in res.files] == ["good.ss"]
    staged = stage(tmp_path)
    assert not (staged / "bad.ss").exists()
    assert (staged / "bad.dat.csv").is_file() is (bad != "no csv")


def test_every_scene_unreadable_fails_naming_the_first(tmp_path):
    folder = scenes(tmp_path, {"a": BAD_SCENES["unreadable call"], "b": BAD_SCENES["no csv"]})
    with pytest.raises(ImportFailed) as caught:
        import_folder(folder, tmp_path)
    assert caught.value.relative_path == "a.ss"
    assert "no scene could be read: a.ss is unreadable" in caught.value.reason
    assert "run Extract with bundled tools again" in caught.value.reason
    assert not stage(tmp_path).exists()


def test_no_messages_anywhere_fails(tmp_path):
    folder = scenes(tmp_path, {"empty": ("//c\n", [(0, 3, "_00ef_ny", "")])})
    with pytest.raises(ImportFailed) as caught:
        import_folder(folder, tmp_path)
    assert caught.value.reason == "no scene holds any message"
    assert not stage(tmp_path).exists()


def test_source_new_is_removed_on_failure(tmp_path):
    folder = scenes(tmp_path, {"bad": BAD_SCENES["no csv"]})
    with pytest.raises(ImportFailed):
        import_folder(folder, tmp_path)
    assert not stage(tmp_path).exists()


def test_duplicate_scene_names_fail_naming_both(tmp_path):
    folder = scenes(tmp_path, {"sub/a": GOOD, "other/a": GOOD})
    with pytest.raises(ImportFailed) as caught:
        import_folder(folder, tmp_path)
    assert "sub/a.ss" in caught.value.reason and "other/a.ss" in caught.value.reason
    assert not stage(tmp_path).exists()


def test_duplicate_scene_names_differing_only_in_case_fail(tmp_path):
    folder = scenes(tmp_path, {"sub/a": GOOD, "other/A": GOOD})
    with pytest.raises(ImportFailed) as caught:
        import_folder(folder, tmp_path)
    assert "sub/a.ss" in caught.value.reason and "other/A.ss" in caught.value.reason
    assert not stage(tmp_path).exists()


@pytest.mark.parametrize("text_map", ["A_GION.dat.csv", "a_gion.dat.csv"])
def test_a_text_map_whose_stem_differs_only_by_case_pairs_with_its_scene(tmp_path, text_map):
    """The tool does not always use the scene's case: 10 of Sana-chan's 86 scenes are `_00_GION.ss` with
    `_00_gion.dat` and `_00_gion.dat.csv`. Everything is staged under the `.ss`'s case, so part 2's
    `<stem>.dat` + `<stem>.dat.csv` pairing is exact."""
    folder = scenes(tmp_path, {}, build_inputs=False)
    (folder / "A_GION.ss").write_bytes(f"{NARRATION}\n".encode("cp932"))
    (folder / "a_gion.dat").write_bytes(b"DAT")
    (folder / text_map).write_bytes(rows_text([(0, 3, "地の文", "")]).encode("utf-8"))
    res = import_folder(folder, tmp_path)
    assert res.unreadable == [] and [f.relative_path for f in res.files] == ["A_GION.ss"]
    assert (stage(tmp_path) / "A_GION.ss").is_file()
    assert (stage(tmp_path) / "A_GION.dat.csv").is_file()
    assert (stage(tmp_path) / "A_GION.dat").read_bytes() == b"DAT"  # the scene's case, not the game's
    assert not [p for p in stage(tmp_path).iterdir() if p.name.startswith("a_")]


def test_nested_folder_keeps_the_relative_path(tmp_path):
    folder = scenes(tmp_path, {"sub/a": GOOD})
    (scene,) = import_folder(folder, tmp_path).files
    assert scene.relative_path == "sub/a.ss"
    assert (stage(tmp_path) / "sub/a.ss").is_file() and (stage(tmp_path) / "sub/a.dat.csv").is_file()


def test_the_import_runs_no_subprocess(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("the Siglus import runs no tool")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    res = import_folder(scenes(tmp_path, {"sana": (f"{SANA}\n{NARRATION}\n", SANA_ROWS)}), tmp_path)
    assert [len(f.messages) for f in res.files] == [2]


def test_a_selbtn_menu_imports_as_choice_lines(tmp_path):
    ss = "@選択肢 = selbtn(\r\n生意気盛りの１０歳,\r\n優しい人\r\n)@選択肢終了\r\n【麦】「あ」R\r\n"
    rows = [(0, 3, "生意気盛りの１０歳", ""), (1, 3, "優しい人", ""), (2, 2, "麦", ""), (3, 1, "「あ」", "")]
    res = import_folder(scenes(tmp_path, {"menu": (ss, rows)}), tmp_path)
    (scene,) = res.files
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in scene.messages] == [
        (0, "choice", None, "生意気盛りの１０歳"),
        (1, "choice", None, "優しい人"),
        (2, "dialogue", "麦", "「あ」"),
    ]


def test_a_speaker_with_no_name_row_imports_as_a_dialogue_line_with_its_speaker(tmp_path):
    ss = "KOE(000100020,001)【有村さん】「妹にチャイナ服を…」R\r\n"
    res = import_folder(scenes(tmp_path, {"a": (ss, [(111, 1, "「妹にチャイナ服を…」", "")])}), tmp_path)
    (scene,) = res.files
    assert [(m.line_type, m.speaker_raw, m.source_raw) for m in scene.messages] == [
        ("dialogue", "有村さん", "「妹にチャイナ服を…」")]
    assert res.unreadable == []


# Task 8, R9: the tag vocabulary is the game's, not the scene's. Scene `a` writes `@大声` alone (`@大声「…」`), which says
# `大声` is a tag name; scene `b` only ever writes it fused to its text.
VOCAB_A = ("【麦】@大声「あ」@声リセットR", [(0, 2, "麦", ""), (1, 1, "「あ」", "")])
VOCAB_B = ("@大声なんかいた！@声リセットR", [(0, 1, "なんかいた！", "")])


def test_a_fused_tag_in_one_scene_splits_by_a_name_another_scene_writes_alone(tmp_path):
    folder = scenes(tmp_path, {"001_a": VOCAB_A, "002_b": VOCAB_B})
    res = import_folder(folder, tmp_path)
    assert res.unreadable == []
    by_scene = {f.relative_path: f.messages for f in res.files}
    assert [m.source_raw for m in by_scene["002_b.ss"]] == ["なんかいた！"]


def test_the_scene_alone_reads_as_it_did_without_the_game_vocabulary(tmp_path):
    folder = scenes(tmp_path, {"001_ok": GOOD, "002_b": VOCAB_B})
    assert import_folder(folder, tmp_path).unreadable == ["002_b.ss"]


def test_measure_reads_a_scene_by_the_same_game_vocabulary(tmp_path):
    from app.engines.siglus.measure import measure

    folder = scenes(tmp_path, {"001_a": VOCAB_A, "002_b": VOCAB_B})
    assert measure(folder).readable == ["001_a.ss", "002_b.ss"]
    assert measure(scenes(tmp_path / "alone", {"002_b": VOCAB_B})).unreadable.keys() == {"002_b.ss"}


# Task 9: the import reads the game's `.inc` files first and records what it read by (D5), so the export reads alike.
INC_DEFINES = "#define\t\t【有村さん】\t\t\t【町民女性１】\r\n#define\t\t@揺れ\t\t\t@shake_round\r\n"
ARIMURA = ("KOE(609300150,051)【有村さん】「妹にチャイナ服を着せていたらしいわよ」R\r\n",
           [(0, 2, "町民女性１", ""), (1, 1, "「妹にチャイナ服を着せていたらしいわよ」", "")])
SHAKEN = ("@揺れ小\r\n雑に背中を叩いてきて、そのまま去っていった。R\r\n",
          [(0, 3, "SE_back_pat_leave", ""), (1, 1, "小", ""), (2, 1, "雑に背中を叩いてきて、そのまま去っていった。", "")])


def test_a_speaker_the_inc_files_define_is_imported_as_its_value(tmp_path):  # D3
    folder = scenes(tmp_path, {"a": ARIMURA})
    (folder / "x.inc").write_bytes(INC_DEFINES.encode("cp932"))
    res = import_folder(folder, tmp_path)
    [message] = res.files[0].messages
    assert (message.line_type, message.speaker_raw) == ("dialogue", "町民女性１")
    assert res.unreadable == []


def test_a_game_with_no_inc_definition_keeps_the_written_speaker_and_the_alias_rule(tmp_path):  # D3: the fallback
    res = import_folder(scenes(tmp_path, {"a": ARIMURA}), tmp_path)  # `x.inc` holds `INC`: nothing defined
    assert res.files[0].messages[0].speaker_raw == "有村さん"


def test_a_command_leftover_is_imported_as_one_message_with_the_next_line(tmp_path):  # D4
    folder = scenes(tmp_path, {"a": SHAKEN})
    (folder / "x.inc").write_bytes(INC_DEFINES.encode("cp932"))
    res = import_folder(folder, tmp_path)
    [message] = res.files[0].messages
    assert message.source_raw == "小雑に背中を叩いてきて、そのまま去っていった。"
    assert res.unreadable == []
    with pytest.raises(ImportFailed, match="rows no message claims: 1"):  # without the dictionary the `小` row is left over
        import_folder(scenes(tmp_path / "plain", {"a": SHAKEN}), tmp_path / "plain")


def test_the_import_records_the_inc_dictionary_beside_the_inferred_tags(tmp_path):  # D5
    folder = scenes(tmp_path, {"a": ARIMURA})
    (folder / "x.inc").write_bytes(INC_DEFINES.encode("cp932"))
    import_folder(folder, tmp_path)
    record = json.loads((stage(tmp_path) / "siglus-tags.json").read_text("utf-8"))
    assert record["commands"] == ["揺れ"] and record["names"] == {"有村さん": "町民女性１"}
    assert record["tags"] == []
