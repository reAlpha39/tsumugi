from datetime import UTC, datetime
import threading

import pytest

from app.db.models import AiResponse, GlossaryEntry, Job, Line, Revision, ScriptFile
from app.qc.rules import reimport_message
from app.queries import fluency_failed_line_ids, line_id_in, review_failed_line_ids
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
        [{"id": body["items"][0]["file_id"], "relative_path": "scenario/first.ks", "lines": 7,
          "by_status": {"untranslated": 7}, "triage": 0}]

def _lines_url(slug):
    return f"/api/projects/{slug}/lines"


def _second_file_line(db_for, slug, translation=None, speaker_raw=None) -> int:
    with db_for(slug) as db:
        script = ScriptFile(relative_path="scenario/second.ks", source_sha256="x")
        db.add(script)
        db.flush()
        line = Line(file_id=script.id, ordinal=0, line_type="narration", speaker_raw=speaker_raw,
                    source_raw="別の行", source_hash="h", translation=translation)
        db.add(line)
        db.commit()
        return line.id


def test_text_search_matches_speaker_source_and_translation(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.speaker_raw = "SearchSpeaker"
        line.source_raw = "SearchSource"
        line.translation = "SearchTranslation"
        db.commit()
        line_id = line.id

    for term in ("searchspeaker", "searchsource", "searchtranslation"):
        body = client.get(_lines_url(project_slug), params={"q": term}).json()
        assert [item["id"] for item in body["items"]] == [line_id]
    assert client.get(_lines_url(project_slug), params={"q": "absent"}).json() == {"total": 0, "items": []}


def test_text_search_treats_sql_wildcards_literally(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.translation = "100% real_with_underscore"
        db.commit()
        line_id = line.id
    percent = client.get(_lines_url(project_slug), params={"q": "%"}).json()
    underscore = client.get(_lines_url(project_slug), params={"q": "_"}).json()
    assert [item["id"] for item in percent["items"]] == [line_id]
    assert [item["id"] for item in underscore["items"]] == [line_id]


def test_hash_id_search_returns_exactly_that_line_across_files(client, project_slug, db_for):
    other_id = _second_file_line(db_for, project_slug)
    body = client.get(_lines_url(project_slug), params={"q": f"#{other_id}"}).json()
    assert [i["id"] for i in body["items"]] == [other_id] and body["total"] == 1
    padded = client.get(_lines_url(project_slug), params={"q": f"  #{other_id} "}).json()
    assert [i["id"] for i in padded["items"]] == [other_id]


def test_hash_id_search_ignores_text_that_mentions_the_id(client, project_slug, db_for):
    first = client.get(_lines_url(project_slug), params={"limit": 1}).json()["items"][0]
    other_id = _second_file_line(db_for, project_slug, translation=f"see #{first['id']}", speaker_raw=f"#{first['id']}")
    by_text = client.get(_lines_url(project_slug), params={"q": f"see #{first['id']}"}).json()
    assert [i["id"] for i in by_text["items"]] == [other_id]
    by_id = client.get(_lines_url(project_slug), params={"q": f"#{first['id']}"}).json()
    assert [i["id"] for i in by_id["items"]] == [first["id"]]


def test_hash_id_search_still_combines_with_the_other_filters(client, project_slug, db_for):
    other_id = _second_file_line(db_for, project_slug)
    first = client.get(_lines_url(project_slug), params={"limit": 1}).json()["items"][0]
    params = {"q": f"#{other_id}", "file_id": first["file_id"]}
    assert client.get(_lines_url(project_slug), params=params).json() == {"total": 0, "items": []}


def test_hash_id_search_for_a_missing_id_returns_nothing(client, project_slug):
    assert client.get(_lines_url(project_slug), params={"q": "#999999"}).json() == {"total": 0, "items": []}


def test_a_hash_number_too_big_for_an_id_is_a_text_search(client, project_slug, db_for):
    digits = "#" + "9" * 30
    other_id = _second_file_line(db_for, project_slug, translation=f"see {digits}")
    response = client.get(_lines_url(project_slug), params={"q": digits})
    assert response.status_code == 200
    assert [i["id"] for i in response.json()["items"]] == [other_id]  # the text search ran, not an id lookup


def test_a_bare_number_is_still_a_text_search(client, project_slug, db_for):
    other_id = _second_file_line(db_for, project_slug, translation="room 4242")
    assert other_id != 4242
    body = client.get(_lines_url(project_slug), params={"q": "4242"}).json()
    assert [i["id"] for i in body["items"]] == [other_id]


def test_hash_with_a_non_number_is_a_text_search(client, project_slug, db_for):
    other_id = _second_file_line(db_for, project_slug, translation="tag #abc here")
    body = client.get(_lines_url(project_slug), params={"q": "#abc"}).json()
    assert [i["id"] for i in body["items"]] == [other_id]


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

def test_plain_edit_and_approve_write_no_ai_response(client, project_slug, db_for):  # the assistant's note is opt-in
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    client.patch(f"/api/projects/{project_slug}/lines/{items[0]['id']}", json={"translation": '[[T0]]"Back!"'})
    with db_for(project_slug) as db:
        db.get(Line, items[1]["id"]).translation = "Y"
        db.commit()
    client.post(f"/api/projects/{project_slug}/lines/{items[1]['id']}/approve")
    with db_for(project_slug) as db:
        assert db.query(AiResponse).count() == 0
    entry = client.get(f"/api/projects/{project_slug}/lines/{items[0]['id']}/history").json()["entries"][0]
    assert (entry["author"], entry["action"], entry["note"]) == ("human", "edited", None)

def test_edit_dropping_tag_flags_error(client, project_slug):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "Get back!"}).json()
    assert out["qc_status"] == "error"

def test_preview_uses_wrap_and_box_size(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][1]  # project defaults: 60 x 3
    out = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "The Holy Grail War begins tonight. There is no turning back."}).json()
    assert out["preview"] == {"lines": ["The Holy Grail War begins tonight. There is no turning back."], "fits": True, "chars_per_line": 60, "lines_per_box": 3, "longest_row": 60}

def test_detail_has_context_and_reasons(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    target = items[2]
    with db_for(project_slug) as db:
        line = db.get(Line, target["id"])
        line.status, line.translation, line.qc_status = "drafted", "x", "error"
        line.qc_issues = [{"rule": "TAG_PRESERVATION", "message": 'Missing tag [voice storage="s01"]', "severity": "error"}]
        db.add(Job(stage="draft", status="done_with_errors", runner={}, scope={}, options={"pipeline": True},
                   log=[{"line_ids": [line.id], "error": "Runner error: HTTP 401: bad key"}]))
        db.commit()
    d = client.get(f"/api/projects/{project_slug}/lines/{target['id']}/detail").json()
    assert [b["id"] for b in d["before"]] == [items[0]["id"], items[1]["id"]] and [a["id"] for a in d["after"]] == [items[3]["id"]]
    assert "responses" not in d
    assert d["reasons"] == [{"kind": "qc", "label": "Missing voice tag", "message": 'Missing tag [voice storage="s01"]', "rule": "TAG_PRESERVATION", "key": "", "severity": "error"},
                            {"kind": "failed", "label": "Runner error", "message": "Runner error: HTTP 401: bad key"}]

def test_detail_position_is_the_row_index_in_its_files_window(client, project_slug, db_for):
    url = _lines_url(project_slug)
    first_ids = [row["id"] for row in client.get(url, params={"limit": 7}).json()["items"]]
    with db_for(project_slug) as db:
        for i, line_id in enumerate(first_ids):
            db.get(Line, line_id).ordinal = (i + 1) * 10  # gapped, so a position that is just the ordinal fails
        script = ScriptFile(relative_path="scenario/second.ks", source_sha256="x")  # sorts after first.ks
        db.add(script)
        db.flush()
        second = [Line(file_id=script.id, ordinal=o, line_type="narration", source_raw="別", source_hash="h") for o in (5, 15, 25)]
        db.add_all(second)
        db.commit()
        second_ids = [line.id for line in second]

    def position(line_id):
        return client.get(f"{url}/{line_id}/detail").json()["position"]

    # Each file counts only its own lines: with the file filter dropped, first.ks's later rows would count second.ks's.
    assert [position(i) for i in first_ids] == [0, 1, 2, 3, 4, 5, 6]
    assert [position(i) for i in second_ids] == [0, 1, 2]


def test_detail_position_skips_orphans_and_ranks_an_orphan_among_orphans(client, project_slug, db_for):
    url = _lines_url(project_slug)
    ids = [row["id"] for row in client.get(url, params={"limit": 7}).json()["items"]]
    with db_for(project_slug) as db:
        for line_id in ids[:2]:
            line = db.get(Line, line_id)
            line.status, line.ordinal = "orphaned", -line.id
        db.commit()
    assert client.get(f"{url}/{ids[2]}/detail").json()["position"] == 0  # the live window starts at it now
    orphans = client.get(url, params={"status": "orphaned", "file_id": 1}).json()["items"]
    assert [client.get(f"{url}/{row['id']}/detail").json()["position"] for row in orphans] == [0, 1]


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


def test_history_merges_a_response_with_its_revision(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        rev = Revision(line_id=first["id"], stage="draft", author="api:m", text='[voice storage="s01"]"Get back!"')
        db.add(rev)
        db.flush()
        rev_id = rev.id
        db.add(AiResponse(line_id=first["id"], stage="draft", author="api:m", action="translated", note="Kept the tag.", revision_id=rev.id))
        db.commit()
    url = f"/api/projects/{project_slug}/lines/{first['id']}/history"
    res = client.get(url)
    assert res.status_code == 200
    entries = res.json()["entries"]
    assert len(entries) == 1
    e = entries[0]
    assert e["id"] == str(rev_id)
    assert isinstance(e["id"], str)
    assert {k: e[k] for k in ["stage", "author", "action", "note", "text"]} == {
        "stage": "draft",
        "author": "api:m",
        "action": "translated",
        "note": "Kept the tag.",
        "text": '[[T0]]"Get back!"',
    }
    assert e.get("created_at") is not None


def test_history_response_without_revision_has_null_text(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    with db_for(project_slug) as db:
        resp = AiResponse(line_id=items[0]["id"], stage="review", author="api:m", action="kept", note="Fine.")
        db.add(resp)
        db.commit()
        resp_id = resp.id
    url0 = f"/api/projects/{project_slug}/lines/{items[0]['id']}/history"
    entries0 = client.get(url0).json()["entries"]
    assert len(entries0) == 1
    assert entries0[0]["id"] == f"a{resp_id}"
    assert entries0[0]["text"] is None
    assert entries0[0]["action"] == "kept"
    assert entries0[0]["note"] == "Fine."

    url1 = f"/api/projects/{project_slug}/lines/{items[1]['id']}/history"
    entries1 = client.get(url1).json()["entries"]
    assert entries1 == []


def test_history_human_edit_is_edited_and_discard_is_cleared(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    patch_url = f"/api/projects/{project_slug}/lines/{first['id']}"
    client.patch(patch_url, json={"translation": '[[T0]]"Back!"'})
    client.patch(patch_url, json={"translation": " \n[r] "})
    with db_for(project_slug) as db:
        revs = db.query(Revision).filter(Revision.line_id == first["id"]).order_by(Revision.id).all()
    url = f"/api/projects/{project_slug}/lines/{first['id']}/history"
    entries = client.get(url).json()["entries"]
    assert len(entries) == 2
    cleared, edited = entries[0], entries[1]
    assert cleared["id"] == str(revs[1].id)
    assert edited["id"] == str(revs[0].id)
    assert cleared["stage"] == "human" and cleared["author"] == "human" and cleared["action"] == "cleared"
    assert cleared["note"] is None and cleared["text"] == ""
    assert edited["stage"] == "human" and edited["author"] == "human" and edited["action"] == "edited"
    assert edited["note"] is None and edited["text"] == '[[T0]]"Back!"'


def test_history_is_newest_first_and_a_response_beats_a_revision_at_the_same_time(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        db.add(Revision(line_id=first["id"], stage="human", author="human", text="r1", created_at=datetime(2026, 10, 22, 10, tzinfo=UTC)))
        db.add(Revision(line_id=first["id"], stage="human", author="human", text="r2", created_at=datetime(2026, 10, 22, 16, tzinfo=UTC)))
        db.add(Revision(line_id=first["id"], stage="human", author="human", text="r3", created_at=datetime(2026, 10, 22, 12, tzinfo=UTC)))
        db.commit()
    url = f"/api/projects/{project_slug}/lines/{first['id']}/history"
    entries = client.get(url).json()["entries"]
    assert [e["text"] for e in entries] == ["r2", "r3", "r1"]

    t_same = datetime(2026, 10, 22, 18, tzinfo=UTC)
    with db_for(project_slug) as db:
        db.add(Revision(line_id=first["id"], stage="human", author="human", text="rev_same", created_at=t_same))
        db.add(AiResponse(line_id=first["id"], stage="review", author="api:m", action="kept", note="resp_same", created_at=t_same))
        db.commit()
    entries = client.get(url).json()["entries"]
    assert entries[0]["action"] == "kept" and entries[0]["note"] == "resp_same"
    assert entries[1]["action"] == "edited" and entries[1]["text"] == "rev_same"


def test_history_text_is_raw_when_the_source_no_longer_parses(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        rev = Revision(line_id=first["id"], stage="draft", author="api:m", text='[voice storage="s01"]"Get back!"')
        db.add(rev)
        db.flush()
        db.add(AiResponse(line_id=first["id"], stage="draft", author="api:m", action="translated", note="Kept the tag.", revision_id=rev.id))
        db.commit()
    config = client.get(f"/api/projects/{project_slug}").json()["parser_config"]
    client.patch(f"/api/projects/{project_slug}", json={"parser_config": {**config, "skip_blocks": [["voice", "endvoice"]]}})
    url = f"/api/projects/{project_slug}/lines/{first['id']}/history"
    entries = client.get(url).json()["entries"]
    assert len(entries) == 1
    assert entries[0]["text"] == '[voice storage="s01"]"Get back!"'


def test_history_of_a_missing_line_is_404(client, project_slug):
    url = f"/api/projects/{project_slug}/lines/999999/history"
    res = client.get(url)
    assert res.status_code == 404
    assert res.json()["detail"] == "line not found"


def test_history_reads_only(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        rev = Revision(line_id=first["id"], stage="draft", author="api:m", text='[voice storage="s01"]"Get back!"')
        db.add(rev)
        db.flush()
        db.add(AiResponse(line_id=first["id"], stage="draft", author="api:m", action="translated", note="Kept the tag.", revision_id=rev.id))
        db.commit()
        rev_count_before = db.query(Revision).count()
        resp_count_before = db.query(AiResponse).count()
        line_before = db.get(Line, first["id"])
        trans_before, status_before = line_before.translation, line_before.status
    url = f"/api/projects/{project_slug}/lines/{first['id']}/history"
    res = client.get(url)
    assert res.status_code == 200
    with db_for(project_slug) as db:
        assert db.query(Revision).count() == rev_count_before
        assert db.query(AiResponse).count() == resp_count_before
        line_after = db.get(Line, first["id"])
        assert line_after.translation == trans_before
        assert line_after.status == status_before


def test_history_ids_are_distinct_strings_and_stable(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    line_id = first["id"]
    with db_for(project_slug) as db:
        draft_rev = Revision(line_id=line_id, stage="draft", author="api:m", text="Draft text", created_at=datetime(2026, 10, 22, 10, tzinfo=UTC))
        db.add(draft_rev)
        db.flush()
        draft_rev_id = draft_rev.id
        db.add(AiResponse(line_id=line_id, stage="draft", author="api:m", action="translated", note="Draft note", revision_id=draft_rev.id, created_at=datetime(2026, 10, 22, 10, tzinfo=UTC)))
        kept = AiResponse(line_id=line_id, stage="review", author="api:m", action="kept", note="Kept note", created_at=datetime(2026, 10, 22, 11, tzinfo=UTC))
        db.add(kept)
        db.commit()
        kept_id = kept.id

    client.patch(f"/api/projects/{project_slug}/lines/{line_id}", json={"translation": "Human text"})
    with db_for(project_slug) as db:
        human_rev = db.query(Revision).filter(Revision.line_id == line_id, Revision.stage == "human").one()
        human_rev_id = human_rev.id

    url = f"/api/projects/{project_slug}/lines/{line_id}/history"
    res1 = client.get(url).json()["entries"]
    res2 = client.get(url).json()["entries"]
    ids1 = [e["id"] for e in res1]
    ids2 = [e["id"] for e in res2]
    assert ids1 == ids2
    expected_ids = {str(draft_rev_id), f"a{kept_id}", str(human_rev_id)}
    assert set(ids1) == expected_ids
    assert len(ids1) == 3
    assert all(isinstance(x, str) for x in ids1)


def test_history_ids_stay_distinct_when_two_responses_share_a_revision(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    line_id = first["id"]
    with db_for(project_slug) as db:
        rev = Revision(line_id=line_id, stage="draft", author="api:m", text='[voice storage="s01"]"Shared text"')
        db.add(rev)
        db.flush()
        rev_id = rev.id
        resp1 = AiResponse(line_id=line_id, stage="draft", author="api:m", action="translated", revision_id=rev.id, created_at=datetime(2026, 10, 22, 10, tzinfo=UTC))
        resp2 = AiResponse(line_id=line_id, stage="review", author="api:m", action="flagged", revision_id=rev.id, created_at=datetime(2026, 10, 22, 11, tzinfo=UTC))
        db.add(resp1)
        db.add(resp2)
        db.commit()
        second_id = resp2.id

    url = f"/api/projects/{project_slug}/lines/{line_id}/history"
    entries = client.get(url).json()["entries"]
    assert [e["id"] for e in entries] == [f"a{second_id}", str(rev_id)]
    assert entries[0]["text"] == '[[T0]]"Shared text"'
    assert entries[1]["text"] == '[[T0]]"Shared text"'


def test_lines_carry_character_id(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    with db_for(project_slug) as db:
        line0 = db.get(Line, items[0]["id"])
        line0.character_id = 42
        db.commit()
    res = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    assert res[0]["character_id"] == 42
    assert res[1]["character_id"] is None


def seed_queue(client, slug, db_for) -> list[int]:
    items = client.get(f"/api/projects/{slug}/lines").json()["items"]
    ids = [i["id"] for i in items]
    with db_for(slug) as db:
        l0 = db.get(Line, ids[0])
        l0.status, l0.translation, l0.qc_status = "drafted", "x", "error"
        l0.qc_issues = [
            {"rule": "TAG_PRESERVATION", "message": 'Missing tag [voice storage="s01"]', "severity": "error"},
            {"rule": "TAG_PRESERVATION", "message": "Extra tag [l]", "severity": "error"},
        ]
        l1 = db.get(Line, ids[1])
        l1.status, l1.translation, l1.qc_status = "drafted", "x", "error"
        l1.qc_issues = [{"rule": "TAG_PRESERVATION", "message": "Malformed tag: unclosed tag", "severity": "error"}]
        l1.flags = [{"stage": "review", "author": "m", "note": "n", "created_at": "t"}]
        l2 = db.get(Line, ids[2])
        l2.translation = None
        l3 = db.get(Line, ids[3])
        l3.translation = None
        l4 = db.get(Line, ids[4])
        l4.translation = None
        l5 = db.get(Line, ids[5])
        l5.status, l5.ordinal, l5.translation = "orphaned", -ids[5], "Old"
        l6 = db.get(Line, ids[6])
        l6.status, l6.translation, l6.qc_status = "drafted", "x", "error"
        l6.qc_issues = [{"rule": "EMPTY_TRANSLATION", "message": "Translation is empty", "severity": "error"}]

        db.add(
            Job(
                stage="draft",
                status="done_with_errors",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[
                    {"line_ids": [ids[2]], "error": "Runner error: HTTP 401: bad key"},
                    {"line_ids": [ids[3]], "error": "Invalid reply: no line 2"},
                    {"line_ids": [ids[4]], "error": reimport_message("unclosed ruby block")},
                ],
            )
        )
        db.commit()
    return ids


def test_needs_you_counts_count_each_group_once_per_line(client, project_slug, db_for):
    seed_queue(client, project_slug, db_for)
    res = client.get(f"/api/projects/{project_slug}/triage/counts")
    assert res.status_code == 200
    assert res.json() == {
        "total": 7,
        "groups": [
            {"key": "tag-problem", "label": "Tag problem", "count": 2},
            {"key": "flag", "label": "Flag", "count": 1},
            {"key": "invalid-reply", "label": "Invalid reply", "count": 1},
            {"key": "runner-error", "label": "Runner error", "count": 1},
            {"key": "empty-translation", "label": "Empty translation", "count": 1},
            {"key": "orphaned", "label": "Orphaned", "count": 1},
            {"key": "reimport-needed", "label": "Re-import needed", "count": 1},
        ],
        "terms": [],
    }


def test_reason_filter_lists_a_line_under_every_group_it_is_in(client, project_slug, db_for):
    ids = seed_queue(client, project_slug, db_for)
    expectations = {
        "tag-problem": [ids[0], ids[1]],
        "flag": [ids[1]],
        "invalid-reply": [ids[3]],
        "runner-error": [ids[2]],
        "empty-translation": [ids[6]],
        "orphaned": [ids[5]],
        "reimport-needed": [ids[4]],
    }
    for key, expected_ids in expectations.items():
        res = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true", "reason": key})
        assert res.status_code == 200
        body = res.json()
        assert [i["id"] for i in body["items"]] == expected_ids
        assert body["total"] == len(expected_ids)
        if key == "flag":
            l1_item = body["items"][0]
            assert l1_item["reasons"] == ["Malformed tag", "Flag"]


def test_counts_agree_with_the_filter_and_the_project_progress(client, project_slug, db_for):
    seed_queue(client, project_slug, db_for)
    counts = client.get(f"/api/projects/{project_slug}/triage/counts").json()
    for group in counts["groups"]:
        filtered = client.get(
            f"/api/projects/{project_slug}/lines", params={"needs_you": "true", "reason": group["key"]}
        ).json()
        assert filtered["total"] == group["count"]
    unfiltered = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()
    assert counts["total"] == unfiltered["total"]
    progress = client.get(f"/api/projects/{project_slug}").json()["progress"]
    assert counts["total"] == progress["needs_you"]


def test_counts_of_an_empty_queue(client, project_slug):
    counts = client.get(f"/api/projects/{project_slug}/triage/counts").json()
    assert counts == {"total": 0, "groups": [], "terms": []}
    filtered = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true", "reason": "flag"}).json()
    assert filtered == {"total": 0, "items": []}


def test_reason_is_validated(client, project_slug):
    res_bad_reason = client.get(
        f"/api/projects/{project_slug}/lines", params={"needs_you": "true", "reason": "nope"}
    )
    assert res_bad_reason.status_code == 422
    assert res_bad_reason.json()["detail"] == "unknown reason"

    res_no_needs_you = client.get(f"/api/projects/{project_slug}/lines", params={"reason": "flag"})
    assert res_no_needs_you.status_code == 422
    assert res_no_needs_you.json()["detail"] == "reason needs needs_you"


def test_sent_back_flag_is_its_own_reason(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    ids = [i["id"] for i in items]
    with db_for(project_slug) as db:
        l0 = db.get(Line, ids[0])
        l0.status, l0.translation = "drafted", "x"
        l0.flags = [{"stage": "spot-check", "author": "human", "note": "wrong name", "created_at": "2026-10-26T00:00:00Z"}]
        l1 = db.get(Line, ids[1])
        l1.status, l1.translation = "drafted", "x"
        l1.flags = [{"stage": "review", "author": "human", "note": "wrong name", "created_at": "2026-10-26T00:00:00Z"}]
        db.commit()

    res = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()
    items_by_id = {item["id"]: item for item in res["items"]}
    assert items_by_id[ids[0]]["reasons"] == ["Sent back"]
    assert items_by_id[ids[1]]["reasons"] == ["Flag"]

    counts = client.get(f"/api/projects/{project_slug}/triage/counts").json()
    assert counts["groups"] == [
        {"key": "flag", "label": "Flag", "count": 1},
        {"key": "sent-back", "label": "Sent back", "count": 1},
    ]

    filtered = client.get(
        f"/api/projects/{project_slug}/lines", params={"needs_you": "true", "reason": "sent-back"}
    ).json()
    assert filtered["total"] == 1
    assert [item["id"] for item in filtered["items"]] == [ids[0]]


def test_line_id_in_survives_more_ids_than_sqlite_binds(db):
    assert db.query(Line.id).filter(line_id_in(range(300_000), "ids")).all() == []
    assert db.query(Line.id).filter(line_id_in([], "ids")).all() == []


def test_qc_warnings_have_labels_and_groups(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    with db_for(project_slug) as db:
        l1, l2, l3, l4 = (db.get(Line, items[i]["id"]) for i in range(4))
        l1.status, l1.translation, l1.qc_status = "drafted", "あ", "warning"
        l1.qc_issues = [{"rule": "RESIDUAL_JAPANESE", "message": "Japanese text left: あ", "severity": "warning", "key": ""}]
        l2.status, l2.translation, l2.qc_status = "drafted", "。", "warning"
        l2.qc_issues = [{"rule": "JP_PUNCTUATION", "message": "Non-ASCII punctuation: 。", "severity": "warning", "key": ""}]
        l3.status, l3.translation, l3.qc_status = "drafted", "long text", "warning"
        l3.qc_issues = [{"rule": "BOX_OVERFLOW", "message": "Wraps to 4 lines, the box holds 3", "severity": "warning", "key": ""}]
        l4.status, l4.translation, l4.qc_status = "drafted", "text", "warning"
        l4.qc_issues = [{"rule": "GLOSSARY_CONSISTENCY", "message": "Glossary: X should be Y", "severity": "warning", "key": "X"}]
        db.commit()

    got = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()
    labels = {i["id"]: i["reasons"] for i in got["items"]}
    assert labels[items[0]["id"]] == ["Japanese left"]
    assert labels[items[1]["id"]] == ["Punctuation"]
    assert labels[items[2]["id"]] == ["Too long for box"]
    assert labels[items[3]["id"]] == ["Glossary"]

    counts = client.get(f"/api/projects/{project_slug}/triage/counts").json()
    group_keys = [g["key"] for g in counts["groups"]]
    assert "japanese-left" in group_keys
    assert "punctuation" in group_keys
    assert "too-long" in group_keys
    assert "glossary" in group_keys

    too_long = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true", "reason": "too-long"}).json()
    assert [i["id"] for i in too_long["items"]] == [items[2]["id"]]


def seed_terms(client, project_slug, db_for):
    """Lines 0 to 2 wait on 兄さん, line 2 on 縁側 too, line 3 on a term with no entry any more; line 4 is approved."""
    ids = [i["id"] for i in client.get(f"/api/projects/{project_slug}/lines").json()["items"]]
    keys = {0: ["兄さん"], 1: ["兄さん"], 2: ["縁側", "兄さん"], 3: ["昔"], 4: ["縁側"]}
    with db_for(project_slug) as db:
        entries = [GlossaryEntry(source_term="縁側", target_term="veranda"), GlossaryEntry(source_term="兄さん", target_term="Nii-san", category="person")]
        db.add_all(entries)
        for at, terms in keys.items():
            line = db.get(Line, ids[at])
            line.status, line.translation, line.qc_status = "approved" if at == 4 else "drafted", "x", "warning"
            line.qc_issues = [{"rule": "GLOSSARY_CONSISTENCY", "message": f"Glossary: {t} should be Y", "severity": "warning", "key": t}
                              for t in terms]
        other = db.get(Line, ids[5])  # another rule's key is not a term
        other.status, other.translation, other.qc_status = "drafted", "x", "warning"
        other.qc_issues = [{"rule": "BOX_OVERFLOW", "message": "Wraps", "severity": "warning", "key": "兄さん"}]
        db.commit()
        return ids, {e.source_term: e.id for e in entries}


def test_counts_list_the_glossary_terms_that_hold_lines_back(client, project_slug, db_for):
    _, entry_ids = seed_terms(client, project_slug, db_for)
    counts = client.get(f"/api/projects/{project_slug}/triage/counts").json()
    assert counts["terms"] == [
        {"term": "兄さん", "count": 3, "entry_id": entry_ids["兄さん"], "target": "Nii-san", "category": "person"},
        {"term": "昔", "count": 1, "entry_id": None, "target": None, "category": None},
        {"term": "縁側", "count": 1, "entry_id": entry_ids["縁側"], "target": "veranda", "category": "other"},
    ]


def test_a_term_lists_the_lines_it_holds_back(client, project_slug, db_for):
    ids, _ = seed_terms(client, project_slug, db_for)
    for term, expected in {"兄さん": ids[:3], "縁側": [ids[2]], "昔": [ids[3]], "無": []}.items():
        params = {"needs_you": "true", "reason": "glossary", "term": term}
        body = client.get(f"/api/projects/{project_slug}/lines", params=params).json()
        assert ([i["id"] for i in body["items"]], body["total"]) == (expected, len(expected)), term


def test_a_term_needs_the_glossary_reason(client, project_slug):
    for params in ({"term": "兄さん"}, {"term": "兄さん", "needs_you": "true"}, {"term": "兄さん", "needs_you": "true", "reason": "flag"}):
        res = client.get(f"/api/projects/{project_slug}/lines", params=params)
        assert (res.status_code, res.json()["detail"]) == (422, "term needs the glossary reason")


def test_edit_clears_qc_ignored(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        line.qc_ignored = ["BOX_OVERFLOW"]
        db.commit()
    res = client.patch(f"/api/projects/{project_slug}/lines/{first['id']}", json={"translation": "Hello."})
    assert res.status_code == 200
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        assert line.qc_ignored == []


def test_reviewed_line_with_warning_not_in_needs_you(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        line.status = "reviewed"
        line.translation = "Hi。"
        line.qc_status = "warning"
        line.qc_issues = [{"rule": "JP_PUNCTUATION", "message": "Non-ASCII punctuation: 。", "severity": "warning", "key": ""}]
        db.commit()
    res = client.get(f"/api/projects/{project_slug}/lines", params={"needs_you": "true"}).json()
    assert first["id"] not in [i["id"] for i in res["items"]]


def test_review_failed_lines_appear_in_needs_you(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    line_id = first["id"]
    error = "Review failed: Runner error: HTTP 500"
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "drafted"
        line.translation = "Drafted translation"
        line.qc_status = "clean"
        line.qc_issues = []
        line.flags = []
        db.add(
            Job(
                stage="draft",
                status="done_with_errors",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[{"line_ids": [line_id], "error": error}],
            )
        )
        db.commit()

    # In needs_you_filter and reason is "Review failed"
    url = f"/api/projects/{project_slug}/lines"
    res = client.get(url, params={"needs_you": "true"}).json()
    assert [i["id"] for i in res["items"]] == [line_id]
    assert res["items"][0]["reasons"] == ["Review failed"]

    # Detail reasons has kind, label, message
    detail = client.get(f"{url}/{line_id}/detail").json()
    assert detail["reasons"] == [{"kind": "failed", "label": "Review failed", "message": error}]

    # Counted under review-failed group
    counts = client.get(f"/api/projects/{project_slug}/triage/counts").json()
    assert counts["total"] == 1
    assert counts["groups"] == [{"key": "review-failed", "label": "Review failed", "count": 1}]

    # Filtered by reason=review-failed
    filtered = client.get(url, params={"needs_you": "true", "reason": "review-failed"}).json()
    assert [i["id"] for i in filtered["items"]] == [line_id]
    assert filtered["total"] == 1

    # Leaves queue once approved
    approve_res = client.post(f"{url}/{line_id}/approve")
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0

    # Leaves queue when a later pipeline job's log lacks it
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "drafted"
        db.add(
            Job(
                stage="draft",
                status="done",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[],
            )
        )
        db.commit()
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0


def test_drafted_clean_line_with_plain_invalid_reply_not_in_needs_you(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    line_id = first["id"]
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "drafted"
        line.translation = "Drafted translation"
        line.qc_status = "clean"
        line.qc_issues = []
        line.flags = []
        db.add(
            Job(
                stage="draft",
                status="done_with_errors",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[{"line_ids": [line_id], "error": "Invalid reply: no translation"}],
            )
        )
        db.commit()

    url = f"/api/projects/{project_slug}/lines"
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0
    assert client.get(f"/api/projects/{project_slug}/triage/counts").json()["total"] == 0


def test_review_failed_line_ids_query(db):
    assert review_failed_line_ids(db) == set()
    db.add(
        Job(
            stage="draft",
            status="done_with_errors",
            runner={},
            scope={},
            options={"pipeline": True},
            log=[
                {"line_ids": [10, 20], "error": "Review failed: Runner error: 500"},
                {"line_ids": [30], "error": "Invalid reply: no line"},
            ],
        )
    )
    db.commit()
    assert review_failed_line_ids(db) == {10, 20}




def _response(line_id, stage, action, note, hour):
    return AiResponse(
        line_id=line_id, stage=stage, author="api:m", action=action, note=note,
        created_at=datetime(2026, 10, 22, hour, tzinfo=UTC),
    )


def test_a_review_keep_without_a_note_leaves_the_drafts_note(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        db.add(_response(first["id"], "draft", "translated", "Kept the honorific -san", 10))
        db.add(_response(first["id"], "review", "kept", None, 11))
        db.commit()
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    assert items[0]["note"] == "Kept the honorific -san"


def test_a_review_keep_with_a_note_shows_the_newer_note(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        db.add(_response(first["id"], "draft", "translated", "Kept the honorific -san", 10))
        db.add(_response(first["id"], "review", "kept", "Matches the Japanese", 11))
        db.commit()
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    assert items[0]["note"] == "Matches the Japanese"


def test_review_failed_shows_only_lines_that_still_need_review(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    reviewed_id, waiting_id = items[0]["id"], items[1]["id"]
    error = "Review failed: Invalid reply: no valid entry after one retry"
    with db_for(project_slug) as db:
        for line_id in (reviewed_id, waiting_id):
            line = db.get(Line, line_id)
            line.status, line.translation, line.qc_status, line.qc_issues, line.flags = "drafted", "Drafted", "clean", [], []
            db.add(Revision(line_id=line_id, stage="draft", author="api:m", text="Drafted", created_at=datetime(2026, 10, 22, 10, tzinfo=UTC)))
        # the first line was reviewed after its newest draft revision, the second was not
        db.add(_response(reviewed_id, "review", "kept", None, 11))
        db.add(Job(stage="draft", status="done_with_errors", runner={}, scope={}, options={"pipeline": True},
                   log=[{"line_ids": [reviewed_id, waiting_id], "error": error}]))
        db.commit()

    url = f"/api/projects/{project_slug}/lines"
    queue = client.get(url, params={"needs_you": "true"}).json()
    assert [i["id"] for i in queue["items"]] == [waiting_id]
    assert client.get(f"/api/projects/{project_slug}/triage/counts").json()["groups"] == [
        {"key": "review-failed", "label": "Review failed", "count": 1}
    ]


def test_fluency_failed_lines_appear_in_needs_you(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    line_id = first["id"]
    error = "Fluency failed: Runner error: HTTP 500"
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "drafted"
        line.translation = "Drafted translation"
        line.qc_status = "clean"
        line.qc_issues = []
        line.flags = []
        db.add(
            Job(
                stage="draft",
                status="done_with_errors",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[{"line_ids": [line_id], "error": error}],
            )
        )
        db.commit()

    # In needs_you_filter and reason is "Fluency failed"
    url = f"/api/projects/{project_slug}/lines"
    res = client.get(url, params={"needs_you": "true"}).json()
    assert [i["id"] for i in res["items"]] == [line_id]
    assert res["items"][0]["reasons"] == ["Fluency failed"]

    # Detail reasons has kind, label, message
    detail = client.get(f"{url}/{line_id}/detail").json()
    assert detail["reasons"] == [{"kind": "failed", "label": "Fluency failed", "message": error}]

    # Counted under fluency-failed group
    counts = client.get(f"/api/projects/{project_slug}/triage/counts").json()
    assert counts["total"] == 1
    assert counts["groups"] == [{"key": "fluency-failed", "label": "Fluency failed", "count": 1}]

    # Filtered by reason=fluency-failed
    filtered = client.get(url, params={"needs_you": "true", "reason": "fluency-failed"}).json()
    assert [i["id"] for i in filtered["items"]] == [line_id]
    assert filtered["total"] == 1

    # Leaves queue once approved
    approve_res = client.post(f"{url}/{line_id}/approve")
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0

    # Leaves queue when a later pipeline job's log lacks it
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "drafted"
        db.add(
            Job(
                stage="draft",
                status="done",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[],
            )
        )
        db.commit()
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0


def test_fluency_failed_accepted_line_not_in_needs_you(client, project_slug, db_for):
    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    line_id = first["id"]
    error = "Fluency failed: Runner error: HTTP 500"
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        line.status = "accepted"
        line.translation = "Drafted translation"
        line.qc_status = "clean"
        line.qc_issues = []
        line.flags = []
        db.add(
            Job(
                stage="draft",
                status="done_with_errors",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[{"line_ids": [line_id], "error": error}],
            )
        )
        db.commit()

    url = f"/api/projects/{project_slug}/lines"
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0
    assert client.get(f"/api/projects/{project_slug}/triage/counts").json()["total"] == 0


def test_fluency_failed_shows_only_lines_that_still_need_polish(client, project_slug, db_for):
    items = client.get(f"/api/projects/{project_slug}/lines").json()["items"]
    polished_id, waiting_id = items[0]["id"], items[1]["id"]
    error = "Fluency failed: Invalid reply: no valid entry after one retry"
    with db_for(project_slug) as db:
        for line_id in (polished_id, waiting_id):
            line = db.get(Line, line_id)
            line.status, line.translation, line.qc_status, line.qc_issues, line.flags = "drafted", "Drafted", "clean", [], []
            db.add(Revision(line_id=line_id, stage="draft", author="api:m", text="Drafted", created_at=datetime(2026, 10, 22, 10, tzinfo=UTC)))
        # the first line was polished after its newest draft revision, the second was not
        db.add(_response(polished_id, "fluency", "kept", None, 11))
        db.add(
            Job(
                stage="draft",
                status="done_with_errors",
                runner={},
                scope={},
                options={"pipeline": True},
                log=[{"line_ids": [polished_id, waiting_id], "error": error}],
            )
        )
        db.commit()

    url = f"/api/projects/{project_slug}/lines"
    queue = client.get(url, params={"needs_you": "true"}).json()
    assert [i["id"] for i in queue["items"]] == [waiting_id]
    assert client.get(f"/api/projects/{project_slug}/triage/counts").json()["groups"] == [
        {"key": "fluency-failed", "label": "Fluency failed", "count": 1}
    ]

    # once waiting_id is polished, it leaves the queue too
    with db_for(project_slug) as db:
        db.add(_response(waiting_id, "fluency", "kept", None, 12))
        db.commit()
    assert client.get(url, params={"needs_you": "true"}).json()["total"] == 0


def test_fluency_failed_line_ids_query(db):
    assert fluency_failed_line_ids(db) == set()
    db.add(
        Job(
            stage="draft",
            status="done_with_errors",
            runner={},
            scope={},
            options={"pipeline": True},
            log=[
                {"line_ids": [10, 20], "error": "Fluency failed: Runner error: 500"},
                {"line_ids": [30], "error": "Review failed: Runner error: 500"},
                {"line_ids": [40], "error": "Invalid reply: no line"},
            ],
        )
    )
    db.commit()
    assert fluency_failed_line_ids(db) == {10, 20}


def test_blocked_flag_has_own_needs_you_reason(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/lines"
    ids = [item["id"] for item in client.get(url).json()["items"][:2]]
    with db_for(project_slug) as db:
        blocked = db.get(Line, ids[0])
        blocked.status, blocked.translation = "drafted", "x"
        blocked.flags = [{"stage": "escalate", "kind": "blocked", "note": "blocked"}]
        plain = db.get(Line, ids[1])
        plain.status, plain.translation = "drafted", "x"
        plain.flags = [{"stage": "escalate", "note": "flagged"}]
        db.commit()

    items = client.get(url, params={"needs_you": "true"}).json()["items"]
    by_id = {item["id"]: item for item in items}
    assert by_id[ids[0]]["reasons"] == ["Blocked by prompt filter"]
    assert by_id[ids[1]]["reasons"] == ["Flag"]
    groups = client.get(f"/api/projects/{project_slug}/triage/counts").json()["groups"]
    assert {"key": "blocked", "label": "Blocked by prompt filter", "count": 1} in groups


def test_triage_id_search_finds_orphan(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/lines"
    first = client.get(url).json()["items"][0]
    with db_for(project_slug) as db:
        line = db.get(Line, first["id"])
        line.status, line.ordinal, line.translation = "orphaned", -line.id, "Old"
        db.commit()
    result = client.get(url, params={"needs_you": "true", "q": f"#{first['id']}"}).json()
    assert result["total"] == 1
    assert [item["id"] for item in result["items"]] == [first["id"]]
    assert result["items"][0]["reasons"] == ["Orphaned"]


def test_semantic_editor_and_history_keep_raw_revisions_and_name_indices(client, project_slug, db_for):
    from app.db.models import Project

    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.engine = "hibiki"
        project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
        line = db.query(Line).first()
        line.line_type = "dialogue"
        line.source_raw = "[narrator]は[name]と[code]"
        line.source_hash = "unchanged-hash"
        line.translation = "[narrator] saw [name] [code]"
        line.status = "reviewed"
        db.add(Revision(line_id=line.id, stage="human", author="human", text=line.translation))
        db.commit()
        line_id, ordinal, raw = line.id, line.ordinal, line.source_raw
    url = f"/api/projects/{project_slug}/lines/{line_id}"
    view = client.get(url + "/detail").json()["line"]
    assert view["source"] == "⟪SELF0:first-person⟫は[[T1]]と[[T2]]"
    assert view["translation"] == "⟪SELF0:first-person⟫ saw [[T1]] [[T2]]"
    history = client.get(url + "/history").json()["entries"]
    assert any("⟪SELF0:first-person⟫ saw [[T1]] [[T2]]" in str(entry) for entry in history)
    result = client.patch(url, json={"translation": view["translation"]})
    assert result.status_code == 200
    assert result.json()["qc_status"] == "error"
    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert (line.source_raw, line.source_hash, line.ordinal) == (raw, "unchanged-hash", ordinal)
        assert [r.text for r in db.query(Revision).filter_by(line_id=line_id).order_by(Revision.id)] == [
            "[narrator] saw [name] [code]", "[narrator] saw [name] [code]"
        ]


def test_semantic_mapping_does_not_change_choice_editor(client, project_slug, db_for):
    from app.db.models import Project

    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.engine = "hibiki"
        project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
        line = db.query(Line).first()
        line.line_type, line.source_raw, line.translation = "choice", "[narrator] [name]", "[narrator] [name]"
        db.commit()
        line_id = line.id
    view = client.get(f"/api/projects/{project_slug}/lines/{line_id}/detail").json()["line"]
    assert view["source"] == "[[T0]] [[T1]]"
    assert view["translation"] == "[[T0]] [[T1]]"


def test_lines_by_ids_returns_only_those_lines(client, project_slug):
    rows = client.get(_lines_url(project_slug)).json()["items"]
    wanted = [rows[1]["id"], rows[3]["id"]]
    body = client.get(_lines_url(project_slug), params={"ids": ",".join(map(str, wanted))}).json()
    assert body["total"] == 2 and [r["id"] for r in body["items"]] == wanted


def test_lines_by_ids_leaves_out_orphans(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.status, line.ordinal = "orphaned", -line.id
        db.commit()
        line_id = line.id
    assert client.get(_lines_url(project_slug), params={"ids": str(line_id)}).json()["items"] == []


def test_lines_by_ids_refuses_a_bad_id(client, project_slug):
    res = client.get(_lines_url(project_slug), params={"ids": "3,x"})
    assert (res.status_code, res.json()["detail"]) == (422, "ids must be line ids")


def test_lines_by_ids_refuses_more_than_50(client, project_slug):
    res = client.get(_lines_url(project_slug), params={"ids": ",".join(map(str, range(1, 52)))})
    assert (res.status_code, res.json()["detail"]) == (422, "at most 50 ids")
