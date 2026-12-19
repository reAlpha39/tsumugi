import pytest

from app.wrap import box_for, map_visible, visible_len, visible_text, wrap_for_export, wrap_lines


def test_tags_zero_width():
    assert wrap_lines("[voice a]Hello there general Kenobi", 11) == ["[voice a]Hello there", "general", "Kenobi"]


def test_long_word_not_split():
    assert wrap_lines("a supercalifragilistic b", 5) == ["a", "supercalifragilistic", "b"]


def test_export_joins_with_r():
    assert wrap_for_export("The Holy Grail War begins tonight. There is no turning back.", 30) == \
        "The Holy Grail War begins[r]tonight. There is no turning[r]back."


def test_escaped_bracket_counts_one():
    assert visible_len("[[x]") == 3


def test_spaces_inside_a_tag_are_not_break_points():
    # visible text "ab cd ef" is 8 wide; the tag's own spaces and width must not matter
    assert wrap_lines("ab [wait time=100]cd ef", 8) == ["ab [wait time=100]cd ef"]
    assert wrap_lines("ab [wait time=100]cd ef", 7) == ["ab [wait time=100]cd", "ef"]


def test_lone_tag_never_forces_a_break():
    assert wrap_lines("aaaa [l] bbbb", 4) == ["aaaa [l]", "bbbb"]
    assert wrap_lines("aaaa [l]", 4) == ["aaaa [l]"]
    assert wrap_lines("[l] supercalifragilistic", 5) == ["[l] supercalifragilistic"]


def test_visible_text():
    assert visible_text('[voice x="a"]Hi [[ok]') == "Hi [ok]"


def test_map_visible():
    assert map_visible("a。[x 。]b。", str.upper) == "A。[x 。]B。"



@pytest.mark.parametrize(
    "args, expected",
    [
        ((48, 3, 36, 45), (38, 2)),
        ((48, 3, 36, 24), (48, 3)),
        ((48, 3, 36, 36), (48, 3)),
        ((48, 3, None, 45), (48, 3)),
        ((48, 3, 36, None), (48, 3)),
        ((4, 1, 10, 75), (1, 1)),
    ],
)
def test_box_for_shrinks_the_box_for_a_larger_font(args, expected):
    assert box_for(*args) == expected
