import pytest

from app.engines.bgi.encoding import unstorable
from app.engines.nscripter2.english import answer, cells, message, name, rows


@pytest.mark.parametrize(("stored", "shown", "written"), [
    ("Yes♥\ufe0f no❤ so♡", ["Yes♥ no♥ so♥"], "Yes〓 no〓 so〓"),
    ("Q&A {x} C:\\d", ["Q＆A ｛x｝ C:＼d"], "Q＆A ｛x｝ C:＼d"),
    ("wait_ ", ["wait＿"], "wait＿"),
    ("she_ said", ["she_ said"], "she_ said"),
    ("a《b》c", ["ac"], "ac"),
    ("[[note] x", ["[note] x"], "[note] x"),
    ("café – x", ["cafe - x"], "cafe - x"),
    ("line\nbreak　x", ["line break x"], "line break x"),
    ("  ", [], ""),
    ("《あ》", [], ""),
])
def test_a_message(stored, shown, written):
    assert (rows(stored, 59), message(stored, 59)) == (shown, written)


@pytest.mark.parametrize(("stored", "width", "expected"), [
    ("aaaa bbbb", 9, ["aaaa bbbb"]),
    ("aaaa bbbb_", 9, ["aaaa", "bbbb＿"]),  # the wide mark no longer fits, and an overfull row stops the game
    ("[[note] abcd", 9, ["[note]", "abcd"]),  # text in brackets counts in full
    ("Q&A abc", 7, ["Q＆A", "abc"]),
    ("…… ab", 7, ["…… ab"]),
    ("…… ab", 6, ["……", "ab"]),
    ("♥♥ ab", 6, ["♥♥", "ab"]),
    ("an extraordinarily", 9, ["an", "extraordinarily"]),
])
def test_rows_are_wrapped_in_cells_after_the_replacements(stored, width, expected):
    assert rows(stored, width) == expected


def test_cells_counts_the_text_it_is_given():
    assert cells("a[[…♥〓") == 9


def test_message_rows_are_joined_with_the_games_own_break():
    assert message("aaaa bbbb", 5) == "aaaa\\nbbbb"


@pytest.mark.parametrize(("stored", "expected"), [
    ('He said "go"; A/B & C\\D♥', "He said ”go”； A／B ＆ C＼D"),
    ("Yes\nno", "Yes no"), ("♥\ufe0f", ""), ("[[a] b", "[a] b"),
    ("a《b》c é", "ac e"),
])
def test_an_answer(stored, expected):
    assert answer(stored) == expected


@pytest.mark.parametrize(("english", "expected"), [
    ('Nurse/"A" [B]\\&', "Nurse／”A” ［B］＼＆"), ("  Hospital  Nurse ", "Hospital Nurse"), (" ", ""),
    ("Chloé", "Chloe"),
])
def test_a_name(english, expected):
    assert name(english) == expected


def test_everything_written_can_be_stored():
    text = "".join(map(chr, range(32, 127))) + "♥❤♡"
    assert unstorable(message(text, 59) + answer(text) + name("".join(map(chr, range(32, 127))))) == []
