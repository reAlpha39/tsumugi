import threading

import pytest

from app.db.models import AiResponse, Job, Line, Revision
from app.qc.rules import reimport_message
from tests.fakes import FakeRunner


def test_window_and_filters(client, project_slug, monkeypatch):
    body = client.get(f"/api/projects/{project_slug}/lines", params={"limit": 2}).json()
    assert body["total"] == 7 and len(body["items"]) == 2
    assert body["items"][0]["source"] == "[[T0]]「シロウ、下がって！」" and body["items"][0]["reasons"] == []
    assert client.get(f"/api/projects/{project_slug}/lines", params={"q": "聖杯"}).json()["total"] == 1
    assert client.get(f"/api/projects/{project_slug}/lines", params={"speaker": "リン"}).json()["total"] == 1
    monkeypatch.setattr("app.api.lines.MAX_LIMIT", 1)  # the fixture has only 7 lines, so cap at 1 to see the clamp
    capped = client.get(f"/api/projects/{project_slug}/lines", params={"limit": 10000})
    assert capped.status_code == 200 and len(capped.json()["items"]) == 1 and capped.json()["total"] == 7
    assert client.get(f"/api/projects/{project_slug}/files").json() == \
        [{"id": body["items"][0]["file_id"], "relative_path": "scenario/first.ks", "lines": 7}]

def test_edit_unmasks_records_revision_and_qc(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": '[[T0]]"Get back!"'}).json()
    assert out["status"] == "reviewed" and out["qc_status"] == "clean" and out["translation"] == '[[T0]]"Get back!"'
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        assert line.translation == '[voice storage="s01"]"Get back!"'
        assert [r.stage for r in db.query(Revision).filter_by(line_id=line.id)] == ["human"]

def test_edit_and_approve_clear_flags(client, project_slug, db_for):  # spec 11: a human edit or approval clears flags
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    flag = [{"stage": "review", "author": "api:m", "note": "ambiguous subject", "created_at": "2026-10-22T00:00:00Z"}]
    with db_for(project_slug) as db:
        db.get(Line, items[0]["id"]).flags = flag
        second = db.get(Line, items[1]["id"]); second.flags, second.translation, second.status = flag, "Y", "drafted"
        db.commit()
    assert client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]["flags"][0]["note"] == "ambiguous subject"
    assert client.patch(f"/api/projects/{project_slug}/lines/{items[0]['id']}", json={"translation": '[[T0]]"Back!"'}).json()["flags"] == []
    approved = client.post(f"/api/projects/{project_slug}/lines/{items[1]['id']}/approve").json()
    assert approved["status"] == "approved" and approved["flags"] == []

def test_edit_dropping_tag_flags_error(client, project_slug):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "Get back!"}).json()
    assert out["qc_status"] == "error"

def test_preview_uses_wrap_and_box_size(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]  # project defaults: 60 x 3
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "The Holy Grail War begins tonight. There is no turning back."}).json()
    assert out["preview"] == {"lines": ["The Holy Grail War begins tonight. There is no turning back."], "fits": True, "chars_per_line": 60, "lines_per_box": 3}

def test_detail_has_context_responses_and_reasons(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    target = items[2]
    with db_for(project_slug) as db:
        line = db.get(Line, target["id"])
        line.status, line.translation, line.qc_status = "drafted", "x", "error"
        line.qc_issues = [{"rule": "TAG_PRESERVATION", "message": 'Missing tag [voice storage="s01"]', "severity": "error"}]
        db.add(AiResponse(line_id=line.id, stage="draft", author="api:m", action="translated", note="Kept 戦う as 'Fight'."))
        db.add(Job(stage="draft", status="done_with_errors", runner={}, scope={}, options={"pipeline": True},
                   log=[{"line_ids": [line.id], "error": "Runner error: HTTP 401: bad key"}]))
        db.commit()
    d = client.get(f"/api/projects/{project_slug}/lines/{target['id']}/detail").json()
    assert [b["id"] for b in d["before"]] == [items[0]["id"], items[1]["id"]] and [a["id"] for a in d["after"]] == [items[3]["id"]]
    assert d["responses"][0]["note"] == "Kept 戦う as 'Fight'."
    assert d["reasons"] == [{"kind": "qc", "label": "Missing voice tag", "message": 'Missing tag [voice storage="s01"]'},
                            {"kind": "failed", "label": "Runner error", "message": "Runner error: HTTP 401: bad key"}]

def test_needs_you_filter(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    with db_for(project_slug) as db:
        a, b, c = (db.get(Line, items[i]["id"]) for i in (0, 1, 2))
        a.status, a.translation, a.qc_status = "drafted", "x", "error"
        a.qc_issues = [{"rule": "EMPTY_TRANSLATION", "message": "Translation is empty", "severity": "error"}]
        b.status, b.translation, b.flags = "drafted", "y", [{"stage": "review", "author": "m", "note": "n", "created_at": "t"}]
        c.status, c.translation = "accepted", "z"
        db.commit()
    got = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()
    assert {i["id"]: i["reasons"] for i in got["items"]} == {items[0]["id"]: ["Empty translation"], items[1]["id"]: ["Flag"]}
    assert client.get(f"/api/projects/{project_slug}/lines", params={"status": "accepted"}).json()["total"] == 1

def test_approve_requires_translation(client, project_slug):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    assert client.post(f"/api/projects/{project_slug}/lines/{first['id']}/approve").status_code == 409

def test_edit_to_empty_untranslates_with_one_revision(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": '[[T0]]"Back!"'})
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": " \n[r] "}).json()
    assert (out["translation"], out["status"], out["qc_status"], out["preview"]["lines"]) == (None, "untranslated", "clean", [])
    with db_for(project_slug) as db:
        assert db.get(Line, first["id"]).translation is None
        assert [r.text for r in db.query(Revision).filter_by(line_id=first["id"]).order_by(Revision.id)] == ['[voice storage="s01"]"Back!"', ""]

def test_orphans_only_in_needs_you_and_orphaned_filter(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        line.status, line.ordinal, line.translation = "orphaned", -line.id, "Old"
        db.commit()
    url = f"/api/projects/{project_slug}/lines"
    assert client.get(url).json()["total"] == 6
    assert [i["reasons"] for i in client.get(url, params={"needs_you": "true"}).json()["items"]] == [["Orphaned"]]
    assert [i["id"] for i in client.get(url, params={"status": "orphaned"}).json()["items"]] == [first["id"]]
    assert client.get(f"/api/projects/{project_slug}/files").json()[0]["lines"] == 6
    reasons = client.get(f"{url}/{first['id']}/detail").json()["reasons"]
    assert reasons == [{"kind": "orphaned", "label": "Orphaned", "message": "Its source line disappeared on re-import."}]
    assert client.patch(f"{url}/{first['id']}", json={"translation": "x"}).status_code == 409
    assert client.post(f"{url}/{first['id']}/approve").status_code == 409

def test_discarding_an_orphans_translation_clears_it_from_needs_you(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        line.status, line.ordinal, line.translation = "orphaned", -line.id, "Old"
        db.commit()
    url = f"/api/projects/{project_slug}/lines"
    assert client.get(f"/api/projects/{project_slug}").json()["progress"]["needs_you"] == 1
    out = client.patch(f"{url}/{first['id']}", json={"translation": " "}).json()
    assert (out["status"], out["translation"]) == ("orphaned", None)
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0
    assert client.get(f"/api/projects/{project_slug}").json()["progress"]["needs_you"] == 0
    with db_for(project_slug) as db:
        assert [r.text for r in db.query(Revision).filter_by(line_id=first["id"])] == [""]

def test_discarding_works_when_the_orphans_source_no_longer_parses(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]  # its source starts with @voice
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        line.status, line.ordinal, line.translation = "orphaned", -line.id, "Old"
        db.commit()
    config = client.get(f"/api/projects/{project_slug}").json()["parser_config"]
    client.patch(f"/api/projects/{project_slug}", json={"parser_config": {**config, "skip_blocks": [["voice", "endvoice"]]}})
    url = f"/api/projects/{project_slug}/lines"
    assert client.patch(f"{url}/{first['id']}", json={"translation": "x"}).status_code == 409
    r = client.patch(f"{url}/{first['id']}", json={"translation": "\n[r] "})
    assert r.status_code == 200 and (r.json()["status"], r.json()["translation"]) == ("orphaned", None)
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0
    with db_for(project_slug) as db:
        assert [r.text for r in db.query(Revision).filter_by(line_id=first["id"])] == [""]

def test_editing_a_failed_line_clears_it_from_needs_you(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", status="done_with_errors", runner={}, scope={}, options={"pipeline": True},
                   log=[{"line_ids": [first["id"]], "error": "Invalid reply: no line 2"}]))
        db.commit()
    url = f"/api/projects/{project_slug}/lines"
    assert [i["reasons"] for i in client.get(url, params={"needs_you": "true"}).json()["items"]] == [["Invalid reply"]]
    assert client.patch(f"{url}/{first['id']}", json={"translation": "Night [falls]."}).json()["status"] == "reviewed"
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0
    assert client.get(f"/api/projects/{project_slug}").json()["progress"]["needs_you"] == 0

def test_parse_failure_is_labelled_reimport_needed(client, project_slug, db_for):  # parser settings changed mid-run
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]
    error = reimport_message("unclosed ruby block")
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", status="done_with_errors", runner={}, scope={}, options={"pipeline": True},
                   log=[{"line_ids": [first["id"]], "error": error}]))
        db.commit()
    url = f"/api/projects/{project_slug}/lines"
    assert [i["reasons"] for i in client.get(url, params={"needs_you": "true"}).json()["items"]] == [["Re-import needed"]]
    detail = client.get(f"{url}/{first['id']}/detail").json()
    assert detail["reasons"] == [{"kind": "failed", "label": "Re-import needed", "message": error}]

def test_source_that_no_longer_parses_shows_raw_and_refuses_edit(client, project_slug):  # parser_config changed
    config = client.get(f"/api/projects/{project_slug}").json()["parser_config"]
    client.patch(f"/api/projects/{project_slug}", json={"parser_config": {**config, "skip_blocks": [["voice", "endvoice"]]}})
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    assert first["source"].startswith("@voice")
    assert client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "x"}).status_code == 409


def orphan_soon(db_for, slug, line_id) -> threading.Timer:
    """An import orphaning the line: it holds SQLite's write lock now and commits a moment later."""
    db = db_for(slug)
    line = db.get(Line, line_id)
    line.status, line.ordinal = "orphaned", -line.id
    db.flush()
    timer = threading.Timer(0.3, lambda: (db.commit(), db.close()))
    timer.start()
    return timer

@pytest.mark.parametrize("action", ["edit", "approve", "retranslate"])
def test_an_import_that_orphans_the_line_mid_request_wins(client, project_slug, db_for, monkeypatch, action):
    line_id = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id); line.status, line.translation = "drafted", "Night"; db.commit()
    url = f"/api/projects/{project_slug}/lines/{line_id}"
    timers = []
    class ImportMeanwhile(FakeRunner):  # the import starts while the runner works on the line
        def translate(self, req, on_retry=None):
            timers.append(orphan_soon(db_for, project_slug, line_id))
            return super().translate(req, on_retry)
    monkeypatch.setattr("app.api.lines.runner_for", lambda *a: ImportMeanwhile())
    if action == "edit":
        timers.append(orphan_soon(db_for, project_slug, line_id))
        r = client.patch(url, json={"translation": "Night falls."})
    elif action == "approve":
        timers.append(orphan_soon(db_for, project_slug, line_id))
        r = client.post(f"{url}/approve")
    else:
        r = client.post(f"{url}/retranslate")
    timers[0].join()
    assert r.status_code == 409
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert (line.status, line.ordinal, line.translation) == ("orphaned", -line_id, "Night")
        assert db.query(Revision).filter_by(line_id=line_id).count() == 0
