"""A translation turned into the strings and commands an `.ast` holds. All text here is invented."""

import pytest

from app.engines.artemis.ast_text import Tag, TextError, choice_row, final, message_rows

BIG, PLAIN = '{"exfont",size="f4"}', '{"exfont"}'


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("plain", "plain"),
        ("$500", " $500"),
        ("costs $5", "costs $5"),
        ("a\tb", "a b"),
        ("\u200b$5", " $5"),
        ("a\u2060b\ufeff", "ab"),
        ("\t$5", " $5"),
        ('"Hi" \\ [world]', '"Hi" \\ [world]'),
        ("\u2665\ufe0f a", "\u2665 a"),
        ("\ufe0f$5", " $5"),
        ("a\u2028b", "a b"),
        ("a\u2029b", "a b"),
        ("e\u0301", "e\u0301"),
    ],
)
def test_final(text, want):
    assert final(text) == want


def test_a_control_character_is_refused():
    with pytest.raises(TextError, match="U\\+0007"):
        final("a\x07b")


@pytest.mark.parametrize("control", ["\x07", "\x0b", "\x85"])
def test_a_control_character_in_a_message_is_not_a_line_break(control):
    with pytest.raises(TextError):
        message_rows(f"a{control}b", [])


def test_rows_split_at_every_line_break():
    assert message_rows("a\r\nb\nc\rd", []) == (("a",), ("b",), ("c",), ("d",))


def test_font_tags_come_back():
    assert message_rows("[T0]BIG[T1] end", [BIG, PLAIN]) == ((Tag(BIG), "BIG", Tag(PLAIN), " end"),)


def test_font_tags_in_two_rows():
    assert message_rows("[T0]a\r\nb[T1]", [BIG, PLAIN]) == ((Tag(BIG), "a"), ("b", Tag(PLAIN)))


def test_a_bracket_that_is_no_tag_stays_text():
    assert message_rows("[world] [T5]", [BIG]) == (("[world] [T5]",),)


def test_a_dollar_after_a_tag():
    assert message_rows("[T0]$5", [BIG]) == ((Tag(BIG), " $5"),)


def test_readings_are_dropped_and_empty_rows_left_out():
    assert message_rows("a《x》\r\n《y》\r\nb", []) == (("a",), ("b",))


def test_a_row_of_only_a_tag_stays_beside_text():
    assert message_rows("[T0]\r\na", [BIG]) == ((Tag(BIG),), ("a",))


@pytest.mark.parametrize("body", ["《x》", "《x》\r\n ", "\u200b", "[T0] \r\n[T0]"])
def test_nothing_left_is_no_rows(body):
    assert message_rows(body, [BIG]) == ()


def test_a_row_of_only_spaces_is_left_out():
    assert message_rows("a\r\n   \r\nb", []) == (("a",), ("b",))


def test_a_row_of_invisible_characters_is_left_out():
    assert message_rows("a\r\n\u200b\r\nb", []) == (("a",), ("b",))


@pytest.mark.parametrize(
    ("body", "want"),
    [
        ("one\r\ntwo", (("one two",),)),
        ("$5", ((" $5",),)),
        ("《x》", ()),
        ("《x》\r\n ", ()),
        ("\u200b", ()),
        ("[T0]", (("[T0]",),)),
        ("a《x》\r\n《y》\r\nb", (("a b",),)),  # a row with only a reading is not a space of its own
    ],
)
def test_choice_row(body, want):
    assert choice_row(body) == want
