"""app.state.open_changes: the requests that change something, which Quit asks about."""
import pytest
from starlette.testclient import TestClient

from app.project_requests import ProjectRequests


@pytest.mark.parametrize("method, path, counted", [
    ("POST", "/api/projects/x/build", 1), ("PATCH", "/api/projects/x/lines/1", 1), ("PUT", "/api/settings", 1),
    ("GET", "/api/projects/x/jobs/1/stream", 0), ("HEAD", "/api/projects/x", 0),
])
def test_a_change_counts_while_its_request_is_open(method, path, counted):
    changes, seen = set(), []

    async def app(scope, receive, send):
        seen.append(len(changes))
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body"})

    TestClient(ProjectRequests(app, changes)).request(method, path)
    assert (seen, len(changes)) == ([counted], 0)


def test_a_change_that_fails_stops_counting():
    changes = set()

    async def app(scope, receive, send):
        raise RuntimeError("build failed")

    with pytest.raises(RuntimeError):
        TestClient(ProjectRequests(app, changes)).post("/api/projects/x/build")
    assert not changes
