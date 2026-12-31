"""Routes of a story: what a save refuses, and what the script names suggest."""

import sqlite3

import pytest

from app.db.models import Project
from app.db.session import close_db, open_db
from app.routes import StoryRoute, check_routes, read_before, reading_order, scope_names, suggest_routes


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


def _suggest(*names, lines=20, h_scenes=False):
    """The suggestion for these script names as (name, before, script names). It must always be one a save accepts."""
    paths = dict(enumerate(names, 1))
    routes = suggest_routes([(i, path, lines) for i, path in paths.items()], h_scenes=h_scenes)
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


@pytest.mark.parametrize("name", ["op", "common", "共通", "main", "プロローグ", "start"])
def test_suggest_puts_an_opening_group_first(name):
    assert _suggest("anna_01.ks", f"{name}_01.ks") == [
        (name.capitalize(), [], [f"{name}_01.ks"]), ("Anna", [name.capitalize()], ["anna_01.ks"])]


def test_suggest_lists_opening_groups_in_story_order_and_each_reads_the_earlier_ones():
    names = ["common_01", "nana_01", "op_01", "pro_01", "prologue_01", "start_01"]
    openings = ["Pro", "Prologue", "Op", "Start"]
    assert [(name, before) for name, before, _ in _suggest(*names)] == [
        ("Pro", []), ("Prologue", []), ("Op", ["Pro", "Prologue"]), ("Start", ["Pro", "Prologue"]),
        ("Common", openings), ("Nana", [*openings, "Common"])]


def test_suggest_reads_main_before_the_heroines_and_leaves_out_their_extra_h_scenes():
    names = ["ain_00", "ain_00_1", "ain_03h", "ain_10ed", "ain_EXh", "main_00", "main_09h", "main_10", "vin_01",
             "vin_EX1h"]
    assert _suggest(*(f"Scn/{n}.ws2" for n in names)) == [
        ("Main", [], ["Scn/main_00.ws2", "Scn/main_10.ws2"]),
        ("Ain", ["Main"], ["Scn/ain_00.ws2", "Scn/ain_00_1.ws2", "Scn/ain_10ed.ws2"]),
        ("Vin", ["Main"], ["Scn/vin_01.ws2"]),
    ]


def test_suggest_puts_the_h_scenes_in_their_routes_when_asked_and_changes_nothing_else():
    names = ["ain_00", "ain_03h", "ain_10ed", "ain_EXh", "main_00", "main_09h", "main_10"]
    assert _suggest(*(f"{n}.ws2" for n in names), h_scenes=True) == [
        ("Main", [], ["main_00.ws2", "main_09h.ws2", "main_10.ws2"]),
        ("Ain", ["Main"], ["ain_00.ws2", "ain_03h.ws2", "ain_10ed.ws2"]),  # an extra of its own name is no part of it
    ]


def test_suggest_makes_no_route_of_h_scenes_alone_also_when_asked():
    scripts = [(1, "nana_01.ks", 20), (2, "nana_h01.ks", 20), (3, "nana_h02.ks", 0), (4, "ran_01.ks", 10), (5, "ran_h01.ks", 90)]
    assert suggest_routes(scripts, h_scenes=True) == [StoryRoute(name="Nana", scripts=[1, 2])]


def test_suggest_ends_a_route_name_at_the_scene_number():
    names = ["a01_03_b", "a01_03_a", "b01_01", "01_common_06_koharu", "01_common_06", "yu_02_b_3"]
    assert [(name, scripts) for name, _, scripts in _suggest(*(f"{n}.ks" for n in names))] == [
        ("Common", ["01_common_06.ks", "01_common_06_koharu.ks"]), ("A", ["a01_03_a.ks", "a01_03_b.ks"]),
        ("B", ["b01_01.ks"]), ("Yu", ["yu_02_b_3.ks"])]


def test_suggest_reads_a_japanese_name_behind_a_number_or_a_sign():
    assert _suggest("00共通_010401_00.ks", "01愛子_011101_00.ks", "02雪_05月.ks", "★本編－その１.ks") == [
        ("共通", [], ["00共通_010401_00.ks"]), ("愛子", ["共通"], ["01愛子_011101_00.ks"]),
        ("雪", ["共通"], ["02雪_05月.ks"]), ("本編", ["共通"], ["★本編－その１.ks"])]


def test_suggest_reads_the_earlier_part_of_the_same_route_first():
    names = ["008_com_01", "101_yuki_com_01", "110_yuki_01", "119_yuki_ex01", "201_yukina_01"]
    assert [(name, before) for name, before, _ in _suggest(*(f"{n}.ks" for n in names))] == [
        ("Com", []), ("Yuki Com", ["Com"]), ("Yuki", ["Com", "Yuki Com"]), ("Yuki Ex", ["Com", "Yuki"]),
        ("Yukina", ["Com"])]


@pytest.mark.parametrize("name", ["test", "debug_01", "動作確認", "999_デバッグ", "999_サンプルスクリプト", "999_バストアップテスト"])
def test_suggest_leaves_out_the_developers_test_scripts(name):
    assert [r[0] for r in _suggest("nana_01.ks", "contest_01.ks", f"{name}.ks")] == ["Contest", "Nana"]


def test_suggest_is_empty_when_the_names_place_less_than_half_of_the_story():
    assert _suggest("00_01.ks", "01_01.ks", "02_01.ks", "cd27.ks") == []
    assert [r[0] for r in _suggest("00_01.ks", "cd27.ks")] == ["Cd"]
    assert [r[0] for r in _suggest("a_01h.ks", "a_02h.ks", "nana_01.ks")] == ["Nana"]  # h-scenes do not count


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


def _flow(*jumps, lines=20, h_scenes=False, **sizes):
    """The suggestion for a game whose scripts jump as given ("a_01 > a_02"), as (name, before, script names)."""
    pairs = [[name.strip() for name in jump.split(">")] for jump in jumps]
    ids = {name: i for i, name in enumerate(dict.fromkeys(name for pair in pairs for name in pair), 1)}
    names = {i: name for name, i in ids.items()}
    links: dict[int, list[int]] = {}
    for one, other in (pair for pair in pairs if len(pair) == 2):
        links.setdefault(ids[one], []).append(ids[other])
    routes = suggest_routes([(i, f"{name}.ks", sizes.get(name, lines)) for name, i in ids.items()], links,
                            h_scenes=h_scenes)
    check_routes(routes, set(names))
    return [(r.name, r.before, [names[i] for i in r.scripts]) for r in routes]


def test_a_route_starts_where_the_game_branches_even_when_the_names_are_only_numbers():
    assert _flow("00_1 > 00_2", "00_2 > 01_1", "00_2 > 02_1", "01_1 > 01_2", "02_1 > 02_2") == [
        ("00", [], ["00_1", "00_2"]), ("01", ["00"], ["01_1", "01_2"]), ("02", ["00"], ["02_1", "02_2"])]


def test_numbers_that_follow_each_other_without_a_branch_are_one_route():
    assert _flow("01_1 > 02_1", "02_1 > 03_1") == [("Story", [], ["01_1", "02_1", "03_1"])]


def test_the_common_route_is_found_by_the_jumps_whatever_it_is_called():
    assert _flow("k_1 > k_2", "k_2 > a_1", "k_2 > b_1", "a_1 > a_2") == [
        ("K", [], ["k_1", "k_2"]), ("A", ["K"], ["a_1", "a_2"]), ("B", ["K"], ["b_1"])]


def test_the_way_back_to_a_menu_is_no_part_of_the_story():
    routes = _flow("z_1 > z_2", "z_2 > z_3", "z_3 > z_4", "z_4 > select", "select > a_1", "select > b_1", "a_1 > select", select=0)
    assert routes == [("Z", [], ["z_1", "z_2", "z_3", "z_4"]), ("A", ["Z"], ["a_1"]), ("B", ["Z"], ["b_1"])]


def test_variants_of_a_scene_that_join_again_stay_in_the_route_in_play_order():
    assert _flow("s_1 > s_9", "s_1 > s_2", "s_9 > s_3", "s_2 > s_3") == [("S", [], ["s_1", "s_2", "s_9", "s_3"])]


def test_an_h_scene_a_script_only_calls_stands_right_behind_that_script():
    jumps = ("com_1 > ann_1", "com_1 > bea_1", "ann_1 > ann_2", "ann_2 > ann_3", "ann_1 > ann_h1", "ann_1 > ann_h2",
             "ann_2 > ann_h3", "ann_h3 > ann_h4")
    com, ann, bea = _flow(*jumps, h_scenes=True)
    assert ann == ("Ann", ["Com"], ["ann_1", "ann_h1", "ann_h2", "ann_2", "ann_h3", "ann_h4", "ann_3"])
    assert _flow(*jumps) == [com, ("Ann", ["Com"], ["ann_1", "ann_2", "ann_3"]), bea]


def test_an_h_scene_stays_on_its_side_of_the_ending_without_a_route():
    jumps = "com_1 > com_2", "com_1 > com_h1", "com_2 > ann_1", "com_2 > bea_1", "com_2 > com_3", "com_3 > com_h2"
    routes = {name: scripts for name, _, scripts in _flow(*jumps, h_scenes=True)}
    assert routes["Com"] == ["com_1", "com_h1", "com_2"] and routes["Com End"] == ["com_3", "com_h2"]


def test_an_h_scene_alone_is_no_ending_without_a_route():
    jumps = "com_1 > com_2", "com_2 > ann_1", "com_2 > bea_1", "com_2 > com_h1"
    assert _flow(*jumps, h_scenes=True) == [
        ("Com", [], ["com_1", "com_2", "com_h1"]), ("Ann", ["Com"], ["ann_1"]), ("Bea", ["Com"], ["bea_1"])]


def test_an_h_scene_goes_to_the_ending_with_its_caller_when_the_flow_leaves_it_out():
    names = ["com_1", "com_2", "com_3", "com_h1", "ann_1", "bea_1"]
    scripts = [(i, f"{name}.bgi", 20) for i, name in enumerate(names, 1)]
    flow = {1: [2], 2: [5, 6, 3]}
    routes = {r.name: r.scripts for r in suggest_routes(scripts, {**flow, 3: [4]}, None, flow, h_scenes=True)}
    assert routes == {"Com": [1, 2], "Com End": [3, 4], "Ann": [5], "Bea": [6]}


def test_two_names_the_game_goes_back_and_forth_between_are_one_route():
    assert _flow("main_1 > ev_a_1", "ev_a_1 > main_2", "main_2 > ev_a_2", "ev_a_2 > main_3") == [
        ("Main", [], ["main_1", "ev_a_1", "main_2", "ev_a_2", "main_3"])]


def test_a_scene_several_routes_visit_joins_none_of_them():
    visits = [jump for r in "abc" for jump in (f"{r}_1 > {r}_2", f"{r}_1 > rain", "rain > a_2")]
    assert ("A", [], ["a_1", "a_2"]) in _flow(*visits, "b_2 > b_3", "c_2 > c_3")


def test_the_jumps_set_the_order_inside_a_route():
    assert _flow("a_2020 > a_1961", "a_1961 > a_1962", "a_1962 > a_2021") == [
        ("A", [], ["a_2020", "a_1961", "a_1962", "a_2021"])]


def test_a_script_nothing_leads_to_stands_behind_the_one_before_it_by_name():
    assert _flow("a_1 > a_2", "a_2 > a_3", "a_2_sub") == [("A", [], ["a_1", "a_2", "a_2_sub", "a_3"])]


def test_an_engine_file_and_a_list_of_scenes_are_no_jumps():
    many = [f"a_{i}" for i in range(20)]
    listed = [*(f"gallery > {name}" for name in many), *(f"{name} > engine" for name in many), "engine > b_1"]
    assert _flow(*listed, engine=0, gallery=0) == [("A", [], many), ("B", [], ["b_1"])]


def test_a_map_the_story_comes_back_to_opens_the_routes_but_a_gallery_does_not():
    scenes = [f"{route}_{i}" for route in ("ann", "bea", "cat") for i in range(1, 6)]
    opened = [f"map > {name}" for name in scenes]
    back = [f"{name} > map" for name in scenes if not name.endswith("5")]
    routes = _flow("z_1 > z_2", "z_2 > map", *opened, *back, map=0)
    assert [(name, before) for name, before, _ in routes] == [("Z", []), ("Ann", ["Z"]), ("Bea", ["Z"]), ("Cat", ["Z"])]
    routes = _flow("z_1 > z_2", "z_2 > map", *opened, *back, "map > ann_1h", map=0)
    assert [(name, before) for name, before, _ in routes] == [("Ann", []), ("Bea", []), ("Cat", []), ("Z", [])]


def test_a_side_story_that_leaves_the_main_line_reads_it_first_and_an_unlinked_one_keeps_the_name_rule():
    assert _flow("com_1 > com_2", "com_2 > com_3", "com_2 > s_1", "extra_1") == [
        ("Com", [], ["com_1", "com_2", "com_3"]), ("S", ["Com"], ["s_1"]), ("Extra", ["Com", "S"], ["extra_1"])]


def test_several_ways_into_a_route_leave_only_what_all_of_them_read_before_it():
    ways = [jump for r in "abc" for jump in (f"k_1 > {r}_1", f"{r}_1 > {r}_2", f"{r}_1 > rain_1")]
    routes = {name: before for name, before, _ in _flow(*ways)}
    assert routes == {"K": [], "A": ["K"], "B": ["K"], "C": ["K"], "Rain": ["K"]}
    assert ("X", ["A", "B"], ["x_1"]) in _flow("a_1 > x_1", "b_1 > x_1", "a_1 > a_2", "b_1 > b_2")


def test_a_number_before_a_name_counts_chapters_and_an_epilogue_belongs_to_its_number():
    assert _suggest("01_com05.ks", "07_com02.ks", "08_ann01.ks") == [
        ("Com", [], ["01_com05.ks", "07_com02.ks"]), ("Ann", ["Com"], ["08_ann01.ks"])]
    assert _flow("01_1 > 02_1", "01_1 > 03_1", "02_1 > 02_epi_1", "03_1 > 03_epi_1") == [
        ("01", [], ["01_1"]), ("02", ["01"], ["02_1", "02_epi_1"]), ("03", ["01"], ["03_1", "03_epi_1"])]


def test_a_letter_behind_two_numbers_is_a_variant_of_the_scene():
    assert _flow("00_08 > 00_08_a", "00_08_a > 00_09") == [("Story", [], ["00_08", "00_08_a", "00_09"])]


def test_an_extra_is_read_last_and_that_of_one_route_after_that_route_only():
    routes = [(name, before) for name, before, _ in _suggest("ann_1", "ann ex_1", "bea_1", "com_1", "ex_1")]
    assert routes == [("Com", []), ("Ann", ["Com"]), ("Ann Ex", ["Com", "Ann"]), ("Bea", ["Com"]),
                      ("Ex", ["Com", "Ann", "Bea"])]


def test_the_title_of_a_scene_is_no_route_but_an_opening_is():
    assert _flow("opening > meeting", "meeting > cellar", "cellar > door") == [
        ("Opening", [], ["opening"]), ("Meeting", ["Opening"], ["meeting", "cellar", "door"])]


def test_a_scene_played_between_two_of_a_route_is_a_part_of_it():
    assert _flow("k_1 > ann_1", "ann_1 > k_2", "k_2 > ann_2", "k_2 > bea_1", "ann_2 > ann_3", "bea_1 > bea_2") == [
        ("K", [], ["k_1", "ann_1", "k_2"]), ("Ann", ["K"], ["ann_2", "ann_3"]), ("Bea", ["K"], ["bea_1", "bea_2"])]


def test_a_route_with_no_known_way_in_reads_what_the_others_have_in_common():
    routes = _flow("k_1 > ann_1", "k_1 > bea_1", "dee_1")
    assert [(name, before) for name, before, _ in routes] == [("K", []), ("Ann", ["K"]), ("Bea", ["K"]), ("Dee", ["K"])]
    routes = _flow("a_1 > bea_1", "a_1 > cat_1", "dee_1", "pro_1")
    assert ("Dee", ["Pro", "A"], ["dee_1"]) in routes


def test_a_later_scene_is_the_way_in_only_from_where_the_story_splits():
    met = ["ann_1 > board", "bea_1 > board", "cat_1 > board"]  # scenes a list plays before the routes begin
    split = _flow("k_1 > ann_2", "k_1 > bea_2", "k_1 > cat_2", *met, board=0)
    assert {name: before for name, before, _ in split}["Ann"] == ["K"]
    assert ("Ann", [], ["ann_1", "ann_2"]) in _flow("k_1 > ann_2", "ann_1 > board", "k_1 > k_2", board=0)


def test_a_short_engine_file_does_not_change_the_start_the_names_share():
    assert [name for name, *_ in _flow("sc_ann_1", "sc_bea_1", "config", config=2)] == ["Ann", "Bea"]


def _heard(speakers, *names, links=None):
    """The suggestion with who speaks how many lines in each script, as {name: before}."""
    ids = {name: i for i, name in enumerate(names, 1)}
    routes = suggest_routes([(i, f"{name}.ks", 100) for name, i in ids.items()],
                            {ids[a]: [ids[b] for b in to] for a, to in (links or {}).items()},
                            {ids[name]: who for name, who in speakers.items()})
    check_routes(routes, set(ids.values()))
    return {r.name: r.before for r in routes}


def test_a_route_that_is_only_a_number_is_named_after_who_leads_it():
    speakers = {"00_1": {"Ryota": 40, "Rinka": 20, "Nagisa": 20, "Serina": 15},
                "01_1": {"Ryota": 40, "Rinka": 30, "Nagisa": 10}, "02_1": {"Ryota": 40, "Nagisa": 30, "Rinka": 20},
                "03_1": {"Ryota": 40, "Clerk": 9, "Rinka": 8, "Guard": 7}}
    links = {"00_1": ["01_1", "02_1", "03_1"]}
    assert _heard(speakers, "00_1", "01_1", "02_1", "03_1", links=links) == {
        "00": [], "Rinka": ["00"], "Nagisa": ["00"], "03": ["00"]}


def test_two_routes_one_person_leads_keep_their_numbers():
    speakers = {"00_1": {"Hero": 9, "Ann": 5, "Bea": 5, "Cat": 5}, "01_1": {"Hero": 9, "Ann": 8},
                "02_1": {"Hero": 9, "Ann": 8}, "03_1": {"Hero": 9, "Bea": 8}, "04_1": {"Hero": 9, "Cat": 8}}
    names = _heard(speakers, *speakers, links={"00_1": ["01_1", "02_1", "03_1", "04_1"]})
    assert list(names) == ["00", "01", "02", "Bea", "Cat"]


def test_a_part_all_the_leads_share_is_read_before_their_routes_when_no_jump_says_so():
    speakers = {"kt_1": {"Hero": 50, "Em": 28, "Hs": 23, "Tm": 20}, "xhs_1": {"Hero": 40, "Hs": 47, "Em": 20},
                "xem_1": {"Hero": 40, "Em": 47, "Hs": 20}, "xtm_1": {"Hero": 40, "Tm": 57, "Em": 14},
                "zz_1": {"Hero": 40, "Em": 33, "Hs": 33, "Tm": 33}, "zzz_1": {"Hero": 40, "Hs": 47, "Em": 20}}
    assert _heard(speakers, *speakers) == {  # the part after their routes, `zz`, is a sequel
        "Kt": [], "Xem": ["Kt"], "Xhs": ["Kt"], "Xtm": ["Kt"], "Zz": ["Kt"], "Zzz": ["Kt"]}


def test_a_first_word_most_scripts_share_names_no_route_and_does_not_hide_the_common_part():
    heroines = [f"sc_{name}_{part}" for name in ("ann", "bea") for part in ("d01_a", "d02_a", "end_a", "main_a_1")]
    routes = _suggest(*(f"{name}.ks" for name in ("sc_common_00", *heroines, "definitions")))
    assert [(name, before) for name, before, _ in routes] == [
        ("Common", []), ("Definitions", ["Common"]), ("Ann", ["Common"]), ("Bea", ["Common"])]


def test_a_first_word_of_one_route_stays_its_name():
    names = ("ann_a_1", "ann_b_1", "ann_c_1", "ann_d_1", "bea_1")
    assert [name for name, *_ in _suggest(*(f"{name}.ks" for name in names))] == ["Ann A", "Ann B", "Ann C", "Ann D", "Bea"]


def test_a_list_of_definitions_is_no_route():
    assert [name for name, *_ in _suggest("キャラ名定義.ks", "koharu_01.ks", "mio_01.ks")] == ["Koharu", "Mio"]


def test_what_is_played_when_no_route_was_taken_is_an_ending_no_route_reads():
    jumps = "com_1 > com_2", "com_2 > ann_1", "com_2 > bea_1", "com_2 > com_3", "com_3 > com_4"
    assert _flow(*jumps) == [("Com", [], ["com_1", "com_2"]), ("Ann", ["Com"], ["ann_1"]), ("Bea", ["Com"], ["bea_1"]),
                             ("Com End", ["Com"], ["com_3", "com_4"])]


def test_a_scene_from_which_a_route_can_still_be_reached_is_no_ending():
    many = [f"com_2 > {name}_1" for name in ("ann", "bea", "cat", *(f"x{n}" for n in range(12)))]
    jumps = "com_1 > ann_1", "com_1 > bea_1", "com_1 > cat_1", "com_1 > com_2", *many
    assert "Com End" not in [name for name, *_ in _flow(*jumps)]


def test_a_scene_nothing_follows_before_the_last_way_out_is_no_ending():
    jumps = "com_1 > com_2", "com_1 > ann_1", "com_1 > com_3", "com_3 > ann_1", "com_3 > bea_1", "ann_1 > com_2"
    routes = {name: scripts for name, _, scripts in _flow(*jumps)}
    assert "com_2" in routes["Com"] and "Com End" not in routes


def test_the_scenes_after_a_way_into_one_route_only_are_no_ending():
    assert _flow("com_1 > ann_1", "com_1 > com_2")[0] == ("Com", [], ["com_1", "com_2"])


def test_a_flow_that_leaves_scenes_out_only_says_where_the_ending_is():
    names = ["com_1", "com_2", "ann_com_1", "ann_1", "bea_1"]
    scripts = [(i, f"{name}.bgi", 20) for i, name in enumerate(names)]
    plain = {r.name: r for r in suggest_routes(scripts)}
    routes = {r.name: r for r in suggest_routes(scripts, flow={0: [3, 4, 1]})}
    assert routes.pop("Com End").scripts == [1] and routes["Com"].scripts == [0]
    assert {name: r.before for name, r in routes.items()} == {name: r.before for name, r in plain.items()}


def test_a_menu_the_last_scene_leads_to_does_not_make_the_whole_part_an_ending():
    jumps = "com_1 > com_2", "com_2 > ann_1", "com_2 > bea_1", "com_2 > com_3", "com_2 > menu", "menu > com_1"
    routes = {name: scripts for name, _, scripts in _flow(*jumps, menu=0)}
    assert routes["Com"] == ["com_1", "com_2"] and routes["Com End"] == ["com_3"]


def test_the_reading_order_takes_every_ready_route_before_those_that_wait():
    routes = [{"name": "Nana 2", "before": ["Nana"], "scripts": [5]}, {"name": "Common", "before": [], "scripts": [2, 1]},
              {"name": "Nana", "before": ["Common"], "scripts": [4, 9]}, {"name": "Mio", "before": ["Common"], "scripts": [3]}]
    paths = {script: f"{script}.ks" for script in (1, 2, 3, 4, 5)}  # 9 went with a new import
    assert reading_order(routes, paths) == ["2.ks", "1.ks", "4.ks", "3.ks", "5.ks"]
    assert reading_order([], paths) == []


# Scripts 1 to 3 are Common and Aki, 4 and 5 are Haru, 6 to 8 are in no route. Id 99 went with a new import.
NAMED = [_route("Common", scripts=[1]).model_dump(), _route("Aki", scripts=[2, 3, 99]).model_dump(),
         _route("Haru", scripts=[4, 5]).model_dump(), _route("Epilogue").model_dump()]


@pytest.mark.parametrize("file_ids, names", [
    (None, ["Whole game"]),
    ([], []),
    ([1, 2, 3], ["Common", "Aki"]),
    ([5, 4, 3, 2], ["Aki", "Haru"]),
    ([6, 7, 8], ["Scripts not in a route"]),
    ([1, 6, 7, 8], ["Common", "Scripts not in a route"]),
    ([2], ["1 other script"]),
    ([1, 2, 6, 7], ["Common", "3 other scripts"]),
    ([1, 99, 100], ["Common"]),
])
def test_a_scope_is_named_by_its_whole_routes_and_what_is_left_over(file_ids, names):
    assert scope_names(NAMED, file_ids, set(range(1, 9))) == names


def test_a_project_with_every_script_in_a_route_has_no_group_outside_them():
    assert scope_names(NAMED, [1], {1, 2, 3, 4, 5}) == ["Common"]


@pytest.mark.parametrize("file_ids", [None, [1]])
def test_a_scope_of_a_project_without_routes_has_no_names(file_ids):
    assert scope_names([], file_ids, {1}) is None
