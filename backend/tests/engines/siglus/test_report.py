"""Reading what `siglus-ssu` prints, so a build checks its own archive instead of trusting an exit code.

The fixtures in `real_output.py` are 0.5.8's measured output on a real `Scene.pck`.
"""

import pytest

from app.engines.siglus.report import (
    COUNT_KEYS,
    PayloadRow,
    ReportError,
    bad_scenes,
    parse_applied,
    parse_counts,
    parse_payload,
    parse_payload_summary,
    scene_rows,
)

from .real_output import APPLY_OUTPUT, COUNTS_OUTPUT, PAYLOAD_OUTPUT

COUNTS = {"inc_prop": 0, "inc_cmd": 455, "scn_name": 92, "scn_data_index": 92, "scn_data_cnt": 92}
HEADER = "START1      LAST1       SIZE1       START2      LAST2       SIZE2       ID         PAYLOAD     NAME"
UNDERLINE = ("----------  ----------  ----------  ----------  ----------  ----------  ---------  ----------  "
             "----------------------------------------")
COMPARE = ["==== Compare ====", "file1: a.pck", "file2: b.pck"]


def table(*rows: str) -> list[str]:
    """A comparison whose section table holds `rows`, with the underline 0.5.8 prints under the head."""
    return [*COMPARE, "", "Section differences:", HEADER, UNDERLINE, *rows]


def test_parse_counts_reads_the_measured_block():
    assert COUNT_KEYS == ("inc_prop", "inc_cmd", "scn_name", "scn_data_index", "scn_data_cnt")
    assert parse_counts(COUNTS_OUTPUT.splitlines()) == COUNTS


def test_parse_counts_stops_at_the_first_line_that_is_not_indented():
    """The structure rows below the counts block hold names like `inc_prop_list`; nothing past the block is read."""
    lines = ["counts:", "  inc_prop=1  inc_cmd=2", "  scn_name=3  scn_data_index=4  scn_data_cnt=5",
             "0x00000010  0x000943FF      4210  inc_prop_list",
             "inc_prop=999 inc_cmd=999 scn_name=999 scn_data_index=999 scn_data_cnt=999"]
    assert parse_counts(lines) == {"inc_prop": 1, "inc_cmd": 2, "scn_name": 3, "scn_data_index": 4, "scn_data_cnt": 5}


def test_parse_counts_without_a_counts_line_raises():
    with pytest.raises(ReportError, match="counts"):
        parse_counts(["==== Analyze ====", "type: pck"])


def test_parse_counts_names_a_missing_key():
    lines = ["counts:", "  inc_prop=356  inc_cmd=158", "  scn_name=86  scn_data_index=86"]
    with pytest.raises(ReportError, match="scn_data_cnt"):
        parse_counts(lines)


def test_parse_applied_reads_the_measured_output():
    assert parse_applied(APPLY_OUTPUT.splitlines()) == 1


def test_parse_applied_sums_every_applied_line_and_ignores_the_others():
    """A `no changes to apply` line holds "changes" too, and must not be read as one."""
    lines = ["textmap: applied 2 changes", "textmap: map file not found: C:\\tmp\\a03.dat.csv",
             "textmap: a02.dat: no changes to apply", "textmap: applied 3 changes"]
    assert parse_applied(lines) == 5


def test_parse_applied_without_an_applied_line_raises():
    with pytest.raises(ReportError, match="applied"):
        parse_applied(["textmap: a02.dat: no changes to apply"])


def test_parse_payload_reads_the_measured_comparison():
    """The head's dashed underline is not a row, and an embedded source row prints `0020/-` in the ID column."""
    assert parse_payload(PAYLOAD_OUTPUT.splitlines()) == [
        PayloadRow("_000_btn_test", "text_only"),
        PayloadRow("_000_btn_test.ss", "-"),
        PayloadRow("a01シーン０.ss", "-"),
    ]


def test_parse_payload_skips_the_head_underline():
    """0.5.8 prints a dashed line under the head; read as a row it fails every real build."""
    assert parse_payload(table()) == []
    assert parse_payload(table(
        "0x00005B4C  0x00006560        2581  0x00005B4C  0x00006572        2599  -          text_only   a01")) == [
        PayloadRow("a01", "text_only")]


def test_bad_scenes_ignores_an_embedded_source_row():
    """The `.ss` rows have no payload of their own, which is not a difference in a scene."""
    assert bad_scenes(parse_payload(PAYLOAD_OUTPUT.splitlines())) == []


def test_bad_scenes_ignores_a_source_row_whatever_its_name():
    """A real archive embeds `Gameexe.ini` beside its `.ss` chunks, so the name cannot say what a `-` row is."""
    rows = parse_payload(table(
        "0x001B2FD0  0x001B7A31       68904  -           -                    0  -          -           Gameexe.ini"))
    assert bad_scenes(rows) == []


def test_scene_rows_keeps_exactly_the_rows_the_summary_counts():
    """`same + text_only` counts scenes, and only a `same`/`text_only` row is one: a `-` row is a source or an
    unavailable scene, and the summary counts the second kind under `unavailable`."""
    rows = parse_payload(PAYLOAD_OUTPUT.splitlines())
    assert scene_rows(rows) == [PayloadRow("_000_btn_test", "text_only")]
    summary = parse_payload_summary(PAYLOAD_OUTPUT.splitlines())
    assert summary["same"] + summary["text_only"] == len(scene_rows(rows))


def test_a_name_with_a_space_is_kept_whole():
    rows = parse_payload(table(
        "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -  real_diff  a 02"))
    assert rows == [PayloadRow("a 02", "real_diff")]


def test_bad_scenes_compares_the_payload_without_case():
    assert bad_scenes([PayloadRow("a06", "SAME"), PayloadRow("a07", "Text_Only")]) == []


def test_bad_scenes_names_every_row_that_is_not_same_or_text_only():
    rows = parse_payload(table(
        "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          same        a01",
        "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          text_only   a02",
        "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          real_diff   a03",
        "0x00094417  0x00095488        4210  -           -                    0  -          -           a04",
        "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          INCOMPLETE  a05",
        "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          real_diff   x.inc",
        "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          real_diff   y.SS",
    ))
    assert [row.name for row in bad_scenes(rows)] == ["a03", "a05", "x.inc", "y.SS"]


def test_parse_payload_without_a_comparison_raises():
    with pytest.raises(ReportError, match="no comparison in the output"):
        parse_payload(["==== Analyze ====", "type: pck"])


def test_parse_payload_quotes_a_malformed_table_line():
    with pytest.raises(ReportError, match="0x00094417  oops"):
        parse_payload(table("0x00094417  oops"))


def test_parse_payload_without_a_table_is_empty():
    assert parse_payload(COMPARE) == []


def test_parse_payload_with_a_head_and_no_rows_is_empty():
    lines = [*COMPARE, "", "Section differences:", HEADER, UNDERLINE, "",
             "scene_data payload: same=0 text_only=0 real_diff=0 unavailable=0 INCOMPLETE=0"]
    assert parse_payload(lines) == []


def test_parse_payload_reads_an_indented_head():
    rows = parse_payload([*COMPARE, "", "Section differences:", f"  {HEADER}", f"  {UNDERLINE}",
                          "  0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  "
                          "-          real_diff   a01"])
    assert rows == [PayloadRow("a01", "real_diff")]


def test_parse_payload_refuses_rows_without_a_head():
    """Rows with no head is the table not parsing, not an archive with nothing to compare."""
    with pytest.raises(ReportError, match="START1"):
        parse_payload([*COMPARE, "", "Section differences:",
                       "0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  "
                       "-          real_diff   a01"])


def test_parse_payload_summary_reads_the_measured_line():
    assert parse_payload_summary(PAYLOAD_OUTPUT.splitlines()) == {
        "same": 0, "text_only": 1, "real_diff": 0, "unavailable": 0, "INCOMPLETE": 0}


def test_parse_payload_summary_without_the_line_raises():
    with pytest.raises(ReportError, match="scene_data payload"):
        parse_payload_summary(COMPARE)
