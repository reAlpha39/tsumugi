from app.db.models import Job, Line, Project


def test_preview_and_apply_routes(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 10
        project.lines_per_box = 1
        line = [l for l in db.query(Line).order_by(Line.ordinal) if "@voice" not in l.source_raw and "ruby" not in l.source_raw][0]
        line.status = "accepted"
        line.translation = "Long overflowing translation text"
        line_id = line.id
        db.commit()

    # Preview
    res_prev = client.post(f"/api/projects/{project_slug}/qc/recheck/preview")
    assert res_prev.status_code == 200
    prev_data = res_prev.json()
    assert prev_data["checked"] == 1
    assert prev_data["would_send_back"] == 1
    assert prev_data["by_reason"] == {"Too long for box": 1}
    assert len(prev_data["samples"]) == 1
    assert prev_data["samples"][0]["line_id"] == line_id
    assert prev_data["samples"][0]["label"] == "Too long for box"

    # Line is still accepted in DB
    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.status == "accepted"

    # Apply
    res_apply = client.post(f"/api/projects/{project_slug}/qc/recheck")
    assert res_apply.status_code == 200
    apply_data = res_apply.json()
    assert apply_data == {
        "checked": 1,
        "sent_back": 1,
        "by_reason": {"Too long for box": 1},
    }

    # Line is now drafted in DB, and project has last_qc_recheck
    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.status == "drafted"
        p = db.query(Project).one()
        assert p.last_qc_recheck is not None
        assert p.last_qc_recheck["cause"] == "Re-check QC"
        assert p.last_qc_recheck["checked"] == 1
        assert p.last_qc_recheck["sent_back"] == 1
        assert p.last_qc_recheck["by_reason"] == {"Too long for box": 1}


def test_both_routes_409_during_a_run(client, project_slug, db_for):
    with db_for(project_slug) as db:
        job = Job(
            stage="draft",
            options={"pipeline": True},
            status="running",
        )
        db.add(job)
        db.commit()
        job_id = job.id

    res_prev = client.post(f"/api/projects/{project_slug}/qc/recheck/preview")
    assert res_prev.status_code == 409
    assert res_prev.json()["detail"] == "a run is in progress; wait for it to finish"

    res_apply = client.post(f"/api/projects/{project_slug}/qc/recheck")
    assert res_apply.status_code == 409
    assert res_apply.json()["detail"] == "a run is in progress; wait for it to finish"

    # Same when paused
    with db_for(project_slug) as db:
        job = db.get(Job, job_id)
        job.status = "paused"
        db.commit()

    res_prev_paused = client.post(f"/api/projects/{project_slug}/qc/recheck/preview")
    assert res_prev_paused.status_code == 409

    res_apply_paused = client.post(f"/api/projects/{project_slug}/qc/recheck")
    assert res_apply_paused.status_code == 409

    # 200 when completed
    with db_for(project_slug) as db:
        job = db.get(Job, job_id)
        job.status = "done"
        db.commit()

    res_prev_done = client.post(f"/api/projects/{project_slug}/qc/recheck/preview")
    assert res_prev_done.status_code == 200


def test_project_exposes_the_record(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 10
        project.lines_per_box = 1
        line = db.query(Line).first()
        line.status = "accepted"
        line.translation = "Long overflowing translation text"
        db.commit()

    res_before = client.get(f"/api/projects/{project_slug}")
    assert res_before.status_code == 200
    assert res_before.json().get("last_qc_recheck") is None

    res_apply = client.post(f"/api/projects/{project_slug}/qc/recheck")
    assert res_apply.status_code == 200

    res_after = client.get(f"/api/projects/{project_slug}")
    assert res_after.status_code == 200
    rec = res_after.json()["last_qc_recheck"]
    assert rec is not None
    assert rec["cause"] == "Re-check QC"
    assert rec["sent_back"] == 1


def test_apply_reports_its_own_counts(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 10
        project.lines_per_box = 1
        lines = [l for l in db.query(Line).order_by(Line.ordinal) if "@voice" not in l.source_raw and "ruby" not in l.source_raw]
        lines[0].status = "accepted"
        lines[0].translation = "First overflowing line"
        db.commit()

    # Preview sees 1
    res_prev = client.post(f"/api/projects/{project_slug}/qc/recheck/preview")
    assert res_prev.status_code == 200
    assert res_prev.json()["would_send_back"] == 1

    # Now add translation to second line before applying
    with db_for(project_slug) as db:
        lines = [l for l in db.query(Line).order_by(Line.ordinal) if "@voice" not in l.source_raw and "ruby" not in l.source_raw]
        lines[1].status = "accepted"
        lines[1].translation = "Second overflowing line"
        db.commit()

    # Apply reports 2
    res_apply = client.post(f"/api/projects/{project_slug}/qc/recheck")
    assert res_apply.status_code == 200
    data = res_apply.json()
    assert data["checked"] == 2
    assert data["sent_back"] == 2
    assert data["by_reason"] == {"Too long for box": 2}
