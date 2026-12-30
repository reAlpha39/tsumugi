from datetime import UTC, datetime

from app.db.models import GlossaryEntry, Line, Project, ScriptFile
from app.qc.recheck import (
    SAMPLE_COUNT,
    RecheckReport,
    preview,
    recheck_lines,
    recheck_terms,
    translated_lines,
)


def _make_line(
    db,
    file_id: int,
    ordinal: int,
    source_raw: str,
    translation: str | None,
    status: str = "accepted",
) -> Line:
    line = Line(
        file_id=file_id,
        ordinal=ordinal,
        line_type="dialogue",
        source_raw=source_raw,
        source_hash="dummy",
        translation=translation,
        status=status,
    )
    db.add(line)
    db.flush()
    return line


def test_preview_writes_nothing(db):
    project = db.query(Project).one()
    project.chars_per_line = 10
    project.lines_per_box = 1
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    line = _make_line(
        db,
        sf.id,
        1,
        source_raw="あ",
        translation="This is a very long line that clearly overflows",
        status="accepted",
    )

    report = preview(db)
    assert isinstance(report, RecheckReport)
    assert report.checked == 1
    assert report.sent_back == 1
    assert report.by_reason == {"Too long for box": 1}
    assert len(report.samples) == 1
    sample = report.samples[0]
    assert sample["line_id"] == line.id
    assert sample["label"] == "Too long for box"
    assert sample["reason"] == "Too long for box"
    assert "Wraps to" in sample["message"]
    assert sample["translation"] == line.translation

    # Database objects must be completely untouched
    db.refresh(line)
    assert line.status == "accepted"
    assert line.qc_status == "clean"
    assert line.qc_issues == []
    db.refresh(project)
    assert project.last_qc_recheck is None


def test_recheck_sends_back_and_records(db):
    project = db.query(Project).one()
    project.chars_per_line = 10
    project.lines_per_box = 1
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    line1 = _make_line(
        db,
        sf.id,
        1,
        source_raw="あ",
        translation="Long sentence one that overflows",
        status="accepted",
    )
    line2 = _make_line(
        db,
        sf.id,
        2,
        source_raw="い",
        translation="Long sentence two that overflows",
        status="accepted",
    )

    lines = translated_lines(db)
    report = recheck_lines(db, lines, cause="box settings")
    assert report.checked == 2
    assert report.sent_back == 2
    assert report.by_reason == {"Too long for box": 2}
    assert report.samples == []

    assert line1.status == "drafted"
    assert line1.qc_status == "warning"
    assert line2.status == "drafted"
    assert line2.qc_status == "warning"

    record = project.last_qc_recheck
    assert record is not None
    assert record["cause"] == "box settings"
    assert record["checked"] == 2
    assert record["sent_back"] == 2
    assert record["by_reason"] == {"Too long for box": 2}
    assert "at" in record


def test_no_record_when_nothing_moves(db):
    project = db.query(Project).one()
    old_record = {
        "at": "2026-10-26T00:00:00+00:00",
        "cause": "initial",
        "checked": 1,
        "sent_back": 1,
        "by_reason": {"Too long for box": 1},
    }
    project.last_qc_recheck = old_record
    project.chars_per_line = 60
    project.lines_per_box = 3
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    _make_line(db, sf.id, 1, source_raw="あ", translation="Short clean text", status="accepted")

    report = recheck_lines(db, translated_lines(db), cause="Re-check QC")
    assert report.checked == 1
    assert report.sent_back == 0
    assert report.by_reason == {}

    db.refresh(project)
    assert project.last_qc_recheck == old_record


def test_reviewed_line_gets_the_warning_but_keeps_its_status(db):
    project = db.query(Project).one()
    project.chars_per_line = 10
    project.lines_per_box = 1
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    line = _make_line(
        db,
        sf.id,
        1,
        source_raw="あ",
        translation="Long sentence that overflows",
        status="reviewed",
    )

    report = recheck_lines(db, [line], cause="Re-check QC")
    assert report.checked == 1
    assert report.sent_back == 0
    assert report.by_reason == {}

    assert line.status == "reviewed"
    assert line.qc_status == "warning"
    assert len(line.qc_issues) == 1
    assert project.last_qc_recheck is None


def test_line_with_two_issues_counts_under_both_reasons(db):
    project = db.query(Project).one()
    project.chars_per_line = 10
    project.lines_per_box = 1
    db.flush()

    db.add(GlossaryEntry(source_term="秤事", target_term="Hakarigoto"))
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    line = _make_line(
        db,
        sf.id,
        1,
        source_raw="「秤事だ」",
        translation="A very long sentence that wraps and lacks term",
        status="accepted",
    )

    report = recheck_lines(db, [line], cause="Re-check QC")
    assert report.checked == 1
    assert report.sent_back == 1
    assert report.by_reason == {"Too long for box": 1, "Glossary": 1}


def test_samples_are_spread_and_capped(db):
    assert SAMPLE_COUNT == 10
    project = db.query(Project).one()
    project.chars_per_line = 10
    project.lines_per_box = 1
    db.flush()

    db.add(GlossaryEntry(source_term="秤事", target_term="Hakarigoto"))
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    # Create 24 accepted lines: 12 box overflow, 12 glossary
    for i in range(1, 13):
        _make_line(
            db,
            sf.id,
            i,
            source_raw=f"Plain source {i}",
            translation="This is an overflowing line for box testing",
            status="accepted",
        )
    for i in range(13, 25):
        _make_line(
            db,
            sf.id,
            i,
            source_raw="「秤事だ」",
            translation="Short",
            status="accepted",
        )

    report = preview(db)
    assert report.checked == 24
    assert report.sent_back == 24
    assert len(report.samples) == 10
    labels = [s["label"] for s in report.samples]
    # Round-robin alternates between the two groups
    assert labels.count("Too long for box") == 5
    assert labels.count("Glossary") == 5
    assert "Glossary" in labels
    unique_ids = {s["line_id"] for s in report.samples}
    assert len(unique_ids) == 10

    # Test with 3 lines
    lines = db.query(Line).all()
    for l in lines[3:]:
        db.delete(l)
    db.flush()

    report_3 = preview(db)
    assert report_3.checked == 3
    assert report_3.sent_back == 3
    assert len(report_3.samples) == 3


def test_a_sample_names_the_reason_its_count_stands_under(db):
    project = db.query(Project).one()
    project.engine = "bgi"
    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()
    _make_line(db, sf.id, 1, source_raw="[b]あ[/b]", translation="Ah")
    _make_line(db, sf.id, 2, source_raw="あ", translation="Smile \U0001f600")

    report = preview(db)

    assert report.sent_back == 2
    # A missing tag is grouped as in Triage; Encoding has no Triage group and keeps its own name.
    assert set(report.by_reason) == {"Tag problem", "Encoding"}
    assert {s["reason"] for s in report.samples} == set(report.by_reason)


def test_empty_project(db):
    report = preview(db)
    assert report.checked == 0
    assert report.sent_back == 0
    assert report.by_reason == {}
    assert report.samples == []

    report_recheck = recheck_lines(db, [], cause="Re-check QC")
    assert report_recheck.checked == 0
    assert report_recheck.sent_back == 0
    assert report_recheck.by_reason == {}
    assert report_recheck.samples == []


def test_unparseable_source_does_not_crash(db):
    project = db.query(Project).one()
    project.parser_config = {"skip_blocks": [["voice", "endvoice"]]}
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    line = _make_line(
        db,
        sf.id,
        1,
        source_raw='@voice storage="s01"\r\n「シロウ」',
        translation="Hello world",
        status="accepted",
    )

    report_prev = preview(db)
    assert report_prev.checked == 1
    assert report_prev.sent_back == 1

    report = recheck_lines(db, [line], cause="parser settings")
    assert report.checked == 1
    assert report.sent_back == 1
    assert line.status == "drafted"
    assert line.qc_status == "error"
    assert any("Re-import needed" in iss["message"] for iss in line.qc_issues)


def test_recheck_terms_only_touches_lines_containing_a_term(db):
    db.add(GlossaryEntry(source_term="秤事", target_term="Hakarigoto"))
    db.flush()

    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()

    line1 = _make_line(
        db,
        sf.id,
        1,
        source_raw="「秤事だ」",
        translation="Hello",
        status="accepted",
    )
    line2 = _make_line(
        db,
        sf.id,
        2,
        source_raw="「こんにちは」",
        translation="Hello",
        status="accepted",
    )

    report = recheck_terms(db, ["秤事", ""], cause="glossary entry")
    assert report.checked == 1
    assert report.sent_back == 1
    assert report.by_reason == {"Glossary": 1}

    assert line1.status == "drafted"
    assert line2.status == "accepted"


def test_recheck_terms_matches_the_masked_source_the_rule_uses(db):
    db.add(GlossaryEntry(source_term="杉並", target_term="Suginami"))
    db.flush()
    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()
    # the raw source never holds 杉並 in a row; the masked plain source does
    line = _make_line(
        db,
        sf.id,
        1,
        source_raw='「[ruby text="すぎ"]杉[ruby text="なみ"]並の話」',
        translation="Hello",
        status="accepted",
    )
    assert "杉並" not in line.source_raw

    report = recheck_terms(db, ["杉並"], cause="glossary entry")

    assert report.checked == 1
    assert report.sent_back == 1
    assert report.by_reason == {"Glossary": 1}
    assert line.status == "drafted"
    assert db.query(Project).one().last_qc_recheck["sent_back"] == 1


def test_recheck_terms_skips_a_source_that_no_longer_parses(db):
    project = db.query(Project).one()
    project.parser_config = {"skip_blocks": [["voice", "endvoice"]]}
    db.add(GlossaryEntry(source_term="シロウ", target_term="Shirou"))
    db.flush()
    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()
    line = _make_line(
        db,
        sf.id,
        1,
        source_raw='@voice storage="s01"\r\n「シロウ」',
        translation="Hello",
        status="accepted",
    )

    report = recheck_terms(db, ["シロウ"], cause="glossary entry")

    assert report.checked == 0
    assert line.status == "accepted"


def test_preview_sends_the_whole_translation_of_a_long_sample(db):
    project = db.query(Project).one()
    project.chars_per_line = 10
    project.lines_per_box = 1
    db.flush()
    sf = ScriptFile(relative_path="test.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()
    long_text = " ".join(f"word{n:02d}" for n in range(30))  # 209 characters
    short_text = "Too long for ten."
    _make_line(db, sf.id, 1, source_raw="あ", translation=long_text, status="accepted")
    _make_line(db, sf.id, 2, source_raw="い", translation=short_text, status="accepted")

    report = preview(db)

    by_line = {s["line_id"]: s["translation"] for s in report.samples}
    assert len(by_line) == 2
    assert sorted(by_line.values(), key=len) == [short_text, long_text]


def test_semantic_recheck_demotes_only_accepted_and_preserves_owner_text(db):
    project = db.query(Project).one()
    project.engine = "hibiki"
    project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
    sf = ScriptFile(relative_path="test.ks", source_sha256="source-hash")
    db.add(sf)
    db.flush()
    lines = [_make_line(db, sf.id, i, "[narrator]は[name]", "[narrator] saw [name]", status)
             for i, status in enumerate(("accepted", "reviewed", "approved"))]
    before = [(line.source_raw, line.source_hash, line.ordinal, line.translation) for line in lines]
    result = recheck_lines(db, lines, "semantic mapping")
    assert result.sent_back == 1
    assert [line.status for line in lines] == ["drafted", "reviewed", "approved"]
    assert all(line.qc_status == "error" for line in lines)
    assert [(line.source_raw, line.source_hash, line.ordinal, line.translation) for line in lines] == before


def test_semantic_mapping_leaves_a_hibiki_choice_with_its_raw_macro_clean(db):
    # A choice keeps the macro as required code: neither the preview nor the re-check may read it as unresolved.
    project = db.query(Project).one()
    project.engine = "hibiki"
    project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
    sf = ScriptFile(relative_path="test.ks", source_sha256="source-hash")
    db.add(sf)
    db.flush()
    line = _make_line(db, sf.id, 1, "[narrator]と行く", "Go with [narrator]")
    line.line_type = "choice"
    db.flush()
    assert preview(db).sent_back == 0
    assert recheck_lines(db, [line], "semantic mapping").sent_back == 0
    assert (line.status, line.qc_status, line.qc_issues) == ("accepted", "clean", [])


def test_unresolved_macro_reads_as_a_tag_problem_in_triage(db):
    from app.api.lines import queue_reasons
    from app.needs_reasons import line_groups, reason_group
    from app.projects import parser_config
    from app.qc.rules import apply_qc

    project = db.query(Project).one()
    project.engine = "hibiki"
    project.parser_config = {"semantic_macros": {"narrator": "first_person"}}
    sf = ScriptFile(relative_path="test.ks", source_sha256="source-hash")
    db.add(sf)
    db.flush()
    line = _make_line(db, sf.id, 1, "[narrator]は[name]", "[narrator] saw [name]", status="drafted")
    apply_qc(line, parser_config(project))
    db.flush()
    labels = queue_reasons(db)[line.id]
    assert labels == ["Untranslated game macro"]
    assert reason_group(labels[0]) == "tag-problem"
    assert line_groups(labels) == {"tag-problem"}


def test_preview_reads_the_lines_box_at_its_font_size(db):
    project = db.query(Project).one()
    project.chars_per_line, project.lines_per_box = 48, 3
    project.parser_config = {**(project.parser_config or {}), "bgi_default_font_size": 36}
    sf = ScriptFile(relative_path="sized.bgi", source_sha256="dummy")
    db.add(sf)
    db.flush()
    sixteen = " ".join(["aaaa"] * 16)
    sized = _make_line(db, sf.id, 1, "あ", sixteen)
    sized.font_size = 45
    _make_line(db, sf.id, 2, "あ", sixteen)
    db.flush()

    report = preview(db)

    assert report.checked == 2 and report.sent_back == 1
    assert report.samples[0]["line_id"] == sized.id
    assert "at font size 45" in report.samples[0]["message"]


def test_preview_and_recheck_agree_with_a_save_on_a_held_you_line(db):
    from app.qc.rules import qc_env
    from tests.test_qc_address import _world

    hero, nana, _, _ = _world(db)
    sf = ScriptFile(relative_path="held.ks", source_sha256="dummy")
    db.add(sf)
    db.flush()
    speech = "「おにいさんの部屋で」"
    first = _make_line(db, sf.id, 1, speech, '"In your room."')
    second = _make_line(db, sf.id, 2, speech, '"In your room."')
    narrated = _make_line(db, sf.id, 3, speech, "In your room.")
    first.character_id = second.character_id = nana.id
    hero_line = _make_line(db, sf.id, 4, "あ", None, status="untranslated")
    hero_line.character_id = hero.id
    first.line_type = second.line_type = "dialogue"
    narrated.line_type = "narration"
    db.flush()
    assert qc_env(db).holders

    assert preview(db).sent_back == 1
    recheck_lines(db, [first, second, narrated], "test")
    assert [l.status for l in (first, second, narrated)] == ["accepted", "accepted", "drafted"]
