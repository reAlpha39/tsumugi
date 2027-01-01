import pytest

from app.api import projects as projects_api
from app.db.models import Character, GlossaryEntry, GlossaryForm, Job, Line, Project, Proposal
from app.translation.name_job import run_name_speakers
from tests.fakes import FakeRunner, PrepareRunner
from tests.prepare_helpers import add_glossary_entry, add_lines, seed, seed_character, seed_style_guide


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
    assert options == {"prepare": True, "include_declined": True, "fallback": False}


def test_prepare_without_a_body_stores_include_declined_false(client, project_slug, db_for, monkeypatch):
    assert start_prepare_options(client, project_slug, db_for, monkeypatch) == {"prepare": True, "include_declined": False, "fallback": False}


def test_prepare_with_an_empty_object_stores_include_declined_false(client, project_slug, db_for, monkeypatch):
    options = start_prepare_options(client, project_slug, db_for, monkeypatch, json={})
    assert options == {"prepare": True, "include_declined": False, "fallback": False}


def set_fallback(db_for, slug, name):
    with db_for(slug) as db:
        project = db.get(Project, slug)
        project.stage_runners = {"fallback": name}
        db.commit()


def test_prepare_with_a_missing_fallback_runner_is_409(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)
    set_fallback(db_for, project_slug, "gone")
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "no fallback runner"
    with db_for(project_slug) as db:
        assert db.query(Job).count() == 0


def test_prepare_passes_the_fallback_and_records_it(client, project_slug, db_for, monkeypatch):
    fb = PrepareRunner(lambda r: {})
    fb.name = "fb"
    calls = []
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.runner_for", lambda settings, project, stage: fb)
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: calls.append(a))
    set_fallback(db_for, project_slug, "fb")
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 201
    assert calls[0][3] is fb
    with db_for(project_slug) as db:
        job = db.get(Job, res.json()["id"])
        assert job.summary["runners"]["fallback"] == {"name": "fb", "kind": "api"}
        assert job.options["fallback"] is True


def test_prepare_hands_the_run_the_base_style_guide_as_the_settings_hold_it(client, project_slug, monkeypatch):
    calls = []
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: calls.append(a))
    client.put("/api/settings/base-style-guide", json={"text": "Context: <x>\nOwner base."})
    assert client.post(f"/api/projects/{project_slug}/prepare").status_code == 201
    assert calls[0][4] == "Context: <x>\nOwner base."


def test_get_proposals_reports_the_runner_the_job_used(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)
    assert client.post(f"/api/projects/{project_slug}/prepare").status_code == 201
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert body["job"]["runner"] == {"name": "fake", "model": "fake-model"}


def test_get_proposals_has_no_runner_when_no_prepare_job_ran(client, project_slug, db_for):
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert body["job"] is None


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
    assert body["counts"] == {"pending": 1, "flagged": 0, "accepted": 1, "rejected": 0}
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
    assert taken.status_code == 409 and taken.json()["detail"] == '"甲" is already in the glossary as "x"'
    bad = client.post(f"/api/projects/{project_slug}/proposals/{ids['乙']}/accept", json={"english": " "})
    assert bad.status_code == 422


def test_accept_reject_restore_return_the_updated_proposal(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    base = f"/api/projects/{project_slug}/proposals/{ids['甲']}"
    assert client.post(f"{base}/reject").json()["status"] == "rejected"
    assert client.post(f"{base}/restore").json()["status"] == "pending"
    assert client.post(f"{base}/accept", json={"english": "Kou"}).json()["payload"]["english"] == "Kou"


def test_rollback_returns_the_proposal_to_pending_and_refuses_a_second_rollback(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    base = f"/api/projects/{project_slug}/proposals/{ids['甲']}"
    client.post(f"{base}/accept", json={"english": "Kou"})
    assert client.get(f"/api/projects/{project_slug}/glossary").json() != []
    back = client.post(f"{base}/rollback")
    assert (back.status_code, back.json()["status"], back.json()["payload"]["english"]) == (200, "pending", "Kou")
    assert client.get(f"/api/projects/{project_slug}/glossary").json() == []
    again = client.post(f"{base}/rollback")
    assert again.status_code == 409 and again.json()["detail"] == "proposal is not accepted (status is pending)"
    assert client.post(f"/api/projects/{project_slug}/proposals/999/rollback").status_code == 404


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
    assert body["counts"] == {"pending": 1, "flagged": 0, "accepted": 0, "rejected": 0}
    assert body["pending_by_kind"] == {"glossary": 1, "character": 1, "style_guide": 0, "family_name": 0, "identity": 0, "context": 0} and body["total"] == 4
    assert body["flagged_by_kind"] == {"glossary": 0, "character": 0, "style_guide": 0, "family_name": 0, "identity": 0, "context": 0}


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


def test_a_character_proposal_shows_what_the_character_holds_now(client, project_slug, db_for):
    made = client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜"}).json()
    seed_character(db_for, project_slug, "愛乃亜")  # held as it was at prepare time: no name, gender or notes
    seed_character(db_for, project_slug, "新人", is_new=True, name="Newcomer")
    edit = {"name_en": "Noa Shiratori", "gender": "female", "notes": "Transfer student."}
    assert client.patch(f"/api/projects/{project_slug}/characters/{made['id']}", json=edit).status_code == 200
    items = client.get(f"/api/projects/{project_slug}/proposals?kind=character").json()["items"]
    held = {i["key"]: i["payload"]["held"] for i in items}
    assert held["愛乃亜"] == {"name_en": "Noa Shiratori", "gender": "female", "notes": "Transfer student."}
    assert held["新人"] == {"name_en": "", "gender": "", "notes": ""}  # a label no character holds keeps its snapshot


def test_a_character_accept_that_finds_a_style_is_409(client, project_slug, db_for):
    client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜", "personality_prompt": "Gruff."})
    cid = seed_character(db_for, project_slug, "愛乃亜")
    res = client.post(f"/api/projects/{project_slug}/proposals/{cid}/accept", json={})
    assert res.status_code == 409 and res.json()["detail"] == '"愛乃亜" already has a speaking style'


def test_a_style_guide_accept_is_409_while_the_guide_differs_and_works_once_it_matches(client, project_slug, db_for):
    sid = seed_style_guide(db_for, project_slug, based_on="something else")
    stale = client.post(f"/api/projects/{project_slug}/proposals/{sid}/accept", json={})
    assert stale.status_code == 409 and stale.json()["detail"] == "the style guide changed since this was proposed"
    current = client.get(f"/api/projects/{project_slug}/style-guide/history").json()["style_guide"]
    with db_for(project_slug) as db:                                            # the row now matches the guide
        row = db.get(Proposal, sid); row.payload = {**row.payload, "based_on": current}; db.commit()
    ok = client.post(f"/api/projects/{project_slug}/proposals/{sid}/accept", json={"text": "New guide."})
    assert ok.status_code == 200 and client.get(f"/api/projects/{project_slug}/style-guide/history").json()["style_guide"] == "New guide."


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



# The name-speakers job (A1a Task 9)


def tag_a_line(db_for, slug, tag="少女"):
    with db_for(slug) as db:
        db.query(Line).update({Line.speaker_raw: None})  # the sample game has speakers of its own
        db.query(Line).first().speaker_raw = tag
        db.commit()


def stub_name_runner(monkeypatch, runner=None):
    """The draft runner is the fake and the thread does nothing, so the job stays queued."""
    monkeypatch.setattr("app.api.setup.runner_for", lambda settings, project, stage: runner or FakeRunner(names={1: "Girl"}))
    monkeypatch.setattr("app.api.setup.run_name_speakers", lambda *a, **k: None)


def test_nothing_to_name_route_is_409(client, project_slug, db_for, monkeypatch):
    stub_name_runner(monkeypatch)
    with db_for(project_slug) as db:
        db.query(Line).update({Line.speaker_raw: None})
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/name-speakers")
    assert (res.status_code, res.json()["detail"]) == (409, "no speakers to name")
    with db_for(project_slug) as db:
        assert db.query(Job).count() == 0


def test_a_tag_a_character_holds_is_nothing_to_name(client, project_slug, db_for, monkeypatch):
    stub_name_runner(monkeypatch)
    with db_for(project_slug) as db:
        db.query(Line).update({Line.speaker_raw: None})
        first = db.query(Line).first()
        first.speaker_raw = "少女"
        character = Character(name_jp="少女", name_en="Girl")
        db.add(character)
        db.flush()
        first.character_id = character.id
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/name-speakers")
    assert (res.status_code, res.json()["detail"]) == (409, "no speakers to name")


def test_the_route_starts_a_names_job_and_a_second_start_is_refused(client, project_slug, db_for, monkeypatch):
    stub_name_runner(monkeypatch)
    tag_a_line(db_for, project_slug)
    first = client.post(f"/api/projects/{project_slug}/name-speakers")
    assert first.status_code == 201
    with db_for(project_slug) as db:
        job = db.get(Job, first.json()["id"])
        assert (job.stage, job.status, job.options) == ("names", "queued", {"name_speakers": True})
        assert job.runner == {"name": "fake", "model": "fake-model"}
    second = client.post(f"/api/projects/{project_slug}/name-speakers")
    assert (second.status_code, second.json()["detail"]) == (409, "a run is already active")


def test_route_409_when_a_run_is_active_or_busy_or_no_runner(client, app, project_slug, db_for, ctx_for, monkeypatch):
    url = f"/api/projects/{project_slug}/name-speakers"
    tag_a_line(db_for, project_slug)

    no_runner = client.post(url)  # nothing stubbed: the project has no draft runner
    assert (no_runner.status_code, no_runner.json()["detail"]) == (409, "no draft runner")

    agy = {"name": "agy", "type": "agy", "base_url": None, "model": "gemini-3.8-flash-medium"}
    assert client.put("/api/settings/runners", json=[agy]).status_code == 200
    app.state.settings = app.state.settings.model_copy(update={"agy_path": None})
    assert client.patch(f"/api/projects/{project_slug}", json={"stage_runners": {"draft": "agy"}}).status_code == 200
    agy_res = client.post(url)
    assert (agy_res.status_code, agy_res.json()["detail"]) == (409, "set the agy path in Settings")

    stub_name_runner(monkeypatch)
    with projects_api._import_lock(ctx_for(project_slug).dir):
        busy = client.post(url)
    assert (busy.status_code, busy.json()["detail"]) == (409, projects_api.BUSY)

    with db_for(project_slug) as db:
        db.add(Job(stage="draft", status="running", options={"pipeline": True}, runner={}, scope={}, log=[]))
        db.commit()
    active = client.post(url)
    assert (active.status_code, active.json()["detail"]) == (409, "a run is already active")
    with db_for(project_slug) as db:
        assert db.query(Job).filter(Job.stage == "names").count() == 0


def test_a_names_job_blocks_a_draft_run(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(Job(stage="names", status="running", options={"name_speakers": True}, runner={}, scope={}, log=[]))
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}})
    assert (res.status_code, res.json()["detail"]) == (409, "a run is already active")


def test_a_name_speakers_job_lists_on_logs_as_names(client, project_slug, db_for, ctx_for, monkeypatch):
    stub_name_runner(monkeypatch)
    tag_a_line(db_for, project_slug)
    job_id = client.post(f"/api/projects/{project_slug}/name-speakers").json()["id"]

    run_name_speakers(ctx_for(project_slug), job_id, FakeRunner(names={1: "Girl"}))

    listed = client.get(f"/api/projects/{project_slug}/jobs").json()
    assert [(i["id"], i["kind"]) for i in listed["items"]] == [(job_id, "names")]
    log = client.get(f"/api/projects/{project_slug}/jobs/{job_id}/log").json()
    assert [e["message"] for e in log] == ["Naming 1 speaker", "Named 1 speaker: 少女 → Girl", "Reply in 0.0 s: speaker names"]
    job = client.get(f"/api/projects/{project_slug}/jobs/{job_id}").json()
    assert (job["stage"], job["status"]) == ("names", "done")
    assert job["summary"]["names"] == {"named": 1, "unnamed": 0}


def test_a_stopped_name_speakers_job_counts_what_is_still_unnamed(client, project_slug, db_for, ctx_for, monkeypatch):
    stub_name_runner(monkeypatch)
    tag_a_line(db_for, project_slug)
    job_id = client.post(f"/api/projects/{project_slug}/name-speakers").json()["id"]

    def stopped_mid_call(*args, **kwargs):
        client.post(f"/api/projects/{project_slug}/jobs/{job_id}/stop")
        return None
    monkeypatch.setattr("app.translation.name_job.name_speakers", stopped_mid_call)
    run_name_speakers(ctx_for(project_slug), job_id, FakeRunner(names={1: "Girl"}))

    job = client.get(f"/api/projects/{project_slug}/jobs/{job_id}").json()
    assert job["status"] == "cancelled"
    assert job["summary"]["names"] == {"named": 0, "unnamed": 1}


def test_a_name_speakers_job_counts_the_tags_it_left_unnamed(client, project_slug, db_for, ctx_for, monkeypatch):
    stub_name_runner(monkeypatch)
    tag_a_line(db_for, project_slug)
    job_id = client.post(f"/api/projects/{project_slug}/name-speakers").json()["id"]

    run_name_speakers(ctx_for(project_slug), job_id, FakeRunner(names={}))

    job = client.get(f"/api/projects/{project_slug}/jobs/{job_id}").json()
    assert job["summary"]["names"] == {"named": 0, "unnamed": 1}


def test_a_prepare_job_records_its_runner(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)
    jid = client.post(f"/api/projects/{project_slug}/prepare").json()["id"]
    with db_for(project_slug) as db:
        assert db.get(Job, jid).summary == {"runners": {"prepare": {"name": "fake", "kind": "api"}}}


def test_a_name_speakers_job_records_its_runner(client, project_slug, db_for, monkeypatch):
    stub_name_runner(monkeypatch)
    tag_a_line(db_for, project_slug)
    jid = client.post(f"/api/projects/{project_slug}/name-speakers").json()["id"]
    with db_for(project_slug) as db:
        assert db.get(Job, jid).summary == {"runners": {"names": {"name": "fake", "kind": "api"}}}


def test_accept_glossary_kind_edit_persists(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    res = client.post(f"/api/projects/{project_slug}/proposals/{ids['甲']}/accept", json={"kind": "flexible"})
    assert res.status_code == 200 and res.json()["payload"]["kind"] == "flexible"
    with db_for(project_slug) as db:
        assert db.query(GlossaryEntry).one().kind == "flexible"


def test_accept_glossary_rejects_invalid_kind_edit(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    res = client.post(f"/api/projects/{project_slug}/proposals/{ids['甲']}/accept", json={"kind": "other"})
    assert res.status_code == 422
    with db_for(project_slug) as db:
        assert db.query(GlossaryEntry).count() == 0
        assert db.get(Proposal, ids["甲"]).status == "pending"


def set_judge(db_for, slug, name):
    with db_for(slug) as db:
        project = db.get(Project, slug)
        project.stage_runners = {"judge": name}
        db.commit()


def test_prepare_with_a_missing_judge_runner_is_409(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)
    set_judge(db_for, project_slug, "gone")
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "no judge runner"
    with db_for(project_slug) as db:
        assert db.query(Job).count() == 0


def test_prepare_passes_the_judge_and_records_it(client, project_slug, db_for, monkeypatch):
    judge = PrepareRunner(lambda r: {})
    judge.name = "judge"
    calls = []
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.runner_for", lambda settings, project, stage: judge)
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: calls.append(a))
    set_judge(db_for, project_slug, "judge")
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 201
    assert calls[0][5] is judge
    with db_for(project_slug) as db:
        assert db.get(Job, res.json()["id"]).summary["runners"]["judge"] == {"name": "judge", "kind": "api"}


def test_start_prepare_records_context_runner(client, project_slug, db_for, monkeypatch):
    slot = PrepareRunner(lambda r: {})
    slot.name = "ctx"
    calls = []
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.runner_for", lambda settings, project, stage: slot)
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: calls.append((a, k)))
    with db_for(project_slug) as db:
        db.get(Project, project_slug).stage_runners = {"context": "ctx"}
        db.commit()
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 201
    assert calls[0][1]["context"] is slot
    with db_for(project_slug) as db:
        runners = db.get(Job, res.json()["id"]).summary["runners"]
        assert runners["context"] == {"name": "ctx", "kind": "api"} and "fallback" not in runners


def test_prepare_without_a_context_runner_records_none(client, project_slug, db_for, monkeypatch):
    calls = []
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: calls.append((a, k)))
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert calls[0][1]["context"] is None
    with db_for(project_slug) as db:
        assert "context" not in db.get(Job, res.json()["id"]).summary["runners"]


def test_prepare_without_a_judge_passes_none(client, project_slug, monkeypatch):
    calls = []
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: calls.append(a))
    assert client.post(f"/api/projects/{project_slug}/prepare").status_code == 201
    assert calls[0][5] is None


def test_flagged_proposals_are_listed_and_counted_apart_from_the_pending_ones(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "flagged"), ("丙", "flagged"), ("丁", "accepted")])
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert body["counts"] == {"pending": 1, "flagged": 2, "accepted": 1, "rejected": 0}
    assert body["pending_by_kind"] == {"glossary": 1, "character": 0, "style_guide": 0, "family_name": 0, "identity": 0, "context": 0}
    assert body["flagged_by_kind"] == {"glossary": 2, "character": 0, "style_guide": 0, "family_name": 0, "identity": 0, "context": 0} and body["total"] == 4
    assert {i["key"]: i["status"] for i in body["items"]} == {
        "甲": "pending", "乙": "flagged", "丙": "flagged", "丁": "accepted",
    }


def test_a_flagged_proposal_can_be_accepted_rejected_and_restored_over_the_api(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "flagged"), ("乙", "flagged")])
    base = f"/api/projects/{project_slug}/proposals"
    assert client.post(f"{base}/{ids['甲']}/accept", json={"english": "Kou"}).json()["status"] == "accepted"
    assert client.post(f"{base}/{ids['乙']}/reject").json()["status"] == "rejected"
    assert client.post(f"{base}/{ids['乙']}/restore").json()["status"] == "pending"


# ---- live: what an accepted proposal reads against now ----

def accepted_live(client, db_for, slug, key="甲", **accept_body):
    """Seeds and accepts one glossary proposal through the route; returns a function reading its live block."""
    ids = seed(db_for, slug, [(key, "pending")])
    client.post(f"/api/projects/{slug}/proposals/{ids[key]}/accept", json=accept_body)

    def read(kind="glossary"):
        items = client.get(f"/api/projects/{slug}/proposals?kind={kind}").json()["items"]
        return next(i for i in items if i["key"] == key)["payload"]

    return read


def edit_entry(db_for, slug, **fields):
    with db_for(slug) as db:
        entry = db.query(GlossaryEntry).one()
        for name, value in fields.items():
            setattr(entry, name, value)
        db.commit()


def test_an_untouched_accepted_glossary_proposal_reads_same_live(client, project_slug, db_for):
    payload = accepted_live(client, db_for, project_slug)()
    assert payload["live"]["state"] == "same"
    assert payload["live"]["entry"]["target_term"] == "English_甲"
    assert payload["live"]["entry"]["forms"] == []


def test_exclusion_only_owner_edit_is_visible_and_protected_from_rollback(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("プリン", "pending")])
    proposals = f"/api/projects/{project_slug}/proposals"
    entry_url = f"/api/projects/{project_slug}/glossary"
    pid = ids["プリン"]
    assert client.post(f"{proposals}/{pid}/accept", json={"english": "Purin"}).status_code == 200
    entry = client.get(entry_url).json()[0]
    assert client.patch(f"{entry_url}/{entry['id']}", json={"source_exclusions": ["プリント"]}).status_code == 200
    item = client.get(f"{proposals}?kind=glossary").json()["items"][0]
    assert item["payload"]["live"]["state"] == "edited"
    assert item["payload"]["live"]["entry"]["source_exclusions"] == ["プリント"]
    assert client.post(f"{proposals}/{pid}/rollback").status_code == 409
    assert client.get(entry_url).json()[0]["source_exclusions"] == ["プリント"]
    assert client.patch(f"{entry_url}/{entry['id']}", json={"source_exclusions": []}).status_code == 200
    assert client.get(f"{proposals}?kind=glossary").json()["items"][0]["payload"]["live"]["state"] == "same"
    assert client.post(f"{proposals}/{pid}/rollback").status_code == 200
    assert client.get(entry_url).json() == []


@pytest.mark.parametrize("fields", [
    {"target_term": "Kou"}, {"notes": "Changed."}, {"category": "title"}, {"kind": "flexible"},
    {"source_exclusions": ["甲乙"]},
])
def test_an_accepted_glossary_proposal_edited_in_the_glossary_reads_edited_live(client, project_slug, db_for, fields):
    read = accepted_live(client, db_for, project_slug)
    edit_entry(db_for, project_slug, **fields)
    assert read()["live"]["state"] == "edited"


def test_a_listed_owner_form_reads_edited_live_and_a_pending_form_does_not(client, project_slug, db_for):
    read = accepted_live(client, db_for, project_slug)
    with db_for(project_slug) as db:
        entry = db.query(GlossaryEntry).one()
        db.add(GlossaryForm(entry_id=entry.id, text="Pend", status="pending", origin="fluency"))
        db.commit()
    assert read()["live"]["state"] == "same"
    with db_for(project_slug) as db:
        entry = db.query(GlossaryEntry).one()
        db.add(GlossaryForm(entry_id=entry.id, text="Auntie", when_note="warm", status="listed", origin="owner"))
        db.add(GlossaryForm(entry_id=entry.id, text="Gone", status="rejected", origin="fluency"))
        db.commit()
    live = read()["live"]
    assert live["state"] == "edited"
    assert [f["text"] for f in live["entry"]["forms"]] == ["Pend", "Auntie"]
    assert live["entry"]["forms"][1] == {"text": "Auntie", "when_note": "warm", "status": "listed", "origin": "owner"}


def test_a_wording_read_from_the_note_is_no_edit_until_the_owner_changes_it(client, project_slug, db_for):
    read = accepted_live(client, db_for, project_slug)
    with db_for(project_slug) as db:
        form = GlossaryForm(entry_id=db.query(GlossaryEntry).one().id, text="Auntie", status="listed", origin="note")
        db.add(form)
        db.commit()
        form_id = form.id
    assert read()["live"]["state"] == "same"
    changed = client.patch(f"/api/projects/{project_slug}/glossary/forms/{form_id}", json={"when_note": "warm"})
    assert changed.json()["origin"] == "owner" and read()["live"]["state"] == "edited"


def test_a_renamed_entry_reads_edited_live_with_the_renamed_entry(client, project_slug, db_for):
    read = accepted_live(client, db_for, project_slug, key="主くん")
    edit_entry(db_for, project_slug, source_term="飼い主くん")
    live = read()["live"]
    assert live["state"] == "edited" and live["entry"]["source_term"] == "飼い主くん"


def test_a_deleted_entry_reads_missing_live(client, project_slug, db_for):
    read = accepted_live(client, db_for, project_slug)
    with db_for(project_slug) as db:
        db.delete(db.query(GlossaryEntry).one())
        db.commit()
    assert read()["live"] == {"state": "missing"}


def test_a_settled_proposal_reads_same_live_until_edited(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    add_glossary_entry(db_for, project_slug, "甲", target_term="English_甲", notes="Guidance for 甲")
    client.post(f"/api/projects/{project_slug}/proposals/{ids['甲']}/accept", json={})
    def live():
        return client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()["items"][0]["payload"]["live"]
    assert live()["state"] == "same"
    edit_entry(db_for, project_slug, notes="Edited.")
    assert live()["state"] == "edited"


def test_an_old_payload_without_category_or_note_is_not_edited_live(client, project_slug, db_for):
    read = accepted_live(client, db_for, project_slug)
    with db_for(project_slug) as db:
        prop = db.query(Proposal).one()
        prop.payload = {k: v for k, v in prop.payload.items() if k not in ("category", "entry_note")}
        entry = db.query(GlossaryEntry).one()
        entry.notes = ""
        db.commit()
    assert read()["live"]["state"] == "same"


def test_pending_and_rejected_proposals_carry_no_live(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "rejected")])
    for item in client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()["items"]:
        assert "live" not in item["payload"]


def test_a_style_guide_proposal_reads_same_live_then_edited(client, project_slug, db_for):
    pid = seed_style_guide(db_for, project_slug, text="Guide B")
    client.post(f"/api/projects/{project_slug}/proposals/{pid}/accept", json={})
    def live():
        return client.get(f"/api/projects/{project_slug}/proposals?kind=style_guide").json()["items"][0]["payload"]["live"]
    assert live() == {"state": "same"}
    with db_for(project_slug) as db:
        db.get(Project, project_slug).style_guide = "Guide C"
        db.commit()
    assert live() == {"state": "edited"}


# The audit proposal kind (term audit, Part 2)

AUDIT_GROUPS = [
    {"spelling": "Haneyasumi", "spellings": ["Haneyasumi"], "count": 2, "line_ids": []},
    {"spelling": "Hayasume", "spellings": ["Hayasume"], "count": 1, "line_ids": []},
]


def seed_audit(db_for, slug, statuses=("accepted", "accepted")):
    """An audit proposal for 羽休山 and two lines of `statuses`, the second one using the minority rendering."""
    with db_for(slug) as db:
        lines = add_lines(db, [("file1.ks", "羽休山へ行く", "Go to Haneyasumi."), ("file1.ks", "羽休山へ行く", "Go to Hayasume.")])
        for line, status in zip(lines, statuses):
            line.status, line.qc_status = status, "clean"
        prop = Proposal(
            kind="audit", key="羽休山", status="pending", note="",
            payload={
                "english": "Haneyasumi", "category": "location", "entry_note": "", "kind": "fixed", "suggested": "Haneyasumi",
                "decision": "majority", "groups": AUDIT_GROUPS, "not_found": [], "term_lines": 2, "sample_line_ids": [],
            },
        )
        db.add(prop)
        db.commit()
        return prop.id, [line.id for line in lines]


def test_accepting_an_audit_proposal_sends_back_lines_without_its_form(client, project_slug, db_for):
    pid, (kept, sent) = seed_audit(db_for, project_slug)
    res = client.post(f"/api/projects/{project_slug}/proposals/{pid}/accept")
    assert res.status_code == 200 and res.json()["status"] == "accepted"
    with db_for(project_slug) as db:
        assert db.get(Line, sent).status == "drafted"
        assert db.get(Line, kept).status == "accepted"


def test_a_reviewed_or_approved_line_is_never_sent_back(client, project_slug, db_for):
    pid, (kept, held) = seed_audit(db_for, project_slug, ("accepted", "approved"))
    client.post(f"/api/projects/{project_slug}/proposals/{pid}/accept")
    with db_for(project_slug) as db:
        line = db.get(Line, held)
        assert line.status == "approved"
        assert any(i["rule"] == "GLOSSARY_CONSISTENCY" for i in line.qc_issues)


def test_accept_with_forms_over_the_api_writes_a_flexible_entry(client, project_slug, db_for):
    pid, (_, sent) = seed_audit(db_for, project_slug)
    res = client.post(
        f"/api/projects/{project_slug}/proposals/{pid}/accept", json={"kind": "flexible", "forms": ["Hayasume"]}
    )
    assert res.status_code == 200 and res.json()["payload"]["forms"] == ["Hayasume"]
    with db_for(project_slug) as db:
        entry = db.query(GlossaryEntry).one()
        assert entry.kind == "flexible"
        assert [(f.text, f.origin) for f in db.query(GlossaryForm).filter_by(entry_id=entry.id)] == [("Hayasume", "audit")]
        assert db.get(Line, sent).status == "accepted"  # its rendering is a listed form now


def test_accept_with_bad_forms_over_the_api_is_422(client, project_slug, db_for):
    pid, _ = seed_audit(db_for, project_slug)
    res = client.post(f"/api/projects/{project_slug}/proposals/{pid}/accept", json={"kind": "fixed", "forms": ["Hayasume"]})
    assert res.status_code == 422 and res.json()["detail"] == "a fixed entry has no other forms"


def test_rolling_back_an_audit_proposal_rechecks(client, project_slug, db_for):
    pid, (_, sent) = seed_audit(db_for, project_slug)
    client.post(f"/api/projects/{project_slug}/proposals/{pid}/accept")
    with db_for(project_slug) as db:
        assert db.get(Line, sent).qc_status == "warning"
    res = client.post(f"/api/projects/{project_slug}/proposals/{pid}/rollback")
    assert res.status_code == 200 and res.json()["status"] == "pending"
    with db_for(project_slug) as db:
        assert db.get(Line, sent).qc_status == "clean"
        assert db.query(GlossaryEntry).count() == 0


def test_an_accepted_audit_proposal_reads_its_live_entry(client, project_slug, db_for):
    pid, _ = seed_audit(db_for, project_slug)
    res = client.post(f"/api/projects/{project_slug}/proposals/{pid}/accept")
    live = res.json()["payload"]["live"]
    assert live["state"] == "same" and live["entry"]["target_term"] == "Haneyasumi"


def test_a_family_name_is_listed_and_accepted_with_an_edit(client, project_slug, db_for):
    with db_for(project_slug) as db:
        c = Character(name_jp="一登", given_en="Ichito", name_en="Ichito")
        db.add(c)
        db.flush()
        prop = Proposal(kind="family_name", key="常坂一登", status="pending", payload={
            "character_id": c.id, "name_jp": "一登", "family_jp": "常坂", "family_en": "Tokisaka", "line_count": 5, "sample_line_ids": []})
        db.add(prop)
        db.commit()
        proposal_id = prop.id
    base = f"/api/projects/{project_slug}"
    body = client.get(f"{base}/proposals?kind=family_name").json()
    assert [i["key"] for i in body["items"]] == ["常坂一登"]
    assert body["pending_by_kind"]["family_name"] == 1
    res = client.post(f"{base}/proposals/{proposal_id}/accept", json={"family_en": "Tokizaka"})
    assert res.status_code == 200 and res.json()["status"] == "accepted"
    with db_for(project_slug) as db:
        c = db.query(Character).one()
        assert (c.name_jp, c.family_en, c.name_en) == ("常坂 一登", "Tokizaka", "Tokizaka Ichito")


def test_accepting_a_family_name_for_a_renamed_character_is_409_and_changes_nothing(client, project_slug, db_for):
    with db_for(project_slug) as db:
        c = Character(name_jp="一登 改", given_en="Ichito", name_en="Ichito")
        db.add(c)
        db.flush()
        prop = Proposal(kind="family_name", key="常坂一登", status="pending", payload={
            "character_id": c.id, "name_jp": "一登", "family_jp": "常坂", "family_en": "Tokisaka", "line_count": 5, "sample_line_ids": []})
        db.add(prop)
        db.commit()
        proposal_id = prop.id
    res = client.post(f"/api/projects/{project_slug}/proposals/{proposal_id}/accept")
    assert res.status_code == 409
    with db_for(project_slug) as db:
        c = db.query(Character).one()
        assert (c.name_jp, c.family_en, c.name_en) == ("一登 改", "", "Ichito")
        assert db.get(Proposal, proposal_id).status == "pending"


def test_a_style_guide_proposal_still_carries_samples(client, project_slug, db_for):
    seed_style_guide(db_for, project_slug)
    items = client.get(f"/api/projects/{project_slug}/proposals?kind=style_guide").json()["items"]
    assert len(items) == 1 and "samples" in items[0]


def test_proposals_route_lists_context_kind(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(Proposal(kind="context", key="context", status="pending", payload={"text": "New.", "replaces": "Old.", "sample_line_ids": []}))
        db.commit()
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=context").json()
    assert [i["key"] for i in body["items"]] == ["context"]
    assert body["pending_by_kind"]["context"] == 1
