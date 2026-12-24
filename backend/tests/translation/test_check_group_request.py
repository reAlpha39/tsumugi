import json
from pathlib import Path
from types import SimpleNamespace

from app.db.models import Character, GlossaryEntry
from app.translation.prompt import active_template
from app.translation.rereview_check import (
    CHECK_GROUP_STAGE,
    CHECK_STAGE,
    CheckCase,
    build_check_group_request,
    build_check_request,
    group_cases,
)
from tests.translation.test_rereview_check_request import _lines

GOLDEN = Path(__file__).parent / "fixtures" / "check-one-line-golden.json"


def _golden_request(db, project):
    lines = _lines(db, 40)
    target = lines[20]
    target.source_raw = "あの噛みついた時か"
    lines[2].source_raw = "噛みついた時の話"
    lines[4].source_raw = "噛みついた後の話"
    case = CheckCase(target.id, "He bit me then.", "That was when he bit me.")
    hidden = frozenset({lines[19].id, lines[4].id})
    return build_check_request(db, project, target, case, hidden, active_template(db, CHECK_STAGE))


def test_a_one_line_request_is_unchanged(db, project):
    req = _golden_request(db, project)
    assert "噛みついた時の話\n      EN: en 2" in req.user
    assert "噛みついた後の話\n      EN: (English not shown)" in req.user
    assert {"system": req.system, "user": req.user} == json.loads(GOLDEN.read_text(encoding="utf-8"))


def group(ordinals):
    by_id = {n: SimpleNamespace(id=n, ordinal=n) for n in ordinals}
    return group_cases([CheckCase(n, "e", "r") for n in ordinals], by_id)


def ords(groups):
    return [[case.line_id for case in g] for g in groups]


def test_at_most_eight_lines_per_group():
    assert ords(group(range(1, 10))) == [[1, 2, 3, 4, 5, 6, 7, 8], [9]]


def test_a_line_past_the_span_starts_a_group():
    assert ords(group([1, 81, 82])) == [[1, 81], [82]]  # 81 - 1 = 80 is inside, 82 - 1 = 81 is not


def test_groups_come_in_story_order():
    assert ords(group([5, 1, 3])) == [[1, 3, 5]]


def test_no_cases_make_no_group():
    assert group([]) == []


def _request(db, project, lines, ordinals, *, also_hidden=()):
    picked = [lines[i] for i in ordinals]
    cases = [CheckCase(line.id, "earlier", "rewrite") for line in picked]
    hidden = frozenset(line.id for line in [*picked, *(lines[i] for i in also_hidden)])
    template = active_template(db, CHECK_GROUP_STAGE)
    return build_check_group_request(db, project, picked, cases, hidden, template)


def _scene(req):
    return req.user.split("left out):\n")[1].split("\n\nLine under review")[0]


def _recall(req):
    return req.user.split("callbacks and referents):\n")[1].split("\n\nScenes")[0]


def test_far_apart_lines_show_both_scenes_with_a_gap_mark(db, project):
    scene = _scene(_request(db, project, _lines(db, 100), (20, 70)))
    assert scene.count("\n...\n") == 1
    assert "行34\n" in scene and "行35\n" not in scene and "行54\n" not in scene and "行55\n" in scene


def test_overlapping_scenes_show_each_line_once(db, project):
    scene = _scene(_request(db, project, _lines(db, 60), (20, 30)))
    assert "..." not in scene and scene.count("行25\n") == 1


def test_an_orphan_between_two_scenes_is_no_gap(db, project):
    lines = _lines(db, 80)
    lines[35].status = "orphaned"  # the scenes end at 34 and start at 36
    db.flush()
    assert "..." not in _scene(_request(db, project, lines, (20, 51)))


def test_group_scene_at_the_file_edges_has_no_gap_mark(db, project):
    scene = _scene(_request(db, project, _lines(db, 20), (0, 19)))
    assert not scene.startswith("...") and not scene.endswith("...")


def test_group_marks_identical_lines_by_id(db, project):
    lines = _lines(db, 40)
    a, b = lines[20], lines[22]
    a.source_raw = b.source_raw = "「うん」"
    scene = _scene(_request(db, project, lines, (20, 22)))
    assert f">> [#{a.id}] 「うん」\n      EN: (line under review)" in scene
    assert f">> [#{b.id}] 「うん」\n      EN: (line under review)" in scene


def test_a_disputed_line_of_another_group_is_hidden_but_not_marked(db, project):
    lines = _lines(db, 60)
    scene = _scene(_request(db, project, lines, (20, 30), also_hidden=(25,)))
    assert "   行25\n      EN: (English not shown)" in scene and f"[#{lines[25].id}]" not in scene
    assert "   行26\n      EN: en 26" in scene


def test_recall_holds_a_line_once_and_none_the_scene_shows(db, project):
    lines = _lines(db, 100)
    lines[40].source_raw = lines[75].source_raw = "あの噛みついた時か"
    lines[2].source_raw = "噛みついた昔の話"
    lines[45].source_raw = "噛みついた今の話"  # inside the first scene only
    recall = _recall(_request(db, project, lines, (40, 75), also_hidden=(2,)))
    assert recall.count("噛みついた昔の話") == 1 and "噛みついた今の話" not in recall
    assert "噛みついた昔の話\n      EN: (English not shown)" in recall


def test_an_empty_recall_reads_none(db, project):
    req = _request(db, project, _lines(db, 20), (5, 7))  # nothing comes before the scene
    assert "callbacks and referents):\n(none)\n" in req.user


def test_glossary_and_characters_cover_every_line_of_the_group(db, project):
    lines = _lines(db, 40)
    character = Character(name_jp="春香", name_en="Haruka")
    db.add_all([character, GlossaryEntry(source_term="魔導書", target_term="grimoire")])
    db.flush()
    lines[22].source_raw, lines[22].character_id = "魔導書だ", character.id
    req = _request(db, project, lines, (20, 22))
    assert "魔導書 → grimoire" in req.system + req.user
    assert "春香 → Haruka" in req.system + req.user


def test_ids_and_schema_match_the_group(db, project):
    lines = _lines(db, 40)
    a, b = lines[20], lines[22]
    req = _request(db, project, lines, (20, 22))
    assert req.line_ids == (a.id, b.id) and req.review and req.restore
    assert set(json.loads(req.response_schema)["properties"]) == {str(a.id), str(b.id)}
    assert f"Line under review, id {a.id}:" in req.user and f"Line under review, id {b.id}:" in req.user
    assert "{{" not in req.system + req.user
