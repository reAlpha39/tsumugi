"""The order a BGI game plays its scripts in, read from its scripts without text."""

from app.engines.bgi.root_flow import read_flow
from tests.engines.bgi.helpers import BROKEN_SCRIPT, END, SIZE, bgi_script, leave_if, play, push


def _read(tmp_path, scripts: dict[str, bytes], *names: str) -> dict[str, list[str]]:
    for name, data in scripts.items():
        (tmp_path / f"{name}.bgi").write_bytes(data)
    links = read_flow(tmp_path, {i: f"{name}.bgi" for i, name in enumerate(names)})
    return {names[one]: [names[other] for other in others] for one, others in links.items()}


def test_a_scene_leads_to_the_routes_the_script_leaves_for_and_to_what_it_plays_when_it_does_not(tmp_path):
    common = (*play("com_01"), *play("fade"), *play("com_02"))
    at = 3 * (SIZE + 4)
    ops = (*common, *leave_if("root_Ann", at), *leave_if("root_bea", at + 3 * SIZE + 4), *play("com_03"), END, *play("ann_02"))
    scripts = {"root_common": bgi_script(*ops), "root_ann": bgi_script(*play("ann_01"), *play("ANN_02"), END),
               "root_bea": bgi_script(*play("bea_01"), END), "fade": bgi_script(push("white"), END)}
    assert _read(tmp_path, scripts, "com_01", "com_02", "com_03", "ann_01", "ann_02", "bea_01") == {
        "com_01": ["com_02"], "com_02": ["ann_01", "bea_01", "com_03"], "ann_01": ["ann_02"]}


def test_a_jump_skips_what_lies_between(tmp_path):
    start = SIZE + 4
    behind = start + SIZE + 4 + SIZE + 4
    ops = (*play("a"), (0x01, behind), (0x18,), *play("b"), *play("c"), END)
    assert _read(tmp_path, {"main": bgi_script(*ops)}, "a", "b", "c") == {"a": ["c"]}


def test_no_flow_scripts_or_a_broken_one_give_no_links(tmp_path):
    assert _read(tmp_path / "missing", {}, "a") == {}
    assert _read(tmp_path, {"main": BROKEN_SCRIPT}, "a") == {}
