import threading
import time
from pathlib import Path

import pytest
from fastapi import HTTPException
from app.db.models import Job, JobEvent
from app.extract_agent.approval import answer, wait_for_answer
from app.extract_agent.run_tool import Prepared


@pytest.fixture
def pending(project_ctx, make_job_ctx):
    job_id = make_job_ctx(project_ctx, stage='extract', options={'extract': True}, status='running')
    return project_ctx, job_id, Prepared(['tool.exe', 'arg'], Path('.'), 10, Path('tool.exe'), 'hash', True, 'https://example.com', 'needed')


@pytest.mark.parametrize(('allowed', 'expected'), [(True, 'allow'), (False, 'deny')])
def test_wait_returns_answer_and_seconds_waited(pending, allowed, expected):
    ctx, job_id, prepared = pending
    def respond():
        time.sleep(.2)
        answer(ctx, job_id, 1, allowed)
    thread = threading.Thread(target=respond)
    thread.start()
    result, elapsed = wait_for_answer(ctx, job_id, prepared, poll_s=.01)
    thread.join()
    assert result == expected and elapsed >= .15
    with ctx.Session() as db:
        card = db.get(Job, job_id).summary['approval']
        event = db.query(JobEvent).filter_by(kind='approval').one()
        assert card == {'id': 1, 'program': 'tool.exe', 'sha256': 'hash', 'url': 'https://example.com', 'args': ['arg'], 'reason': 'needed', 'state': 'allowed' if allowed else 'denied'}
        assert event.decision and event.data['state'] == 'pending'


def test_stop_while_waiting_returns_cancelled_and_marks_the_card(pending):
    ctx, job_id, prepared = pending
    def stop():
        time.sleep(.1)
        with ctx.Session() as db:
            db.get(Job, job_id).status = 'cancelled'
            db.commit()
    thread = threading.Thread(target=stop)
    thread.start()
    assert wait_for_answer(ctx, job_id, prepared, poll_s=.01)[0] == 'cancelled'
    thread.join()
    with ctx.Session() as db:
        assert db.get(Job, job_id).summary['approval']['state'] == 'cancelled'


def test_answer_with_a_stale_id_is_409(pending):
    ctx, job_id, _ = pending
    with pytest.raises(HTTPException) as exc:
        answer(ctx, job_id, 42, True)
    assert exc.value.status_code == 409
