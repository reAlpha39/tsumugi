"""`build_state`: whether the patch on disk still holds what the export would take now."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.build_policy import POLICY_FILE, invalidate_build_policy, project_policy, write_build_policy
from app.core.config import load_settings
from app.db.models import Character, GlossaryEntry, Revision, ScriptFile
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.patch_state import build_state, install_state, patch_facts, ships
from app.patching import collect_exports, export_digest

T = datetime(2026, 1, 1, tzinfo=UTC)


def _translated(db, line):
    db.add(Character(name_jp="凛", aliases=["リン"], given_en="Rin"))
    db.flush()
    line.character_id = db.query(Character).one().id
    line.translation, line.status = "Wait.", "drafted"
    db.flush()


def _built(db, project, tmp_path, **record) -> Path:
    """A patch file whose record matches the project as it is now."""
    patch = tmp_path / "build" / "patch.xp3"
    patch.parent.mkdir(exist_ok=True)
    patch.write_bytes(b"x")
    project.patch_built_at = T
    db.flush()
    mapping, context = project_policy(project)
    write_build_policy(patch.parent, engine=project.engine, mapping=mapping, masking_context=context, built_at=T,
                       **({"errors_left_out": 0, "font_lowered": 0, "export_digest": export_digest(db, project)} | record))
    return patch


STALE = {
    "edit": lambda db, project, line: setattr(line, "translation", "Hold on."),
    "qc error": lambda db, project, line: setattr(line, "qc_status", "error"),
    "renamed character": lambda db, project, line: setattr(db.query(Character).one(), "given_en", "Lynn"),
    "box width": lambda db, project, line: setattr(project, "chars_per_line", 40),
    "box height": lambda db, project, line: setattr(project, "lines_per_box", project.lines_per_box + 1),
    "parser setting": lambda db, project, line: setattr(
        project, "parser_config", {**project.parser_config, "bgi_default_font_size": 30}),
    "font size": lambda db, project, line: setattr(line, "font_size", 45),
    "changed source": lambda db, project, line: setattr(db.get(ScriptFile, line.file_id), "source_sha256", "other"),
}


@pytest.mark.parametrize("change", STALE.values(), ids=STALE.keys())
def test_what_the_export_takes_makes_the_build_stale(change, db, project, imported_lines, tmp_path):
    line = imported_lines[0]
    _translated(db, line)
    patch = _built(db, project, tmp_path)
    assert build_state(db, patch) == "current"
    change(db, project, line)
    db.flush()
    assert build_state(db, patch) == "stale"


def test_what_the_export_does_not_take_leaves_the_build_current(db, project, imported_lines, tmp_path):
    line = imported_lines[0]
    _translated(db, line)
    patch = _built(db, project, tmp_path)
    line.status = "accepted"
    db.flush()
    assert build_state(db, patch) == "current"
    db.add(Revision(line_id=line.id, stage="review", author="a", text=line.translation,
                    created_at=T + timedelta(seconds=1)))
    db.flush()
    assert build_state(db, patch) == "current"
    db.add(GlossaryEntry(source_term="少女", target_term="Girl"))
    db.flush()
    assert build_state(db, patch) == "current"


def test_a_glossary_term_makes_an_artemis_build_stale(db, project, imported_lines, tmp_path):
    project.engine = "artemis"
    _translated(db, imported_lines[0])
    patch = _built(db, project, tmp_path)
    assert build_state(db, patch) == "current"
    db.add(GlossaryEntry(source_term="少女", target_term="Girl"))
    db.flush()
    assert build_state(db, patch) == "stale"


def test_a_record_without_a_digest_follows_the_revisions(db, project, imported_lines, tmp_path):
    line = imported_lines[0]
    _translated(db, line)
    patch = _built(db, project, tmp_path, export_digest=None)
    assert build_state(db, patch) == "current"
    db.add(Revision(line_id=line.id, stage="human", author="o", text="x", created_at=T + timedelta(seconds=1)))
    db.flush()
    assert build_state(db, patch) == "stale"


def test_no_patch_file_is_not_built(db, project, imported_lines, tmp_path):
    _translated(db, imported_lines[0])
    patch = _built(db, project, tmp_path)
    patch.unlink()
    assert build_state(db, patch) == "not_built"


def test_a_broken_record_is_stale(db, project, imported_lines, tmp_path):
    _translated(db, imported_lines[0])
    patch = _built(db, project, tmp_path)
    (patch.parent / POLICY_FILE).write_text("{", encoding="utf-8")
    assert build_state(db, patch) == "stale"


def test_an_unfinished_build_is_not_built(db, project, tmp_path):
    scripts = tmp_path / "build" / "scripts"
    scripts.mkdir(parents=True)
    invalidate_build_policy(scripts.parent)
    assert build_state(db, scripts) == "not_built"


def test_a_new_project_is_not_built(db, tmp_path):
    assert build_state(db, tmp_path / "build" / "patch.xp3") == "not_built"


def _mixed(db, lines):
    """accepted, accepted with a QC error, drafted with one, Triage, reviewed, approved, drafted with no text."""
    states = [("accepted", "clean", []), ("accepted", "error", []), ("drafted", "error", []), ("drafted", "clean", ["x"]),
              ("reviewed", "clean", []), ("approved", "clean", []), ("drafted", "clean", [])]
    for n, (line, (status, qc, flags)) in enumerate(zip(lines, states, strict=True)):
        line.status, line.qc_status, line.flags = status, qc, flags
        line.translation = None if n == 6 else f"Line {n}."
    db.flush()


def test_every_live_line_ships_once(db, imported_lines):
    _mixed(db, imported_lines)
    expected = {"accepted": 1, "approved": 1, "edited": 1, "triage": 1, "drafted": 0, "errors": 2, "untranslated": 1,
                "english": 4}
    assert ships(db) == expected
    imported_lines[0].status = "orphaned"
    db.flush()
    assert ships(db) == expected | {"accepted": 0, "english": 3}


def test_english_is_what_the_export_takes(db, project, imported_lines):
    _mixed(db, imported_lines)
    exported = collect_exports(db, project, KirikiriAdapter(load_settings()))
    assert ships(db)["english"] == sum(len(messages) for messages in exported.values())


@pytest.mark.parametrize("name, installed_at, built_at, state", [
    (None, None, T, "none"),
    ("patch.xp3", T, T, "installed"),
    ("patch.xp3", T, T + timedelta(days=1), "older"),
    ("patch.xp3", None, T, "installed"),
])
def test_install_states(project, name, installed_at, built_at, state):
    project.installed_patch_name, project.installed_built_at, project.patch_built_at = name, installed_at, built_at
    assert install_state(project) == state


def _facts(db, tmp_path) -> dict:
    db.flush()
    return patch_facts(db, tmp_path / "build", load_settings())


@pytest.mark.parametrize("name, files, shown", [
    ("patch2.xp3", {}, "patch2.xp3"),
    ("12 files", {"a.bgi": "x"}, "12 files"),
    ("krkrpatch", {"patch.xp3": "x"}, "patch.xp3 (KrkrPatch)"),
    ("advhd", {"Rio2.arc": "x", "Rio1.arc": "x", "Rio1.arc.tsumugi-orig": "x"}, "Rio1.arc, Rio2.arc"),
])
def test_the_installed_name(db, project, tmp_path, name, files, shown):
    project.installed_patch_name, project.installed_files = name, files
    assert _facts(db, tmp_path)["install"]["name"] == shown


def test_only_a_dll_is_removable(db, project, tmp_path):
    assert _facts(db, tmp_path)["install"]["removable"] is False
    project.installed_dll = True
    install = _facts(db, tmp_path)["install"]
    assert (install["state"], install["name"], install["removable"]) == ("none", None, True)


def _revise(db, line, text):
    db.add(Revision(line_id=line.id, stage="human", author="o", text=text, created_at=T + timedelta(seconds=1)))


def test_changed_lines_counts_each_live_line_once(db, project, imported_lines, tmp_path):
    first, second, orphan, untouched = imported_lines[:4]
    _translated(db, first)
    _built(db, project, tmp_path)
    first.translation = "Hold on."
    orphan.status = "orphaned"
    for line in (first, first, second, orphan):
        _revise(db, line, "x")
    db.add(Revision(line_id=untouched.id, stage="human", author="o", text="x", created_at=T - timedelta(seconds=1)))
    build = _facts(db, tmp_path)["build"]
    assert (build["state"], build["changed_lines"]) == ("stale", 2)


def test_a_current_build_counts_no_changed_lines(db, project, imported_lines, tmp_path):
    line = imported_lines[0]
    _translated(db, line)
    patch = _built(db, project, tmp_path, errors_left_out=2, font_lowered=3)
    _revise(db, line, line.translation)
    assert _facts(db, tmp_path)["build"] == {
        "state": "current", "installable": True, "built_at": T.isoformat(), "changed_lines": 0,
        "file": str(patch), "errors_left_out": 2, "font_lowered": 3}


def test_a_missing_patch_has_no_facts(db, project, imported_lines, tmp_path):
    _translated(db, imported_lines[0])
    patch = _built(db, project, tmp_path)
    patch.unlink()  # what a failed build leaves: no patch and a record that still says building
    invalidate_build_policy(patch.parent)
    assert _facts(db, tmp_path)["build"] == {
        "state": "not_built", "installable": False, "built_at": None, "changed_lines": 0,
        "file": None, "errors_left_out": None, "font_lowered": None}


def test_a_patch_built_under_other_macro_settings_is_not_installable(db, project, imported_lines, tmp_path):
    _translated(db, imported_lines[0])
    patch = _built(db, project, tmp_path)
    write_build_policy(patch.parent, engine=project.engine, mapping={"[me]": "I"}, masking_context=(), built_at=T,
                       errors_left_out=0, font_lowered=0)
    build = _facts(db, tmp_path)["build"]
    assert patch.exists() and (build["state"], build["installable"]) == ("stale", False)


@pytest.mark.parametrize(("engine", "name", "counts"), [
    ("catsystem2", "catsystem2-meta.json", True), ("nscripter2", "nscripter2-import.json", True),
    ("catsystem2", "nscripter2-import.json", False), ("nscripter2", "catsystem2-meta.json", False),
    ("kirikiri", "catsystem2-meta.json", False), ("bgi", "nscripter2-import.json", False),
    ("tyranoscript", "tyranoscript-import.json", True), ("nscripter2", "tyranoscript-import.json", False),
])
def test_a_build_follows_only_its_engines_import_record(engine, name, counts, db, project, imported_lines):
    project.engine = engine
    _translated(db, imported_lines[0])
    before = export_digest(db, project)
    record = Path(db.get_bind().url.database).parent / "source" / name
    record.parent.mkdir(exist_ok=True)
    record.write_text('{"archives": []}', encoding="utf-8")
    assert (export_digest(db, project) != before) is counts
