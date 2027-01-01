import os
from pathlib import Path
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event

from app.db.models import Character, Proposal, Revision, ScriptFile, SpotCheckItem, SpotCheckSample
from app.importer import ORPHANED
from app.overview import file_rows, last_run, progress_segments, waiting
from app.patch_state import ships
from app.reference_counts import reference_waiting

T = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def _kinds(db, tmp_path, name="p.zip"):
    return {item["kind"]: item for item in waiting(db, tmp_path / name)}


def test_segments_add_up_to_total_with_orphans_triage_and_failures(db, imported_lines, make_job):
    ls = imported_lines
    states = [("accepted", "a"), ("approved", "b"), ("reviewed", "c"), ("drafted", "d"), ("drafted", "e")]
    for line, (status, text) in zip(ls, states):
        line.status, line.translation = status, text
    ls[3].qc_status = "error"  # drafted, in triage
    ls[5].status, ls[5].translation = ORPHANED, "old"  # left out of every count
    job = make_job(stage="draft", options={"pipeline": True})
    job.log = [{"line_ids": [ls[6].id], "error": "boom"}]  # untranslated, failed: triage
    db.flush()
    s = progress_segments(db)
    assert s["total"] == 7 - 1
    assert (s["accepted"], s["approved"], s["edited"]) == (1, 1, 1)
    assert (s["triage"], s["drafted"], s["untranslated"]) == (2, 1, 0)
    assert s["accepted"] + s["approved"] + s["edited"] + s["triage"] + s["drafted"] + s["untranslated"] == s["total"]
    assert s["done"] == s["accepted"] + s["approved"] + s["edited"]


def test_a_line_in_triage_is_counted_only_there(db, imported_lines):
    flagged, accepted = imported_lines[0], imported_lines[1]
    flagged.status, flagged.translation, flagged.flags = "drafted", "a", [{"stage": "review"}]
    accepted.status, accepted.translation, accepted.flags = "accepted", "b", [{"stage": "review"}]  # triage ignores accepted lines
    db.flush()
    s = progress_segments(db)
    assert (s["triage"], s["drafted"], s["accepted"], s["done"], s["untranslated"]) == (1, 0, 1, 1, 5)
    assert s["total"] == 7


@pytest.mark.parametrize("count", [progress_segments, file_rows, ships])
def test_a_count_asks_the_triage_rule_once_per_line(count, db, imported_lines):
    """Asked again for every status, it made each of these queries ten times slower on SQLite 3.50."""
    asked = []

    def note(_conn, _cursor, sql, *_rest):
        asked.append(sql.count("json_array_length"))

    event.listen(db.get_bind(), "before_cursor_execute", note)
    try:
        count(db)
    finally:
        event.remove(db.get_bind(), "before_cursor_execute", note)
    assert sum(asked) == 1


def test_a_line_of_no_known_status_still_counts_in_the_totals(db, imported_lines):
    line = imported_lines[0]
    before = progress_segments(db)
    line.status = "other"
    db.flush()
    after = progress_segments(db)
    assert after == before | {"untranslated": before["untranslated"] - 1}
    row = next(r for r in file_rows(db) if r["id"] == line.file_id)
    assert (row["lines"], row["done"], row["triage"]) == (len([x for x in imported_lines if x.file_id == line.file_id]), 0, 0)


def test_a_translation_only_on_an_orphaned_line_has_no_patch_item(db, imported_lines, tmp_path):
    imported_lines[0].status, imported_lines[0].translation = ORPHANED, "old"
    db.flush()
    assert "patch" not in _kinds(db, tmp_path)


def test_waiting_triage_counts_orphans_as_the_triage_page_does(db, imported_lines, tmp_path):
    imported_lines[0].status, imported_lines[0].translation, imported_lines[0].qc_status = "drafted", "x", "error"
    imported_lines[1].status, imported_lines[1].translation = ORPHANED, "old"  # listed in Triage until discarded
    db.flush()
    assert _kinds(db, tmp_path)["triage"]["count"] == 2
    assert progress_segments(db)["triage"] == 1  # Progress still leaves orphans out


def test_an_empty_project_is_all_zero(db, project):
    assert set(progress_segments(db).values()) == {0}
    assert file_rows(db) == []
    assert last_run(db) is None
    assert waiting(db, Path("none")) == []


def test_the_figures_of_a_script_add_up(db, imported_lines):
    ls = imported_lines
    states = [("accepted", "a"), ("approved", "b"), ("reviewed", "c"), ("drafted", "d"), ("drafted", "e")]
    for line, (status, text) in zip(ls, states):
        line.status, line.translation = status, text
    ls[3].qc_status = "error"  # drafted and in triage: counts in triage only
    ls[5].status, ls[5].translation = ORPHANED, "old"  # left out
    db.flush()
    [row] = file_rows(db)
    assert (row["lines"], row["done"], row["drafted"], row["triage"]) == (6, 3, 1, 1)  # and one untranslated


def test_waiting_reference_is_the_sidebars_number(db, imported_lines, tmp_path):
    db.add(Proposal(kind="glossary", key="k", status="pending"))
    db.flush()
    # the fixture's two speakers have no character: they wait on Reference and are no proposals
    assert _kinds(db, tmp_path)["reference"]["count"] == sum(reference_waiting(db).values()) == 3


def test_waiting_lists_only_what_has_something_waiting(db, imported_lines, tmp_path):
    # the fixture's speakers need a character, or they wait on Reference by themselves
    tags = {line.speaker_raw.strip() for line in imported_lines if line.speaker_raw}
    db.add_all([Character(name_jp=tag) for tag in tags])
    db.flush()
    assert waiting(db, tmp_path / "p.zip") == []
    imported_lines[0].status, imported_lines[0].translation, imported_lines[0].qc_status = "drafted", "x", "error"
    imported_lines[1].status, imported_lines[1].translation = "accepted", "y"
    db.add(Proposal(kind="glossary", key="k", status="pending"))
    sample = SpotCheckSample()
    db.add(sample)
    db.flush()
    db.add(SpotCheckItem(sample_id=sample.id, line_id=imported_lines[1].id))
    db.flush()
    got = waiting(db, tmp_path / "p.zip")
    assert [(w["kind"], w["count"], w["reason"]) for w in got] == [
        ("triage", 1, None), ("reference", 1, None), ("spot_check", 1, None), ("patch", None, "not_built"),
    ]


def test_waiting_patch_states(db, imported_lines, project, tmp_path):
    patch = tmp_path / "p.zip"
    assert "patch" not in _kinds(db, tmp_path)  # no translation
    line = imported_lines[0]
    line.translation, line.status = "x", "drafted"
    db.flush()
    assert _kinds(db, tmp_path)["patch"]["reason"] == "not_built"
    patch.write_bytes(b"z")
    project.patch_built_at = T
    os.utime(patch, ((T + timedelta(seconds=10)).timestamp(),) * 2)
    assert "patch" not in _kinds(db, tmp_path)
    line.status = "accepted"  # a status change is not a translation change
    line.qc_status = "error"
    db.flush()
    assert "patch" not in _kinds(db, tmp_path)
    # made while the build ran: after T, before the file's mtime
    db.add(Revision(line_id=line.id, stage="human", author="o", text="x", created_at=T + timedelta(seconds=5)))
    db.flush()
    assert _kinds(db, tmp_path)["patch"]["reason"] == "stale"


def test_waiting_patch_mtime_fallback(db, imported_lines, project, tmp_path):
    patch = tmp_path / "p.zip"
    patch.write_bytes(b"z")
    os.utime(patch, (T.timestamp(),) * 2)
    imported_lines[0].translation = "x"
    db.add(Revision(line_id=imported_lines[0].id, stage="draft", author="a", text="x", created_at=T - timedelta(days=1)))
    db.flush()
    assert project.patch_built_at is None
    assert "patch" not in _kinds(db, tmp_path)
    db.add(Revision(line_id=imported_lines[0].id, stage="human", author="o", text="y", created_at=T + timedelta(days=1)))
    db.flush()
    assert _kinds(db, tmp_path)["patch"]["reason"] == "stale"


def test_last_run_is_the_latest_pipeline_job_with_its_tokens(db, make_job, make_job_ctx):
    make_job(stage="draft", options={"extract": True})  # not a pipeline run
    old = make_job(stage="draft", options={"pipeline": True})
    old.summary = {"files": {"a": 3, "b": 2}, "figures": {"tokens_in": 10, "tokens_out": 4}}
    db.flush()
    got = last_run(db)
    assert (got["id"], got["lines"], got["tokens_in"], got["tokens_out"]) == (old.id, 5, 10, 4)
    live = make_job(stage="draft", options={"pipeline": True}, status="running")
    db.flush()
    got = last_run(db)  # no stored figures, no events: the figures are None
    assert (got["id"], got["lines"], got["tokens_in"], got["status"]) == (live.id, 0, None, "running")


def test_last_run_reads_events_for_a_job_without_stored_figures(db, make_job):
    from app.translation.events import record
    job = make_job(stage="draft", options={"pipeline": True})
    record(db, job.id, "draft", "reply", "r", data={"tokens_in": 7, "tokens_out": 2})
    db.flush()
    got = last_run(db)
    assert (got["tokens_in"], got["tokens_out"]) == (7, 2)


def test_file_rows_are_in_path_order(db, imported_lines):
    a = ScriptFile(relative_path="a.ks", source_sha256="x")
    z = ScriptFile(relative_path="z.ks", source_sha256="x")
    db.add_all([a, z])
    db.flush()
    from app.db.models import Line
    db.add_all([
        Line(file_id=z.id, ordinal=0, line_type="narration", source_raw="x", source_hash="1", status="drafted",
             translation="t", qc_status="error"),
        Line(file_id=z.id, ordinal=1, line_type="narration", source_raw="x", source_hash="2", status="accepted",
             translation="t"),
        Line(file_id=z.id, ordinal=2, line_type="narration", source_raw="x", source_hash="3", status=ORPHANED,
             translation="t"),
    ])
    db.flush()
    rows = file_rows(db)
    assert [r["path"] for r in rows] == sorted(r["path"] for r in rows)  # triage does not move a file up
    assert {"a.ks"} <= {r["path"] for r in rows}  # a file with no lines still lists
    last = rows[-1]
    assert last["path"] == "z.ks"
    assert (last["lines"], last["done"], last["drafted"], last["triage"]) == (2, 1, 0, 1)
    assert set(last) == {"id", "path", "lines", "done", "drafted", "triage"}


def test_semantic_policy_without_sidecar_is_stale(db, imported_lines, project, tmp_path):
    patch = tmp_path / "p.zip"
    patch.write_bytes(b"old")
    imported_lines[0].translation = "translated"
    project.engine = "hibiki"
    project.parser_config = {"semantic_macros": {"私": "first_person"}}
    db.flush()
    assert _kinds(db, tmp_path)["patch"]["reason"] == "stale"


def test_the_patch_item_notices_a_renamed_character(db, imported_lines, project, tmp_path):
    from app.build_policy import project_policy, write_build_policy
    from app.patching import export_digest

    character = Character(name_jp="凛", given_en="Rin")
    db.add(character)
    db.flush()
    line = imported_lines[0]
    line.translation, line.status, line.character_id = "x", "drafted", character.id
    project.patch_built_at = T
    db.flush()
    (tmp_path / "p.zip").write_bytes(b"z")
    mapping, context = project_policy(project)
    write_build_policy(tmp_path, engine=project.engine, mapping=mapping, masking_context=context, built_at=T,
                       errors_left_out=0, font_lowered=0, export_digest=export_digest(db, project))
    assert "patch" not in _kinds(db, tmp_path)
    character.given_en = "Lynn"
    db.flush()
    assert _kinds(db, tmp_path)["patch"]["reason"] == "stale"
