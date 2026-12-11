"""Replies are gzip-compressed for slow links, except the job stream, which must reach the Live log as it happens."""

from tests.api.test_audit_api import seed_audit
from tests.fakes import FakeRunner

GZIP = {"Accept-Encoding": "gzip"}


def test_a_large_json_reply_is_gzipped(client, project_slug, db_for):
    seed_audit(db_for, project_slug, [(f"term{i}", "pending", i) for i in range(10)])
    res = client.get(f"/api/projects/{project_slug}/audit", headers=GZIP)
    assert res.headers["content-encoding"] == "gzip"
    assert len(res.json()["items"]) == 10


def test_a_small_reply_is_not_gzipped(client, project_slug):
    res = client.get(f"/api/projects/{project_slug}/audit", headers=GZIP)
    assert "content-encoding" not in res.headers
    assert res.json()["items"] == []


def test_the_job_stream_is_not_gzipped(client, project_slug, monkeypatch):
    monkeypatch.setattr("app.api.jobs.runner_for", lambda *a: FakeRunner())
    jid = client.post(f"/api/projects/{project_slug}/pipeline", json={"scope": {}, "options": {}}).json()["id"]
    with client.stream("GET", f"/api/projects/{project_slug}/jobs/{jid}/stream", headers=GZIP) as res:
        assert "content-encoding" not in res.headers
        assert res.headers["content-type"].startswith("text/event-stream")
        assert any(line.startswith("data:") for line in res.iter_lines())


def test_replies_are_compressed_at_level_6(client):
    # Level 9 costs about 3x the CPU of level 6 for replies about 2% smaller.
    gzip = [m for m in client.app.user_middleware if m.cls.__name__ == "GZipMiddleware"]
    assert len(gzip) == 1 and gzip[0].kwargs.get("compresslevel") == 6
