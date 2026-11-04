"""Writing a translation into the `.dat.csv` text map: `escape` and `fill_csv`.

Measured with `siglus-ssu` 0.5.8 on a copy of a real `Scene.pck`: the CSV is UTF-8 with a BOM, its header is
`index,kind,original,replacement`, it is written by Python's `csv.writer` with the default dialect, and the tool
refuses the whole file (`text mismatch`) when a row's `original` no longer matches the `.dat`. So every field but a
named row's `replacement` has to come back exactly as it was read.
"""

import csv
import io

import pytest

from app.engines.siglus.textmap import CsvError, CsvRow, escape, fill_csv, read_rows, unescape

HEADER = "index,kind,original,replacement\n"
SANA = HEADER + "0,3,_00ef_ny,_00ef_ny\n" + '1,3,"【サナ】「さむっ…」",\n' + "2,1,駅前で震える,\n"


def raw_fields(text: str) -> list[list[str]]:
    """The CSV's records as read, no header check and no unescaping."""
    return list(csv.reader(io.StringIO(text, newline="")))


def test_escape_inverts_unescape():
    for text in ["a\nb", "back\\slash", "\\n", "\t\r", "\ud800x"]:
        assert unescape(escape(text)) == text
    assert escape("a\nb\\c\td\r") == "a\\nb\\\\c\\td\\r"
    assert escape("\ud800") == "\\uD800"


def test_fill_csv_replaces_only_named_rows():
    rows = read_rows(fill_csv(SANA, {1: '【Sana】"So cold..."'}))
    assert rows[1].replacement == '【Sana】"So cold..."'
    assert rows[1].original == "【サナ】「さむっ…」"
    assert rows[0].replacement == rows[0].original == "_00ef_ny"
    assert rows[2] == CsvRow(2, 1, "駅前で震える", "")


def test_fill_csv_writes_untouched_fields_verbatim():
    text = HEADER + "0,1,abc\\x41\\\\n,\n"
    before, after = raw_fields(text), raw_fields(fill_csv(text, {0: "abc"}))
    assert after[1] == before[1][:3] + ["abc"]
    # An unknown escape and a literal backslash-n pair do not survive a decode/encode, which is why the raw field is
    # written back as read: the tool checks `original` against the `.dat` and refuses the file on a mismatch.
    assert escape(unescape(before[1][2])) != before[1][2]


def test_a_newline_in_a_replacement_is_escaped():
    text = fill_csv(SANA, {2: "a\nb"})
    field = raw_fields(text)[3][3]
    assert field == "a\\nb"
    assert "\n" not in field
    assert read_rows(text)[2].replacement == "a\nb"


def test_an_index_that_is_not_in_the_file_raises():
    with pytest.raises(ValueError, match="row 7 is not in the csv"):
        fill_csv(SANA, {7: "x"})


def test_fill_csv_refuses_a_wrong_header():
    with pytest.raises(CsvError, match="index,kind,original,replacement"):
        fill_csv("id,kind,original,replacement\n0,1,a,b\n", {0: "x"})
