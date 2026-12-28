"""Which Siglus scenes are played after which."""

from app.engines.siglus.scene_flow import read_flow


def _flow(tmp_path, scenes: int, **files: str) -> dict[str, list[str]]:
    """The links between `s1.ss`, `s2.ss`, ..., for a game that also holds `files`."""
    for name in (f"s{i}" for i in range(1, scenes + 1)):
        files.setdefault(name, "#z00\nreturn\n")
    for name, text in files.items():
        (tmp_path / (name if name.endswith("_inc") else f"{name}.ss")).with_suffix(
            ".inc" if name.endswith("_inc") else ".ss").write_bytes(text.encode("cp932"))
    links = read_flow(tmp_path, {i: f"s{i}.ss" for i in range(1, scenes + 1)})
    return {f"s{one}": [f"s{other}" for other in others] for one, others in links.items()}


def test_a_scene_that_plays_the_others_gives_their_order_and_its_forks(tmp_path):
    story = """#z00
        FARCALL("S1")
        if(<FLAG>==0){ farcall("s2") }elseif(<FLAG>==1){ farcall("s3") goto #end }else{ farcall("s4") }
        farcall("s5")
        #end
        farcall("s6")
        returnmenu"""
    assert _flow(tmp_path, 6, story=story) == {
        "s1": ["s2", "s3", "s4"], "s2": ["s5"], "s3": ["s6"], "s4": ["s5"], "s5": ["s6"]}


def test_a_switch_plays_one_of_its_cases(tmp_path):
    story = 'farcall("s1") switch(@x){ case(0) farcall("s2") case(1) farcall("s3") } farcall("s4")'
    assert _flow(tmp_path, 4, story=story) == {"s1": ["s2", "s3", "s4"], "s2": ["s4"], "s3": ["s4"]}


def test_comments_and_text_play_nothing(tmp_path):
    story = 'farcall("s1") // farcall("s2")\n; farcall("s2")\n/* farcall("s2")\n */ @say("farcall(s2)")\nfarcall("s3")'
    assert _flow(tmp_path, 3, story=story) == {"s1": ["s3"]}


def test_a_scene_leads_to_the_scenes_it_plays_itself(tmp_path):
    assert _flow(tmp_path, 3, s1='text #z10 jump("s2") farcall("s3")') == {"s1": ["s2"]}


def test_the_label_a_game_works_out_is_any_route_no_other_scene_starts(tmp_path):
    story = """#inc_start
        #define @check  if( $$route ) { jump(get_scene_name, $label) }
        #inc_end
        #z00 farcall("s1") @check returnmenu
        #z100 farcall("s2") returnmenu
        #z200 farcall("s3") returnmenu
        #z300 farcall("s4") returnmenu"""
    assert _flow(tmp_path, 4, story=story, _menu='jump("story", 300)') == {"s1": ["s2", "s3"]}


def test_a_macro_of_another_file_can_play_a_scene(tmp_path):
    assert _flow(tmp_path, 2, lib_inc='#macro @visit(@n)\n farcall("s2")\n', story='farcall("s1")\n@visit(3)\n') == {
        "s1": ["s2"]}


def test_a_game_without_sources_has_no_links(tmp_path):
    assert read_flow(tmp_path / "none", {1: "s1.ss"}) == {}
