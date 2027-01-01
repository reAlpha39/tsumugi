"""Route review when something comes between: a person's edit, a failure, the quota, Pause, Stop and a crash. No line
may end unread without a log event, and nothing may land in `job.log`."""

from pathlib import Path
from threading import Barrier, Event
from types import SimpleNamespace

import pytest

from app.core import proc
from app.db.models import Line, Project
from app.translation import route_prompt, route_stage
from app.translation.route_session import RunSessions
from app.translation.route_stage import run_route_stage
from tests.translation.route_world import (  # noqa: F401  codex, nana and world are fixtures
    BOOM,
    MACROS,
    MIN,
    QUOTA,
    REFUSED,
    codex,
    nana,
    rewrite,
    world,
)
from tests.translation.test_route_select import BROKEN, FLAG, change


# --- a person meanwhile ---


def test_a_line_edited_while_its_message_is_out_keeps_the_text_of_the_person(world, codex, nana):
    codex.changes = {nana[0]: rewrite("He left.")}
    codex.steps["message"] = [{"during": lambda call: world.edit(nana[0], translation="Mine.", status="reviewed")}]
    world.run()
    assert (world.line(nana[0]).translation, world.line(nana[0]).status) == ("Mine.", "reviewed")
    assert world.answers(nana[0]) == []
    assert "Nana: 1 line changed by hand while the message was out, so its answer was not used" in world.log()
    assert world.accounted(nana) == [nana[0]]


def test_a_message_goes_out_with_the_english_of_that_moment(world, codex, nana):
    def meanwhile(call):
        world.edit(nana[90], translation="Mine.", status="approved")
        world.edit(nana[91], translation="Drafted again.")
    codex.steps["message"] = [{"during": meanwhile}]
    codex.changes = {nana[91]: rewrite("He left.")}
    world.run()
    message = codex.calls[2]
    assert nana[90] not in message.ids and '"Mine."]' in message.text and '"Drafted again."]' in message.text
    assert world.line(nana[90]).translation == "Mine." and world.line(nana[91]).translation == "He left."
    assert world.accounted(nana) == [nana[90]]


def test_answers_are_not_used_when_the_settings_changed_what_a_placeholder_means(world, codex, nana):
    world.db.query(Project).one().engine = "hibiki"  # the only one whose macros can have a meaning
    world.db.commit()

    def meanwhile(call):
        with world.ctx.Session() as db:
            project = db.query(Project).one()
            project.parser_config = {**project.parser_config, **MACROS}
            db.commit()
    codex.steps["message"] = [{"during": meanwhile}]
    codex.changes = {nana[0]: rewrite("He left.")}
    world.run()
    assert world.line(nana[0]).translation == "nana_01.ks text 0."
    assert ("Nana: 90 lines not read with the route: the settings changed while the message was out"
            in world.log())
    assert world.accounted(nana) == nana[:90]


def test_the_database_is_free_while_codex_works(world, codex, nana):
    def write(call):
        with world.ctx.Session() as db:
            db.connection().exec_driver_sql("PRAGMA busy_timeout = 0")
            db.get(Line, nana[-1]).source_hash = call.kind
            db.commit()
    codex.steps = {kind: [{"during": write}] * 5 for kind in codex.steps}
    change(world.db, nana[0], flags=FLAG)
    assert world.run() == "done"
    assert world.line(nana[-1]).source_hash == "closing"


# --- when something goes wrong ---


def test_a_refused_start_leaves_the_route_to_the_other_stages(world, codex, nana):
    codex.steps["base"] = [REFUSED]
    assert world.run() == "done"
    assert world.kinds() == ["base"]
    [told] = [e for e in world.events() if e.line_ids]
    assert told.message.startswith("Nana: 270 lines not read with the route: the start was refused (")
    assert world.accounted(nana) == nana


def test_a_start_that_fails_is_tried_once_more(world, codex, nana):
    codex.steps["base"] = [BOOM]
    world.run()
    assert world.kinds() == ["base", "base", "message", "message", "message"]
    [retry] = world.events("retry")
    assert retry.message.startswith("Nana: no answer (") and retry.data["chunk_index"] == 1
    assert retry.line_ids == []  # with ids the Logs page would call the lines recovered, also after a second failure
    assert world.accounted(nana) == []


def test_a_start_that_fails_twice_leaves_the_route_to_the_other_stages(world, codex, nana):
    codex.steps["base"] = [BOOM, BOOM]
    assert world.run() == "done"
    assert world.kinds() == ["base", "base"]
    assert any(m.startswith("Nana: 270 lines not read with the route: the start failed twice (")
               for m in world.log())
    assert world.accounted(nana) == nana
    assert world.job.chunks_done == world.job.chunks_total


@pytest.mark.parametrize("step", [BOOM, {"reply": "no JSON here"}, {"reply": '{"999999": "keep"}'}])
def test_a_message_that_fails_is_tried_once_more_in_the_same_session(world, codex, nana, step):
    codex.steps["message"] = [{}, step]
    world.run()
    assert world.asked() == [nana[:90], nana[90:180], nana[90:180], nana[180:]]
    assert {call.session for call in codex.calls[1:]} == {"S1"}
    assert world.accounted(nana) == []


def test_a_message_that_fails_twice_ends_the_route_but_not_the_closing_message(world, codex, nana):
    change(world.db, nana[0], flags=FLAG)
    codex.steps["message"] = [{}, BOOM, BOOM]
    assert world.run() == "done"
    assert world.kinds() == ["base", "message", "message", "message", "closing"]
    assert any(m.startswith("Nana: 180 lines not read with the route: the message failed twice (")
               for m in world.log())
    assert world.accounted(nana) == nana[90:]
    assert world.line(nana[0]).flags == []
    assert world.job.chunks_done == world.job.chunks_total == 3


def test_a_refused_message_is_left_out_and_the_session_goes_on(world, codex, nana):
    codex.steps["message"] = [REFUSED]
    assert world.run() == "done"
    assert world.asked() == [nana[:90], nana[90:180], nana[180:]]
    assert any(m.startswith("Nana: 90 lines not read with the route: the message was refused (")
               for m in world.log())
    assert "You are the reviewer" in codex.calls[2].text  # no message had an answer yet
    assert "nana_01.ks text 5." not in codex.calls[2].text  # Codex refused these rows, so it is not told of them again
    assert world.accounted(nana) == nana[:90]


@pytest.mark.parametrize("steps, calls", [([REFUSED], 1), ([BOOM, BOOM], 2)])
def test_a_closing_message_without_an_answer_leaves_its_lines_to_escalate(world, codex, nana, steps, calls):
    change(world.db, nana[0], flags=FLAG)
    codex.steps["closing"] = steps
    assert world.run() == "done"
    assert world.kinds().count("closing") == calls
    assert any(m.startswith("Nana: the closing message for 1 line got no answer: ") for m in world.log())
    assert "Nana: 1 line read but still in doubt: no closing answer" in world.log()
    assert world.line(nana[0]).flags == FLAG
    assert world.accounted(nana) == []


def test_the_log_of_a_route_that_failed_is_true_also_when_the_run_then_halts(world, codex):
    """No later stage takes the lines then, so the log does not say that one will."""
    for n in range(8):
        world.route(f"R{n}", world.script(f"r{n}_01.ks"))
    codex.steps["message"] = [BOOM] * 16
    assert world.run() == "failed"
    told = [m for m in world.log() if "100 lines" in m and "to check" not in m]
    assert len(told) == 7 and all(": 100 lines not read with the route: the message failed twice (" in m for m in told)


def test_a_codex_that_keeps_failing_stops_the_run_as_in_every_stage(world, codex):
    for n in range(8):  # two failures each: the run stops at fifteen in a row
        world.route(f"R{n}", world.script(f"r{n}_01.ks"))
    codex.steps["message"] = [BOOM] * 16
    assert world.run() == "failed"
    [entry] = world.job.log
    assert entry["error"] == "Run stopped: agy keeps failing: codex exited with code 1: boom"


def test_after_a_closing_message_that_failed_twice_no_other_goes_out(world, codex, nana):
    for line_id in nana[:100]:
        world.line(line_id).flags = FLAG
    world.db.commit()
    codex.steps["closing"] = [BOOM, BOOM]
    world.run()
    assert world.asked("closing") == [nana[:90], nana[:90]]
    assert "Nana: 100 lines read but still in doubt: no closing answer" in world.log()
    assert world.accounted(nana) == []


def test_after_a_stop_two_speeches_still_do_not_get_the_same_text(world, codex, nana):
    """The text saved before the Stop has the quotes of a speech, the session's answer after it has none."""
    barks, late = nana[5], nana[100]
    world.edit(barks, source_raw="「犬が庭で吠えている」")
    world.edit(late, source_raw="「明日のテストは延期」")
    codex.changes = {barks: rewrite("The dog barks."), late: rewrite("The dog barks.")}
    codex.closing = {late: None}
    codex.steps["message"] = [{"during": lambda call: world.set(status="cancelled")}]
    world.run()
    assert world.line(barks).translation == '"The dog barks."'
    world.run()
    assert world.line(late).translation == "nana_01.ks text 100."
    assert len(world.line(late).flags) == 1 and f"#{barks}" in world.line(late).flags[0]["note"]


# --- quota ---


def test_a_wait_for_the_quota_goes_on_in_the_same_session(world, codex, nana):
    world.reset_s = 10 * MIN
    codex.steps["message"] = [{}, QUOTA]
    world.run()
    assert world.kinds() == ["base", "message", "message", "message", "message"]
    assert codex.calls[3].session == "S1" and codex.now >= 10 * MIN
    assert len(world.log("quota")) == 1
    assert world.accounted(nana) == []


def test_use_the_fallback_ends_the_session(world, codex, nana):
    change(world.db, nana[0], flags=FLAG)
    world.reset_s, world.action = 10 * MIN, "fallback"
    codex.steps["message"] = [{}, QUOTA]
    fallback = SimpleNamespace(name="fb", author="api:fb", model="m", max_concurrency=1)
    assert world.run(fallback=fallback) == "done"
    assert world.kinds() == ["base", "message", "message"]
    assert "Nana: 180 lines not read with the route: cx is out of quota" in world.log()
    assert "Nana: the closing message for 1 line got no answer: cx is out of quota" in world.log()
    assert world.accounted(nana) == nana[90:]


def test_a_quota_with_no_end_and_no_fallback_leaves_the_rest_unread(world, codex, nana):
    codex.steps["message"] = [QUOTA]
    assert world.run() == "done"
    assert world.kinds() == ["base", "message"]
    assert "Nana: 270 lines not read with the route: cx is out of quota" in world.log()
    assert world.accounted(nana) == nana


def test_a_wait_of_26_minutes_starts_a_new_session_with_what_was_read_as_story(world, codex, nana):
    world.reset_s = 26 * MIN
    codex.changes = {nana[0]: rewrite("He left.")}
    codex.steps["message"] = [{}, QUOTA]
    world.run()
    assert world.kinds() == ["base", "message", "message", "base", "message", "message"]
    assert world.asked() == [nana[:90], nana[90:180], nana[90:180], nana[180:]]
    story = world.start(1)
    assert "\nHe left.\n" in story and "nana_01.ks text 89." in story and "nana_01.ks text 90." not in story
    assert "from line 91" in codex.calls[4].text and "You are the reviewer" in codex.calls[4].text
    assert "Nana: the session waited more than 25 minutes, so the rest needs a new one" in world.log()
    assert world.accounted(nana) == []


def test_a_first_message_that_waited_26_minutes_gets_its_start_again_and_no_new_plan(world, codex, nana):
    world.reset_s = 26 * MIN
    codex.steps["message"] = [QUOTA]
    world.run()
    assert world.kinds() == ["base", "message", "base", "message", "message", "message"]
    assert world.start(0) == world.start(1)
    assert not any("needs a new one" in m for m in world.log())
    assert world.accounted(nana) == []


def test_after_a_long_wait_the_rest_has_to_be_worth_a_session_too(world, codex):
    ids = world.script("nana_01.ks", 300)
    world.route("Nana", ids)
    for n, line_id in enumerate(ids):
        if n % 3:
            world.line(line_id).status = "accepted"
    world.db.commit()
    few = ids[::3]  # 100 lines: worth a session, and a third of the script
    world.reset_s = 26 * MIN
    codex.steps["message"] = [{}, QUOTA]
    world.run()
    assert world.kinds() == ["base", "message", "message"]
    waited, left = [m for m in world.log() if "more than 25 minutes" in m or "66 lines" in m]
    assert waited.endswith("so the rest needs a new one") and "66 lines not read with the route: too few for" in left
    assert world.accounted(few) == few[34:]


def test_after_a_long_wait_the_rest_of_a_whole_script_gets_a_session(world, codex):
    ids = world.script("nana_01.ks", 170)
    world.route("Nana", ids)
    world.reset_s = 26 * MIN
    codex.steps["message"] = [{}, QUOTA]
    world.run()
    assert world.kinds() == ["base", "message", "message", "base", "message"]
    assert world.asked()[-1] == ids[85:]
    assert world.accounted(ids) == []


def test_a_script_stays_whole_when_its_messages_were_refused(world, codex):
    ids = world.script("nana_01.ks", 425)
    world.route("Nana", ids)
    world.reset_s = 26 * MIN
    codex.steps["message"] = [{}, REFUSED, REFUSED, REFUSED, QUOTA]
    world.run()
    assert world.kinds().count("base") == 2
    assert world.asked()[-1] == ids[340:]
    assert world.accounted(ids) == ids[85:340]


def test_after_a_stop_the_rest_of_a_whole_script_gets_a_session(world, codex):
    ids = world.script("nana_01.ks", 170)
    world.route("Nana", ids)
    codex.steps["message"] = [{"during": lambda call: world.set(status="cancelled")}]
    assert world.run() == "cancelled"
    codex.calls.clear()
    assert world.run() == "done"
    assert world.kinds() == ["base", "message"] and world.asked() == [ids[85:]]
    assert "nana_01.ks text 84." in world.start()
    assert world.accounted(ids) == []


def test_a_closing_message_is_not_worth_a_new_session(world, codex, nana):
    change(world.db, nana[0], flags=FLAG)
    world.reset_s = 26 * MIN
    codex.steps["closing"] = [QUOTA]
    world.run()
    assert world.kinds()[-2:] == ["message", "closing"]
    assert "Nana: 1 line read but still in doubt: no closing answer" in world.log()
    assert world.accounted(nana) == []


# --- Pause, Stop, Continue, a crash ---


def test_a_pause_holds_after_the_message_that_is_out(world, codex, nana):
    seen = []

    def is_out():  # what a Stop would kill, and what makes the page show Pausing
        return proc.in_flight((world.ctx.slug, world.job.id))

    def pause(call):
        seen.append(is_out())
        world.set(status="paused")

    def resume():
        seen.append((is_out(), len(codex.calls)))
        world.set(status="running")
    world.on_sleep = resume
    codex.steps["message"] = [{"during": pause}]
    assert world.run() == "done"
    assert seen == [True, (False, 2)]
    assert [m for m in world.log() if m in ("Paused", "Resumed")] == ["Paused", "Resumed"]
    assert {call.session for call in codex.calls[1:]} == {"S1"}
    assert world.accounted(nana) == []


def test_a_pause_of_26_minutes_starts_a_new_session(world, codex, nana):
    def resume():
        codex.now += 26 * MIN
        world.set(status="running")
    world.on_sleep = resume
    codex.steps["message"] = [{"during": lambda call: world.set(status="paused")}]
    world.run()
    assert world.kinds() == ["base", "message", "base", "message", "message"]
    assert len(world.log("chunk_sent")) == 3  # the message that found the session too old never went out
    assert world.accounted(nana) == []


def test_a_stop_keeps_the_message_that_came_back_and_sends_no_more(world, codex, nana):
    change(world.db, nana[0], flags=FLAG)
    codex.steps["message"] = [{}, {"during": lambda call: world.set(status="cancelled")}]
    assert world.run() == "cancelled"
    assert world.kinds() == ["base", "message", "message"]
    assert [len(world.answers(i)) for i in nana] == [1] * 180 + [0] * 90
    assert not any("not read" in m for m in world.log())  # they are read when the run goes on


def test_a_run_goes_on_in_the_middle_of_a_script(world, codex, nana):
    change(world.db, nana[0], flags=FLAG)
    change(world.db, nana[200], source_raw=BROKEN)
    codex.steps["message"] = [{"during": lambda call: world.set(status="cancelled")}]
    world.run()
    codex.calls.clear()
    assert world.run() == "done"
    assert world.asked() == [nana[90:180], [*nana[180:200], *nana[201:]]]
    assert "nana_01.ks text 89." in world.start() and "nana_01.ks text 90." not in world.start()
    assert world.asked("closing") == [[nana[0]]]  # read before the Stop, so it only waits for the closing message
    assert {len(world.answers(i)) for i in nana[1:] if i != nana[200]} == {1}
    assert (world.job.summary["route_review"]["selected"], world.job.summary["skipped"]) == (269, 1)


def test_a_text_used_before_a_stop_is_still_that_of_its_line(world, codex, nana):
    barks, early, late = nana[5], nana[6], nana[100]
    for line_id, source in ((barks, "犬が庭で吠えている"), (early, "明日のテストは延期"), (late, "駅前の店はもう閉まった")):
        world.edit(line_id, source_raw=source)
    codex.changes = {barks: rewrite("The dog barks."), late: rewrite("The dog barks.")}
    codex.steps["message"] = [{"during": lambda call: world.set(status="cancelled")}]
    world.run()
    codex.changes[nana[101]] = rewrite(world.line(early).translation)  # a text the session kept is not one it gave out
    codex.closing = {late: None}
    world.run()
    assert world.line(late).translation == "nana_01.ks text 100."
    assert len(world.line(late).flags) == 1 and f"#{barks}" in world.line(late).flags[0]["note"]
    assert world.line(nana[101]).translation == "nana_01.ks text 6." and world.line(nana[101]).flags == []


def test_a_run_stopped_before_the_closing_message_opens_no_session_for_it(world, codex, nana):
    change(world.db, nana[0], flags=FLAG)
    codex.steps["message"] = [{}, {}, {"during": lambda call: world.set(status="cancelled")}]
    world.run()
    codex.calls.clear()
    assert world.run() == "done"
    assert codex.calls == []
    assert "Nana: 1 line read but still in doubt: no closing answer" in world.log()


def test_a_run_stopped_between_two_closing_messages_closes_the_rest_with_the_next_part(world, codex, monkeypatch):
    monkeypatch.setattr(route_prompt, "SESSION_ROWS", 180)
    monkeypatch.setattr(route_prompt, "LEFTOVER_ROWS", 60)
    first, second = world.script("nana_01.ks", 180), world.script("nana_02.ks", 180)
    world.route("Nana", first, second)
    for line_id in first[:100]:
        world.line(line_id).flags = FLAG
    world.db.commit()
    codex.steps["closing"] = [{"during": lambda call: world.set(status="cancelled")}]
    assert world.run() == "cancelled"
    assert world.asked("closing") == [first[:90]]
    codex.calls.clear()
    assert world.run() == "done"
    assert world.asked() == [second[:90], second[90:]]
    assert world.asked("closing") == [first[90:100]]
    assert [len(world.answers(i)) for i in first + second] == [2] * 100 + [1] * 260
    assert world.accounted(first + second) == []


@pytest.mark.parametrize("wait", ["pause", "quota"])
def test_a_stop_during_a_wait_ends_it_and_the_run_goes_on_later(world, codex, nana, wait):
    if wait == "pause":
        codex.steps["message"] = [{"during": lambda call: world.set(status="paused")}]
    else:
        world.reset_s = 10 * MIN
        codex.steps["message"] = [{}, QUOTA]
    world.on_sleep = lambda: world.set(status="cancelled")
    assert world.run() == "cancelled"
    assert world.asked() == [nana[:90]] + ([nana[90:180]] if wait == "quota" else [])
    assert codex.now < MIN  # it did not wait the quota out
    codex.calls.clear()
    world.on_sleep = None
    assert world.run() == "done"
    assert world.asked() == [nana[90:180], nana[180:]]
    assert {len(world.answers(i)) for i in nana} == {1}
    assert world.accounted(nana) == []


def test_a_save_that_breaks_frees_the_database_before_codex_deletes_the_session(world, codex, nana, monkeypatch):
    """Deleting starts a process, and a person's edit would wait for it."""
    def write_and_delete(session):
        with world.ctx.Session() as db:
            db.connection().exec_driver_sql("PRAGMA busy_timeout = 0")
            db.get(Line, nana[-1]).source_hash = "free"
            db.commit()
        codex.saved.remove(session.session)

    def save(*args, **kwargs):
        raise ZeroDivisionError("a bug")
    monkeypatch.setattr(route_stage, "RunSessions", lambda: RunSessions(delete=write_and_delete))
    monkeypatch.setattr(route_stage.pipeline, "_save_review", save)
    with pytest.raises(ZeroDivisionError):
        world.run()
    world.db.expire_all()
    assert world.line(nana[-1]).source_hash == "free" and world.answers(nana[0]) == []


def test_a_start_that_breaks_leaves_no_folder(world, codex, nana, monkeypatch):
    made, real = [], route_stage.RunSessions

    def remembered():
        made.append(real())
        return made[-1]

    def broken(ctx):
        raise ZeroDivisionError("a bug")
    world.run()
    monkeypatch.setattr(route_stage, "RunSessions", remembered)
    monkeypatch.setattr(route_stage.pipeline, "_quota_gate", broken)
    with pytest.raises(ZeroDivisionError):
        run_route_stage(world.ctx, world.job.id, world.runner())
    assert not any(Path(saved.instructions).exists() for saved in made)


def test_a_crash_ends_the_other_routes_and_reaches_the_caller(world, codex, monkeypatch):
    nana, ran = world.script("nana_01.ks", 270), world.script("ran_01.ks", 270)
    world.route("Nana", nana)
    world.route("Ran", ran)
    crashed, both = Event(), Barrier(2, timeout=10)
    real = route_stage.pipeline._save_review

    def out(call):
        both.wait()
        if call.ids[0] in ran:
            assert crashed.wait(10)  # its answer comes back after the other route has crashed

    def save(db, run, job, chunk, *args, **kwargs):
        if chunk[0].id in nana:
            crashed.set()
            raise ZeroDivisionError("a bug")
        assert run.crashed.wait(10)
        real(db, run, job, chunk, *args, **kwargs)
    codex.steps["message"] = [{"during": out}, {"during": out}]
    monkeypatch.setattr(route_stage.pipeline, "_save_review", save)
    with pytest.raises(ZeroDivisionError):
        world.run(workers=2)
    assert len(world.asked()) == 2
    assert [len(world.answers(i)) for i in ran] == [1] * 90 + [0] * 180  # what came back is still saved
