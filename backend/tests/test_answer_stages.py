import pytest

from app.answer_stages import answer_stages
from app.db.models import AiResponse, Job
from tests.repeat_helpers import add_script

STARTS = {"draft": 0, "review": 10, "fluency": 20, "route_review": 30, "rereview": 40, "escalate": 50}


def _stage(db, answer_id, saved, starts=STARTS):
    """The stage `answer_stages` gives an answer with this id, saved under `saved` in a run with these starts."""
    (line_id,), job = add_script(db, "a.ks", ["x"]), Job(stage="pipeline", summary={} if starts is None else {"stage_starts": starts})
    db.add(job)
    db.flush()
    db.add(AiResponse(id=answer_id, line_id=line_id, job_id=job.id, stage=saved, author="t", action="kept"))
    db.flush()
    return [answer.stage for answer in answer_stages(db, [line_id])]


@pytest.mark.parametrize("answer_id, saved, stage", [
    (11, "review", "review"),
    (30, "review", "review"),  # the last answer before Read-through started
    (31, "review", "route_review"),
    (40, "escalate", "route_review"),  # its closing message
    (41, "review", "rereview"),
    (51, "escalate", "escalate"),
])
def test_an_answer_gets_the_stage_that_was_running(db, answer_id, saved, stage):
    assert _stage(db, answer_id, saved) == [stage]


def test_a_stage_that_answered_nothing_does_not_take_the_next_ones_answers(db):
    assert _stage(db, 31, "review", {"review": 30, "route_review": 30}) == ["route_review"]


@pytest.mark.parametrize("starts", [None, {}, {"route_review": 60}])
def test_a_run_that_does_not_know_keeps_the_saved_stage(db, starts):
    assert _stage(db, 31, "review", starts) == ["review"]


def test_an_answer_outside_a_run_keeps_the_saved_stage(db):
    (line_id,) = add_script(db, "a.ks", ["x"])
    db.add(AiResponse(line_id=line_id, stage="review", author="t", action="kept"))
    db.flush()
    assert [answer.stage for answer in answer_stages(db, [line_id])] == ["review"]


def test_no_lines_have_no_answers(db):
    assert answer_stages(db, []) == []
