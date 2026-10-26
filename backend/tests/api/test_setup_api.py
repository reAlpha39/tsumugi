from app.db.models import Job, Line, Proposal
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_glossary_entry, seed, seed_character, seed_style_guide


def test_prepare_starts_a_job_and_a_second_start_is_refused(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)   # the job stays queued
    first = client.post(f"/api/projects/{project_slug}/prepare")
    assert first.status_code == 201
    second = client.post(f"/api/projects/{project_slug}/prepare")
    assert second.status_code == 409 and second.json()["detail"] == "a run is already active"


def start_prepare_options(client, slug, db_for, monkeypatch, **post):
    """Starts a prepare job that stays queued and returns the options it was created with."""
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)   # the job stays queued
    res = client.post(f"/api/projects/{slug}/prepare", **post)
    assert res.status_code == 201
    with db_for(slug) as db:
        return db.get(Job, res.json()["id"]).options


def test_prepare_stores_include_declined_in_the_job_options(client, project_slug, db_for, monkeypatch):
    options = start_prepare_options(client, project_slug, db_for, monkeypatch, json={"include_declined": True})
    assert options == {"prepare": True, "include_declined": True}


def test_prepare_without_a_body_stores_include_declined_false(client, project_slug, db_for, monkeypatch):
    assert start_prepare_options(client, project_slug, db_for, monkeypatch) == {"prepare": True, "include_declined": False}


def test_prepare_with_an_empty_object_stores_include_declined_false(client, project_slug, db_for, monkeypatch):
    options = start_prepare_options(client, project_slug, db_for, monkeypatch, json={})
    assert options == {"prepare": True, "include_declined": False}


def test_prepare_refuses_a_non_boolean_include_declined(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)
    for bad in ("yes", "true", 1, None):
        res = client.post(f"/api/projects/{project_slug}/prepare", json={"include_declined": bad})
        assert res.status_code == 422, bad
    with db_for(project_slug) as db:
        assert db.query(Job).count() == 0


def test_prepare_without_a_runner_is_409(client, project_slug):
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "no prepare runner"


def test_a_draft_run_blocks_prepare(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", status="running", options={"pipeline": True}, runner={}, scope={}, log=[]))
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "a run is already active"


def test_a_prepare_run_blocks_a_draft(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(Job(stage="prepare", status="running", options={"prepare": True}, runner={}, scope={}, log=[]))
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert res.status_code == 409 and res.json()["detail"] == "a run is already active"


def test_get_proposals_lists_counts_samples_and_hides_declined(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "accepted"), ("丙", "declined")])   # helper: rows with a payload and a sample line id
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert body["counts"] == {"pending": 1, "accepted": 1, "rejected": 0}
    assert [i["key"] for i in body["items"]] == ["甲", "乙"] and body["job"] is None
    assert body["items"][0]["samples"][0].keys() >= {"line_id", "file_path", "ordinal", "source", "translation"}


def test_proposals_list_the_most_frequent_terms_first_and_the_older_row_among_equals(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending", 5), ("乙", "pending", 50), ("丙", "pending", 5)])
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert [i["key"] for i in body["items"]] == ["乙", "甲", "丙"]


def test_a_proposal_with_no_evidence_counts_as_no_lines(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending", 0), ("乙", "pending", 2)])
    with db_for(project_slug) as db:
        db.query(Proposal).filter_by(key="甲").one().payload = {"english": "x"}
        db.commit()
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert [i["key"] for i in body["items"]] == ["乙", "甲"]


def test_accept_conflict_is_409_and_an_invalid_edit_is_422(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending"), ("乙", "pending")])
    add_glossary_entry(db_for, project_slug, "甲")
    taken = client.post(f"/api/projects/{project_slug}/proposals/{ids['甲']}/accept", json={})
    assert taken.status_code == 409 and taken.json()["detail"] == '"甲" is already in the glossary'
    bad = client.post(f"/api/projects/{project_slug}/proposals/{ids['乙']}/accept", json={"english": " "})
    assert bad.status_code == 422


def test_accept_reject_restore_return_the_updated_proposal(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    base = f"/api/projects/{project_slug}/proposals/{ids['甲']}"
    assert client.post(f"{base}/reject").json()["status"] == "rejected"
    assert client.post(f"{base}/restore").json()["status"] == "pending"
    assert client.post(f"{base}/accept", json={"english": "Kou"}).json()["payload"]["english"] == "Kou"


def test_accept_all_and_reject_remaining_report_counts(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "pending"), ("丙", "pending")])
    add_glossary_entry(db_for, project_slug, "乙")
    assert client.post(f"/api/projects/{project_slug}/proposals/accept-all").json() == {"accepted": 2, "skipped": 1}
    assert client.post(f"/api/projects/{project_slug}/proposals/reject-remaining").json() == {"rejected": 1}


def test_unknown_proposal_is_404(client, project_slug):
    assert client.post(f"/api/projects/{project_slug}/proposals/999/accept", json={}).status_code == 404


def test_get_proposals_lists_one_kind_with_pending_counts_by_kind_and_a_total(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "accepted"), ("丙", "declined")])
    seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug, "rejected")
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=character").json()
    assert [(i["key"], i["kind"]) for i in body["items"]] == [("愛乃亜", "character")]
    assert body["counts"] == {"pending": 1, "accepted": 0, "rejected": 0}
    assert body["pending_by_kind"] == {"glossary": 1, "character": 1, "style_guide": 0} and body["total"] == 4


def test_characters_are_listed_most_lines_first(client, project_slug, db_for):
    seed_character(db_for, project_slug, "甲", line_count=5); seed_character(db_for, project_slug, "乙", line_count=20)
    keys = [i["key"] for i in client.get(f"/api/projects/{project_slug}/proposals?kind=character").json()["items"]]
    assert keys == ["乙", "甲"]


def test_an_unknown_kind_is_422(client, project_slug):
    assert client.get(f"/api/projects/{project_slug}/proposals?kind=nope").status_code == 422


def test_accepting_a_character_writes_the_owners_style(client, project_slug, db_for):
    client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜"})
    cid = seed_character(db_for, project_slug, "愛乃亜")
    res = client.post(f"/api/projects/{project_slug}/proposals/{cid}/accept", json={"style": "Calm."})
    assert (res.status_code, res.json()["status"], res.json()["payload"]["style"]) == (200, "accepted", "Calm.")
    assert client.get(f"/api/projects/{project_slug}/characters").json()[0]["personality_prompt"] == "Calm."


def test_a_character_accept_that_finds_a_style_is_409(client, project_slug, db_for):
    client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜", "personality_prompt": "Gruff."})
    cid = seed_character(db_for, project_slug, "愛乃亜")
    res = client.post(f"/api/projects/{project_slug}/proposals/{cid}/accept", json={})
    assert res.status_code == 409 and res.json()["detail"] == '"愛乃亜" already has a speaking style'


def test_a_style_guide_accept_is_409_while_the_guide_differs_and_works_once_it_matches(client, project_slug, db_for):
    sid = seed_style_guide(db_for, project_slug, based_on="something else")
    stale = client.post(f"/api/projects/{project_slug}/proposals/{sid}/accept", json={})
    assert stale.status_code == 409 and stale.json()["detail"] == "the style guide changed since this was proposed"
    current = client.get(f"/api/projects/{project_slug}").json()["style_guide"]
    with db_for(project_slug) as db:                                            # the row now matches the guide
        row = db.get(Proposal, sid); row.payload = {**row.payload, "based_on": current}; db.commit()
    ok = client.post(f"/api/projects/{project_slug}/proposals/{sid}/accept", json={"text": "New guide."})
    assert ok.status_code == 200 and client.get(f"/api/projects/{project_slug}").json()["style_guide"] == "New guide."


def test_accept_all_takes_characters_and_leaves_the_style_guide(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending")]); client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜"})
    seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug)
    assert client.post(f"/api/projects/{project_slug}/proposals/accept-all").json() == {"accepted": 2, "skipped": 0}
    assert client.get(f"/api/projects/{project_slug}/proposals?kind=style_guide").json()["counts"]["pending"] == 1


def test_reject_remaining_rejects_every_kind(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending")]); seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug)
    assert client.post(f"/api/projects/{project_slug}/proposals/reject-remaining").json() == {"rejected": 3}


def test_accept_glossary_proposal_rechecks(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("聖杯", "pending")])
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        line.translation = "The war begins."
        line.status = "accepted"
        line.qc_status = "clean"
        db.commit()
        lid = line.id

    res = client.post(f"/api/projects/{project_slug}/proposals/{ids['聖杯']}/accept", json={"english": "Holy Grail"})
    assert res.status_code == 200

    with db_for(project_slug) as db:
        l = db.get(Line, lid)
        assert l.status == "drafted"
        assert l.qc_status == "warning"
        assert any(i["rule"] == "GLOSSARY_CONSISTENCY" for i in l.qc_issues)

    proj = client.get(f"/api/projects/{project_slug}").json()
    rec = proj["last_qc_recheck"]
    assert rec is not None
    assert rec["cause"] == "glossary entry"
    assert rec["sent_back"] == 1
    assert rec["by_reason"] == {"Glossary": 1}


def test_accept_all_writes_one_record_for_the_accepted_terms(client, project_slug, db_for):
    seed(db_for, project_slug, [("聖杯", "pending"), ("シロウ", "pending")])
    with db_for(project_slug) as db:
        line1 = db.query(Line).filter(Line.source_raw.contains("聖杯")).first()
        line2 = db.query(Line).filter(Line.source_raw.contains("シロウ")).first()
        line1.translation = "The war begins."
        line1.status = "accepted"
        line1.qc_status = "clean"
        line2.translation = '[voice storage="s01"]Wait.'
        line2.status = "accepted"
        line2.qc_status = "clean"
        db.commit()
        id1, id2 = line1.id, line2.id

    res = client.post(f"/api/projects/{project_slug}/proposals/accept-all")
    assert res.status_code == 200
    assert res.json()["accepted"] == 2

    with db_for(project_slug) as db:
        assert db.get(Line, id1).status == "drafted"
        assert db.get(Line, id2).status == "drafted"

    proj = client.get(f"/api/projects/{project_slug}").json()
    rec = proj["last_qc_recheck"]
    assert rec is not None
    assert rec["cause"] == "glossary entry"
    assert rec["sent_back"] == 2
    assert rec["by_reason"] == {"Glossary": 2}


def test_accept_all_with_every_proposal_skipped_writes_no_record(client, project_slug, db_for):
    seed(db_for, project_slug, [("聖杯", "pending")])
    add_glossary_entry(db_for, project_slug, "聖杯")

    res = client.post(f"/api/projects/{project_slug}/proposals/accept-all")
    assert res.status_code == 200
    assert res.json() == {"accepted": 0, "skipped": 1}

    proj = client.get(f"/api/projects/{project_slug}").json()
    assert proj.get("last_qc_recheck") is None

