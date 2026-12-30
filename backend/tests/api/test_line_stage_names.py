"""Read-through and Re-review save their answers as Review's and Escalate's. A page names the stage that ran."""

from app.db.models import AiResponse, Job, Line, Revision


def _items(client, slug, file_id=None):
    return client.get(f"/api/projects/{slug}/lines", params={"file_id": file_id} if file_id else {}).json()["items"]


def _answer(db, line_id, *, key, saved="review", action="rewrote", note="He, not she.", text="He left."):
    """One answer of the run stage `key`, as `_save_review` and `_save_escalate` store it."""
    after = db.query(AiResponse).count()
    job = Job(stage="pipeline", summary={"stage_starts": {key: after}})
    db.add(job)
    db.flush()
    revision = Revision(line_id=line_id, stage=saved, author="t", text=text, job_id=job.id) if action == "rewrote" else None
    if revision:
        db.add(revision)
        db.flush()
    db.add(AiResponse(line_id=line_id, job_id=job.id, stage=saved, author="t", action=action, note=note,
                      revision_id=revision.id if revision else None))
    db.commit()


def test_scripts_names_the_stage_that_last_wrote_the_line(client, project_slug, db_for):
    first, second, third = _items(client, project_slug)[:3]
    with db_for(project_slug) as db:
        _answer(db, first["id"], key="route_review")
        _answer(db, second["id"], key="route_review", saved="escalate")
        _answer(db, third["id"], key="review")
    stages = {item["id"]: item["last_stage"] for item in _items(client, project_slug)}
    assert [stages[item["id"]] for item in (first, second, third)] == ["route_review", "route_review", "review"]


def test_a_kept_line_still_names_the_stage_that_wrote_it(client, project_slug, db_for):
    item = _items(client, project_slug)[0]
    with db_for(project_slug) as db:
        db.add(Revision(line_id=item["id"], stage="fluency", author="t", text="x"))
        _answer(db, item["id"], key="route_review", action="kept")
    assert _items(client, project_slug, item["file_id"])[0]["last_stage"] == "fluency"


def test_history_names_the_stage_that_ran(client, project_slug, db_for):
    item = _items(client, project_slug)[0]
    with db_for(project_slug) as db:
        _answer(db, item["id"], key="review", action="kept")
        _answer(db, item["id"], key="route_review")
        _answer(db, item["id"], key="route_review", saved="escalate", action="kept")
        _answer(db, item["id"], key="rereview", action="kept")
    history = client.get(f"/api/projects/{project_slug}/lines/{item['id']}/history").json()["entries"]
    assert [entry["stage"] for entry in history][:4] == ["rereview", "route_review", "route_review", "review"]


def test_a_flag_names_the_stage_that_raised_it(client, project_slug, db_for):
    item = _items(client, project_slug)[0]
    saved = [{"stage": "review", "author": "t", "note": note} for note in ("Who is he?", "Which door?")]
    with db_for(project_slug) as db:
        _answer(db, item["id"], key="review", action="flagged", note="Who is he?")
        _answer(db, item["id"], key="route_review", action="flagged", note="Which door?")
        db.get(Line, item["id"]).flags = [*saved, {"stage": "fluency", "author": "t", "note": "Which door?"}]
        db.commit()
    flags = _items(client, project_slug, item["file_id"])[0]["flags"]
    assert [flag["stage"] for flag in flags] == ["review", "route_review", "fluency"]
    with db_for(project_slug) as db:  # only what is shown changes
        assert db.get(Line, item["id"]).flags[:2] == saved
