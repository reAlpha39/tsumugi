"""After the routes are read, the Judge may allow a glossary entry one more wording: which lines and entries it is asked
about, what a yes changes, and that nothing else does."""

import json
import re

import pytest

from app.db.models import AiResponse, Character, GlossaryEntry, GlossaryForm, Line, Project
from app.projects import parser_config
from app.qc.rules import apply_qc
from app.translation.runners import RunnerError, RunnerResult, parse_reply
from tests.translation.route_world import codex, nana, world  # noqa: F401  3 fixtures
from tests.translation.test_route_select import change

TERM, LISTED, SECOND = "夜学", "night school", "night classes"
NOTE = 'Use "night classes" for the lessons.'
YES = {"wording": SECOND, "when": "the lessons", "text": "The note names it."}
NO = {"wording": "", "when": "", "text": "One meaning, one wording."}


class Judge:
    """Answers each question with the next of `answers` (the last one again), through the parser all runners use."""

    author, name, model, max_concurrency = "api:judge", "judge", "judge-model", 1

    def __init__(self, *answers, during=None):
        self.answers, self.during, self.requests = list(answers), during, []

    def translate(self, req, on_retry=None):
        self.requests.append(req)
        if self.during:
            self.during()
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps({str(req.line_ids[0]): answer})
        return RunnerResult(parse_reply(text, req.line_ids), 100, 20, 5, self.model)


def add_entry(world, source=TERM, target=LISTED, **fields):
    entry = GlossaryEntry(**{"source_term": source, "target_term": target, "category": "concept", "notes": NOTE,
                             "kind": "fixed", **fields})
    world.db.add(entry)
    world.db.commit()
    return entry.id


def lesson(world, *line_ids, source="夜学は今日からだ。", text="Night classes start today.", **fields):
    """These lines say this, as checked now."""
    config = parser_config(world.db.query(Project).one())
    for line_id in line_ids:
        change(world.db, line_id, source_raw=source, translation=text, **fields)
        apply_qc(world.db.get(Line, line_id), config)
    world.db.commit()


def forms(world, entry_id):
    rows = world.db.query(GlossaryForm).filter_by(entry_id=entry_id).order_by(GlossaryForm.id)
    return [(row.text, row.status, row.origin, row.when_note) for row in rows]


def kind(world, entry_id):
    return world.db.get(GlossaryEntry, entry_id).kind


def stopped(world, line_ids):
    return [i for i in line_ids if world.line(i).qc_status != "clean"]


def judged(world, line_id):
    return [(action, note) for stage, action, note in world.answers(line_id) if stage == "judge"]


def untouched(world, entry_id, line_ids):
    """The glossary and the lines are as they are without a Judge."""
    assert forms(world, entry_id) == [] and kind(world, entry_id) == "fixed"
    assert stopped(world, line_ids) == list(line_ids)
    assert {world.line(i).status for i in line_ids} == {"drafted"}


@pytest.fixture
def school(world, nana):
    """An entry whose note allows a second wording, and three lines Read-through keeps with it."""
    entry_id = add_entry(world)
    lesson(world, *nana[:3])
    return entry_id


# --- a yes ---


def test_a_wording_the_judge_allows_clears_every_line_it_stopped(world, nana, school):
    judge = Judge(YES)
    lesson(world, nana[3], source="夜学生も来た。", text="The night classes had come along too.")  # in a longer word
    lesson(world, nana[4], source="夜学へ行く。", text="I'm going.")  # leaves the term out
    before = {i: world.line(i).translation for i in nana[:5]}
    assert world.run(judge=judge) == "done"
    assert len(judge.requests) == 1
    assert forms(world, school) == [(SECOND, "listed", "judge", "the lessons")] and kind(world, school) == "flexible"
    assert stopped(world, nana[:5]) == [nana[4]]
    assert {i: world.line(i).translation for i in nana[:5]} == before
    assert world.log("judged") == [
        'Judge allowed "night classes" for 夜学 (the lessons): The note names it. 4 lines have no warning left']
    assert world.events("judged")[0].line_ids == nana[:4]
    tally = world.job.summary["judge"]
    assert (tally["asked"], tally["picked"], tally["made_flexible"], tally["added"]) == (1, 1, 1, 0)
    assert judged(world, nana[0]) == [("allowed", 'Allowed "night classes" for 夜学: The note names it.')]
    assert judged(world, nana[4]) == [
        ("declined", 'Allowed "night classes" for 夜学: The note names it. This line still has a warning.')]


@pytest.mark.parametrize("reason", ["The lessons", "As in “attend classes.”"])
def test_the_reason_ends_in_one_full_stop(world, nana, school, reason):
    world.run(judge=Judge({**YES, "text": reason}))
    message = world.log("judged")[0]
    assert ".”. " not in message and message.endswith(" 3 lines have no warning left") and reason in message
    assert re.search(r"[.”] 3 lines", message)


def test_a_flexible_entry_gets_one_more_wording(world, nana):
    entry_id = add_entry(world, kind="flexible")
    world.db.add(GlossaryForm(entry_id=entry_id, text="evening school", status="listed", origin="owner", when_note="old"))
    world.db.commit()
    lesson(world, *nana[:2])
    judge = Judge(YES)
    world.run(judge=judge)
    assert [text for text, *_ in forms(world, entry_id)] == ["evening school", SECOND]
    assert stopped(world, nana[:2]) == [] and world.job.summary["judge"]["added"] == 1
    assert "evening school (old)" in judge.requests[0].user


def test_a_yes_leaves_lines_outside_the_routes_and_accepted_ones_alone(world, nana, school):
    other = world.script("other_01.ks", 2)
    lesson(world, *other)
    lesson(world, nana[5], text="The night school opens today.", status="accepted")
    world.run(judge=Judge(YES))
    assert stopped(world, other) == other and world.line(nana[5]).status == "accepted"


def test_only_lines_of_the_run_s_own_files_are_checked_again(world, nana, school):
    ran = world.script("ran_01.ks", 2)
    lesson(world, *ran)
    world.route("Ran", ran)
    world.db.commit()
    world.scope = {"file_ids": [world.line(nana[0]).file_id]}
    world.run(judge=Judge(YES))
    assert stopped(world, nana[:3]) == [] and stopped(world, ran) == ran


def test_two_routes_with_the_same_wording_ask_once(world, nana, school):
    ran = world.script("ran_01.ks")
    lesson(world, *ran[:2])
    world.route("Ran", ran)
    judge = Judge(YES)
    world.run(judge=judge, workers=2)
    assert len(judge.requests) == 1 and stopped(world, [*nana[:3], *ran[:2]]) == []


def test_each_entry_is_a_question_of_its_own(world, nana, school):
    other = add_entry(world, "朝市", "morning market")
    lesson(world, *nana[10:12], source="朝市に行った。", text="I went to the farmers' stalls.")
    judge = Judge(NO, YES)
    world.run(judge=judge)
    assert [TERM in request.user for request in judge.requests] == [True, False]
    assert forms(world, school) == forms(world, other) == []  # "night classes" is in none of the market's lines
    assert world.job.summary["judge"]["asked"] == 2


# --- the question ---


def test_the_question_shows_the_entry_its_use_and_the_lines(world, nana, school):
    lesson(world, nana[20], source="夜学はどこだ？", text="Where's the night school?", status="accepted")
    judge = Judge(NO)
    world.run(judge=judge)
    text = judge.requests[0].user
    assert f"{TERM} => {LISTED}" in text and NOTE in text
    assert "Accepted lines with a listed wording: 1" in text and "Where's the night school?" in text
    assert f'[{nana[0]}, null, "夜学は今日からだ。", "Night classes start today."]' in text
    assert f'{{"{nana[0]}": {{"wording"' in text and judge.requests[0].line_ids == tuple(nana[:3])


def test_a_long_list_is_shown_in_part_from_all_over_it(world, nana, school):
    lesson(world, *nana[:20])
    judge = Judge(YES)
    world.run(judge=judge)
    shown = judge.requests[0].line_ids
    assert len(shown) == 12 and shown[0] == nana[0] and shown[-1] in nana[17:20]
    assert "Lines kept without one: 20, 12 of them shown" in judge.requests[0].user
    assert stopped(world, nana[:20]) == []


@pytest.mark.parametrize("where", ["kept", "accepted"])
def test_a_line_with_sexual_words_is_not_shown(world, nana, school, where):
    fields = {"source": "夜学でセックスした。", "text": "Night classes. Sex.", "status": "drafted"}
    if where == "accepted":
        fields = {**fields, "text": "Sex at the night school.", "status": "accepted"}
    lesson(world, nana[3], **fields)
    judge = Judge(YES)
    world.run(judge=judge, route_guard=False)
    assert "セックス" not in judge.requests[0].user and "Sex" not in judge.requests[0].user


# --- when nothing is asked ---


def character(world, name):
    world.db.add(Character(name_jp=name, name_en="Yoru"))
    world.db.commit()


LINE = {"source": "夜学は今日からだ。", "text": "Night classes start today."}


def test_without_a_judge_the_run_is_the_one_it_was(world, nana, school):
    assert world.run() == "done"
    untouched(world, school, nana[:3])
    assert world.events("judged") == [] and "judge" not in world.job.summary


@pytest.mark.parametrize("line, fields", [
    ({"source": "夜学生だ。", "text": "They take night classes."}, {}),
    (LINE, {"category": "person"}),
    ({"source": "姉ちゃんだ。", "text": "It's that girl."}, {"source": "姉ちゃん", "target": "Nee-chan"}),
], ids=["only in a longer word", "a person", "a kinship word"])
def test_lines_and_entries_that_are_not_asked_about(world, nana, line, fields):
    entry_id = add_entry(world, **fields)
    lesson(world, *nana[:3], **line)
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == []
    untouched(world, entry_id, nana[:3])


def test_a_character_is_not_asked_about(world, nana, school):
    character(world, TERM)
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == [] and forms(world, school) == []


@pytest.mark.parametrize("fields", [{"notes": "Used during sex."}, {"target_term": "sex"}], ids=["note", "wording"])
def test_an_entry_with_sexual_words_is_not_asked_about(world, nana, school, fields):
    for name, value in fields.items():
        setattr(world.db.get(GlossaryEntry, school), name, value)
    world.db.commit()
    lesson(world, *nana[:3])
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == [] and forms(world, school) == []


def test_an_entry_linked_to_a_character_is_not_asked_about(world, nana, school):
    character(world, "誰か")
    world.db.get(GlossaryEntry, school).character_id = world.db.query(Character).one().id
    world.db.commit()
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == []


@pytest.mark.parametrize("flexible, count", [(True, 3), (False, 1)], ids=["full", "fixed again by the owner"])
def test_an_entry_that_takes_no_more_wordings_is_not_asked_about(world, nana, school, flexible, count):
    world.db.get(GlossaryEntry, school).kind = "flexible" if flexible else "fixed"
    world.db.add_all([GlossaryForm(entry_id=school, text=f"wording {n}", status="listed", origin="owner")
                      for n in range(count)])
    world.db.commit()
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == [] and len(forms(world, school)) == count


def test_a_wording_only_one_line_needs_is_not_asked_about(world, nana):
    entry_id = add_entry(world)
    lesson(world, nana[0])
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == []
    untouched(world, entry_id, nana[:1])


def test_a_line_with_another_problem_does_not_count(world, nana, school):
    lesson(world, nana[0], text="Night classes start today。")  # a Japanese full stop
    change(world.db, nana[1], flags=[{"stage": "spot-check", "author": "human", "note": "too stiff"}])
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == [] and forms(world, school) == []


def test_a_line_two_entries_stop_does_not_count(world, nana, school):
    add_entry(world, "朝市", "morning market")
    lesson(world, *nana[:3], source="夜学と朝市。", text="Night classes and farmers' stalls.")
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == [] and forms(world, school) == []


def test_lines_no_closing_message_answered_are_not_asked_about(world, codex, nana, school):
    codex.closing = {nana[1]: None, nana[2]: None}
    judge = Judge(YES)
    world.run(judge=judge)
    assert judge.requests == [] and forms(world, school) == []


def test_a_line_fluency_asked_the_judge_about_still_counts(world, nana, school):
    judge = Judge(YES)
    world.before_stage = lambda job: world.db.add_all(
        [AiResponse(line_id=i, job_id=job.id, stage="judge", author="t", action="baseline", note="n") for i in nana[:3]])
    world.run(judge=judge)
    assert len(judge.requests) == 1 and stopped(world, nana[:3]) == []


# --- an answer that changes nothing ---


@pytest.mark.parametrize("answer", [
    NO,
    {**YES, "when": " "},
    {**YES, "wording": "evening lessons"},
], ids=["no", "not said when", "not in the lines"])
def test_an_answer_that_allows_nothing(world, nana, school, answer):
    world.run(judge=Judge(answer))
    untouched(world, school, nana[:3])
    tally = world.job.summary["judge"]
    assert (tally["asked"], tally["baseline"], tally["picked"], tally["failed"]) == (1, 1, 0, 0)
    ((action, note),) = judged(world, nana[0])
    assert action == "declined" and answer["text"] in note
    assert world.log("judged")[0].startswith("Judge allowed no other wording for 夜学: ")


def test_a_pronoun_is_no_wording(world, nana, school):
    lesson(world, *nana[:3], text="You start today.")
    world.run(judge=Judge({**YES, "wording": "You"}))
    untouched(world, school, nana[:3])
    assert '"You" is not used, because it only points at a person.' in world.log("judged")[0]


def test_a_wording_has_to_stand_in_two_lines_with_the_term_by_itself(world, nana, school):
    lesson(world, nana[1], text="It starts today.")
    lesson(world, nana[2], text="It starts today.")
    lesson(world, *nana[3:6], source="夜学生だ。", text="They take night classes.")
    world.run(judge=Judge(YES))
    assert forms(world, school) == [] and stopped(world, nana[:6]) == nana[:6]
    assert "because fewer than 2 of the lines hold it by itself." in world.log("judged")[0]


def test_the_article_is_not_part_of_the_wording(world, nana, school):
    lesson(world, nana[0], text="The night classes start today.")
    world.run(judge=Judge({**YES, "wording": "the night classes"}))
    assert [text for text, *_ in forms(world, school)] == [SECOND] and stopped(world, nana[:3]) == []


@pytest.mark.parametrize("answer", ["I can't help with that.", RunnerError("boom", reason="failed")],
                         ids=["unreadable", "failed"])
def test_no_answer_changes_nothing_and_leaves_no_note(world, nana, school, answer):
    assert world.run(judge=Judge(answer)) == "done"
    untouched(world, school, nana[:3])
    assert [judged(world, i) for i in nana[:3]] == [[], [], []]
    assert world.job.summary["judge"]["failed"] == 1 and world.job.log == []
    assert world.log("judged")[0].startswith("Judge gave no answer about 夜学: ")


def test_a_judge_without_quota_does_not_fail_the_run(world, nana, school):
    judge = Judge(RunnerError("usage limit", reason="quota"))
    world.action = "fallback"
    assert world.run(judge=judge) == "done"
    untouched(world, school, nana[:3])


# --- meanwhile ---


def test_the_database_is_free_while_the_judge_works(world, nana, school):
    judge = Judge(YES, during=lambda: world.edit(nana[100], translation="Mine.", status="reviewed"))
    world.run(judge=judge)
    assert world.line(nana[100]).translation == "Mine." and stopped(world, nana[:3]) == []


def test_a_line_edited_meanwhile_keeps_its_text_and_the_others_are_cleared(world, nana, school):
    judge = Judge(YES, during=lambda: world.edit(nana[0], translation="Mine.", status="reviewed"))
    world.run(judge=judge)
    assert (world.line(nana[0]).translation, world.line(nana[0]).status) == ("Mine.", "reviewed")
    assert judged(world, nana[0]) == [] and stopped(world, nana[1:3]) == []


def test_a_line_whose_draft_was_edited_meanwhile_no_longer_counts(world, nana):
    entry_id = add_entry(world)
    lesson(world, *nana[:2])
    judge = Judge(YES, during=lambda: world.edit(nana[0], translation="The night classes, then."))
    world.run(judge=judge)
    untouched(world, entry_id, nana[:2])
    assert world.log("judged") == ["Judge left 夜学 alone: the entry or its lines changed while it was asked"]


def test_an_entry_changed_meanwhile_is_left_alone(world, nana, school):
    def meanwhile():
        with world.ctx.Session() as db:
            db.get(GlossaryEntry, school).notes = "Always the same."
            db.commit()
    world.run(judge=Judge(YES, during=meanwhile))
    untouched(world, school, nana[:3])
    assert world.log("judged") == ["Judge left 夜学 alone: the entry or its lines changed while it was asked"]
    assert judged(world, nana[1]) == []


def test_a_stop_during_the_call_leaves_the_question_for_the_continued_run(world, nana, school):
    def stop():
        world.set(status="cancelled")
        raise RunnerError("killed", reason="failed")
    assert world.run(judge=Judge(YES, during=stop)) == "cancelled"
    untouched(world, school, nana[:3])
    assert judged(world, nana[0]) == [] and world.events("judged") == []
    assert world.run(judge=Judge(YES)) == "done"
    assert stopped(world, nana[:3]) == []


def test_a_continued_run_does_not_ask_again_after_a_no(world, nana, school):
    other = add_entry(world, "朝市", "morning market")
    lesson(world, *nana[10:12], source="朝市に行った。", text="I went to the farmers' stalls.")
    first = Judge(NO, during=lambda: world.set(status="cancelled") if len(first.requests) == 2 else None)
    assert world.run(judge=first) == "cancelled"
    again = Judge(NO)
    assert world.run(judge=again) == "done"
    assert len(first.requests) == 2 and again.requests == []  # both answers came back, so both count
    assert forms(world, other) == []


def test_a_stop_before_the_step_asks_nothing(world, codex, nana, school):
    codex.steps["closing"] = [{"during": lambda call: world.set(status="cancelled")}]
    judge = Judge(YES)
    assert world.run(judge=judge) == "cancelled"
    assert judge.requests == []


def test_a_run_that_halts_asks_nothing(world, codex, nana, school, monkeypatch):
    from app.translation import route_stage

    real = route_stage._read_routes

    def halted(stage):
        real(stage)
        stage.run.streaks.halted.set()
    monkeypatch.setattr(route_stage, "_read_routes", halted)
    judge = Judge(YES)
    assert world.run(judge=judge) == "failed"
    assert judge.requests == []
