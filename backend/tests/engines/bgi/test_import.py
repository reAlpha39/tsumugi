"""`BgiAdapter.import_scripts`: a quick read of the folder the extraction job filled. Each `<entry>.bgi` is paired with
its `<entry>.bgi.json`, staged with the sidecar beside it, and a script whose JSON is missing or unusable is reported
rather than dropped. No tool runs."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from app.core.config import Settings, load_settings
from app.db.models import Line
from app.engines.base import ImportFailed, NeedsExtraction, promote_source
from app.engines.bgi import adapter as bgi_adapter
from app.engines.bgi.adapter import BgiAdapter
from app.engines.kirikiri.scn import entry_hash
from app.importer import apply_import
from app.projects import create_project

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"

SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_B = (FIXTURES / "scene_b.bgi").read_bytes()
SCENE_A_JSON = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))
SCENE_B_JSON = json.loads((FIXTURES / "scene_b.json").read_text(encoding="utf-8"))


def write_pairs(folder: Path, pairs: dict[str, tuple[bytes, list | str | None]]) -> Path:
    """`<entry>.bgi` for each entry, and `<entry>.bgi.json` when its second value is not None (a str is written as is,
    anything else as JSON)."""
    folder.mkdir(parents=True, exist_ok=True)
    for entry, (data, entries) in pairs.items():
        (folder / f"{entry}.bgi").write_bytes(data)
        if entries is not None:
            text = entries if isinstance(entries, str) else json.dumps(entries, ensure_ascii=False)
            (folder / f"{entry}.bgi.json").write_text(text, encoding="utf-8")
    return folder


@pytest.fixture
def settings(tmp_path):
    return Settings(tool_dir=tmp_path / "tools")


def import_folder(settings, folder: Path | None, workdir: Path, game: Path | None = None):
    return BgiAdapter(settings).import_scripts(game or workdir, folder, workdir, {}, frozenset(), None)


def test_messages_keep_their_speaker_and_type(tmp_path, settings):
    folder = write_pairs(tmp_path / "raw", {"scene_a": (SCENE_A, SCENE_A_JSON)})
    (file,) = import_folder(settings, folder, tmp_path / "w").files
    assert file.relative_path == "scene_a.bgi"
    assert file.source_sha256 == hashlib.sha256(SCENE_A).hexdigest()
    assert len(file.messages) == 35
    # the first entry has no name, the second one is Nasuka speaking
    assert file.messages[0].line_type == "narration" and file.messages[0].speaker_raw is None
    assert file.messages[1].line_type == "dialogue" and file.messages[1].speaker_raw == SCENE_A_JSON[1]["name"]
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in file.messages] == [
        (i, "dialogue" if e.get("name") else "narration", e.get("name"), e["message"])
        for i, e in enumerate(SCENE_A_JSON)
    ]
    assert file.messages[3].source_hash == entry_hash(SCENE_A_JSON[3].get("name"), SCENE_A_JSON[3]["message"])


def test_source_raw_is_the_message_verbatim(tmp_path, settings):
    # no KAG masking: BGI text is plain, so `to_kag` would turn "[a]" into "[[a]" and lose the newline's meaning
    messages = [{"message": "「a[b]」%f;\\n"}, {"name": "リン", "message": "一行目\n二行目"}]
    folder = write_pairs(tmp_path / "raw", {"scene_a": (SCENE_A, messages)})
    narration, dialogue = import_folder(settings, folder, tmp_path / "w").files[0].messages
    assert narration.source_raw == "「a[b]」%f;\\n"  # byte-identical, escapes included
    assert dialogue.source_raw == "一行目\n二行目"  # a real break survives (two exist in the test games)
    assert dialogue.speaker_raw == "リン" and dialogue.line_type == "dialogue"
    assert dialogue.source_hash == entry_hash("リン", "一行目\n二行目")


def test_the_sidecar_json_is_staged_beside_the_script(tmp_path, settings):
    folder = write_pairs(tmp_path / "raw", {"scene_a": (SCENE_A, SCENE_A_JSON), "scene_b": (SCENE_B, SCENE_B_JSON)})
    work = tmp_path / "w"
    import_folder(settings, folder, work)
    stage = work / "source.new"
    assert (stage / "scene_a.bgi").read_bytes() == SCENE_A
    assert json.loads((stage / "scene_a.bgi.json").read_text(encoding="utf-8")) == SCENE_A_JSON
    assert (stage / "scene_b.bgi").is_file() and (stage / "scene_b.bgi.json").is_file()
    assert not (work / "source").exists()  # staged only, until promote_source


def test_a_bgi_with_no_json_is_unreadable_and_the_rest_import(tmp_path, settings):
    folder = write_pairs(tmp_path / "raw", {"broken": (b"x", None), "scene_a": (SCENE_A, SCENE_A_JSON)})
    result = import_folder(settings, folder, tmp_path / "w")
    assert [f.relative_path for f in result.files] == ["scene_a.bgi"]
    assert result.unreadable == ["broken"]
    assert not (tmp_path / "w/source.new/broken.bgi").exists()


@pytest.mark.parametrize(
    "text",
    ['{"a":', '{"message": "x"}', "[1, 2]", '["x"]', '[{"name": "n"}]', '[{"message": 5}]'],
    ids=["malformed", "not-a-list", "non-dicts", "strings", "no-message", "non-string-message"],
)
def test_a_json_that_is_not_a_list_of_messages_is_unreadable(tmp_path, settings, text):
    folder = write_pairs(tmp_path / "raw", {"bad": (b"x", text), "scene_a": (SCENE_A, SCENE_A_JSON)})
    result = import_folder(settings, folder, tmp_path / "w")
    assert result.unreadable == ["bad"]
    assert [f.relative_path for f in result.files] == ["scene_a.bgi"]


def test_a_pair_with_an_empty_json_is_not_imported_and_not_unreadable(tmp_path, settings):
    folder = write_pairs(tmp_path / "raw", {"flow": (b"x", []), "scene_a": (SCENE_A, SCENE_A_JSON)})
    result = import_folder(settings, folder, tmp_path / "w")
    assert [f.relative_path for f in result.files] == ["scene_a.bgi"]
    assert result.unreadable == []


def test_no_extracted_folder_needs_extraction(tmp_path, settings):
    with pytest.raises(NeedsExtraction):
        import_folder(settings, None, tmp_path / "w")
    with pytest.raises(NeedsExtraction):
        import_folder(settings, tmp_path / "missing", tmp_path / "w")
    assert not (tmp_path / "w/source.new").exists()


def test_a_folder_with_no_bgi_needs_extraction(tmp_path, settings):
    folder = tmp_path / "raw"
    folder.mkdir()
    (folder / "scene_a").write_bytes(SCENE_A)  # an extensionless file is not a script of ours
    (folder / "scene_a.json").write_text("[]", encoding="utf-8")
    with pytest.raises(NeedsExtraction):
        import_folder(settings, folder, tmp_path / "w")


def test_every_script_unreadable_fails_naming_them(tmp_path, settings):
    # Reading nothing must fail: apply_import treats a file missing from the result as gone, so a "successful"
    # empty import would orphan every line the project already has.
    folder = write_pairs(tmp_path / "raw", {"broken": (b"x", None)})
    with pytest.raises(ImportFailed, match="broken"):
        import_folder(settings, folder, tmp_path / "w")
    assert not (tmp_path / "w/source.new").exists()


def test_an_import_that_reads_nothing_does_not_orphan_existing_lines(tmp_path, settings):
    # the consequence the failure exists to prevent: an empty result orphans everything (see apply_import)
    folder = write_pairs(tmp_path / "raw", {"broken": (b"x", None)})
    ctx = create_project(settings, title="t", game_path=tmp_path, extracted_dir=None, game_exe=None)
    with pytest.raises(ImportFailed):
        BgiAdapter(settings).import_scripts(tmp_path, folder, ctx.dir, {}, frozenset(), None, True)
    with ctx.Session() as db:
        assert db.query(Line).count() == 0  # nothing was orphaned because nothing was imported
    assert not (ctx.dir / "source").exists() or not any((ctx.dir / "source").iterdir())


def test_import_runs_no_subprocess(tmp_path, settings, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the import started a process")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    folder = write_pairs(tmp_path / "raw", {"scene_a": (SCENE_A, SCENE_A_JSON), "scene_b": (SCENE_B, SCENE_B_JSON)})
    assert len(import_folder(settings, folder, tmp_path / "w").files) == 2


def test_a_reimport_keeps_translations(tmp_path):
    # Review Focus 4: a second import after lines are translated must not lose them
    folder = write_pairs(tmp_path / "raw", {"scene_a": (SCENE_A, SCENE_A_JSON)})
    ctx = create_project(load_settings(), title="bgi", game_path=tmp_path, extracted_dir=folder, game_exe="game.exe")
    adapter = BgiAdapter(load_settings())
    with ctx.Session() as db:
        apply_import(db, adapter.import_scripts(tmp_path, folder, ctx.dir, {}, frozenset(), None))
        db.commit()
    promote_source(ctx.dir)
    with ctx.Session() as db:
        line = db.query(Line).order_by(Line.ordinal).first()
        line.translation, line.status = "Hello", "drafted"
        db.commit()
        line_id = line.id
    with ctx.Session() as db:
        summary = apply_import(db, adapter.import_scripts(tmp_path, folder, ctx.dir, {}, frozenset(), None))
        db.commit()
        assert db.get(Line, line_id).translation == "Hello"
        assert db.query(Line).count() == 35
    assert (summary.kept, summary.new, summary.orphaned) == (35, 0, 0)


def test_import_failure_leaves_source_untouched(tmp_path, settings, monkeypatch):
    # a failure partway through staging leaves neither a half-written source.new nor a changed source/
    folder = write_pairs(tmp_path / "raw", {"scene_a": (SCENE_A, SCENE_A_JSON), "scene_b": (SCENE_B, SCENE_B_JSON)})
    work = tmp_path / "w"
    (work / "source").mkdir(parents=True)
    (work / "source/keep.txt").write_text("kept", encoding="utf-8")
    real, calls = bgi_adapter._messages, []

    def boom(entries, sizes):
        calls.append(entries)
        if len(calls) == 2:
            raise OSError("disk full")
        return real(entries, sizes)

    monkeypatch.setattr(bgi_adapter, "_messages", boom)
    with pytest.raises(OSError, match="disk full"):
        import_folder(settings, folder, work)
    assert (work / "source/keep.txt").read_text(encoding="utf-8") == "kept"
    assert not (work / "source.new").exists()


def test_names_differing_only_in_case_fail_the_import(tmp_path, settings):
    # two entries differing only in case land on one file on a Windows disk, so one would silently replace the other
    folder = write_pairs(tmp_path / "raw", {"scene": (SCENE_A, SCENE_A_JSON), "SCENE": (SCENE_B, SCENE_B_JSON)})
    if len(list(folder.glob("*.bgi"))) < 2:
        pytest.skip("case-insensitive filesystem")
    with pytest.raises(ImportFailed, match=r"duplicate script name: scene\.bgi \((scene\.bgi and SCENE\.bgi|SCENE\.bgi and scene\.bgi)\)"):
        import_folder(settings, folder, tmp_path / "w")


def test_a_real_import_then_export_round_trip_does_not_raise_stale(tmp_path, settings):
    # the hash the import stores must be the hash the export recomputes from the sidecar, or every build fails
    from app.engines.base import ExportMessage

    folder = write_pairs(tmp_path / "raw", {"scene_a": (SCENE_A, SCENE_A_JSON)})
    work = tmp_path / "w"
    result = import_folder(settings, folder, work)
    promote_source(work)
    (file,) = result.files
    # export every message unchanged: the stale check is what would fail if the two hashes disagreed
    messages = [ExportMessage(m.ordinal, m.source_hash, m.speaker_raw, m.source_raw) for m in file.messages]

    def insertlocal(settings, name, args, cwd=None):
        scn_dir, json_dir, out_dir = Path(args[1]), Path(args[2]), Path(args[3])
        for scn in scn_dir.glob("*.bgi"):
            (out_dir / scn.name).write_bytes((json_dir / f"{scn.stem}.json").read_bytes())
        return subprocess.CompletedProcess(args, 0, "", "")

    from app.engines.kirikiri import scn as scn_module

    original = scn_module.run_tool
    scn_module.run_tool = insertlocal
    try:
        written = BgiAdapter(settings).export_scripts(work, {}, {"scene_a.bgi": messages}, tmp_path / "o")
    finally:
        scn_module.run_tool = original
    assert [p.name for p in written] == ["scene_a.bgi"]
    exported = json.loads((tmp_path / "o" / "scene_a.bgi").read_text(encoding="utf-8"))
    assert [e["message"] for e in exported] == [e["message"] for e in SCENE_A_JSON]


def test_the_duplicate_name_message_names_both_files():
    from app.engines.kirikiri.adapter import _check_unique_basenames

    with pytest.raises(ImportFailed, match=r"duplicate script name: scene\.bgi \(scene\.bgi and SCENE\.bgi\)"):
        _check_unique_basenames(["scene.bgi", "SCENE.bgi"])


def test_each_message_carries_its_font_size(tmp_path, settings):
    from .helpers import bgi_script, font_call

    message = ((0x0003, "こんにちは"), (0x0140,))
    data = bgi_script(*font_call(45), *message, *font_call(0), *message)
    entries = [{"message": "こんにちは"}, {"message": "こんにちは"}]
    folder = write_pairs(tmp_path / "raw", {"s": (data, entries)})

    (file,) = import_folder(settings, folder, tmp_path / "w").files

    assert [m.font_size for m in file.messages] == [45, None]


def test_a_script_whose_count_differs_imports_with_no_sizes_and_one_warning(tmp_path, settings, caplog):
    from .helpers import bgi_script, font_call

    data = bgi_script(*font_call(45), (0x0003, "こんにちは"), (0x0140,))
    folder = write_pairs(tmp_path / "raw", {"mismatch_scene": (data, [{"message": "あ"}, {"message": "い"}])})

    with caplog.at_level("WARNING", logger="app.engines.bgi.fonts"):
        (file,) = import_folder(settings, folder, tmp_path / "w").files

    assert [m.font_size for m in file.messages] == [None, None]
    (warning,) = caplog.records
    assert "mismatch_scene" in warning.getMessage()
