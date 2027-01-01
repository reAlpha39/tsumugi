"""Route review reads each route in story order: what goes out, what is saved, and what is left to the other stages."""

import re
from threading import Barrier
from types import SimpleNamespace

import pytest

from app.answer_stages import answer_stages
from app.db.models import Character, Job, Line, Project
from app.translation import route_prompt, route_rows, route_stage
from app.translation.codex_runner import BASE_ENDING
from app.translation.pipeline import _finish_pipeline, run_job
from app.translation.route_prompt import CODEX_TOKENS, READ_NOTE, tokens
from tests.fakes import FakeReviewRunner
from tests.repeat_helpers import add_script
from tests.translation.route_world import MACROS, NOTE, World, codex, nana, rewrite, world  # noqa: F401  3 fixtures
from tests.translation.test_route_select import BROKEN, FAILING, FLAG, change, polish


@pytest.fixture
def short_sessions(monkeypatch):
    monkeypatch.setattr(route_prompt, "SESSION_ROWS", 180)
    monkeypatch.setattr(route_prompt, "LEFTOVER_ROWS", 60)


# --- order ---


@pytest.mark.parametrize("workers", [1, 3])
def test_a_route_starts_when_the_ones_it_reads_first_are_done(world, codex, workers):
    nana, common, opening = world.script("nana_01.ks"), world.script("common_01.ks"), world.script("op_01.ks")
    world.route("Nana", nana, before=["Common", "Opening"])
    world.route("Opening", opening)
    world.route("Common", common, before=["Opening"])
    codex.changes = {common[3]: rewrite("Common as read now.")}
    assert world.run(workers=workers) == "done"
    assert world.asked() == [opening, common, nana]
    story = world.start(2)
    # in story order, whatever order the list and "Read first" have, with the English of this run
    assert story.index("op_01.ks text 0.") < story.index("common_01.ks text 0.") < story.index("Common as read now.")
    assert "nana_01.ks" not in story


def test_a_route_gets_the_story_of_the_routes_its_own_read_first(world, codex):
    nana, common, opening = (world.script(f"{name}_01.ks") for name in ("nana", "common", "op"))
    world.route("Nana", nana, before=["Common"])
    world.route("Common", common, before=["Opening"])
    world.route("Opening", opening)
    world.route("Ran", world.script("ran_01.ks"))
    assert world.run() == "done"
    story = next(text for text in (world.start(i) for i in range(4)) if "common_01.ks text 0." in text)
    assert story.index("op_01.ks text 0.") < story.index("common_01.ks text 0.")
    assert "ran_01.ks" not in story and "nana_01.ks" not in story


def test_the_files_list_goes_by_the_order_the_routes_are_read(world):
    """Not by file id: a script imported late can stand early in its route. A script with nothing to read is left out."""
    second, first, after, done = (world.script(f"{name}.ks") for name in ("second", "first", "after", "done"))
    for line_id in done:
        world.line(line_id).status = "accepted"
    world.route("After", after, before=["Nana"])
    world.route("Nana", first, done, second)
    assert world.run() == "done"
    assert world.job.summary["stage_order"] == ["first.ks", "second.ks", "after.ks"]


def test_routes_that_do_not_wait_for_each_other_run_side_by_side(world, codex):
    both = Barrier(2, timeout=10)
    codex.steps["message"] = [{"during": lambda call: both.wait()} for _ in range(2)]
    ran, nana = world.script("ran_01.ks"), world.script("nana_01.ks")
    world.route("Ran", ran)
    world.route("Nana", nana)
    assert world.run(workers=2) == "done"
    assert sorted(world.asked()) == sorted([ran, nana])


def test_routes_with_the_same_start_open_a_session_each(world):
    world.route("Common", world.script("common_01.ks"))
    for name in ("Nana", "Ran"):
        ids = world.script(f"{name}_01.ks", speaker=name)
        world.route(name, ids, before=["Common"])
    world.db.add_all([Character(name_jp=name, name_en=name) for name in ("Nana", "Ran")])
    world.db.commit()
    world.run()
    assert world.kinds() == ["base", "message"] * 3
    assert world.start(1) == world.start(2)


# --- what is saved ---


def test_every_line_is_saved_as_a_review_with_its_reason(world, codex, nana):
    codex.changes = {nana[0]: rewrite("He left."), nana[1]: rewrite("He has left.", "wording")}
    assert world.run() == "done"
    assert world.kinds() == ["base", "message", "message", "message"]
    assert [call.session for call in codex.calls] == ["S1"] * 4
    assert world.asked() == [nana[:90], nana[90:180], nana[180:]]
    assert world.answers(nana[0]) == [("review", "rewrote", NOTE)]
    assert world.answers(nana[1]) == [("review", "kept", 
        f"Read-through: style suggestion, not used. {NOTE} Suggested: He has left.")]
    assert {tuple(world.answers(i)) for i in nana[2:]} == {(("review", "kept", READ_NOTE),)}
    assert [world.line(i).translation for i in nana[:3]] == ["He left.", "nana_01.ks text 1.", "nana_01.ks text 2."]
    assert "You are the reviewer" in codex.calls[1].text and "You are the reviewer" not in codex.calls[2].text
    [first, *_] = world.log("chunk_sent")
    assert first.startswith("Nana: message 1 of 3 sent: nana_01.ks, lines 0 to 89, cx (gpt-6.2-sol)")
    assert len(world.log("reply")) == 3 and world.log("rewrote") == [f"Rewrote #{nana[0]}"]
    assert world.log()[-1] == "Read-through: 270 lines, 269 kept, 1 rewritten, 0 restored, 0 flagged"
    assert world.job.summary["route_review"]["selected"] == 270 and "route_review" in world.job.summary["stage_starts"]
    assert world.job.chunks_done == world.job.chunks_total == 3
    assert world.accounted(nana) == []


def test_a_change_of_a_line_fluency_rewrote_is_used(world, codex, nana):
    codex.changes = {nana[0]: rewrite("He left.")}
    world.job = Job(stage="draft", scope={}, options={"route_guard": True, "routes": world.routes})
    world.db.add(world.job)
    world.db.commit()
    polish(world.db, nana[0], world.job)
    world.run()
    assert (world.line(nana[0]).translation, world.line(nana[0]).flags) == ("He left.", [])


def test_tags_are_masked_in_a_message_and_put_back_in_the_answer(world, codex, nana):
    world.edit(nana[0], source_raw="犬　が[wait time=9]来た", translation="The dog [wait time=9]came.")
    codex.changes = {nana[0]: rewrite("A dog [[T0]]came.")}
    world.run()
    assert f'[{nana[0]}, null, "犬が[[T0]]来た", "The dog [[T0]]came."]' in codex.calls[1].text
    assert world.line(nana[0]).translation == "A dog [wait time=9]came."


def test_a_macro_with_a_meaning_is_explained(world, codex, nana):
    project = world.db.query(Project).one()
    project.engine, project.parser_config = "hibiki", {**project.parser_config, **MACROS}
    world.db.commit()
    world.edit(nana[0], source_raw="[一人称]の話")
    world.run()
    assert "SELF annotations describe" in codex.calls[1].text and "⟪SELF0:first-person⟫の話" in codex.calls[1].text


def test_the_story_shows_the_names_of_the_export(world, codex):
    world.db.add(Character(id=7, name_jp="奈々", name_en="Nana Kohinata", given_en="Nana"))
    world.db.add(Character(id=8, name_jp="裸の男", name_en="Naked Man"))
    world.route("Common", world.script("common_01.ks", speaker="奈々", character_id=7),
                world.script("common_02.ks", 2, status="accepted", speaker="裸の男", character_id=8))
    world.route("Nana", world.script("nana_01.ks"), before=["Common"])
    world.run()
    assert "\nNana: common_01.ks text 0.\n" in world.start(1)
    assert "\n裸の男: common_02.ks text 0.\n" in world.start(1) and "Naked" not in world.start(1)


def test_the_text_of_another_changed_line_becomes_a_flag_that_names_it(world, codex, nana):
    world.edit(nana[5], source_raw="犬が庭で吠えている")
    world.edit(nana[100], source_raw="明日のテストは延期")
    codex.changes = {nana[5]: rewrite("The dog barks."), nana[6]: rewrite("Same."), nana[7]: rewrite("Same."),
                     nana[100]: rewrite("The dog barks.")}  # in the next message
    codex.closing = {nana[100]: None}
    world.run()
    assert world.line(nana[5]).translation == "The dog barks."
    assert (world.line(nana[6]).translation, world.line(nana[7]).translation) == ("Same.", "Same.")  # alike in Japanese
    line = world.line(nana[100])
    assert line.translation == "nana_01.ks text 100."
    assert [flag["note"] for flag in line.flags] == [
        f"Read-through: new English not used, it is the same as that of #{nana[5]}, whose Japanese says something else: "
        "The dog barks."]
    assert f"#{nana[5]}" in codex.calls[-1].text  # the closing message says what was wrong


# --- the closing message ---


def test_the_closing_message_settles_the_lines_in_doubt(world, codex, nana):
    flagged, failing, both, sent_back, reviewed, blocked = nana[:6]
    change(world.db, blocked, flags=[{"stage": "escalate", "kind": "blocked", "author": "t", "note": "agy refused"}])
    change(world.db, flagged, flags=FLAG)
    change(world.db, failing, **FAILING)
    change(world.db, both, flags=[{"stage": "fluency", "author": "t", "note": "her or him?"}], **FAILING)
    change(world.db, sent_back, flags=[{"stage": "spot-check", "author": "human", "note": "too stiff"}])
    codex.closing = {failing: {"text": "Shorter."}}
    assert world.run() == "done"
    assert world.asked("closing") == [[*nana[:4], blocked]]
    closing = codex.calls[-1]
    assert closing.session == codex.calls[1].session
    for line_id, why in ((flagged, "who is he?"), (failing, "Too long"), (both, "Too long; her or him?"),
                         (blocked, "an earlier step was not sure of this line")):
        assert re.search(rf'^\[?\[{line_id}, .*, "{re.escape(why)}"\]', closing.text, re.M)
    assert [world.answers(i)[1][:2] for i in nana[:4]] == [
        ("escalate", "kept"), ("escalate", "rewrote"), ("escalate", "kept"), ("escalate", "kept")]
    again = "Read-through, second look. Earlier problem: "
    assert [world.answers(i)[1][2] for i in (flagged, failing, both, blocked)] == [
        f"{again}Review flagged it: who is he?", f"{again}Too long", f"{again}Too long; Fluency flagged it: her or him?",
        f"{again}Escalate flagged it: agy refused"]
    assert (world.line(failing).translation, world.line(failing).qc_status) == ("Shorter.", "clean")
    assert world.line(flagged).flags == world.line(both).flags == []
    assert {answer.stage for answer in answer_stages(world.db, nana)} == {"route_review"}  # saved as review and escalate
    assert [flag["note"] for flag in world.line(sent_back).flags] == ["too stiff"]  # the person's own doubt stays
    assert world.answers(reviewed) == [("review", "kept", READ_NOTE)]
    assert world.log("chunk_sent")[-1].startswith("Nana: closing message sent: 5 lines, cx (gpt-6.2-sol)")
    assert f"Settled #{flagged}: kept as it was" in world.log("settled")
    assert world.accounted(nana) == []


def test_a_hundred_lines_in_doubt_go_in_two_closing_messages(world, nana):
    for line_id in nana[:100]:
        world.line(line_id).flags = FLAG
    world.db.commit()
    world.run()
    assert world.asked("closing") == [nana[:90], nana[90:100]]


def test_a_line_the_closing_answer_leaves_out_goes_to_escalate(world, codex, nana):
    for line_id in nana[:2]:
        change(world.db, line_id, flags=FLAG)
    codex.closing = {nana[1]: None}
    world.run()
    assert world.line(nana[0]).flags == [] and world.line(nana[1]).flags == FLAG
    assert "Nana: 1 line read but still in doubt: no closing answer" in world.log()


def test_a_line_a_person_settles_meanwhile_is_not_in_the_closing_message(world, codex, nana):
    for line_id in nana[:2]:
        change(world.db, line_id, flags=FLAG)
    codex.steps["message"] = [{}, {}, {"during": lambda call: world.edit(nana[0], status="approved", flags=[])}]
    world.run()
    assert world.asked("closing") == [[nana[1]]]


# --- not worth a session ---


def test_a_few_lines_of_a_long_script_make_no_call(world, codex):
    ids = world.script("nana_01.ks", 40, done=60)
    world.route("Nana", ids, world.script("nana_02.ks", status="accepted"))
    assert world.run() == "done"
    assert codex.calls == []
    told, _summary = world.log()
    assert told.startswith("Nana: 40 lines not read with the route: too few for a session, which would read ~")
    assert world.accounted(ids) == ids


def test_lines_left_unread_count_once_when_the_next_stage_takes_them(world, codex):
    ids = world.script("nana_01.ks", 40, done=60)
    world.route("Nana", ids, world.script("nana_02.ks", status="accepted"))
    world.run()
    assert world.job.summary["files"] == {"nana_01.ks": 40}
    assert world.log()[-1] == "Read-through: 40 lines, all skipped"
    review = FakeReviewRunner()
    run_job(world.ctx, world.job.id, review, finish=False, stage="review", repairs_only=True)
    world.db.expire_all()
    assert sorted(i for request in review.requests for i in request.line_ids) == ids
    assert world.job.summary["files"] == {"nana_01.ks": 40}


def test_the_log_says_how_many_lines_were_skipped(world, codex):
    world.route("Nana", world.script("nana_01.ks", 100))
    world.route("Rei", world.script("rei_01.ks", 40, done=60), world.script("rei_02.ks", status="accepted"))
    world.run()
    assert world.log()[-1] == "Read-through: 140 lines, 100 kept, 0 rewritten, 0 restored, 0 flagged, 40 skipped"


def test_a_finished_run_counts_the_lines_it_left_but_not_one_sent_back_meanwhile(world, codex):
    """Without Escalate no stage takes the flagged lines that Read-through leaves."""
    flags = [{"stage": "review", "note": "Who speaks?", "author": "api:x"}]
    left, accepted = world.script("nana_01.ks", 40, done=60, flags=flags), world.script("nana_02.ks", 3, status="accepted")
    world.route("Nana", left, accepted)
    world.run()
    world.edit(accepted[0], status="drafted", flags=flags)
    with world.ctx.Session() as db:
        _finish_pipeline(db, db.get(Job, world.job.id), "done")
        db.commit()
        assert db.get(Job, world.job.id).summary["files"] == {"nana_01.ks": 40}


def test_a_route_with_nothing_to_check_makes_no_call_and_can_still_be_read_first(world, codex):
    world.route("Nana", world.script("nana_01.ks"), before=["Common"])
    world.route("Common", world.script("common_01.ks", status="accepted"))
    world.run()
    assert world.kinds() == ["base", "message"]
    assert "common_01.ks text 0." in world.start()


def test_a_run_with_nothing_to_check_leaves_no_trace(world, codex):
    world.route("Nana", world.script("nana_01.ks", status="accepted"))
    assert world.run() == "done"
    assert codex.calls == [] and world.log() == []
    assert world.job.summary["route_review"] == {"selected": 0}


def test_a_route_to_read_first_without_english_is_named_in_the_log(world, codex, short_sessions):
    nana = world.script("nana_01.ks", 270)
    world.route("Common", add_script(world.db, "common_01.ks", ["朝の話", "nakedの話"]))
    world.route("Nana", nana, before=["Common"])
    world.run()
    assert "common_01.ks" not in world.start() and world.kinds().count("base") == 2
    assert world.log().count("Nana: Common has no English to show, so it is left out of the story") == 1


# --- a long route ---


def test_the_next_part_of_a_long_route_has_all_before_it_as_story(world, codex, short_sessions):
    first, second = world.script("nana_01.ks", 180), world.script("nana_02.ks", 180)
    world.route("Nana", first, second)
    change(world.db, first[0], flags=FLAG)
    saved = []
    codex.steps["base"] = [{}, {"during": lambda call: saved.extend(codex.saved)}]
    world.run()
    assert world.kinds() == ["base", "message", "message", "closing", "base", "message", "message"]
    assert saved == ["S2"]  # the first part's session went when it ended
    assert world.asked() == [first[:90], first[90:], second[:90], second[90:]]
    assert "nana_01.ks text 179." in world.start(1) and "nana_02.ks" not in world.start(1)
    assert world.accounted(first + second) == []


def test_a_part_that_is_not_worth_it_does_not_end_the_route(world, codex, short_sessions):
    few, many = world.script("a_01.ks", 40, done=60), world.script("a_03.ks", 180)
    scenes = world.script("a_02.ks", 170, status="accepted")
    world.route("Nana", few, scenes, many)
    world.run()
    assert world.asked() == [many[:90], many[90:]]
    assert "a_01.ks text 0." in world.start() and "a_02.ks text 0." in world.start()
    assert world.accounted(few + many) == few


def test_a_small_leftover_joins_the_last_session(world, codex, short_sessions):
    first, last = world.script("nana_01.ks", 180), world.script("nana_02.ks", 40)
    world.route("Nana", first, last)
    world.run()
    assert world.kinds() == ["base", "message", "message", "message"]
    assert world.asked() == [first[:90], first[90:], last]
    assert world.accounted(first + last) == []


def test_a_leftover_worth_its_own_start_gets_it(world, codex, short_sessions):
    first, last = world.script("nana_01.ks", 150), world.script("nana_02.ks", 90)
    world.route("Nana", first, last)
    world.run()
    assert world.kinds() == ["base", "message", "message", "base", "message"]
    assert world.accounted(first + last) == []


@pytest.mark.parametrize("count, starts", [(70, 2), (20, 1)])
def test_a_leftover_too_long_to_join_is_read_alone_only_as_a_whole_script(world, codex, short_sessions, count, starts):
    first, last = world.script("nana_01.ks", 180), world.script("nana_02.ks", count, done=70 - count)
    world.route("Nana", first, last)
    world.run()
    assert world.kinds().count("base") == starts
    assert world.accounted(first + last) == ([] if starts == 2 else last)


def test_small_parts_on_both_sides_join_too(world, codex, short_sessions):
    scripts = [world.script("a_01.ks", 40), world.script("a_02.ks", 160), world.script("a_03.ks", 40)]
    world.route("Nana", *scripts)
    world.run()
    assert world.kinds().count("base") == 1
    assert world.accounted(sum(scripts, [])) == []


def test_a_few_lines_spread_over_two_parts_open_no_session(world, codex, short_sessions):
    few = [world.script("a_01.ks", 3, done=117), world.script("a_02.ks", 3, done=117)]
    world.route("Nana", *few)
    world.run()
    assert codex.calls == []
    assert world.accounted(sum(few, [])) == sum(few, [])


def test_a_good_part_is_read_also_when_the_leftover_makes_the_session_too_dear(
    world, codex, short_sessions, monkeypatch,
):
    monkeypatch.setattr(route_stage, "worth_it", lambda ask, other: ask == 60)  # the first part alone
    first = world.script("nana_01.ks", 60, done=100)
    last = world.script("nana_02.ks", 2, done=48)
    world.route("Nana", first, last)
    world.run()
    assert world.kinds().count("base") == 1
    assert world.accounted(first + last) == []


# --- a whole script ---


def test_a_short_script_gets_a_session_of_its_own(world, codex):
    ids = world.script("nana_01.ks", 3)
    world.route("Nana", ids, world.script("nana_02.ks", status="accepted"))
    world.run()
    assert world.kinds() == ["base", "message"]
    assert world.accounted(ids) == []


@pytest.mark.parametrize("done, is_read", [(3, True), (4, False)])
def test_a_script_counts_as_whole_from_half_of_its_lines_on(world, codex, done, is_read):
    ids = world.script("nana_01.ks", 3, done=done)
    world.route("Nana", ids)
    world.run()
    assert world.accounted(ids) == ([] if is_read else ids)


@pytest.mark.parametrize("other", [{"status": "pending", "translation": None}, {"source_raw": "nakedの話"}])
def test_copies_without_english_and_lines_kept_out_do_not_count(world, codex, other):
    ids = world.script("nana_01.ks", 3, done=10)
    world.route("Nana", ids)
    for line_id in range(ids[-1] + 4, ids[-1] + 11):
        change(world.db, line_id, **other)
    world.run()
    assert world.accounted(ids) == []


def test_a_script_with_nothing_to_check_goes_along_in_english(world, codex):
    first, last = world.script("a_01.ks", 90), world.script("a_03.ks", 90)
    between = world.script("a_02.ks", 3, status="accepted")
    world.route("Nana", first, between, last)
    codex.steps["message"] = [{"during": lambda call: world.edit(between[1], translation="Edited.")}]
    world.run()
    lead = codex.calls[2].text.split("File a_03.ks")[0]
    assert "a_02.ks text 0.\nEdited.\na_02.ks text 2." in lead and "の1行目" not in lead


def test_a_start_stays_under_the_limit_without_the_scripts_furthest_back(world, monkeypatch):
    monkeypatch.setattr(route_rows, "START_TOKENS", CODEX_TOKENS + 1_000)
    far, near = world.script("far_01.ks", status="accepted"), world.script("near_01.ks", status="accepted")
    world.route("Nana", far, near, world.script("nana_01.ks"))
    world.run()
    assert tokens(world.start().removesuffix(BASE_ENDING)) <= 1_000
    assert "near_01.ks text 0." in world.start() and "far_01.ks" not in world.start()


def test_accepted_lines_are_read_when_the_run_asks_for_them(world, codex, nana):
    world.edit(nana[0], status="accepted")
    codex.changes = {nana[0]: rewrite("He left.")}
    world.run(review_accepted=True)
    assert world.line(nana[0]).translation == "He left."


# --- the content guard ---


SECRET = "She was naked."


@pytest.fixture
def scenes(world):
    """A route that reads another first, with a line kept from Codex in every place a text can go."""
    common, first, between, last = (world.script(path, count, **fields) for path, count, fields in (
        ("common_01.ks", 5, {"status": "accepted"}), ("nana_01.ks", 91, {}),
        ("nana_02.ks", 5, {"status": "accepted"}), ("nana_03.ks", 95, {})))
    world.route("Common", common)
    world.route("Nana", first, between, last, before=["Common"])
    for line_id in (common[2], first[2], between[2], last[2]):
        change(world.db, line_id, translation=SECRET)
    return SimpleNamespace(common=common, first=first, between=between, last=last)


def test_a_route_the_guard_keeps_out_whole_is_named_in_the_log_once(world, codex):
    ids = world.script("nana_h01.ks")
    world.route("Nana", ids)
    for _ in range(2):  # Continue does not say it again
        assert world.run() == "done"
        [event] = world.events()
        assert (event.message, event.line_ids) == (
            "100 lines of the routes stay out of the session because of the content guard: Review and Escalate take "
            "them as usual", ids)
    assert codex.calls == [] and world.job.summary["route_review"] == {"selected": 0}
    assert world.accounted(ids) == ids


def test_one_line_the_guard_keeps_out(world, nana):
    world.edit(nana[40], source_raw="nakedの話")
    world.run()
    assert world.log().count("1 line of the routes stays out of the session because of the content guard: Review and "
                             "Escalate take it as usual") == 1
    assert world.accounted(nana) == [nana[40]]


def test_with_the_guard_off_an_h_scene_is_read_and_nothing_is_said(world):
    ids = world.script("nana_h01.ks")
    world.route("Nana", ids)
    world.run(route_guard=False)
    assert world.asked() == [ids]
    assert not any("content guard" in message for message in world.log())


def test_a_script_the_run_leaves_out_is_in_no_text_that_goes_out(world, codex, scenes):
    """The guard is off: every other line is read, also one with a listed word. A route read first obeys it too."""
    change(world.db, scenes.last[1], flags=FLAG)
    skipped = [world.db.get(Line, ids[0]).file_id for ids in (scenes.common, scenes.first)]
    assert world.run(route_guard=False, route_skip=skipped) == "done"
    sent = "\n".join(call.text for call in codex.calls)
    assert "nana_01.ks text" not in sent and "common_01.ks text" not in sent
    assert "(91 lines left out)" in world.start()
    assert "Nana: Common has no English to show, so it is left out of the story" in world.log()
    assert "nana_03.ks text" in sent and SECRET in sent
    assert world.accounted(scenes.first + scenes.last) == scenes.first
    assert ("91 lines of the routes stay out of the session because Include explicit scripts is off: Review and "
            "Escalate take them as usual") in world.log()


def test_no_line_kept_from_codex_is_in_any_text_that_goes_out(world, codex, scenes):
    doubted, kept_out = scenes.last[1], scenes.last[2]
    change(world.db, doubted, flags=[{"stage": "review", "author": "t", "note": f"Proposed: {SECRET}"}])
    change(world.db, kept_out, flags=FLAG)
    assert world.run() == "done"
    assert not any("naked" in call.text for call in codex.calls)
    assert all("(1 line left out)" in text for text in (world.start(), codex.calls[1].text, codex.calls[2].text))
    assert codex.calls[2].text.count("(1 line left out)") == 2  # in the script in between and in its own
    assert world.asked("closing") == [[doubted]]
    assert "an earlier step was not sure of this line" in codex.calls[-1].text
    assert world.accounted(scenes.first + scenes.last) == [scenes.first[2], kept_out]
    assert "Nana: 2 lines not read with the route: kept out of the session by the content guard" in world.log()


def test_a_word_that_only_the_row_as_sent_holds_keeps_the_line_out(world, codex, nana):
    """The wide space goes before a row is sent, and the runner's guard would refuse all 90 rows for the one word."""
    world.edit(nana[40], source_raw="タイ　クイズ")
    assert world.run() == "done"
    assert sum(world.asked(), []) == [*nana[:25], *nana[56:]]
    assert "Nana: 31 lines not read with the route: kept out of the session by the content guard" in world.log()
    assert world.accounted(nana) == nana[25:56]


def test_a_guard_turned_on_since_the_run_started_holds_for_what_goes_out(world, codex, nana, monkeypatch):
    """The lines of the routes stay those of the start; the runner's own guard would let the English through."""
    monkeypatch.setattr(world, "runner", lambda workers, guard: World.runner(world, workers, guard=True))
    world.edit(nana[40], translation=SECRET)
    world.run(route_guard=False)
    assert not any("naked" in call.text for call in codex.calls)
    assert world.accounted(nana) == [nana[40]]


def test_with_the_guard_off_nothing_is_left_out(world, codex, scenes):
    world.run(route_guard=False)
    assert all(SECRET in text for text in (world.start(), codex.calls[1].text, codex.calls[2].text))
    assert world.accounted(scenes.first + scenes.last) == []


def test_a_line_that_becomes_explicit_during_the_run_is_not_sent(world, codex, nana):
    codex.changes = {nana[0]: rewrite(SECRET)}
    change(world.db, nana[0], flags=FLAG)
    codex.steps["message"] = [{"during": lambda call: world.edit(nana[95], translation=SECRET)}]
    world.run()
    assert not any("naked" in call.text for call in codex.calls)
    assert world.asked()[1] == [i for i in nana[90:180] if i != nana[95]]
    assert world.asked("closing") == []  # its new English keeps it from Codex now
    assert world.accounted(nana) == [nana[95]]
    assert "Nana: 1 line read but still in doubt: no closing answer" in world.log()


def test_a_message_with_nothing_left_to_ask_is_not_sent(world, codex):
    ids = [world.script(f"a_0{n}.ks", 90) for n in range(3)]
    world.route("Nana", *ids)

    def approve(call):
        with world.ctx.Session() as db:
            db.query(Line).filter(Line.id.in_(ids[1])).update({"status": "approved"})
            db.commit()
    codex.steps["message"] = [{"during": approve}]
    world.run()
    assert world.asked() == [ids[0], ids[2]]
    assert "a_01.ks text 5." in codex.calls[2].text  # the next one tells what was in it
    assert "Nana: 90 lines not asked: changed by hand since the run chose them" in world.log()
    assert world.job.chunks_done == world.job.chunks_total


# --- sources that no longer parse ---


def test_lines_whose_source_no_longer_parses_are_counted_when_the_stage_starts(world, codex, nana):
    change(world.db, nana[0], source_raw=BROKEN)
    world.run()
    skipped = "Skipped 1 line whose source no longer parses with the parser settings — re-import needed"
    assert world.log().count(skipped) == 1 and world.job.summary["skipped"] == 1
    assert BROKEN not in codex.calls[1].text and "(1 line left out)" in codex.calls[1].text


def test_a_run_whose_only_lines_no_longer_parse_says_so(world, codex):
    ids = world.script("nana_01.ks", 2)
    for line_id in ids:
        change(world.db, line_id, source_raw=BROKEN)
    world.route("Nana", ids)
    assert world.run() == "done"
    assert codex.calls == []
    assert world.log("route_review_queued") == ["Read-through: no line to read"]
    [skipped] = world.log()
    assert skipped.startswith("Skipped 2 lines whose source no longer parses")


def test_a_source_that_stops_parsing_during_the_run_is_left_out(world, codex, nana):
    codex.steps["message"] = [{"during": lambda call: world.edit(nana[95], source_raw=BROKEN)}]
    assert world.run() == "done"
    assert nana[95] not in codex.calls[2].ids
    assert ("Nana: 1 line not read with the route: the source no longer parses with the parser settings"
            in world.log())
    assert world.accounted(nana) == [nana[95]]
