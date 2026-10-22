from app.db.models import Line
from app.engines.kirikiri.ks_parser import ParserConfig
from app.qc.rules import Issue, apply_qc, qc_status, run_qc
from tests.fixtures import SAMPLE_CONFIG

SRC = '@voice storage="s01"\r\n「シロウ」'


def test_tag_preserved_clean():
    assert run_qc(SRC, '[voice storage="s01"]"Shirou"', SAMPLE_CONFIG, []) == []


def test_missing_tag_is_error():
    (i,) = run_qc(SRC, '"Shirou"', SAMPLE_CONFIG, [])
    assert (i.rule, i.severity, i.message) == ("TAG_PRESERVATION", "error", 'Missing tag [voice storage="s01"]')


def test_extra_tag_is_error():
    (i,) = run_qc("「あ」", "[wait time=5]hi", SAMPLE_CONFIG, [])
    assert (i.rule, i.severity, i.message) == ("TAG_PRESERVATION", "error", "Extra tag [wait time=5]")


def test_duplicated_tag_counts_each_extra_occurrence():
    issues = run_qc("「あ」[l]", "hi[l][l]", SAMPLE_CONFIG, [])
    assert [i.message for i in issues] == ["Extra tag [l]"]


def test_stray_placeholder_is_error():
    (i,) = run_qc(SRC, '[voice storage="s01"]hi [[T3]]', SAMPLE_CONFIG, [])
    assert (i.rule, i.message) == ("TAG_PRESERVATION", "Unknown placeholder [[T3]]")


def test_empty_translation_error_and_ignored_rules_skipped():
    got = run_qc(SRC, " ", SAMPLE_CONFIG, ["TAG_PRESERVATION"])
    assert [(i.rule, i.message) for i in got] == [("EMPTY_TRANSLATION", "Translation is empty")]


def test_no_translation_is_not_checked():
    assert run_qc(SRC, None, SAMPLE_CONFIG, []) == []


def test_reflow_tags_not_checked():
    assert run_qc("あ[r]い", "A B", SAMPLE_CONFIG, []) == []


def test_translation_starting_with_at_is_text():
    assert run_qc("「あ」", "@home", SAMPLE_CONFIG, []) == []


def test_unparseable_translation_is_a_tag_issue_not_a_crash():
    (i,) = run_qc("「あ」", "hi [wait time=5", SAMPLE_CONFIG, [])
    assert (i.rule, i.severity) == ("TAG_PRESERVATION", "error")
    assert i.message == "Malformed tag: unclosed tag"


def test_source_that_no_longer_parses_is_an_error_not_a_crash():  # parser_config changed since the import
    config = ParserConfig.from_dict({"skip_blocks": [["voice", "endvoice"]]})
    (i,) = run_qc(SRC, '"Shirou"', config, [])
    assert (i.rule, i.severity) == ("TAG_PRESERVATION", "error")
    assert i.message == "Re-import needed: the source no longer parses with the parser settings (unclosed voice block)"


def test_qc_status():
    warn = Issue("X", "m", "warning")
    err = Issue("Y", "m", "error")
    assert qc_status([]) == "clean"
    assert qc_status([warn]) == "warning"
    assert qc_status([warn, err]) == "error"


def test_apply_qc_sets_status_and_issue_dicts():
    line = Line(source_raw=SRC, translation='"Shirou"', qc_ignored=[])
    apply_qc(line, SAMPLE_CONFIG)
    assert line.qc_status == "error"
    assert line.qc_issues == [
        {"rule": "TAG_PRESERVATION", "message": 'Missing tag [voice storage="s01"]', "severity": "error"}
    ]
    line.translation = '[voice storage="s01"]"Shirou"'
    apply_qc(line, SAMPLE_CONFIG)
    assert (line.qc_status, line.qc_issues) == ("clean", [])


def test_apply_qc_honours_qc_ignored():
    line = Line(source_raw=SRC, translation='"Shirou"', qc_ignored=["TAG_PRESERVATION"])
    apply_qc(line, SAMPLE_CONFIG)
    assert (line.qc_status, line.qc_issues) == ("clean", [])
