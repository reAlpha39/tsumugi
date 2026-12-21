import threading
import time

import pytest
from sqlalchemy import inspect

from app.core.config import RunnerConfig
from app.core.proc import current_owner
from app.db.models import AiResponse, Job, JobEvent, Line, Revision
from app.translation.agy_runner import NO_USABLE_ENTRY, AgyRunner
from app.translation.prompt import TemplateText
from app.translation.runners import Reply, RunnerError, RunnerResult
from app.translation import studio_try
from app.translation.studio_try import get_try, start_try, stop_try

T = TemplateText('system', '{{lines}}')


def wait_done(id):
    for _ in range(500):
        result = get_try(id)
        if result and result['done']:
            return result
        time.sleep(.01)
    pytest.fail('try did not finish')


class RecordingRunner:
    max_concurrency = 2
    def __init__(self, outcome=None):
        self.requests = []
        self.owners = []
        self.outcome = outcome
    def translate(self, req):
        self.requests.append(req)
        self.owners.append(current_owner.get())
        if isinstance(self.outcome, Exception):
            raise self.outcome
        if self.outcome == 'missing':
            return RunnerResult({}, 1, 2, 0, 'test')
        return RunnerResult({req.line_ids[0]: Reply('text', 'note', {'action': 'keep'})}, 1, 2, 0, 'test')


def test_columns_and_no_persistence(ctx_with_lines):
    ctx, lines = ctx_with_lines
    ids = [x.id for x in lines[:2]]
    def snapshot():
        with ctx.Session() as db:
            counts = [db.query(model).count() for model in (Revision, AiResponse, JobEvent, Job)]
            rows = [tuple(getattr(line, c.key) for c in inspect(Line).columns) for line in db.query(Line).order_by(Line.id)]
            return counts, rows
    before = snapshot()
    runner = RecordingRunner()
    result = wait_done(start_try(ctx, 'draft', ids, runner, [T, TemplateText('other', '{{lines}}')]))
    assert len(runner.requests) == 4
    assert {r.system for r in runner.requests} == {'system', 'other'}
    assert {c['status'] for c in result['cells']} == {'done'}
    assert all(c['action'] == 'keep' and c['tokens_in'] == 1 for c in result['cells'])
    assert len(set(runner.owners)) == 1 and runner.owners[0][0] == f'try:{ctx.slug}'
    assert snapshot() == before


@pytest.mark.parametrize('outcome,status,detail,reason', [
    ('missing', 'no_answer', None, None),
    (RunnerError(NO_USABLE_ENTRY, detail='raw'), 'no_answer', 'raw', None),
    (RunnerError('blocked message', reason='blocked'), 'failed', 'blocked message', 'blocked'),
    (RunnerError('failure'), 'failed', 'failure', None),
])
def test_errors(ctx_with_lines, outcome, status, detail, reason):
    ctx, lines = ctx_with_lines
    cell = wait_done(start_try(ctx, 'draft', [lines[0].id], RecordingRunner(outcome), [T]))['cells'][0]
    assert (cell['status'], cell['detail'], cell['reason']) == (status, detail, reason)


def test_an_unexpected_error_is_logged_and_its_text_stays_off_the_cell(ctx_with_lines, caplog):
    ctx, lines = ctx_with_lines
    runner = RecordingRunner(ValueError('SELECT secret FROM line'))
    cell = wait_done(start_try(ctx, 'draft', [lines[0].id], runner, [T]))['cells'][0]
    assert (cell['status'], cell['detail']) == ('failed', 'unexpected error')
    assert 'SELECT secret FROM line' in caplog.text


def test_a_real_agy_reply_with_no_entry_is_no_answer_with_its_text(ctx_with_lines, monkeypatch):
    ctx, lines = ctx_with_lines
    reply = '{"status":"SUCCESS","response":"Sorry, I cannot do that."}'
    monkeypatch.setattr(AgyRunner, '_run', lambda self, argv: (reply, '', 0))
    runner = AgyRunner(RunnerConfig(name='agy', type='agy', model='m'), 'agy')
    cell = wait_done(start_try(ctx, 'draft', [lines[0].id], runner, [T]))['cells'][0]
    assert cell['status'] == 'no_answer'
    assert cell['detail'] == 'Sorry, I cannot do that.'


def test_not_renderable(ctx_with_lines):
    ctx, lines = ctx_with_lines
    cell = wait_done(start_try(ctx, 'review', [lines[1].id], RecordingRunner(), [T]))['cells'][0]
    assert cell['status'] == 'failed' and cell['detail'] == 'line has no translation'


def test_stop(ctx_with_lines, monkeypatch):
    ctx, lines = ctx_with_lines
    class Blocking(RecordingRunner):
        max_concurrency = 1
        def __init__(self):
            super().__init__(); self.started = threading.Event(); self.release = threading.Event()
        def translate(self, req):
            self.started.set(); self.release.wait(3)
            return super().translate(req)
    runner = Blocking()
    id = start_try(ctx, 'draft', [x.id for x in lines[:3]], runner, [T])
    assert runner.started.wait(2)
    assert studio_try.has_active_try(ctx.slug)
    killed = []
    monkeypatch.setattr(studio_try, 'kill_owned', killed.append)
    assert stop_try(id)
    assert studio_try.has_active_try(ctx.slug)  # Stop does not mean the worker has finished.
    runner.release.set()
    assert [c['status'] for c in wait_done(id)['cells']] == ['cancelled'] * 3
    assert not studio_try.has_active_try(ctx.slug)
    assert len(runner.requests) == 1 and killed == runner.owners
    assert not stop_try('unknown') and get_try('unknown') is None


def test_retention_and_identity(ctx_with_lines):
    ctx, lines = ctx_with_lines
    ids = []
    for _ in range(21):
        id = start_try(ctx, 'draft', [lines[0].id], RecordingRunner(), [T])
        wait_done(id); ids.append(id)
    assert get_try(ids[0]) is None and get_try(ids[-1]) is not None
    assert studio_try.try_belongs_to(ids[-1], ctx.slug, 'draft')
    assert not studio_try.try_belongs_to(ids[-1], 'other', 'draft')
    assert not studio_try.try_belongs_to(ids[-1], ctx.slug, 'review')


class Held(RecordingRunner):
    max_concurrency = 1
    def __init__(self):
        super().__init__(); self.release = threading.Event()
    def translate(self, req):
        self.release.wait(5)
        return super().translate(req)


def test_retention_keeps_a_running_try_over_finished_ones(ctx_with_lines):
    ctx, lines = ctx_with_lines
    held = Held()
    running = start_try(ctx, 'draft', [lines[0].id], held, [T])
    try:
        for _ in range(21):
            wait_done(start_try(ctx, 'draft', [lines[0].id], RecordingRunner(), [T]))
        assert get_try(running) is not None and not get_try(running)['done']
        assert len(studio_try._tries) == 20
    finally:
        held.release.set()


def test_retention_drops_the_oldest_when_all_twenty_are_running(ctx_with_lines):
    ctx, lines = ctx_with_lines
    held = Held()
    try:
        ids = [start_try(ctx, 'draft', [lines[0].id], held, [T]) for _ in range(21)]
        assert get_try(ids[0]) is None and all(get_try(id) is not None for id in ids[1:])
    finally:
        held.release.set()


def test_concurrency_limit(ctx_with_lines):
    ctx, lines = ctx_with_lines
    class Limited(RecordingRunner):
        def __init__(self):
            super().__init__(); self.lock = threading.Lock(); self.active = 0; self.peak = 0
        def translate(self, req):
            with self.lock:
                self.active += 1
                self.peak = max(self.peak, self.active)
            time.sleep(.03)
            with self.lock:
                self.active -= 1
            return super().translate(req)
    runner = Limited()
    wait_done(start_try(ctx, 'draft', [x.id for x in lines[:5]], runner, [T]))
    assert runner.peak == 2


def test_stop_before_admission_never_calls_runner(ctx_with_lines, monkeypatch):
    ctx, lines = ctx_with_lines
    building = threading.Event()
    release = threading.Event()
    original = studio_try.build_studio_request
    def delayed(*args, **kwargs):
        result = original(*args, **kwargs)
        building.set()
        assert release.wait(3)
        return result
    monkeypatch.setattr(studio_try, 'build_studio_request', delayed)
    runner = RecordingRunner()
    id = start_try(ctx, 'draft', [lines[0].id], runner, [T])
    assert building.wait(2)
    assert stop_try(id)
    release.set()
    assert wait_done(id)['cells'][0]['status'] == 'cancelled'
    assert runner.requests == []


@pytest.mark.parametrize('prompt_cap, expected', [(30_000, True), (None, False)])
def test_the_cap_follows_the_runner_that_is_tried(ctx_with_lines, monkeypatch, prompt_cap, expected):
    ctx, lines = ctx_with_lines
    seen = []
    original = studio_try.build_studio_request
    monkeypatch.setattr(studio_try, 'build_studio_request',
                        lambda *args: seen.append(args[-1]) or original(*args))
    runner = RecordingRunner()
    if prompt_cap is not None:
        runner.prompt_cap = prompt_cap
    wait_done(start_try(ctx, 'draft', [lines[0].id], runner, [T]))
    assert seen == [expected]
