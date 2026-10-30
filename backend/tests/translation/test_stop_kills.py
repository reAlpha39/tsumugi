import sys
import threading
import time

from app.core import proc
from app.core.config import RunnerConfig
from app.db.models import Job, JobEvent, Line
from app.translation.agy_runner import AgyRunner
from app.translation.pipeline import run_job
from app.translation.runners import ApiRunner
import httpx


class SleepingAgyRunner(AgyRunner):
    def command(self, prompt: str) -> list[str]:
        return [sys.executable, "-c", "import time; time.sleep(60)"]


def test_stop_ends_a_running_agy_call_at_once(client, project_slug, ctx_for, make_job_ctx):
    ctx = ctx_for(project_slug)
    jid = make_job_ctx(ctx, stage="draft", options={}, status="running")
    config = RunnerConfig(
        name="sleeping-agy",
        type="agy",
        model="gemini-3.8-flash-medium",
        timeout_s=120,
    )
    runner = SleepingAgyRunner(config, agy_path=sys.executable)

    thread = threading.Thread(target=run_job, args=(ctx, jid, runner), daemon=True)
    proc_obj = None
    try:
        thread.start()
        # Wait (poll, up to 10 s) until proc._live holds a process owned by (project_slug, jid)
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            for p, owner in list(proc._live.items()):
                if owner == (project_slug, jid):
                    proc_obj = p
                    break
            if proc_obj is not None:
                break
            time.sleep(0.05)

        assert proc_obj is not None, "process was not spawned and tracked within 10s"

        res = client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop")
        assert res.status_code == 200

        thread.join(15)
        assert not thread.is_alive()
        assert proc_obj.poll() is not None

        with ctx.Session() as db:
            job = db.get(Job, jid)
            assert job.status == "cancelled"
            assert job.log == []

            events = db.query(JobEvent).filter_by(job_id=jid).all()
            event_kinds = [e.kind for e in events]
            assert "failed" not in event_kinds
            assert "retry" not in event_kinds

            lines = db.query(Line).all()
            assert lines
            assert all(l.status == "untranslated" for l in lines)
            assert all(not l.translation for l in lines)
    finally:
        proc.kill_live()


def test_stop_ends_a_running_api_call_at_once(client, project_slug, ctx_for, make_job_ctx):
    ctx = ctx_for(project_slug)
    jid = make_job_ctx(ctx, stage="draft", options={}, status="running")
    config = RunnerConfig(
        name="sleeping-api",
        type="api",
        base_url="https://example.com/v1",
        model="fake-model",
        timeout_s=120,
    )

    in_request = threading.Event()

    class HangingTransport(httpx.BaseTransport):
        def __init__(self):
            super().__init__()
            self.closed = threading.Event()

        def handle_request(self, request):
            in_request.set()
            self.closed.wait(60)
            if self.closed.is_set():
                raise httpx.TransportError("closed")
            return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

        def close(self):
            self.closed.set()

    runner = ApiRunner(config, api_key="secret", transport=HangingTransport())
    thread = threading.Thread(target=run_job, args=(ctx, jid, runner), daemon=True)
    try:
        thread.start()
        assert in_request.wait(10), "request did not start within 10s"

        res = client.post(f"/api/projects/{project_slug}/jobs/{jid}/stop")
        assert res.status_code == 200

        thread.join(5)
        assert not thread.is_alive(), "thread did not terminate within 5s after stop"

        with ctx.Session() as db:
            job = db.get(Job, jid)
            assert job.status == "cancelled"
            assert job.finished_at is not None
            assert job.log == []
    finally:
        proc.drop_owner((project_slug, jid))
