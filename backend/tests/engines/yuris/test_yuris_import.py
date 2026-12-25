"""The Yu-ris import path: the folder the extraction job leaves, read as `<script>` + `<script>.json` pairs."""

import hashlib
import json
import subprocess

import pytest

from app.core.config import load_settings
from app.engines.base import ImportFailed, NeedsExtraction
from app.engines.yuris import script
from app.engines.yuris.adapter import YurisAdapter, _hash
from tests.helpers.ybn import NAMES, build_ybn, build_ysc, const, story, text, var
from tests.helpers.ypf import build_ypf

YSC = build_ysc()  # the command list every scenario needs beside it
ENTRIES = [{"message": "こんにちは"}, {"name": "少女", "message": "「え？」"}]


def adapter():
    return YurisAdapter(load_settings())


def game(tmp_path, files, *, name="data.ypf", subfolder="pac"):
    g = tmp_path / "game"
    (g / subfolder).mkdir(parents=True, exist_ok=True)
    (g / "game.exe").write_bytes(b"MZ")
    build_ypf(g / subfolder / name, files)
    return g


def pairs(tmp_path, scripts, *, command_list=YSC, archives=None, blobs=None):
    """The folder the extraction job writes: each script at its entry name with its JSON beside it (a value of
    None writes no JSON; a str writes that text as it is), then the command list and `archives.json`."""
    folder = tmp_path / "extracted"
    for rel, entries in scripts.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        listed = isinstance(entries, list) and all("message" in e for e in entries)
        target.write_bytes((blobs or {}).get(rel) or story(entries if listed else []))
        if isinstance(entries, str):
            target.with_name(target.name + ".json").write_text(entries, encoding="utf-8")
        elif entries is not None:
            target.with_name(target.name + ".json").write_text(json.dumps(entries, ensure_ascii=False),
                                                               encoding="utf-8")
    if command_list is not None:
        (folder / "ysbin").mkdir(parents=True, exist_ok=True)
        (folder / "ysbin/ysc.ybn").write_bytes(command_list)
    if archives is not None:
        (folder / "archives.json").write_text(json.dumps({"archives": archives}), encoding="utf-8")
    return folder


def import_folder(folder, tmp_path):
    return adapter().import_scripts(tmp_path / "game", folder, tmp_path / "w", {}, frozenset(), None)


def test_identify_finds_an_archive_in_a_subfolder(tmp_path):
    assert adapter().identify(game(tmp_path, {"ysbin/yst00001.ybn": story(ENTRIES)}))


def test_identify_needs_an_archive(tmp_path):
    g = tmp_path / "g"
    g.mkdir()
    (g / "game.exe").write_bytes(b"MZ")
    assert not adapter().identify(g)


def test_identify_rejects_a_ypf_that_is_not_a_ypf(tmp_path):
    g = tmp_path / "g"
    (g / "pac").mkdir(parents=True)
    (g / "game.exe").write_bytes(b"MZ")
    (g / "pac" / "data.ypf").write_bytes(b"not an archive" * 8)
    assert not adapter().identify(g)


def test_identify_needs_an_exe(tmp_path):
    g = tmp_path / "g"
    (g / "pac").mkdir(parents=True)
    build_ypf(g / "pac" / "data.ypf", {"ysbin/yst00001.ybn": story(ENTRIES)})
    assert not adapter().identify(g)


def test_imports_each_script_with_its_sidecar(tmp_path):
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES, "ysbin/yst00002.ybn": [{"message": "二"}]},
                   archives=["/g/pac/data.ypf"])
    (folder / "ysbin/yst_list.ybn").write_bytes(YSC)  # an engine file, not story
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]
    assert [len(f.messages) for f in res.files] == [2, 1]
    assert res.files[0].source_sha256 == hashlib.sha256(story(ENTRIES)).hexdigest()
    assert not res.needs_unencrypted_dll and res.parser_keys == {} and res.unreadable == []
    stage = tmp_path / "w/source.new"
    assert json.loads((stage / "ysbin/yst00001.ybn.json").read_text("utf-8")) == ENTRIES
    assert (stage / "ysbin/yst00001.ybn").read_bytes() == story(ENTRIES)
    assert (stage / "ysbin/ysc.ybn").read_bytes() == YSC
    assert not (stage / "ysbin/yst_list.ybn").exists()


def test_the_speaker_is_the_json_name_field(tmp_path):
    (f,) = import_folder(pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES}), tmp_path).files
    narration, dialogue = f.messages
    assert (narration.ordinal, narration.line_type, narration.speaker_raw, narration.source_raw) == (
        0, "narration", None, "こんにちは")
    assert (dialogue.ordinal, dialogue.line_type, dialogue.speaker_raw, dialogue.source_raw) == (
        1, "dialogue", "少女", "「え？」")


def test_a_script_with_no_messages_is_empty_not_an_error(tmp_path):
    """108 of the test game's 188 scenarios hold no WORD command: menus and config, not story."""
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES, "ysbin/yst00002.ybn": []})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn", "ysbin/yst00002.ybn"]
    assert [len(f.messages) for f in res.files] == [2, 0]
    assert res.unreadable == []  # an empty list is empty, not unreadable
    stage = tmp_path / "w/source.new"
    assert (stage / "ysbin/yst00002.ybn").is_file()  # the scene is kept
    assert not (stage / "ysbin/yst00002.ybn.json").exists()  # and gets no sidecar, as before


def test_entry_names_keep_their_folder_with_forward_slashes(tmp_path):
    (f,) = import_folder(pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES}), tmp_path).files
    assert f.relative_path == "ysbin/yst00001.ybn"
    stage = tmp_path / "w/source.new"
    assert (stage / "ysbin/yst00001.ybn").is_file()
    assert not [p for p in stage.rglob("*") if "\\" in p.name]


@pytest.mark.parametrize("sidecar", [None, "{not json", '{"message": "x"}', "[1, 2]"],
                         ids=["missing", "malformed", "not a list", "not entries"])
def test_a_script_with_no_usable_json_is_unreadable_and_the_rest_import(tmp_path, sidecar):
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES, "ysbin/yst00002.ybn": sidecar,
                              "ysbin/yst00003.ybn": [{"message": "三"}]})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn", "ysbin/yst00003.ybn"]
    assert res.unreadable == ["ysbin/yst00002.ybn"]
    assert not (tmp_path / "w/source.new/ysbin/yst00002.ybn").exists()  # nothing half-imported is left behind


def test_every_script_unreadable_is_an_import_failure(tmp_path):
    """Importing nothing would orphan every line the project has."""
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": None, "ysbin/yst00002.ybn": "{not json"})
    with pytest.raises(ImportFailed, match="no script could be read"):
        import_folder(folder, tmp_path)
    assert not (tmp_path / "w/source.new").exists()


def test_a_json_entry_with_no_message_is_a_named_failure(tmp_path):
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": [{"name": "少女"}]})
    with pytest.raises(ImportFailed, match=r"yst00001\.ybn.*no message") as e:
        import_folder(folder, tmp_path)
    assert e.value.line_no == 0
    assert not (tmp_path / "w/source.new").exists()


@pytest.mark.parametrize("folder", [None, "missing", "empty", "only_ysc"])
def test_a_folder_with_no_story_script_needs_extraction(tmp_path, folder):
    """Nothing to read means the extraction has not run (or left nothing), which is not an import failure."""
    path = {None: None, "missing": tmp_path / "nowhere", "empty": tmp_path / "empty",
            "only_ysc": pairs(tmp_path, {})}[folder]
    if folder == "empty":
        path.mkdir()
    with pytest.raises(NeedsExtraction):
        adapter().import_scripts(tmp_path / "game", path, tmp_path / "w", {}, frozenset(), None)
    assert not (tmp_path / "w/source.new").exists()


def test_a_folder_without_a_command_list_is_an_import_failure(tmp_path):
    """Every scenario is read through ysc.ybn, so without it the export has nothing to read them with."""
    with pytest.raises(ImportFailed, match=r"no ysc\.ybn"):
        import_folder(pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES}, command_list=None), tmp_path)
    assert not (tmp_path / "w/source.new").exists()


def test_archives_json_is_staged_beside_the_scripts(tmp_path):
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES}, archives=["/g/pac/data.ypf", "/g/pac/update2.ypf"])
    import_folder(folder, tmp_path)
    staged = json.loads((tmp_path / "w/source.new/archives.json").read_text("utf-8"))
    assert staged == {"archives": ["/g/pac/data.ypf", "/g/pac/update2.ypf"]}


def test_a_folder_without_archives_json_imports_with_none_staged(tmp_path):
    """The build then refuses with its own message; the import itself is fine."""
    import_folder(pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES}), tmp_path)
    assert not (tmp_path / "w/source.new/archives.json").exists()


def test_two_scripts_of_one_name_cannot_both_be_imported(tmp_path):
    folder = pairs(tmp_path, {"a/x.ybn": ENTRIES, "b/X.ybn": ENTRIES})
    with pytest.raises(ImportFailed, match="duplicate script name: x.ybn"):
        import_folder(folder, tmp_path)
    assert not (tmp_path / "w/source.new").exists()


def test_the_import_runs_no_subprocess(tmp_path, monkeypatch):
    """No archive is read and no tool is called: the extraction job did all of it."""
    def refuse(*args, **kwargs):
        raise AssertionError("the import must not start a process")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    g = game(tmp_path, {"ysbin/ysc.ybn": YSC, "ysbin/yst00001.ybn": story(ENTRIES)})
    res = adapter().import_scripts(g, pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES}), tmp_path / "w", {},
                                   frozenset(), None)
    assert len(res.files) == 1


NAME_LIST = build_ybn([("GOSUB", [const("ES.CHAR.NAME"), const("【こはる】"), const("【こはる】")])])


def spoken(tmp_path, name, message):
    """The imported message of one script holding `name` + `message`, in a game with a name list."""
    blobs = {"ysbin/yst00001.ybn": build_ybn([("WORD", [text(name + message)])]), "ysbin/yst00002.ybn": NAME_LIST}
    said = script.as_json(script.entries(script.read(blobs["ysbin/yst00001.ybn"], NAMES)))
    entries = {"ysbin/yst00001.ybn": said, "ysbin/yst00002.ybn": []}
    (got,) = import_folder(pairs(tmp_path, entries, blobs=blobs), tmp_path).files[0].messages
    return got


def test_the_speaker_has_no_voice_code(tmp_path):
    name = "KOH_strt_010000000100_00【こはる】"
    got = spoken(tmp_path, name, "「え？」")
    assert (got.speaker_raw, got.line_type, got.source_hash) == ("【こはる】", "dialogue", _hash(name, "え？"))


def test_ordinary_text_before_a_bracket_is_no_speaker(tmp_path):
    got = spoken(tmp_path, "よちよちよち", "（…）")
    assert (got.speaker_raw, got.line_type, got.source_hash) == (None, "dialogue", _hash("よちよちよち", "（…）"))


@pytest.mark.parametrize("broken", [b"junk", build_ybn([("GOSUB", []), ("LET", [var()])])],
                         ids=["not a script", "a call with no target"])
def test_a_script_that_cannot_be_read_is_unreadable_and_the_rest_import(tmp_path, broken):
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES, "ysbin/yst00002.ybn": []},
                   blobs={"ysbin/yst00002.ybn": broken})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn"]
    assert res.unreadable == ["ysbin/yst00002.ybn"]


def test_a_bad_command_list_is_an_import_failure_naming_it(tmp_path):
    with pytest.raises(ImportFailed, match="not a command list") as e:
        import_folder(pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES}, command_list=b"YSCM"), tmp_path)
    assert e.value.relative_path == "ysbin/ysc.ybn"


@pytest.mark.parametrize("broken,sidecar,reason", [
    (b"junk", None, "not a YSTB script"),
    (build_ybn([("WORD", [text("一")]), ("WORD", [])]), [], "a text command has no value"),
    (None, None, "its JSON is missing or unusable; run Extract with bundled tools again"),
], ids=["not a script", "no entries can be read", "no JSON"])
def test_an_unreadable_script_has_a_reason(tmp_path, broken, sidecar, reason):
    folder = pairs(tmp_path, {"ysbin/yst00001.ybn": ENTRIES, "ysbin/yst00002.ybn": sidecar},
                   blobs={"ysbin/yst00002.ybn": broken} if broken else None)
    res = import_folder(folder, tmp_path)
    assert res.unreadable_reasons == {"ysbin/yst00002.ybn": reason}
    assert [f.relative_path for f in res.files] == ["ysbin/yst00001.ybn"]
