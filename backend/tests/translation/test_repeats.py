import pytest

from app.api.lines import queue_reasons
from app.db.models import AiResponse, JobEvent, Line, Project, Revision
from app.projects import parser_config
from app.qc.rules import apply_qc
from app.translation.pipeline import _finish_pipeline
from app.translation.repeats import HeldLine, SceneLine, copy_repeats, held_lines, repeat_groups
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


@pytest.mark.parametrize("fields, files, held_by_a", [
    ({"qc_status": "clean"}, ["b.ks"], False),  # waiting for stages this run will not give it
    ({"qc_status": "clean", "flags": [{"stage": "review"}]}, ["b.ks"], True),
    ({"qc_status": "warnings"}, ["b.ks"], True),
    ({"qc_status": "clean"}, ["a.ks", "b.ks"], True),
    ({"qc_status": "clean"}, None, True),
])
def test_an_unreviewed_draft_outside_the_scope_is_not_a_first_copy(db, fields, files, held_by_a):
    ids = {"a.ks": add_script(db, "a.ks", SCENE, status="drafted", translation="E", **fields),
           "b.ks": add_script(db, "b.ks", SCENE), "c.ks": add_script(db, "c.ks", SCENE)}
    scope = {} if files is None else {"file_ids": [db.get(Line, ids[f][0]).file_id for f in files]}
    if files is not None:
        scope["file_ids"].append(db.get(Line, ids["c.ks"][0]).file_id)  # a later copy, held either way
    held = firsts(held_lines(db, scope))
    assert [held[i] for i in ids["c.ks"]] == ids["a.ks" if held_by_a else "b.ks"]


def test_a_line_that_no_longer_parses_is_not_held(db):
    texts = [*SCENE[:4], "い[voice", *SCENE[5:]]
    add_script(db, "a.ks", texts)
    copy = add_script(db, "b.ks", texts)
    assert set(held_lines(db, {})) == set(copy) - {copy[4]}


def test_the_copies_come_in_group_order(db):
    a, b, c = (add_script(db, path, SCENE) for path in ("a.ks", "b.ks", "c.ks"))
    assert list(held_lines(db, {})) == [copy for pair in zip(b, c) for copy in pair]


FLAG = {"stage": "review", "author": "api:x", "note": "who speaks?"}
LONG = "word " * 60  # too long for the 60 x 3 box


def pair(db, first, copy):
    """Two scripts holding SCENE; returns their first lines with the given fields set."""
    ids = [add_script(db, path, SCENE)[0] for path in ("a.ks", "b.ks")]
    lines = [db.get(Line, line_id) for line_id in ids]
    for line, fields in zip(lines, (first, copy)):
        for name, value in fields.items():
            setattr(line, name, value)
    status = lines[0].status
    apply_qc(lines[0], parser_config(db.query(Project).one()))
    lines[0].status = status
    db.commit()
    return lines


def copied(db, make_job):
    job = make_job(stage="draft", options={"pipeline": True})
    return job, copy_repeats(db, job.id, held_lines(db, {}))


@pytest.mark.parametrize("status, expected", [
    ("approved", "accepted"), ("reviewed", "accepted"), ("accepted", "accepted"), ("drafted", "drafted"),
])
def test_a_copy_takes_the_text_and_is_at_most_accepted(db, make_job, status, expected):
    first, copy = pair(db, {"status": status, "translation": "English."}, {})
    job, result = copied(db, make_job)
    assert (copy.translation, copy.status, copy.qc_status) == ("English.", expected, "clean")
    assert result.line_ids == [copy.id] and result.accepted == (expected == "accepted")
    assert result.missing == [copy.id + n for n in range(1, 10)]
    revision = db.query(Revision).filter_by(line_id=copy.id).one()
    assert (revision.stage, revision.author, revision.job_id, revision.text) == ("tm", "rule", job.id, "English.")
    response = db.query(AiResponse).filter_by(line_id=copy.id).one()
    assert (response.stage, response.author, response.action, response.note) == (
        "tm", "rule", "copied", f"Copied from #{first.id}.")
    assert (response.job_id, response.revision_id) == (job.id, revision.id)


@pytest.mark.parametrize("status", ["approved", "reviewed", "accepted"])
@pytest.mark.parametrize("source, expected", [("「あっ❤」", ("Ah.❤", "accepted")), ("「あ❤っ」", ("Ah.", "drafted"))])
def test_a_copy_gets_the_heart_its_first_copy_lacks_when_the_place_is_certain(db, make_job, status, source, expected):
    first, copy = pair(db, {"source_raw": source, "status": status, "translation": "Ah."}, {"source_raw": source})
    copied(db, make_job)
    assert (copy.translation, copy.status) == expected
    assert db.query(Revision).filter_by(line_id=copy.id).one().text == copy.translation
    assert (first.translation, first.status) == ("Ah.", status)


def test_a_copy_goes_without_a_heart_a_person_dismissed(db, make_job):
    first = {"source_raw": "「あっ❤」", "status": "accepted", "translation": "Ah.", "qc_ignored": ["MISSING_SYMBOL"]}
    _, copy = pair(db, first, {"source_raw": "「あっ❤」"})
    copied(db, make_job)
    assert (copy.translation, copy.status) == ("Ah.", "accepted")


def test_a_flag_goes_with_a_draft(db, make_job):
    first, copy = pair(db, {"status": "drafted", "translation": "English.", "flags": [FLAG]}, {})
    copied(db, make_job)
    assert (copy.status, copy.flags) == ("drafted", [FLAG])
    assert copy.flags is not first.flags


@pytest.mark.parametrize("size, status, issues", [(None, "accepted", []), (60, "drafted", ["BOX_OVERFLOW"])])
def test_a_dismissed_warning_counts_only_at_the_same_font_size(db, make_job, size, status, issues):
    _, copy = pair(db, {"status": "accepted", "translation": LONG, "qc_ignored": ["BOX_OVERFLOW"]}, {"font_size": size})
    copied(db, make_job)
    assert (copy.status, [i["rule"] for i in copy.qc_issues]) == (status, issues)


def test_the_end_of_a_run_copies_counts_and_reports(db, make_job):
    first, copy = pair(db, {"status": "accepted", "translation": "English."}, {})
    job = make_job(stage="draft", options={"pipeline": True})
    _finish_pipeline(db, job, "done")
    assert job.status == "done_with_errors"  # nine copies have no first copy in English
    assert job.summary["accepted"] == 1 and job.summary["files"] == {"b.ks": 1}
    messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id)]
    assert "Copied 1 line of repeated scenes, 1 accepted" in messages
    assert "9 lines not copied: their first copy has no translation" in messages
    missing = [copy.id + n for n in range(1, 10)]
    assert job.log == [{"line_ids": missing, "error": "Not copied: the first copy has no translation"}]
    labels = queue_reasons(db)
    assert labels[copy.id + 1] == ["Not copied"] and copy.id not in labels


@pytest.mark.parametrize("outcome, options", [("failed", {"pipeline": True}), ("done", {})])
def test_a_failed_run_or_a_single_stage_copies_nothing(db, make_job, outcome, options):
    _, copy = pair(db, {"status": "accepted", "translation": "English."}, {})
    _finish_pipeline(db, make_job(stage="draft", options=options), outcome)
    assert copy.status == "untranslated"
