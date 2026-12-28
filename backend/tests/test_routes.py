"""Routes of a story: what a save refuses, and what the script names suggest."""

import sqlite3

import pytest

from app.db.models import Project
from app.db.session import close_db, open_db
from app.routes import StoryRoute, check_routes, read_before, suggest_routes


def _route(name, before=(), scripts=()):
    return StoryRoute(name=name, before=list(before), scripts=list(scripts))


@pytest.mark.parametrize("routes, message", [
    ([_route("")], "Give every route a name."),
    ([_route("  ")], "Give every route a name."),
    ([_route("Nana"), _route("Nana")], 'Two routes are named "Nana".'),
    ([_route("Nana"), _route("Nana ")], 'Two routes are named "Nana".'),
    ([_route("Nana", scripts=[1]), _route("Ran", scripts=[1])], "A script can be in one route only."),
    ([_route("Nana", scripts=[1, 1])], "A script can be in one route only."),
    ([_route("Nana", scripts=[9])], "A script in a route is not in this project."),
    ([_route("Nana", ["Prologue"])], '"Nana" reads "Prologue" first, but there is no route "Prologue".'),
    ([_route("Nana", ["Ran"]), _route("Ran", ["Nana"])], '"Nana" and "Ran" wait for each other.'),
    ([_route("Nana", ["Nana"])], '"Nana" and "Nana" wait for each other.'),
])
def test_check_routes_refuses(routes, message):
    with pytest.raises(ValueError) as refused:
        check_routes(routes, {1, 2})
    assert str(refused.value) == message


def test_check_routes_refuses_a_circle_of_three():
    with pytest.raises(ValueError, match="wait for each other"):
        check_routes([_route("A", ["B"]), _route("B", ["C"]), _route("C", ["A"])], set())


def test_check_routes_accepts_no_routes_and_a_sound_list():
    check_routes([], {1})
    check_routes([_route("Prologue", scripts=[1]), _route("Nana", ["Prologue"], [2]),
                  _route("Ran", [" Prologue", "Nana "])], {1, 2, 3})


def _story(name, *routes):
    """The names of the routes read before `name`, for routes given as (name, before)."""
    return [r["name"] for r in read_before([{"name": n, "before": list(before)} for n, before in routes], name)]


def test_a_route_reads_what_its_routes_read_first_too():
    routes = [("Prologue", []), ("Common", ["Prologue"]), ("Nana", ["Common"]), ("Ran", ["Common"])]
    assert _story("Nana", *routes) == ["Prologue", "Common"]
    assert _story("Prologue", *routes) == []


def test_ticks_that_name_every_earlier_route_read_the_same():
    routes = [("Prologue", []), ("Common", ["Prologue"]), ("Nana", ["Common", "Prologue"])]
    assert _story("Nana", *routes) == ["Prologue", "Common"]


def test_the_story_goes_down_one_branch_to_its_end_whatever_order_the_list_has():
    routes = [("Epilogue", ["B", "A end"]), ("Prologue", []), ("A", ["Prologue"]), ("B", ["Prologue"]), ("A end", ["A"])]
    assert _story("Epilogue", *routes) == ["Prologue", "A", "A end", "B"]


def test_a_route_that_depends_on_nothing_is_no_part_of_the_story_of_others():
    routes = [("Side", []), ("Prologue", []), ("Nana", ["Prologue"])]
    assert _story("Nana", *routes) == ["Prologue"]
    assert _story("Side", *routes) == []


def test_a_long_chain_of_routes_is_read_whole():
    routes = [("R0", []), *((f"R{i}", [f"R{i - 1}"]) for i in range(1, 2000))]
    assert _story("R1999", *routes) == [f"R{i}" for i in range(1999)]


def _suggest(*names, lines=20):
    """The suggestion for these script names as (name, before, script names). It must always be one a save accepts."""
    paths = dict(enumerate(names, 1))
    routes = suggest_routes([(i, path, lines) for i, path in paths.items()])
    check_routes(routes, set(paths))
    return [(r.name, r.before, [paths[i] for i in r.scripts]) for r in routes]


def test_suggest_groups_scripts_by_the_letters_before_their_numbers():
    names = ["prologue_01", "nana_a_01", "nana_a_02", "nana_a_h01", "ran_a_1", "ran_a_10", "ran_a_2"]
    assert _suggest(*(f"data/{n}.ks.scn" for n in names)) == [
        ("Prologue", [], ["data/prologue_01.ks.scn"]),
        ("Nana A", ["Prologue"], ["data/nana_a_01.ks.scn", "data/nana_a_02.ks.scn"]),
        ("Ran A", ["Prologue"], ["data/ran_a_1.ks.scn", "data/ran_a_2.ks.scn", "data/ran_a_10.ks.scn"]),
    ]


def test_suggest_cuts_the_shared_start_but_never_inside_a_word():
    assert [r[0] for r in _suggest("dc5_nana_01.ks", "dc5_nagi_01.ks")] == ["Nagi", "Nana"]
    assert [r[0] for r in _suggest("ran_01.ks", "rena_01.ks")] == ["Ran", "Rena"]


def test_suggest_drops_the_words_that_name_no_route_and_joins_the_first_two_left():
    assert _suggest("ev_nana-sub after_b_c_01.ks", "ran.ks") == [
        ("Nana B", [], ["ev_nana-sub after_b_c_01.ks"]), ("Ran", [], ["ran.ks"])]


def test_suggest_reads_names_in_either_case_as_one_group():
    assert _suggest("NANA_1.ks", "nana_2.ks", "ran.ks")[0] == ("Nana", [], ["NANA_1.ks", "nana_2.ks"])


@pytest.mark.parametrize("name", ["op", "common", "共通", "プロローグ", "start"])
def test_suggest_puts_an_opening_group_first(name):
    assert _suggest("anna_01.ks", f"{name}_01.ks") == [
        (name.capitalize(), [], [f"{name}_01.ks"]), ("Anna", [name.capitalize()], ["anna_01.ks"])]


def test_suggest_lists_opening_groups_in_story_order_and_each_reads_the_earlier_ones():
    names = ["common_01", "nana_01", "op_01", "pro_01", "prologue_01", "start_01"]
    openings = ["Pro", "Prologue", "Op", "Start"]
    assert [(name, before) for name, before, _ in _suggest(*names)] == [
        ("Pro", []), ("Prologue", []), ("Op", ["Pro", "Prologue"]), ("Start", ["Pro", "Prologue"]),
        ("Common", openings), ("Nana", [*openings, "Common"])]


def test_suggest_uses_the_whole_name_when_the_shared_start_is_all_it_has():
    assert _suggest("scene_01.ks", "scene_02.ks") == [("Scene", [], ["scene_01.ks", "scene_02.ks"])]
    assert _suggest("nana_01.ks", "nana_02.ks", "nana_b_01.ks") == [
        ("Nana", [], ["nana_01.ks", "nana_02.ks"]), ("B", [], ["nana_b_01.ks"])]


def test_suggest_leaves_out_scripts_without_live_lines_before_it_reads_the_names():
    scripts = [(1, "dc5_nana_01.ks", 20), (2, "dc5_nana_02.ks", 0), (3, "dc5_ran_01.ks", 20), (4, "title.ks", 0)]
    assert suggest_routes(scripts) == [StoryRoute(name="Nana", scripts=[1]), StoryRoute(name="Ran", scripts=[3])]


def test_suggest_leaves_out_a_group_under_20_lines():
    routes = suggest_routes([(1, "prologue_01.ks", 19), (2, "nana_01.ks", 10), (3, "nana_02.ks", 10)])
    assert routes == [StoryRoute(name="Nana", scripts=[2, 3])]  # and nobody waits for the prologue that is left out


def test_suggest_with_names_that_start_with_numbers():
    assert _suggest("0101.ks", "0102.ks", "02²_1.ks") == []
    assert _suggest("01_scene.ks", "02_scene.ks") == [("Scene", [], ["01_scene.ks", "02_scene.ks"])]
    assert _suggest() == []


def test_an_older_database_gains_no_routes_and_the_switch_off(project_ctx):
    path = project_ctx.dir / "project.db"
    close_db(path)
    with sqlite3.connect(path) as conn:
        conn.execute("ALTER TABLE project DROP COLUMN routes")
        conn.execute("ALTER TABLE project DROP COLUMN route_review")
    with open_db(path)() as db:
        project = db.query(Project).one()
        assert project.routes == [] and project.route_review is False
