import pytest

from app.db.models import Line
from app.translation.repeats import HeldLine, SceneLine, held_lines, repeat_groups
from tests.repeat_helpers import SCENE, add_script


def scene(start, file, texts=SCENE, speaker=None):
    return [SceneLine(start + n, file, ("narration", speaker, text)) for n, text in enumerate(texts)]


def test_ten_matching_lines_in_another_file_link():
    assert repeat_groups(scene(0, 1) + scene(100, 2)) == [[n, 100 + n] for n in range(10)]


@pytest.mark.parametrize("second", [
    scene(100, 2, SCENE[:9]),  # nine lines
    scene(100, 2, speaker="愛"),  # another speaker
    scene(100, 2, [*SCENE[:5], "別", *SCENE[6:]]),  # another line in the middle
    scene(100, 2, SCENE[:5]) + scene(200, 3, SCENE[5:]),  # the run crosses a file end
])
def test_anything_less_than_ten_equal_lines_in_one_file_does_not_link(second):
    assert repeat_groups(scene(0, 1) + second) == []


def test_a_repeat_inside_one_file_links():
    assert repeat_groups(scene(0, 1) + scene(50, 1, ["間"]) + scene(100, 1)) == [[n, 100 + n] for n in range(10)]


def test_a_run_that_overlaps_itself_does_not_link():
    assert repeat_groups(scene(0, 1, ["あ", "い"] * 8)) == []


def test_identical_lines_form_one_group():
    assert repeat_groups(scene(0, 1, ["…………"] * 30)) == [list(range(30))]


def test_three_copies_form_groups_of_three():
    assert repeat_groups(scene(0, 1) + scene(100, 2) + scene(200, 3)) == [[n, 100 + n, 200 + n] for n in range(10)]


def firsts(held):
    return {copy: h.first_id for copy, h in held.items()}


def test_the_later_copy_is_held(db):
    first, copy = add_script(db, "a.ks", SCENE), add_script(db, "b.ks", SCENE)
    held = held_lines(db, {})
    assert firsts(held) == dict(zip(copy, first))
    assert held[copy[3]] == HeldLine(db.get(Line, copy[3]).file_id, 3, first[3])


@pytest.mark.parametrize("a, c, wins", [
    ("accepted", "approved", "c"), ("accepted", "reviewed", "c"), ("drafted", "accepted", "c"),
    ("accepted", "accepted", "a"), ("untranslated", "drafted", "c"), ("orphaned", "drafted", "c"),
])
def test_the_first_copy_is_the_best_line_with_english(db, a, c, wins):
    english = lambda status: {} if status == "untranslated" else {"translation": "E"}
    ids = {"a": add_script(db, "a.ks", SCENE, status=a, **english(a)), "b": add_script(db, "b.ks", SCENE),
           "c": add_script(db, "c.ks", SCENE, status=c, **english(c))}
    held = firsts(held_lines(db, {}))
    assert [held[i] for i in ids["b"]] == ids[wins]
    assert set(held) == set(ids["b"]) | (set(ids["a"]) if a == "untranslated" else set())


def test_a_first_copy_outside_the_scope_needs_english(db):
    outside, inside = add_script(db, "a.ks", SCENE), add_script(db, "b.ks", SCENE)
    scope = {"file_ids": [db.get(Line, inside[0]).file_id]}
    assert held_lines(db, scope) == {}
    db.query(Line).filter(Line.id.in_(outside)).update({"status": "accepted", "translation": "E"})
    assert firsts(held_lines(db, scope)) == dict(zip(inside, outside))


def test_a_line_that_no_longer_parses_is_not_held(db):
    texts = [*SCENE[:4], "い[voice", *SCENE[5:]]
    add_script(db, "a.ks", texts)
    copy = add_script(db, "b.ks", texts)
    assert set(held_lines(db, {})) == set(copy) - {copy[4]}


def test_the_copies_come_in_group_order(db):
    a, b, c = (add_script(db, path, SCENE) for path in ("a.ks", "b.ks", "c.ks"))
    assert list(held_lines(db, {})) == [copy for pair in zip(b, c) for copy in pair]
