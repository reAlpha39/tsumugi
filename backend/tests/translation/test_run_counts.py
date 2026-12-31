"""How many lines a run started now would have work for, per script."""

from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import AiResponse, Job, Line, Project, Revision, ScriptFile
from app.importer import ORPHANED
from app.translation.autofix import kept_state, select_autofix_lines
from app.translation.chunker import select_lines
from app.translation.escalate import select_escalate_lines
from app.translation.fluency import select_fluency_lines
from app.translation.review import select_review_lines
from app.translation.route_select import select_route_lines
from app.translation.run_counts import script_counts
from tests.fixtures import SAMPLE_CONFIG
from tests.repeat_helpers import SCENE, add_script

T0 = datetime(2026, 1, 1, tzinfo=UTC)
FLAG = [{"stage": "review", "author": "t", "note": "who is he?"}]
ISSUE = {"rule": "BOX_OVERFLOW", "severity": "warning", "message": "Too long"}
FAILING = {"qc_status": "warning", "qc_issues": [ISSUE]}
ALL_SLOTS = {"review": "r", "fluency": "f", "escalate": "e"}
BROKEN = "[broken"  # an unclosed tag: the source no longer parses


@pytest.fixture(autouse=True)
def parser(db):
    db.query(Project).one().parser_config = SAMPLE_CONFIG.to_dict()
    db.commit()


def project(db, slots=ALL_SLOTS, **fields):
    row = db.query(Project).one()
    row.stage_runners = dict(slots)
    for name, value in fields.items():
        setattr(row, name, value)
    db.commit()
    return row


def script(db, path, sources=("朝の話",), status="drafted", **fields):
    if status != "untranslated":
        fields.setdefault("translation", "Text.")
    return add_script(db, path, list(sources), status=status, **fields)


def counts(db, ids, slots=ALL_SLOTS, **fields):
    """The counts of the script these line ids are in."""
    found = {row["id"]: row for row in script_counts(db, project(db, slots, **fields))}
    return found[db.get(Line, ids[0]).file_id]


def left(db, ids, slots=ALL_SLOTS, **fields):
    return counts(db, ids, slots, **fields)["left"]


def answer(db, line_id, stage, action="kept", **fields):
    db.add(AiResponse(line_id=line_id, stage=stage, author="t", action=action, **fields))
    db.commit()


def revision(db, line_id, stage, at=T0):
    db.add(Revision(line_id=line_id, stage=stage, author="t", text="Text.", created_at=at))
    db.commit()


def test_every_script_is_listed_by_id_also_with_nothing_to_do(db):
    done = script(db, "common.ks", status="accepted")
    empty = script(db, "aki.ks", status="approved")
    rows = script_counts(db, project(db, {}))
    assert rows == [
        {"id": db.get(Line, ids[0]).file_id, "left": 0, "review": 0, "polish": 0, "both": 0, "blocks": False}
        for ids in (done, empty)
    ]


def test_untranslated_lines_count_unless_the_source_no_longer_parses(db):
    ids = script(db, "common.ks", ["朝の話", "　", BROKEN], status="untranslated")
    assert left(db, ids, {}) == 2  # a source with no text counts: Draft accepts it


def test_every_clean_unflagged_draft_counts_and_no_later_status(db):
    drafts = script(db, "common.ks", ["朝の話", BROKEN])  # accept_clean does not parse
    done = [script(db, f"{status}.ks", status=status) for status in ("accepted", "reviewed", "approved")]
    assert left(db, drafts, {}) == 2
    assert [left(db, ids, {}) for ids in done] == [0, 0, 0]


def test_a_failing_draft_counts_while_auto_fix_would_take_it(db):
    ids = script(db, "common.ks", ["朝の話", "夜の話", BROKEN], **FAILING)
    assert left(db, ids, {}) == 2
    answer(db, ids[0], "autofix", kept_state=kept_state(db.get(Line, ids[0])))
    assert left(db, ids, {}) == 1


def test_a_triage_line_auto_fix_kept_and_escalate_answered_does_not_count(db):
    ids = script(db, "common.ks", flags=FLAG, **FAILING)
    revision(db, ids[0], "draft")
    assert left(db, ids) == 1
    answer(db, ids[0], "autofix", kept_state=kept_state(db.get(Line, ids[0])))
    assert left(db, ids) == 1  # Escalate still takes it
    answer(db, ids[0], "escalate", "flagged")
    assert left(db, ids) == 0


def test_escalate_takes_a_flagged_line_only_with_its_slot(db):
    ids = script(db, "common.ks", ["朝の話", BROKEN], flags=FLAG)
    assert left(db, ids) == 1
    assert left(db, ids, {"review": "r", "fluency": "f"}) == 0


def test_read_through_takes_a_flagged_line_in_a_route_and_not_outside(db):
    inside = script(db, "aki.ks", flags=FLAG)
    outside = script(db, "menu.ks", flags=FLAG)
    routes = [{"name": "Aki", "before": [], "scripts": [db.get(Line, inside[0]).file_id]}]
    slots = {"review": "r"}
    assert left(db, inside, slots, routes=routes, route_review=True) == 1
    assert left(db, outside, slots, routes=routes, route_review=True) == 0
    assert left(db, inside, slots, routes=routes, route_review=False) == 0


@pytest.mark.parametrize("stage", ["review", "fluency"])
def test_review_and_fluency_take_a_failing_line_that_still_needs_them(db, stage):
    ids = script(db, "common.ks", ["朝の話", "　", BROKEN], **FAILING)
    for line_id in ids:
        answer(db, line_id, "autofix", kept_state=kept_state(db.get(Line, line_id)))
    assert left(db, ids, {}) == 0
    assert left(db, ids, {stage: "x"}) == 1
    answer(db, ids[0], stage)
    assert left(db, ids, {stage: "x"}) == 0


def test_review_does_not_take_a_flagged_line(db):
    ids = script(db, "common.ks", flags=FLAG)
    assert left(db, ids, {"review": "r", "fluency": "f"}) == 0


def test_accepted_lines_count_for_the_options_that_still_need_them(db):
    ids = script(db, "common.ks", ["一", "二", "三", "四", "　", BROKEN], status="accepted")
    reviewed, polished, flagged = ids[1], ids[2], ids[3]
    answer(db, reviewed, "review")
    answer(db, polished, "fluency")
    db.get(Line, flagged).flags = FLAG
    db.commit()
    got = counts(db, ids)
    assert (got["left"], got["review"], got["polish"], got["both"]) == (0, 2, 2, 3)


@pytest.mark.parametrize("slot, expected", [("review", (1, 0, 1)), ("fluency", (0, 1, 1))])
def test_an_option_counts_nothing_with_its_slot_empty(db, slot, expected):
    ids = script(db, "common.ks", status="accepted")
    got = counts(db, ids, {slot: "x", "escalate": ""})
    assert (got["review"], got["polish"], got["both"]) == expected


def test_an_accepted_line_without_a_translation_counts_for_no_option(db):
    ids = script(db, "common.ks", status="accepted", translation=None)
    got = counts(db, ids)
    assert (got["review"], got["polish"], got["both"]) == (0, 0, 0)


def test_orphaned_lines_count_nowhere_and_do_not_set_or_lift_blocks(db):
    gone = script(db, "common.ks", status=ORPHANED)
    assert counts(db, gone) | {"id": 0} == {"id": 0, "left": 0, "review": 0, "polish": 0, "both": 0, "blocks": False}
    waiting = script(db, "aki.ks", ["朝の話", "夜の話"], status="untranslated")
    db.get(Line, waiting[1]).status, db.get(Line, waiting[1]).translation = ORPHANED, "Old."
    db.commit()
    assert counts(db, waiting)["blocks"] is True


def test_a_script_read_through_leaves_out_holds_no_later_route_back(db):
    scene = db.get(Line, script(db, "nana_h01.ks", status="untranslated")[0]).file_id
    for skip, blocks in ((), True), ({scene}, False):
        [row] = [row for row in script_counts(db, project(db), skip) if row["id"] == scene]
        assert (row["blocks"], row["left"]) == (blocks, 1)  # Draft takes its line all the same


def test_a_script_blocks_only_with_nothing_in_english_and_a_line_draft_takes(db):
    fresh = script(db, "aki.ks", ["朝の話", "夜の話"], status="untranslated")
    started = script(db, "haru.ks", ["朝の話", "夜の話"], status="untranslated")
    db.get(Line, started[0]).status, db.get(Line, started[0]).translation = "drafted", "Text."
    db.commit()
    broken = script(db, "epilogue.ks", [BROKEN], status="untranslated")
    assert [counts(db, ids)["blocks"] for ids in (fresh, started, broken)] == [True, False, False]


def test_a_copy_of_a_repeated_scene_counts_as_left_and_for_both_options(db):
    first = script(db, "aki.ks", SCENE, status="untranslated")
    copy = script(db, "haru.ks", SCENE, status="untranslated")
    assert (left(db, first), left(db, copy)) == (10, 10)
    accepted = [script(db, path, SCENE, status="accepted") for path in ("common.ks", "epilogue.ks")]
    for ids in accepted:
        got = counts(db, ids)
        assert (got["review"], got["polish"], got["both"]) == (10, 10, 10)


def mixed_project(db):
    """Scripts with every kind of line, no scene repeated."""
    for path in ("common.ks", "aki.ks", "haru.ks"):
        def lines(tag, count=1, **fields):
            sources = [f"{path} {tag} {n}" for n in range(count)]
            return script(db, f"{tag}/{path}", sources, **fields)

        script(db, path, [f"{path}の一", "　", f"{BROKEN}{path}"], status="untranslated")
        clean = lines("clean", 2)
        answer(db, clean[0], "review")
        lines("flagged", flags=FLAG)
        kept = lines("kept", 2, **FAILING)
        answer(db, kept[0], "autofix", kept_state=kept_state(db.get(Line, kept[0])))
        answer(db, kept[0], "review")
        answer(db, kept[0], "fluency")
        settled = lines("settled", flags=FLAG, **FAILING)
        answer(db, settled[0], "autofix", kept_state=kept_state(db.get(Line, settled[0])))
        answer(db, settled[0], "escalate", "flagged")
        script(db, f"blank/{path}", ["　"], **FAILING)
        script(db, f"broken/{path}", [f"{BROKEN} 1{path}"], **FAILING)
        accepted = lines("accepted", 4, status="accepted")
        answer(db, accepted[0], "review")
        answer(db, accepted[1], "fluency")
        lines("acceptedfailing", status="accepted", **FAILING)
        lines("orphan", status=ORPHANED)
        lines("approved", status="approved")


def selected(db, options):
    """Per script, the lines the stages select, plus the clean drafts without a flag. A run with routes has Escalate off here."""
    job = Job(stage="draft", scope={}, options=options)
    db.add(job)
    db.commit()
    found = [
        select_lines(db, job)[0],
        select_autofix_lines(db, {})[0],
        select_review_lines(db, {}, options)[0],
        select_fluency_lines(db, {}, options)[0],
        select_route_lines(db, job)[0] if "routes" in options else select_escalate_lines(db, {}, options)[0],
        [line for line in db.query(Line).filter(Line.status == "drafted", Line.qc_status == "clean") if not line.flags],
    ]
    per_script: dict[int, set[int]] = {}
    for line in (line for lines in found for line in lines):
        per_script.setdefault(line.file_id, set()).add(line.id)
    return {file_id: len(ids) for file_id, ids in per_script.items()}


@pytest.mark.parametrize("accepted", [False, True])
def test_the_counts_are_what_the_stages_select(db, accepted):
    mixed_project(db)
    rows = script_counts(db, project(db))
    expected = selected(db, {"review_accepted": accepted, "fluency_accepted": accepted})
    assert {r["id"]: r["left"] + (r["both"] if accepted else 0) for r in rows if r["id"] in expected} == expected
    assert all(r["left"] + (r["both"] if accepted else 0) == 0 for r in rows if r["id"] not in expected)
    assert sum(r["both"] for r in rows) > 0 and sum(r["left"] for r in rows) > 0


def test_the_counts_are_what_the_stages_select_with_read_through_on_and_escalate_off(db):
    mixed_project(db)
    routed = db.query(ScriptFile.id).filter(ScriptFile.relative_path.not_like("%haru.ks")).order_by(ScriptFile.id)
    routes = [{"name": "Common", "before": [], "scripts": [i for (i,) in routed]}]
    rows = script_counts(db, project(db, {"review": "r", "fluency": "f"}, route_review=True, routes=routes))
    expected = selected(db, {"routes": routes, "route_guard": False})
    assert {r["id"]: r["left"] for r in rows if r["left"]} == expected
    ids = {path: file_id for path, file_id in db.query(ScriptFile.relative_path, ScriptFile.id)}
    assert ids["flagged/aki.ks"] in expected and ids["flagged/haru.ks"] not in expected
    skip = {ids["flagged/aki.ks"]}  # an explicit script Read-through leaves out: with Escalate off nothing takes these
    rows = script_counts(db, project(db, {"review": "r", "fluency": "f"}, route_review=True, routes=routes), skip)
    expected = selected(db, {"routes": routes, "route_guard": False, "route_skip": [*skip]})
    assert {r["id"]: r["left"] for r in rows if r["left"]} == expected and not skip & expected.keys()
