import sys
import threading
import time

from app.core import proc
from app.core.config import RunnerConfig
from app.db.models import Job, JobEvent, Line
from app.translation.agy_runner import AgyRunner
from app.translation.pipeline import run_job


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
