"""`BgiAdapter.import_scripts`: every readable story script staged as `<entry>.bgi` with VNTextPatch's JSON beside it,
and every script that could not be read reported rather than dropped."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import Settings, load_settings
from app.db.models import Line
from app.engines.base import ImportFailed, promote_source
from app.engines.bgi import adapter as bgi_adapter
from app.engines.bgi.adapter import BGI_MAGIC, BgiAdapter
from app.engines.bgi.extract import SCRIPT_MAGIC
from app.engines.kirikiri.scn import entry_hash
from app.importer import apply_import
from app.projects import create_project

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"
FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_bgi_vntextpatch.py"

SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_B = (FIXTURES / "scene_b.bgi").read_bytes()
SCENE_A_JSON = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))
EMPTY_SCRIPT = SCRIPT_MAGIC + b"EMPTY"  # the fake reads this and finds no strings
BROKEN_SCRIPT = SCRIPT_MAGIC + b"CRASH"  # the fake reports the disassembler crash the real tool reports


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """GARbro and VNTextPatch replaced by fakes through the adapter's `run`; `known` holds the JSON the fake returns
    for a script whose bytes match one of its `.bgi` files."""
    plan = tmp_path / "garbro-plan.json"
    plan.write_text("{}")
    known = tmp_path / "known"
    shutil.copytree(FIXTURES, known)
    monkeypatch.setenv("FAKE_GARBRO_PLAN", str(plan))
    monkeypatch.setenv("FAKE_VNTEXTPATCH_KNOWN", str(known))

    def run(command, cwd):
        if "extractlocal" in command:
            done = subprocess.run(
                [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]], cwd=cwd, capture_output=True, text=True,
                encoding="utf-8", errors="replace",
            )
        else:  # a GARbro call: the fake replaces the real exe in the command
            done = subprocess.run(
                [sys.executable, str(FAKE_GARBRO), *command[1:]], cwd=cwd, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            )
        return done.returncode, done.stdout.splitlines()

    # the real command builders resolve the exe under tool_dir; point them at the fakes so no real tool is needed
    tool_dir = tmp_path / "tools"
    (tool_dir / "GARbro").mkdir(parents=True)
    (tool_dir / "VNTextPatch").mkdir(parents=True)
    (tool_dir / "GARbro" / "GARbro.Console.exe").write_bytes(b"")
    (tool_dir / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"")
    return SimpleNamespace(plan=plan, known=known, run=run, settings=Settings(tool_dir=tool_dir))


def bgi_game(tmp_path: Path, tools, entries: dict[str, bytes]) -> Path:
    """A game folder holding the exe and one BURIKO ARC20 archive, and the entries the fake GARbro reports for it."""
    game = tmp_path / "game"
    game.mkdir(exist_ok=True)
    (game / "game.exe").write_bytes(b"MZ")
    (game / "data01000.arc").write_bytes(BGI_MAGIC + b"\x00" * 8)
    tools.plan.write_text(json.dumps({"data01000.arc": {"entries": {n: list(d) for n, d in entries.items()}}}))
    return game


def import_game(game: Path, tools, workdir: Path):
    return BgiAdapter(tools.settings, tools.run).import_scripts(game, None, workdir, {}, frozenset(), None)


def test_messages_keep_their_speaker_and_type(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"scene_a": SCENE_A})
    (file,) = import_game(game, tools, tmp_path / "w").files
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


def test_source_raw_is_the_message_verbatim(tmp_path, tools):
    # no KAG masking: BGI text is plain, so `to_kag` would turn "[a]" into "[[a]" and lose the newline's meaning
    messages = [{"message": "「a[b]」%f;\\n"}, {"name": "リン", "message": "一行目\n二行目"}]
    (tools.known / "scene_a.json").write_text(json.dumps(messages, ensure_ascii=False), encoding="utf-8")
    game = bgi_game(tmp_path, tools, {"scene_a": SCENE_A})
    narration, dialogue = import_game(game, tools, tmp_path / "w").files[0].messages
    assert narration.source_raw == "「a[b]」%f;\\n"  # byte-identical, escapes included
    assert dialogue.source_raw == "一行目\n二行目"  # a real break survives (two exist in the test games)
    assert dialogue.speaker_raw == "リン" and dialogue.line_type == "dialogue"
    assert dialogue.source_hash == entry_hash("リン", "一行目\n二行目")


def test_the_sidecar_json_is_staged_beside_the_script(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"scene_a": SCENE_A, "scene_b": SCENE_B})
    work = tmp_path / "w"
    import_game(game, tools, work)
    stage = work / "source.new"
    assert (stage / "scene_a.bgi").read_bytes() == SCENE_A
    assert json.loads((stage / "scene_a.bgi.json").read_text(encoding="utf-8")) == SCENE_A_JSON
    assert (stage / "scene_b.bgi").is_file() and (stage / "scene_b.bgi.json").is_file()
    assert not (work / "source").exists()  # staged only, until promote_source


def test_unreadable_scripts_are_reported_and_the_rest_import(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"broken": BROKEN_SCRIPT, "scene_a": SCENE_A})
    result = import_game(game, tools, tmp_path / "w")
    assert [f.relative_path for f in result.files] == ["scene_a.bgi"]
    assert result.unreadable == ["broken"]
    assert not (tmp_path / "w/source.new/broken.bgi").exists()


def test_a_script_with_no_strings_is_not_unreadable_and_is_not_imported(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"flow": EMPTY_SCRIPT, "scene_a": SCENE_A})
    result = import_game(game, tools, tmp_path / "w")
    assert [f.relative_path for f in result.files] == ["scene_a.bgi"]
    assert result.unreadable == []


def test_an_archive_that_cannot_be_read_fails_the_import_naming_it(tmp_path, tools):
    # Reading nothing must fail: apply_import treats a file missing from the result as gone, so a "successful"
    # empty import would orphan every line the project already has.
    game = bgi_game(tmp_path, tools, {"scene_a": SCENE_A})
    tools.plan.write_text(json.dumps({"data01000.arc": "unknown"}))
    with pytest.raises(ImportFailed, match="data01000.arc"):
        import_game(game, tools, tmp_path / "w")


def test_a_game_whose_scripts_are_all_unreadable_fails_the_import_naming_them(tmp_path, tools):
    game = bgi_game(tmp_path, tools, {"broken": BROKEN_SCRIPT})
    with pytest.raises(ImportFailed, match="broken"):
        import_game(game, tools, tmp_path / "w")


def test_an_import_that_reads_nothing_does_not_orphan_existing_lines(tmp_path, tools):
    # the consequence the failure exists to prevent: an empty result orphans everything (see apply_import)
    from app.db.models import Line
    from app.engines.bgi.adapter import BgiAdapter
    from app.importer import apply_import

    game = bgi_game(tmp_path, tools, {"broken": BROKEN_SCRIPT})
    tools.plan.write_text(json.dumps({"data01000.arc": {"broken": list(BROKEN_SCRIPT)}}))
    ctx = create_project(tools.settings, title="t", game_path=game, extracted_dir=None, game_exe=None)
    with pytest.raises(ImportFailed):
        BgiAdapter(tools.settings, run=tools.run).import_scripts(
            game, None, ctx.dir, {}, frozenset(), None, True
        )
    with ctx.Session() as db:
        assert db.query(Line).count() == 0  # nothing was orphaned because nothing was imported
    assert not (ctx.dir / "source").exists() or not any((ctx.dir / "source").iterdir())


def test_a_game_with_no_script_archives_fails_the_import(tmp_path, tools):
    # an import that found nothing must not report success with zero lines, as Kirikiri's does
    game = tmp_path / "game"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    with pytest.raises(ImportFailed, match="no story scripts found"):
        import_game(game, tools, tmp_path / "w")


def test_a_reimport_keeps_translations(tmp_path, tools):
    # Review Focus 4: a second import after lines are translated must not lose them
    game = bgi_game(tmp_path, tools, {"scene_a": SCENE_A})
    ctx = create_project(load_settings(), title="bgi", game_path=game, extracted_dir=None, game_exe="game.exe")
    adapter = BgiAdapter(tools.settings, tools.run)
    with ctx.Session() as db:
        apply_import(db, adapter.import_scripts(game, None, ctx.dir, {}, frozenset(), None))
        db.commit()
    promote_source(ctx.dir)
    with ctx.Session() as db:
        line = db.query(Line).order_by(Line.ordinal).first()
        line.translation, line.status = "Hello", "drafted"
        db.commit()
        line_id = line.id
    with ctx.Session() as db:
        summary = apply_import(db, adapter.import_scripts(game, None, ctx.dir, {}, frozenset(), None))
        db.commit()
        assert db.get(Line, line_id).translation == "Hello"
        assert db.query(Line).count() == 35
    assert (summary.kept, summary.new, summary.orphaned) == (35, 0, 0)


def test_import_failure_leaves_source_untouched(tmp_path, tools, monkeypatch):
    # a failure partway through staging leaves neither a half-written source.new nor a changed source/
    game = bgi_game(tmp_path, tools, {"scene_a": SCENE_A, "scene_b": SCENE_B})
    work = tmp_path / "w"
    (work / "source").mkdir(parents=True)
    (work / "source/keep.txt").write_text("kept", encoding="utf-8")
    real, calls = bgi_adapter._messages, []

    def boom(entries):
        calls.append(entries)
        if len(calls) == 2:
            raise OSError("disk full")
        return real(entries)

    monkeypatch.setattr(bgi_adapter, "_messages", boom)
    with pytest.raises(OSError, match="disk full"):
        import_game(game, tools, work)
    assert (work / "source/keep.txt").read_text(encoding="utf-8") == "kept"
    assert not (work / "source.new").exists()


def test_entries_whose_names_collide_fail_the_import(tmp_path, tools):
    # two entries differing only in case land on one file on a Windows disk, so one would silently replace the other
    game = bgi_game(tmp_path, tools, {"scene": SCENE_A, "SCENE": SCENE_B})
    with pytest.raises(ImportFailed, match="duplicate script name"):
        import_game(game, tools, tmp_path / "w")


def test_a_real_import_then_export_round_trip_does_not_raise_stale(tmp_path, tools):
    # the hash the import stores must be the hash the export recomputes from the sidecar, or every build fails
    from app.engines.base import ExportMessage
    from app.engines.bgi.adapter import BgiAdapter as Adapter

    game = bgi_game(tmp_path, tools, {"scene_a": SCENE_A})
    work = tmp_path / "w"
    result = Adapter(tools.settings, tools.run).import_scripts(game, None, work, {}, frozenset(), None)
    promote_source(work)
    (file,) = result.files
    # export every message unchanged: the stale check is what would fail if the two hashes disagreed
    messages = [ExportMessage(m.ordinal, m.source_hash, m.speaker_raw, m.source_raw) for m in file.messages]

    def insertlocal(settings, name, args, cwd=None):
        import subprocess as sp

        scn_dir, json_dir, out_dir = Path(args[1]), Path(args[2]), Path(args[3])
        for scn in scn_dir.glob("*.bgi"):
            (out_dir / scn.name).write_bytes((json_dir / f"{scn.stem}.json").read_bytes())
        return sp.CompletedProcess(args, 0, "", "")

    from app.engines.kirikiri import scn as scn_module

    original = scn_module.run_tool
    scn_module.run_tool = insertlocal
    try:
        written = Adapter(tools.settings, tools.run).export_scripts(work, {}, {"scene_a.bgi": messages}, tmp_path / "o")
    finally:
        scn_module.run_tool = original
    assert [p.name for p in written] == ["scene_a.bgi"]
    exported = json.loads((tmp_path / "o" / "scene_a.bgi").read_text(encoding="utf-8"))
    assert [e["message"] for e in exported] == [e["message"] for e in SCENE_A_JSON]
