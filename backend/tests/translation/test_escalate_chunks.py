import random
from types import SimpleNamespace

from app.translation.chunker import make_chunks
from app.translation.escalate import make_escalate_chunks


def _lines(*pairs):
    return [SimpleNamespace(file_id=f, ordinal=o) for f, o in pairs]


def _ordinals(chunks):
    return [[line.ordinal for line in chunk] for chunk in chunks]


def test_groups_hold_one_file():
    chunks = make_escalate_chunks(_lines((1, 1), (2, 2), (1, 3), (2, 4)), 5)

    assert [[(l.file_id, l.ordinal) for l in c] for c in chunks] == [[(1, 1), (1, 3)], [(2, 2), (2, 4)]]


def test_group_holds_at_most_size_lines():
    chunks = make_escalate_chunks(_lines(*[(1, o) for o in range(1, 8)]), 5)

    assert _ordinals(chunks) == [[1, 2, 3, 4, 5], [6, 7]]


def test_a_line_past_the_span_starts_a_group():
    chunks = make_escalate_chunks(_lines((1, 1), (1, 5), (1, 21), (1, 22)), 5, span=20)

    assert _ordinals(chunks) == [[1, 5, 21], [22]]


def test_size_one_matches_make_chunks():
    lines = _lines(*[(f, o) for f in (3, 1, 2) for o in (4, 1, 9, 2)])
    random.Random(7).shuffle(lines)

    assert make_escalate_chunks(lines, 1) == make_chunks(lines, 1)


def test_output_is_in_file_and_position_order():
    lines = _lines((2, 3), (1, 9), (2, 1), (1, 2))
    random.Random(3).shuffle(lines)

    flat = [(l.file_id, l.ordinal) for c in make_escalate_chunks(lines, 5) for l in c]

    assert flat == [(1, 2), (1, 9), (2, 1), (2, 3)]
