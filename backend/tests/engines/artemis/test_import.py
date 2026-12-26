"""`ArtemisAdapter.import_scripts`: the folder the extraction job fills, read as `<rel>` + `<rel>.json` pairs.

Slot one is the speaker (a message's slots are alternative display names for one character), markup is masked for the
pipeline, a stub scene is skipped and an unreadable script costs only itself. Every scene here is invented.
"""

import hashlib
import json
import logging

import pytest

from app.core.config import load_settings
from app.db.models import Line
from app.engines.artemis import adapter as artemis_adapter
from app.engines.artemis.adapter import ArtemisAdapter, entry_hash
from app.engines.base import ImportFailed, NeedsExtraction, promote_source
from app.engines.bgi.adapter import _nothing_read
from app.importer import apply_import
from app.projects import create_project
from tests.engines.artemis.helpers import SCENE_A, SCENE_B, ast_bytes


def adapter() -> ArtemisAdapter:
    return ArtemisAdapter(load_settings())


def extracted(tmp_path, scripts: dict[str, list | str | None]):
    """The folder the extraction job writes: each scene at its rel with its JSON beside it.

    A value of None writes no JSON, a str writes that text as it is, a list is written as JSON.
    """
    folder = tmp_path / "dump"
    for rel, entries in scripts.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(ast_bytes(entries if isinstance(entries, list) else []))
        if isinstance(entries, str):
            target.with_name(target.name + ".json").write_text(entries, encoding="utf-8")
        elif entries is not None:
            target.with_name(target.name + ".json").write_text(
                json.dumps(entries, ensure_ascii=False), encoding="utf-8"
            )
    return folder


def import_folder(folder, tmp_path):
    return adapter().import_scripts(tmp_path / "game", folder, tmp_path / "w", {}, frozenset(), None)


def test_imports_messages_with_slot_one_as_speaker(tmp_path):
    folder = extracted(tmp_path, {"script/scene_a.ast": SCENE_A})
    (file,) = import_folder(folder, tmp_path).files
    assert file.relative_path == "script/scene_a.ast"
    assert file.source_sha256 == hashlib.sha256(ast_bytes(SCENE_A)).hexdigest()
    assert len(file.messages) == 4
    assert [(m.ordinal, m.line_type, m.speaker_raw) for m in file.messages] == [
        (0, "narration", None),
        (1, "dialogue", "鈴芽"),
        (2, "dialogue", "鈴芽"),  # two slots, and the first is the identity
        (3, "narration", None),
    ]
    assert "《すずめ》" in file.messages[3].source_raw  # ruby is a reading hint for the pipeline
    assert [m.source_hash for m in file.messages] == [entry_hash(entry) for entry in SCENE_A]
    stage = tmp_path / "w/source.new"
    assert (stage / "script/scene_a.ast").read_bytes() == ast_bytes(SCENE_A)
    assert json.loads((stage / "script/scene_a.ast.json").read_text("utf-8")) == SCENE_A


def test_exfont_is_masked(tmp_path):
    folder = extracted(tmp_path, {"script/scene_b.ast": SCENE_B})
    (file,) = import_folder(folder, tmp_path).files
    assert file.messages[0].source_raw == "[T0]「静かにして」[T1]"
    assert file.messages[0].source_hash == entry_hash(SCENE_B[0])  # over the raw message, not the masked view


def test_stub_is_skipped_quietly(tmp_path):
    folder = extracted(tmp_path, {"script/scene_a.ast": SCENE_A, "script/stub.ast": []})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["script/scene_a.ast"]
    assert res.unreadable == []  # a stub is a scene with no text, not a scene that could not be read
    assert not (tmp_path / "w/source.new/script/stub.ast").exists()


@pytest.mark.parametrize("sidecar", [None, "{not json", '{"message": "x"}', "[1, 2]", '[{"names": []}]'],
                         ids=["missing", "malformed", "not a list", "not entries", "empty slots"])
def test_missing_or_bad_sidecar_is_unreadable(tmp_path, sidecar):
    folder = extracted(tmp_path, {"script/scene_a.ast": SCENE_A, "script/broken.ast": sidecar})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["script/scene_a.ast"]
    assert res.unreadable == ["script/broken.ast"]
    assert not (tmp_path / "w/source.new/script/broken.ast").exists()  # nothing half-imported


def test_unknown_markup_is_unreadable(tmp_path, caplog):
    caplog.set_level(logging.WARNING)
    folder = extracted(tmp_path, {"script/scene_a.ast": SCENE_A, "script/broken.ast": [{"message": "[rt2]あ"}]})
    res = import_folder(folder, tmp_path)
    assert [f.relative_path for f in res.files] == ["script/scene_a.ast"]  # one bad scene costs only itself
    assert res.unreadable == ["script/broken.ast"]
    assert "script/broken.ast: unknown Artemis markup: [rt2]" in caplog.text
    assert not (tmp_path / "w/source.new/script/broken.ast").exists()


def test_every_script_empty_says_no_text(tmp_path):
    """Real Eroge Situation 2: the text is in the scripts but in a per-language table of an older layout."""
    folder = extracted(tmp_path, {"script/a.ast": [], "script/b.ast": [], "script/c.ast": []})
    with pytest.raises(ImportFailed) as failed:
        import_folder(folder, tmp_path)
    assert failed.value.reason == artemis_adapter.NO_TEXT
    assert failed.value.reason != _nothing_read([])
    assert "story text outside its scripts" not in failed.value.reason  # the false claim
    assert "the extraction log names it" in failed.value.reason
    assert "a layout Tsumugi reads" in failed.value.reason and "another layout" in failed.value.reason
    assert not (tmp_path / "w/source.new").exists()


def test_every_script_unreadable_names_them(tmp_path):
    folder = extracted(tmp_path, {"script/broken.ast": None, "script/gone.ast": "{not json"})
    with pytest.raises(ImportFailed, match=r"could not read any story script: script/broken\.ast, script/gone\.ast"):
        import_folder(folder, tmp_path)
    assert not (tmp_path / "w/source.new").exists()


@pytest.mark.parametrize("folder", [None, "missing", "empty", "only_json"])
def test_no_ast_needs_extraction(tmp_path, folder):
    """No `.ast` means the extraction has not run (or left nothing), which is not an import failure."""
    path = {
        None: None,
        "missing": tmp_path / "nowhere",
        "empty": tmp_path / "empty",
        "only_json": extracted(tmp_path, {}),
    }[folder]
    if folder == "empty":
        path.mkdir()
    if folder == "only_json":
        (path / "script").mkdir(parents=True)
        (path / "script/scene_a.ast.json").write_text("[]", encoding="utf-8")
    with pytest.raises(NeedsExtraction):
        adapter().import_scripts(tmp_path / "game", path, tmp_path / "w", {}, frozenset(), None)
    assert not (tmp_path / "w/source.new").exists()


def test_case_clash_fails(tmp_path, monkeypatch):
    # two rels that differ only in case are one file on Windows, so the folder listing is faked here
    folder = extracted(tmp_path, {"script/a.ast": SCENE_A})
    monkeypatch.setattr(artemis_adapter, "_folder_files", lambda _: ["script/a.ast", "Script/A.ast"])
    with pytest.raises(ImportFailed, match="duplicate script name: script/a.ast"):
        import_folder(folder, tmp_path)
    assert not (tmp_path / "w/source.new").exists()


def test_an_unsafe_rel_is_refused(tmp_path, monkeypatch):
    # the extraction never writes one (it stages by `_safe_relative`), so the guard is pinned here
    folder = extracted(tmp_path, {"script/scene_a.ast": SCENE_A})
    monkeypatch.setattr(artemis_adapter, "_folder_files", lambda _: ["../x.ast"])
    with pytest.raises(ImportFailed, match="unsafe entry name"):
        import_folder(folder, tmp_path)
    assert not (tmp_path / "w/source.new").exists()
    assert not (tmp_path / "x.ast").exists()


def test_failure_leaves_source_alone(tmp_path, monkeypatch):
    """A failure after one script is already staged removes the stage and leaves the live `source` byte-identical."""
    folder = extracted(tmp_path, {"script/scene_a.ast": SCENE_A, "script/scene_b.ast": SCENE_B})
    work = tmp_path / "w"
    (work / "source").mkdir(parents=True)
    (work / "source/x").write_text("kept", encoding="utf-8")
    real, calls = artemis_adapter._messages, []

    def boom(entries):
        calls.append(entries)
        if len(calls) == 2:
            # the second script fails while the first is already on disk: what the stage cleanup has to undo
            assert (work / "source.new/script/scene_a.ast").is_file()
            raise OSError("disk full")
        return real(entries)

    monkeypatch.setattr(artemis_adapter, "_messages", boom)
    with pytest.raises(OSError, match="disk full"):
        adapter().import_scripts(work / "game", folder, work, {}, frozenset(), None)
    assert len(calls) == 2
    assert (work / "source/x").read_text(encoding="utf-8") == "kept"
    assert not (work / "source.new").exists()


def test_a_reimport_keeps_translations(tmp_path):
    folder = extracted(tmp_path, {"script/scene_a.ast": SCENE_A})
    ctx = create_project(load_settings(), title="artemis", game_path=tmp_path, extracted_dir=folder,
                         game_exe="game.exe", engine="artemis")
    artemis = adapter()
    with ctx.Session() as db:
        apply_import(db, artemis.import_scripts(tmp_path, folder, ctx.dir, {}, frozenset(), None))
        db.commit()
    promote_source(ctx.dir)
    with ctx.Session() as db:
        line = db.query(Line).order_by(Line.ordinal).first()
        line.translation, line.status = "The wind was strong.", "drafted"
        db.commit()
        line_id = line.id
    with ctx.Session() as db:
        summary = apply_import(db, artemis.import_scripts(tmp_path, folder, ctx.dir, {}, frozenset(), None))
        db.commit()
        assert db.get(Line, line_id).translation == "The wind was strong."
        assert db.query(Line).count() == 4
    assert (summary.kept, summary.new, summary.orphaned) == (4, 0, 0)
