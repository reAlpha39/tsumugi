"""`build_state`: whether the patch on disk still holds what the export would take now."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.build_policy import POLICY_FILE, invalidate_build_policy, project_policy, write_build_policy
from app.db.models import Character, GlossaryEntry, Revision, ScriptFile
from app.patch_state import build_state
from app.patching import export_digest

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
