import pytest

from app.db.models import Line, Revision, ScriptFile


@pytest.fixture
def counted_lines(project_slug, db_for):
    with db_for(project_slug) as db:
        first = ScriptFile(relative_path="counts/first.ks", source_sha256="x")
        second = ScriptFile(relative_path="counts/second.ks", source_sha256="x")
        db.add_all([first, second])
        db.flush()
        lines = [
            Line(file_id=first.id, ordinal=0, line_type="narration", source_raw="Match one", source_hash="a", status="accepted", qc_status="clean"),
            Line(file_id=first.id, ordinal=1, line_type="narration", source_raw="Match two", source_hash="b", status="drafted", qc_status="warning"),
            Line(file_id=first.id, ordinal=2, line_type="narration", source_raw="Match three", source_hash="c", status="accepted", qc_status="error"),
            Line(file_id=first.id, ordinal=3, line_type="narration", source_raw="Match orphan", source_hash="d", status="orphaned", qc_status="error"),
            Line(file_id=second.id, ordinal=0, line_type="narration", source_raw="別の行 Match", source_hash="e", status="reviewed", qc_status="clean"),
        ]
        db.add_all(lines)
        db.flush()
        for line, stage in ((lines[0], "draft"), (lines[0], "review"), (lines[1], "fluency"),
                            (lines[1], "human"), (lines[3], "autofix"), (lines[4], "escalate")):
            db.add(Revision(line_id=line.id, stage=stage, author="test", text="x"))
        db.commit()
        return first.id, second.id, [line.id for line in lines]


def test_counts_for_one_file(client, project_slug, counted_lines):
    first, _, _ = counted_lines
    body = client.get(f"/api/projects/{project_slug}/lines/counts", params={"file_id": first}).json()
    assert body == {"total": 3, "status": {"accepted": 2, "drafted": 1, "orphaned": 1},
                    "qc": {"clean": 1, "warning": 1, "error": 1}, "agent": 1, "files": {}}


def test_search_counts_and_combined_file_scope(client, project_slug, counted_lines):
    first, second, _ = counted_lines
    url = f"/api/projects/{project_slug}/lines/counts"
    body = client.get(url, params={"q": "match"}).json()
    assert body["total"] == 4
    assert body["files"] == {str(first): 3, str(second): 1}
    assert body["agent"] == 2
    body = client.get(url, params={"q": "別の行", "file_id": second}).json()
    assert body == {"total": 1, "status": {"reviewed": 1, "orphaned": 0},
                    "qc": {"clean": 1, "warning": 0, "error": 0}, "agent": 1, "files": {str(second): 1}}
    assert client.get(url, params={"q": "別の行", "file_id": first}).json()["total"] == 0


def test_agent_count_matches_window_and_excludes_lines_without_revisions(client, project_slug, counted_lines):
    first, _, _ = counted_lines
    base = f"/api/projects/{project_slug}/lines"
    params = {"file_id": first, "q": "Match"}
    counts = client.get(base + "/counts", params=params).json()
    assert counts["agent"] == 1
    assert client.get(base, params={**params, "agent": "true"}).json()["total"] == 1


def test_orphan_id_counts_agree_with_windows(client, project_slug, counted_lines):
    first, _, ids = counted_lines
    base = f"/api/projects/{project_slug}/lines"
    params = {"file_id": first, "q": f"#{ids[3]}"}
    body = client.get(base + "/counts", params=params).json()
    assert body == {"total": 0, "status": {"orphaned": 1},
                    "qc": {"clean": 0, "warning": 0, "error": 0}, "agent": 0, "files": {}}
    assert client.get(base, params=params).json()["total"] == 0
    assert client.get(base, params={**params, "status": "orphaned"}).json()["total"] == 1
