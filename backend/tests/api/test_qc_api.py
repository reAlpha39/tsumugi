from dataclasses import asdict

import pytest

from app.api import qc as qc_api
from app.db.models import AiResponse, GlossaryEntry, Job, Line, Project, Revision
from app.projects import parser_config
from app.qc.rules import apply_qc, qc_env, run_qc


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


@pytest.mark.parametrize("status", ["queued", "running", "paused"])
def test_both_routes_409_during_a_run(client, project_slug, db_for, status):
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", options={"pipeline": True}, status=status))
        db.commit()

    res_prev = client.post(f"/api/projects/{project_slug}/qc/recheck/preview")
    assert res_prev.status_code == 409
    assert res_prev.json()["detail"] == "a run is in progress; wait for it to finish"

    res_apply = client.post(f"/api/projects/{project_slug}/qc/recheck")
    assert res_apply.status_code == 409
    assert res_apply.json()["detail"] == "a run is in progress; wait for it to finish"


def test_a_finished_run_does_not_refuse(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", options={"pipeline": True}, status="done"))
        db.commit()

    assert client.post(f"/api/projects/{project_slug}/qc/recheck/preview").status_code == 200
    assert client.post(f"/api/projects/{project_slug}/qc/recheck").status_code == 200


@pytest.mark.parametrize("status", ["queued", "running", "paused"])
def test_a_prepare_job_does_not_refuse(client, project_slug, db_for, status):
    with db_for(project_slug) as db:
        db.add(Job(stage="prepare", options={"prepare": True}, status=status))
        db.commit()

    assert client.post(f"/api/projects/{project_slug}/qc/recheck/preview").status_code == 200
    assert client.post(f"/api/projects/{project_slug}/qc/recheck").status_code == 200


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


def test_fix_punctuation(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "「Hello」 world。"
        apply_qc(line, config)
        assert line.qc_status == "warning"
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert res.status_code == 200
    data = res.json()
    assert data["translation"] == '"Hello" world.'
    assert data["status"] == "drafted"
    assert data["qc_status"] == "clean"
    assert data["qc_issues"] == []

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.translation == '"Hello" world.'
        assert l.status == "drafted"

        revs = db.query(Revision).filter_by(line_id=line_id).all()
        assert len(revs) == 1
        assert revs[0].stage == "qc"
        assert revs[0].author == "rule"
        assert revs[0].text == '"Hello" world.'

        resps = db.query(AiResponse).filter_by(line_id=line_id).all()
        assert len(resps) == 1
        assert resps[0].stage == "qc"
        assert resps[0].author == "rule"
        assert resps[0].action == "fixed"
        assert resps[0].revision_id == revs[0].id
        assert resps[0].note == 'Fixed punctuation: 「 to ", 」 to ", 。 to .'

    # Verify history
    h_res = client.get(f"/api/projects/{project_slug}/lines/{line_id}/history")
    assert h_res.status_code == 200
    entries = h_res.json()["entries"]
    assert len(entries) == 1
    assert entries[0]["stage"] == "qc"
    assert entries[0]["author"] == "rule"
    assert "。 to ." in entries[0]["note"]


def test_fix_keeps_tags(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = '[ruby text="あ。"]Hi。'
        apply_qc(line, config)
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert res.status_code == 200
    data = res.json()
    assert data["translation"] == '[ruby text="あ。"]Hi.'


def test_fix_keeps_an_escaped_bracket(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "Hi [[ok] there。"
        apply_qc(line, config)
        assert [i["rule"] for i in line.qc_issues] == ["JP_PUNCTUATION"]
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")

    assert res.status_code == 200
    assert res.json()["qc_status"] == "clean"
    with db_for(project_slug) as db:
        assert db.get(Line, line_id).translation == "Hi [[ok] there."  # still escaped, not read as a tag


def test_fix_writes_the_escaped_bracket_and_adds_no_tag_issue(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "He said ［maybe］ no。"
        apply_qc(line, config)
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert res.status_code == 200
    data = res.json()
    assert data["translation"] == "He said [maybe] no."  # the response is the grid view, `[[` shown as `[`
    assert data["qc_status"] == "clean"
    assert not [i for i in data["qc_issues"] if i["rule"] == "TAG_PRESERVATION"]

    with db_for(project_slug) as db:
        assert db.get(Line, line_id).translation == "He said [[maybe] no."  # stored escaped


def test_fix_twice_is_409_with_one_revision(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "Hello。"
        apply_qc(line, config)
        line_id = line.id
        db.commit()

    r1 = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert r1.status_code == 200

    r2 = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert r2.status_code == 409

    with db_for(project_slug) as db:
        revs = db.query(Revision).filter_by(line_id=line_id, stage="qc").all()
        assert len(revs) == 1


def test_fix_with_only_an_unmapped_character_is_409(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "a〜b"
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert res.status_code == 409


def test_fix_clears_qc_ignored(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "Hello。"
        line.qc_ignored = ["BOX_OVERFLOW"]
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert res.status_code == 200

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.qc_ignored == []


def test_fix_refused_on_orphaned_and_untranslated(client, project_slug, db_for):
    with db_for(project_slug) as db:
        lines = db.query(Line).filter(Line.line_type == "narration").all()
        lines[0].status = "orphaned"
        lines[0].translation = "Hello。"
        orphan_id = lines[0].id

        lines[1].status = "untranslated"
        lines[1].translation = None
        untranslated_id = lines[1].id
        db.commit()

    r1 = client.post(f"/api/projects/{project_slug}/lines/{orphan_id}/qc/fix-punctuation")
    assert r1.status_code == 409

    r2 = client.post(f"/api/projects/{project_slug}/lines/{untranslated_id}/qc/fix-punctuation")
    assert r2.status_code == 409

    r3 = client.post(f"/api/projects/{project_slug}/lines/{orphan_id}/qc/dismiss", json={"rule": "BOX_OVERFLOW"})
    assert r3.status_code == 409


@pytest.mark.parametrize("status", ["drafted", "reviewed"])
def test_dismiss_a_warning_removes_the_issue_and_keeps_the_status(client, project_slug, db_for, status):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 5
        project.lines_per_box = 1
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = status
        line.translation = "Long text overflow"
        apply_qc(line, config)
        assert line.status == status
        assert line.qc_status == "warning"
        assert any(i["rule"] == "BOX_OVERFLOW" for i in line.qc_issues)
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "BOX_OVERFLOW"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == status
    assert data["qc_status"] == "clean"
    assert data["qc_issues"] == []

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.status == status
        assert l.qc_ignored == ["BOX_OVERFLOW"]
        assert db.query(Revision).filter_by(line_id=line_id).count() == 0
        assert db.query(AiResponse).filter_by(line_id=line_id).count() == 0


def test_dismiss_that_removes_the_only_issue_of_an_accepted_line_leaves_it_accepted(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 5
        project.lines_per_box = 1
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "accepted"
        line.translation = "Long text overflow"
        # stale data: an accepted line that still carries its issue (apply_qc would have demoted it)
        issues = run_qc(line.source_raw, line.translation, config, [], qc_env(db))
        line.qc_issues = [asdict(i) for i in issues]
        line.qc_status = "warning"
        assert [i.rule for i in issues] == ["BOX_OVERFLOW"]
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "BOX_OVERFLOW"})
    assert res.status_code == 200
    assert res.json()["status"] == "accepted"
    assert res.json()["qc_status"] == "clean"

    with db_for(project_slug) as db:
        assert db.get(Line, line_id).status == "accepted"


def test_fix_sends_an_accepted_line_with_a_stale_clean_status_back(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 10
        project.lines_per_box = 1
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "accepted"
        line.translation = "Overflowing long text。"
        line.qc_status = "clean"  # stale: nobody ran QC on this line since the box shrank
        line.qc_issues = []
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")
    assert res.status_code == 200
    data = res.json()
    assert data["translation"] == "Overflowing long text."
    assert [i["rule"] for i in data["qc_issues"]] == ["BOX_OVERFLOW"]
    assert data["status"] == "drafted"

    with db_for(project_slug) as db:
        assert db.get(Line, line_id).status == "drafted"


def test_dismiss_one_glossary_entry_keeps_the_other(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(GlossaryEntry(source_term="リンゴ", target_term="apple"))
        db.add(GlossaryEntry(source_term="バナナ", target_term="banana"))
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.source_raw = "リンゴとバナナ"
        line.translation = "Fruit and fruit."
        apply_qc(line, config)
        assert len(line.qc_issues) == 2
        line_id = line.id
        db.commit()

    res = client.post(
        f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss",
        json={"rule": "GLOSSARY_CONSISTENCY", "key": "リンゴ"},
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["qc_issues"]) == 1
    assert data["qc_issues"][0]["rule"] == "GLOSSARY_CONSISTENCY"
    assert data["qc_issues"][0]["key"] == "バナナ"

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.qc_ignored == ["GLOSSARY_CONSISTENCY:リンゴ"]


def test_dismiss_a_glossary_issue_needs_its_key(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.add(GlossaryEntry(source_term="リンゴ", target_term="apple"))
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.source_raw = "リンゴ"
        line.status = "drafted"
        line.translation = "Fruit."
        apply_qc(line, config)
        assert [i["rule"] for i in line.qc_issues] == ["GLOSSARY_CONSISTENCY"]
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "GLOSSARY_CONSISTENCY"})
    assert res.status_code == 409
    assert "key" in res.json()["detail"]

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.qc_ignored == []
        assert [i["rule"] for i in l.qc_issues] == ["GLOSSARY_CONSISTENCY"]


def test_dismiss_twice_adds_one_entry(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 5
        project.lines_per_box = 1
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "Long text overflow"
        apply_qc(line, config)
        line_id = line.id
        db.commit()

    r1 = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "BOX_OVERFLOW"})
    assert r1.status_code == 200

    r2 = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "BOX_OVERFLOW"})
    assert r2.status_code == 409

    with db_for(project_slug) as db:
        l = db.get(Line, line_id)
        assert l.qc_ignored == ["BOX_OVERFLOW"]


def test_dismiss_an_error_is_409(client, project_slug, db_for):
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        config = parser_config(project)
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.source_raw = '[voice storage="s01"]あ'
        line.status = "drafted"
        line.translation = "Ah"  # missing voice tag
        apply_qc(line, config)
        assert any(i["severity"] == "error" for i in line.qc_issues)
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "TAG_PRESERVATION"})
    assert res.status_code == 409


def test_dismiss_unknown_issue_is_409(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "Plain text."
        line_id = line.id
        db.commit()

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "RESIDUAL_JAPANESE"})
    assert res.status_code == 409


@pytest.fixture
def box_resized_before_the_lock(monkeypatch, db_for, project_slug):
    """Another session widens the box right before the route takes the line's write lock: the window in which
    a glossary or box-size save can land. A route that read the settings earlier would judge by the old box."""
    real = qc_api._locked_line

    def locked_after_a_save(db, line_id):
        with db_for(project_slug) as other:
            other.query(Project).one().chars_per_line = 100
            other.commit()
        return real(db, line_id)

    monkeypatch.setattr(qc_api, "_locked_line", locked_after_a_save)


def _overflowing_punctuation_line(db_for, project_slug) -> int:
    with db_for(project_slug) as db:
        project = db.query(Project).one()
        project.chars_per_line = 10
        project.lines_per_box = 1
        line = db.query(Line).filter(Line.line_type == "narration").first()
        line.status = "drafted"
        line.translation = "Overflowing long text。"
        apply_qc(line, parser_config(project))
        assert {i["rule"] for i in line.qc_issues} == {"BOX_OVERFLOW", "JP_PUNCTUATION"}
        line_id = line.id
        db.commit()
    return line_id


def test_fix_judges_by_the_settings_at_the_time_it_holds_the_lock(
    client, project_slug, db_for, box_resized_before_the_lock
):
    line_id = _overflowing_punctuation_line(db_for, project_slug)

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/fix-punctuation")

    assert res.status_code == 200
    assert res.json()["qc_issues"] == []  # 100 characters a line: it fits


def test_dismiss_judges_by_the_settings_at_the_time_it_holds_the_lock(
    client, project_slug, db_for, box_resized_before_the_lock
):
    line_id = _overflowing_punctuation_line(db_for, project_slug)

    res = client.post(f"/api/projects/{project_slug}/lines/{line_id}/qc/dismiss", json={"rule": "JP_PUNCTUATION"})

    assert res.status_code == 200
    assert res.json()["qc_issues"] == []


def test_fix_dialogue_quotes_adds_missing_quotes_but_never_to_a_persons_line(client, project_slug, db_for):
    with db_for(project_slug) as db:
        speech, done, person, narration = db.query(Line).order_by(Line.ordinal).limit(4).all()
        for line, source, status, text in (
            (speech, "「ね？」", "accepted", "See?"),
            (done, "「うん」", "accepted", '"Yes."'),
            (person, "「いや」", "approved", "No."),  # a person approved it: never touched
            (narration, "朝だ。", "accepted", "Morning."),
        ):
            line.source_raw, line.status, line.translation = source, status, text
        db.commit()
        ids = [speech.id, done.id, person.id, narration.id]

    res = client.post(f"/api/projects/{project_slug}/qc/fix-dialogue-quotes")
    assert res.status_code == 200
    assert res.json() == {"fixed": 1, "line_ids": [ids[0]]}
    with db_for(project_slug) as db:
        assert [db.get(Line, i).translation for i in ids] == ['"See?"', '"Yes."', "No.", "Morning."]
        rev = db.query(Revision).filter_by(line_id=ids[0]).order_by(Revision.id.desc()).first()
        assert (rev.stage, rev.author, rev.text) == ("qc", "rule", '"See?"')
        why = db.query(AiResponse).filter_by(line_id=ids[0], revision_id=rev.id).one()
        assert (why.action, why.note) == ("fixed", "Added the speech's quote marks")
    assert client.post(f"/api/projects/{project_slug}/qc/fix-dialogue-quotes").json() == {"fixed": 0, "line_ids": []}
