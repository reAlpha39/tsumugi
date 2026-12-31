"""Which stage of a run takes which line, when the run has routes."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event

from app.db.models import AiResponse, Job, Line, Project, Revision, ScriptFile
from app.importer import ORPHANED
from app.translation.pipeline import run_job
from app.translation.route_select import (
    answered_in_run,
    guarded_route_lines,
    route_line_ids,
    select_route_lines,
    settled_in_run,
    unread_route_lines,
    stages_with_lines,
)
from tests.fakes import FakeReviewRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.repeat_helpers import SCENE, add_script
from tests.translation.test_review_earlier_request import entries

T0 = datetime(2026, 1, 1, tzinfo=UTC)
FLAG = [{"stage": "review", "author": "t", "note": "who is he?"}]
ISSUE = {"rule": "BOX_OVERFLOW", "severity": "warning", "message": "Too long"}
FAILING = {"qc_status": "warning", "qc_issues": [ISSUE]}


@pytest.fixture
def ctx(project_ctx):
    with project_ctx.Session() as db:
        db.query(Project).one().parser_config = SAMPLE_CONFIG.to_dict()
        db.commit()
    return project_ctx


def drafted(db, path, count=2):
    return add_script(db, path, [f"{path}の{n}行目" for n in range(count)], status="drafted", translation="Text.")


def change(db, line_id, **fields):
    for name, value in fields.items():
        setattr(db.get(Line, line_id), name, value)
    db.commit()


def start(db, *scripts, scope=None, **options):
    """A job whose one route holds the scripts these line ids are in."""
    route = {"name": "Nana", "before": [], "scripts": [db.get(Line, ids[0]).file_id for ids in scripts]}
    options = {"pipeline": True, "route_guard": True, "routes": [route], **options}
    job = Job(stage="draft", scope=scope or {}, options=options)
    db.add(job)
    db.commit()
    return job


def answer(db, line_id, stage, action="kept", *, job=None, at=None):
    db.add(AiResponse(line_id=line_id, job_id=job and job.id, stage=stage, author="t", action=action,
                      created_at=at or datetime.now(UTC)))
    db.commit()


def polish(db, line_id, job):
    """What Fluency leaves behind when it rewrites a line in this job."""
    db.add(Revision(line_id=line_id, stage="draft", author="t", text="Earlier text.", created_at=T0))
    db.add(Revision(line_id=line_id, stage="fluency", author="t", text="Text.", created_at=T0 + timedelta(seconds=1)))
    answer(db, line_id, "fluency", "rewrote", job=job, at=T0 + timedelta(seconds=1))


def sent(ctx, job, stage, **fields):
    """The lines the stage asks its runner about."""
    runner = FakeReviewRunner()
    run_job(ctx, job.id, runner, stage=stage, **fields)
    return sorted(i for request in runner.requests for i in request.line_ids)


def ids_of(lines):
    return [line.id for line in lines]


# --- the lines of a route ---


def test_a_route_has_the_lines_of_its_scripts_without_the_ones_kept_from_codex(db):
    nana = add_script(db, "nana_a_01.ks", ["朝の話", "nakedの話", "夜の話"])
    scene, _menu = drafted(db, "nana_a_h01.ks"), drafted(db, "menu.ks")
    assert route_line_ids(db, start(db, nana, scene)) == {nana[0], nana[2]}


def test_with_the_guard_off_nothing_is_kept_out(db):
    nana, scene = add_script(db, "nana_a_01.ks", ["朝の話", "nakedの話"]), drafted(db, "nana_a_h01.ks")
    assert route_line_ids(db, start(db, nana, scene, route_guard=False)) == {*nana, *scene}


def test_the_scripts_a_run_leaves_out_go_to_review_and_a_listed_word_elsewhere_does_not(ctx, db):
    """With the guard off only whole scripts stay out: a line with a listed word in another script is read."""
    nana, scene = add_script(db, "nana_a_01.ks", ["朝の話", "精液の話"], status="drafted", translation="Text."), drafted(db, "1.ybn")
    job = start(db, nana, scene, route_guard=False, route_skip=[db.get(Line, scene[0]).file_id])
    assert route_line_ids(db, job) == set(nana) and guarded_route_lines(db, job) == set(scene)
    assert stages_with_lines(db, job) == ["review", "route_review"]
    assert sent(ctx, job, "review") == scene


def test_a_run_from_before_the_switch_keeps_its_explicit_scripts(db):
    scene = drafted(db, "nana_a_h01.ks")
    assert route_line_ids(db, start(db, scene, route_guard=False)) == set(scene)


def test_a_run_that_does_not_name_the_guard_counts_as_guarded(db):
    scene = drafted(db, "nana_a_h01.ks")
    job = start(db, scene)
    job.options = {"routes": job.options["routes"]}
    assert route_line_ids(db, job) == frozenset()


def test_the_lines_of_a_route_are_the_same_before_and_after_draft(db):
    nana = add_script(db, "nana_a_01.ks", ["朝の話", "昼の話", "夜の話"])
    job = start(db, nana)
    before = route_line_ids(db, job)
    change(db, nana[0], status="drafted", translation="She was naked.")
    change(db, nana[1], status="accepted", translation="At noon.")
    assert route_line_ids(db, job) == before == set(nana)


GONE = {"name": "Nana", "before": [], "scripts": [999]}


@pytest.mark.parametrize("options", [{}, {"routes": []}, {"routes": [GONE]}])
def test_no_route_or_a_script_that_is_gone_gives_no_line(db, options):
    drafted(db, "menu.ks")
    job = Job(stage="draft", scope={}, options=options)
    db.add(job)
    db.commit()
    assert not any(f(db, job) for f in (route_line_ids, unread_route_lines, settled_in_run))
    assert select_route_lines(db, job) == ([], 0)


def test_a_script_whose_lines_are_all_orphaned_gives_no_line(db):
    nana = drafted(db, "nana_a_01.ks")
    for line_id in nana:
        change(db, line_id, status=ORPHANED)
    job = start(db, nana)
    assert not any(f(db, job) for f in (route_line_ids, unread_route_lines, settled_in_run))
    assert select_route_lines(db, job) == ([], 0)


def test_only_the_answers_of_the_lines_asked_about_are_looked_up(db):
    """A run of 40,000 lines asks after each message, under SQLite's write lock."""
    first, _second, unread = nana = drafted(db, "nana_a_01.ks", 3)
    job = start(db, nana)
    for line_id in nana[:2]:
        answer(db, line_id, "review", job=job)
    sent = []
    event.listen(db.connection(), "before_cursor_execute", lambda _c, _cursor, *query: sent.append(query[:2]))
    assert answered_in_run(db, job, frozenset([first, unread]), "review") == {first}
    [(sql, params)] = sent
    assert "job_id=? AND line_id=?" in str(db.connection().exec_driver_sql(f"EXPLAIN QUERY PLAN {sql}", params).all())


# --- Review ---


def test_first_review_takes_every_line_but_the_routes(ctx, db):
    nana, scene, menu = drafted(db, "nana_a_01.ks"), drafted(db, "nana_a_h01.ks"), drafted(db, "menu.ks")
    assert sent(ctx, start(db, nana, scene), "review") == [*scene, *menu]


def test_first_review_takes_every_line_without_routes(ctx, db):
    nana, menu = drafted(db, "nana_a_01.ks"), drafted(db, "menu.ks")
    assert sent(ctx, start(db, nana, routes=[]), "review") == [*nana, *menu]


# --- Route review ---


@pytest.fixture
def standing(db):
    """One line of a route for each way a line can stand when Route review starts."""
    names = "clean both failing flagged back accepted answered read".split()
    ids = dict(zip(names, drafted(db, "nana_a_01.ks", len(names)), strict=True))
    for name in ("failing", "flagged", "read"):
        answer(db, ids[name], "review", at=T0)
    change(db, ids["both"], **FAILING)
    change(db, ids["failing"], **FAILING)
    change(db, ids["flagged"], flags=FLAG)
    change(db, ids["accepted"], status="accepted")
    answer(db, ids["back"], "escalate", at=T0)
    answer(db, ids["back"], "spot-check", "sent_back", at=T0 + timedelta(seconds=1))
    change(db, ids["back"], flags=[{"stage": "spot-check", "author": "human", "note": "wrong"}])
    answer(db, ids["answered"], "escalate", "flagged", at=T0)
    change(db, ids["answered"], flags=[{"stage": "escalate", "author": "t", "note": "unsure"}])
    return ids


@pytest.mark.parametrize("options, more", [
    ({}, []),
    ({"review_accepted": True}, ["accepted"]),
    ({"escalate_again": True}, ["answered"]),
    ({"review_again": True}, ["read"]),
])
def test_route_review_takes_what_review_and_escalate_would(db, standing, options, more):
    drafted(db, "menu.ks")
    job = start(db, [standing["clean"]], **options)
    names = {line_id: name for name, line_id in standing.items()}
    taken = [names[i] for i in ids_of(select_route_lines(db, job)[0])]
    assert taken == ["clean", "both", "failing", "flagged", "back", *more]


@pytest.mark.parametrize("options, more", [({}, []), ({"review_accepted": True}, ["accepted"])])
def test_the_lines_the_guard_keeps_out_are_those_route_review_would_have_read(db, standing, options, more):
    """All of these stand in an h-scene script. First Review of this run comes before, and has read `clean` by now."""
    db.query(ScriptFile).filter_by(relative_path="nana_a_01.ks").one().relative_path = "nana_a_h01.ks"
    drafted(db, "menu_h01.ks")  # in no route
    job = start(db, [standing["clean"]], **options)
    answer(db, standing["clean"], "review", job=job)
    taken = {name for name, line_id in standing.items() if line_id in guarded_route_lines(db, job)}
    assert taken == {"clean", "both", "failing", "flagged", "back", *more}
    assert select_route_lines(db, job) == ([], 0)


def test_only_the_guard_keeps_lines_out_and_only_lines_of_the_run_that_parse(db):
    scene, later = drafted(db, "nana_a_h01.ks", 3), drafted(db, "nana_a_h02.ks")
    nana = drafted(db, "nana_a_01.ks")
    change(db, scene[0], source_raw=BROKEN)
    scope = {"file_ids": [db.get(Line, ids[0]).file_id for ids in (scene, nana)]}
    assert guarded_route_lines(db, start(db, scene, later, nana, scope=scope)) == set(scene[1:])
    assert guarded_route_lines(db, start(db, scene, later, nana, scope=scope, route_guard=False)) == frozenset()


def test_route_review_stays_inside_the_run(db):
    nana, later = drafted(db, "nana_a_01.ks"), drafted(db, "nana_a_02.ks")
    job = start(db, nana, later, scope={"file_ids": [db.get(Line, nana[0]).file_id]})
    assert ids_of(select_route_lines(db, job)[0]) == nana


def test_a_copy_of_a_repeated_scene_is_not_read(db):
    first = add_script(db, "nana_a_01.ks", SCENE, status="drafted", translation="Text.")
    copy = add_script(db, "nana_a_02.ks", SCENE)
    assert ids_of(select_route_lines(db, start(db, first, copy))[0]) == first


BROKEN = "[broken"  # a tag that never ends


@pytest.mark.parametrize("review, skipped", [(None, 2), ({"selected": 0}, 2), ({"selected": 5}, 1)])
def test_lines_whose_source_no_longer_parses_are_counted_unless_first_review_told_of_them(db, review, skipped):
    fine, unreviewed, failing = nana = drafted(db, "nana_a_01.ks", 3)
    menu = drafted(db, "menu.ks")
    for line_id in (unreviewed, failing, menu[0]):
        change(db, line_id, source_raw=BROKEN)
    answer(db, failing, "review", at=T0)
    change(db, failing, **FAILING)  # only Escalate would take this one, so first Review never saw it
    job = start(db, nana)
    job.summary = {} if review is None else {"review": review}
    lines, count = select_route_lines(db, job)
    assert (ids_of(lines), count) == ([fine], skipped)


# --- Re-review ---


@pytest.mark.parametrize("again", [False, True])
def test_rereview_takes_unread_route_lines_and_repaired_other_lines(ctx, db, again):
    unread, polished, failing, read, flagged, reviewed = nana = drafted(db, "nana_a_01.ks", 6)
    repaired, _untouched = menu = drafted(db, "menu.ks")
    job = start(db, nana, review_again=again)
    for line_id in (polished, read, repaired):
        polish(db, line_id, job)
    answer(db, read, "review", job=job)
    change(db, failing, **FAILING)
    change(db, flagged, flags=FLAG)
    answer(db, reviewed, "review")
    change(db, reviewed, **FAILING)
    first_look = [unread, polished, failing, *([reviewed] if again else [])]
    assert ids_of(unread_route_lines(db, job)) == first_look
    assert sent(ctx, job, "review", repairs_only=True, finish=False) == [*first_look, menu[0]]
    assert sent(ctx, job, "escalate") == [failing, flagged, reviewed]  # kept as they were, so still in doubt


def test_an_answer_of_another_run_does_not_make_a_line_read(db):
    nana = drafted(db, "nana_a_01.ks")
    job, earlier = start(db, nana, review_again=True), start(db, nana)
    answer(db, nana[0], "review", job=earlier)
    assert ids_of(unread_route_lines(db, job)) == nana


def test_one_chunk_can_hold_first_looks_and_re_reviews(ctx, db):
    kept_from_codex, unread = ids = add_script(
        db, "nana_a_01.ks", ["nakedの話", "朝の話"], status="drafted", translation="Text."
    )
    job = start(db, ids)
    for line_id in ids:
        polish(db, line_id, job)
    rewrite = {"action": "rewrite", "text": "New text.", "note": "He, not she."}
    review = FakeReviewRunner({line_id: rewrite for line_id in ids})
    verify = FakeReviewRunner({line_id: {"action": "flag", "note": "Meaning lost."} for line_id in ids})

    run_job(ctx, job.id, review, stage="review", repairs_only=True, check=verify)

    [request] = review.requests
    assert [(entry["id"], entry.get("earlier"), entry.get("changed_by")) for entry in entries(request)] == [
        (str(kept_from_codex), "Earlier text.", "Fluency"), (str(unread), None, None),
    ]
    assert [r.line_ids for r in verify.requests] == [(kept_from_codex,)]
    db.expire_all()
    first, other = db.get(Line, unread), db.get(Line, kept_from_codex)
    assert (first.translation, first.flags) == ("New text.", [])
    assert other.translation == "Text."
    assert [flag["note"] for flag in other.flags] == ["He, not she. Verify agreed: Meaning lost. Proposed: New text."]


# --- Escalate ---


@pytest.mark.parametrize("again", [False, True])
def test_escalate_passes_the_lines_the_closing_message_answered(ctx, db, again):
    kept, still_failing, left = nana = drafted(db, "nana_a_01.ks", 3)
    menu = drafted(db, "menu.ks", 1)
    for line_id in (*nana, *menu):
        change(db, line_id, **FAILING)
    job = start(db, nana, escalate_again=again)
    answer(db, kept, "escalate", "kept", job=job)
    answer(db, still_failing, "escalate", "flagged", job=job)
    assert settled_in_run(db, job) == {kept, still_failing}
    assert sent(ctx, job, "escalate") == [left, *menu]


def test_a_refusal_or_an_answer_of_another_run_settles_nothing(db):
    refused, before = nana = drafted(db, "nana_a_01.ks")
    job, earlier = start(db, nana), start(db, nana)
    answer(db, refused, "escalate", "blocked", job=job)
    answer(db, before, "escalate", "kept", job=earlier)
    assert settled_in_run(db, job) == frozenset()


# --- which stages the run will list ---


@pytest.mark.parametrize("other, options, stages", [
    ({"status": "untranslated"}, {}, ["review", "route_review"]),
    ({"status": "drafted", "translation": "Text."}, {}, ["review", "route_review"]),
    ({"status": "accepted", "translation": "Text."}, {}, ["route_review"]),
    ({"status": "accepted", "translation": "Text."}, {"review_accepted": True}, ["review", "route_review"]),
    ({"status": "accepted", "translation": "Text."}, {"include_drafted": True}, ["review", "route_review"]),
    ({"status": ORPHANED}, {}, ["route_review"]),
])
def test_review_has_lines_only_when_the_run_works_on_one_outside_its_routes(db, other, options, stages):
    route = add_script(db, "route.ks", ["雨。"], status="untranslated")
    add_script(db, "other.ks", ["雪。"], **other)
    assert stages_with_lines(db, start(db, route, **options)) == stages


def test_review_has_the_lines_the_guard_keeps_out_of_a_route(db):
    route = add_script(db, "route.ks", ["雨。", "イク。"], status="untranslated")
    assert stages_with_lines(db, start(db, route)) == ["review"]  # the row beside an explicit one stays out too
    assert stages_with_lines(db, start(db, route, route_guard=False)) == ["route_review"]


def test_a_source_with_no_text_gives_no_stage_a_line(db):
    route = add_script(db, "route.ks", ["雨。"], status="untranslated")
    add_script(db, "other.ks", ["　"], status="untranslated")
    assert stages_with_lines(db, start(db, route)) == ["route_review"]


def test_a_copy_of_a_repeated_scene_gives_no_stage_a_line(db):
    route = add_script(db, "route.ks", SCENE, status="untranslated")
    add_script(db, "replay.ks", SCENE, status="untranslated")  # gets the first copy's English when the run ends
    assert stages_with_lines(db, start(db, route)) == ["route_review"]


@pytest.mark.parametrize("broken, stages", [("other.ks", ["route_review"]), ("route.ks", ["review"])])
@pytest.mark.parametrize("state", [{"status": "untranslated"}, {"status": "drafted", "translation": "Text."}])
def test_a_source_that_no_longer_parses_gives_no_stage_a_line(ctx, db, broken, stages, state):
    ids = {path: add_script(db, path, ["雨。"], **state) for path in ("route.ks", "other.ks")}
    change(db, ids[broken][0], source_raw=BROKEN)
    assert stages_with_lines(db, start(db, ids["route.ks"])) == stages


def test_read_through_has_a_reviewed_line_that_still_fails_qc(db):
    route = drafted(db, "route.ks", count=1)
    answer(db, route[0], "review")
    job = start(db, route)
    assert stages_with_lines(db, job) == []
    change(db, route[0], **FAILING)
    assert stages_with_lines(db, job) == ["route_review"]


def test_the_stages_named_at_the_start_are_those_that_find_lines_after_draft(ctx, db):
    route = add_script(db, "route.ks", ["雨。", "風。"], status="untranslated")
    other = add_script(db, "other.ks", ["雪。"], status="untranslated")
    for scripts, stages in (([route], ["review", "route_review"]), ([route, other], ["route_review"])):
        for line_id in (*route, *other):
            change(db, line_id, status="untranslated", translation=None)
        job = start(db, *scripts)
        assert stages_with_lines(db, job) == stages
        for line_id in (*route, *other):
            change(db, line_id, status="drafted", translation="Text.")
        assert bool(sent(ctx, job, "review")) is ("review" in stages)
        assert bool(select_route_lines(db, job)[0]) is ("route_review" in stages)
