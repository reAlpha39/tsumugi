from app.db.models import Line, ScriptFile
from app.importer import ORPHANED


def test_files_report_status_counts_and_triage_per_file(client, project_slug, db_for):
    with db_for(project_slug) as db:
        lines = db.query(Line).order_by(Line.id).all()
        for line, status in zip(lines, ["accepted"] * 3 + ["drafted"] * 2 + ["untranslated"] * 2):
            line.status = status
        lines[3].flags = [{"stage": "review", "note": "Check this"}]
        db.commit()
    item = client.get(f"/api/projects/{project_slug}/files").json()[0]
    assert item["lines"] == 7
    assert item["by_status"] == {"accepted": 3, "drafted": 2, "untranslated": 2}
    assert item["triage"] == 1


def test_a_file_whose_lines_are_all_orphaned_is_listed_with_zeros(client, project_slug, db_for):
    with db_for(project_slug) as db:
        script = ScriptFile(relative_path="scenario/second.ks", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=0, line_type="narration", source_raw="lost",
                    source_hash="h", status=ORPHANED, translation="Lost translation"))
        db.commit()
    item = client.get(f"/api/projects/{project_slug}/files").json()[1]
    assert item["lines"] == 0 and item["by_status"] == {} and item["triage"] == 1
