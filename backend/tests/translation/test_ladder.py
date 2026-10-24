from app.db.models import Line
from app.translation.ladder import BLOCKED_STEPS, Step, describe_lines, split


def test_describe_lines():
    assert describe_lines([5]) == "line #5"
    assert describe_lines([5, 9]) == "lines #5, #9"
    assert describe_lines([5, 9, 12]) == "lines #5, #9, #12"
    assert describe_lines(list(range(101, 131))) == "30 lines, #101 to #130"


def test_split_halves_in_order():
    items = [Line(id=i, ordinal=i) for i in range(1, 7)]
    left, right = split(items)
    assert [line.id for line in left] == [1, 2, 3]
    assert [line.id for line in right] == [4, 5, 6]


def test_split_of_two_gives_two_singles():
    items = [Line(id=1, ordinal=1), Line(id=2, ordinal=2)]
    left, right = split(items)
    assert [line.id for line in left] == [1]
    assert [line.id for line in right] == [2]


def test_blocked_steps():
    assert BLOCKED_STEPS == (
        Step("4 lines of history", 4, True),
        Step("no history", 0, True),
        Step("no history and no characters block", 0, False),
    )


