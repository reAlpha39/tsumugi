import re

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient

import app.main_app as main_app
from app.core.security import require_host, require_host_action
from tests.conftest import BASE


def fresh(app):  # not logged in, sends a matching Origin
    return TestClient(app, base_url=BASE, headers={"Origin": BASE})


def test_api_requires_session(app):
    assert fresh(app).get("/api/session").status_code == 401


def test_every_api_route_requires_session(app):  # guards every router added later, too
    c = fresh(app)
    checked = set()
    for route in iter_route_contexts(app.routes):  # app.routes alone hides the routes of included routers
        if not isinstance(route.original_route, APIRoute) or not route.path.startswith("/api/"):
            continue
        for method in route.methods:
            if (method, route.path) == ("POST", "/api/session"):
                continue
            r = c.request(method, re.sub(r"\{[^}]+\}", "1", route.path))
            assert r.status_code == 401, f"{method} {route.path} answered {r.status_code} without a session"
            checked.add(f"{method} {route.path}")
    assert {"GET /api/session", "GET /api/projects", "POST /api/projects/{slug}/import",
            "GET /api/projects/{slug}/assistant", "POST /api/projects/{slug}/assistant/messages",
            "POST /api/projects/{slug}/assistant/cards/{card_id}", "POST /api/projects/{slug}/assistant/stop",
            "PUT /api/projects/{slug}/assistant/mode", "DELETE /api/projects/{slug}/assistant",
            "DELETE /api/assistant/chats"} <= checked


def test_wrong_token_rejected(app):
    assert fresh(app).post("/api/session", json={"token": "nope"}).status_code == 401


def test_post_without_origin_rejected(app):  # spec 8: state-changing requests must carry an Origin
    c = TestClient(app, base_url=BASE)
    r = c.post("/api/session", json={"token": app.state.settings.access_token})
    assert r.status_code == 403 and r.json() == {"detail": "bad origin"}


def test_token_exchange_sets_strict_httponly_cookie(app):
    c = fresh(app)
    r = c.post("/api/session", json={"token": app.state.settings.access_token})
    assert r.status_code == 204
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert c.get("/api/session").json() == {"is_host": False, "host_actions": False}  # testclient host is not loopback


@pytest.mark.parametrize("host", ["evil.example.com", "attacker.test:8765"])
def test_hostname_host_header_rejected(client, host):
    assert client.get("/api/session", headers={"host": host}).status_code == 400


def test_ip_and_localhost_hosts_allowed(client):
    for host in ["127.0.0.1:8765", "192.168.1.5:8765", "localhost:8765", "[::1]:8765"]:
        assert client.get("/api/session", headers={"host": host}).status_code == 200


def test_origin_mismatch_rejected(client):
    r = client.post("/api/settings/token/regenerate", headers={"origin": "http://evil.example.com"})
    assert r.status_code == 403


def test_host_only_forbidden_for_lan(lan_client):
    assert lan_client.post("/api/settings/token/regenerate").status_code == 403


def test_regenerate_token_ends_sessions(client, lan_client):
    r = client.post("/api/settings/token/regenerate")
    assert r.status_code == 200 and r.json()["token"]
    assert lan_client.get("/api/session").status_code == 401
    assert client.get("/api/session").status_code == 401


def test_regenerated_token_replaces_old_one(app, client):
    old = app.state.settings.access_token
    new = client.post("/api/settings/token/regenerate").json()["token"]
    assert new != old and app.state.settings.access_token == new
    assert fresh(app).post("/api/session", json={"token": old}).status_code == 401
    assert fresh(app).post("/api/session", json={"token": new}).status_code == 204


def test_spa_fallback_serves_index_without_session(app, tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets" / "a.js").write_text("js")
    (dist / "index.html").write_text("<html>spa</html>")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(main_app, "FRONTEND_DIST", dist)
    c = fresh(main_app.create_app(app.state.settings))
    assert c.get("/assets/a.js").text == "js"
    assert c.get("/some/route").text == "<html>spa</html>"
    assert c.get("/%2e%2e/secret.txt").text == "<html>spa</html>"  # no path traversal
    assert c.get("/api/nope").status_code == 404


def test_spa_hashed_assets_cache_forever_and_pages_always_recheck(app, tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets" / "index-abc123.js").write_text("js")
    (dist / "favicon.svg").write_text("<svg/>")
    (dist / "index.html").write_text("<html>spa</html>")
    monkeypatch.setattr(main_app, "FRONTEND_DIST", dist)
    c = fresh(main_app.create_app(app.state.settings))
    assert c.get("/assets/index-abc123.js").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert c.get("/p/x/triage").headers["cache-control"] == "no-cache"
    assert c.get("/index.html").headers["cache-control"] == "no-cache"
    assert c.get("/favicon.svg").headers["cache-control"] == "no-cache"


def test_session_reports_host_actions(client, lan_client):
    assert client.get("/api/session").json() == {"is_host": True, "host_actions": True}
    assert lan_client.get("/api/session").json() == {"is_host": False, "host_actions": False}
    assert client.put("/api/settings/lan-host-actions", json={"enabled": True}).status_code == 200
    assert lan_client.get("/api/session").json() == {"is_host": False, "host_actions": True}


HOST_ONLY = {
    ("POST", "/api/projects/{slug}/launch"), ("POST", "/api/projects/{slug}/dump/start"),
    ("POST", "/api/projects/{slug}/dump/finish"), ("PUT", "/api/settings/host"),
    ("POST", "/api/settings/token/regenerate"), ("PUT", "/api/settings/lan-host-actions"),
}
HOST_ACTION = {
    ("POST", "/api/projects"), ("PATCH", "/api/projects/{slug}/game"),
    ("DELETE", "/api/projects/{slug}"),
    ("POST", "/api/projects/{slug}/patch/install"), ("POST", "/api/projects/{slug}/patch/uninstall"),
    ("POST", "/api/projects/{slug}/extract"),  # extract/cxdec checks inside its handler: BGI is ungated
    ("POST", "/api/projects/{slug}/extract/approval"), ("PUT", "/api/projects/{slug}/extract/mode"),
}


def test_host_checks_per_route(app):  # a route added later with either check fails here until it is listed
    found = {"host": set(), "action": set()}
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute):
            continue
        calls = {d.call for d in route.original_route.dependant.dependencies}
        for method in route.methods:
            if require_host in calls:
                found["host"].add((method, route.path))
            if require_host_action in calls:
                found["action"].add((method, route.path))
    assert found == {"host": HOST_ONLY, "action": HOST_ACTION}


def test_lan_game_path_edit_follows_the_switch(client, lan_client, project_slug, sample_game):
    url, body = f"/api/projects/{project_slug}/game", {"game_path": str(sample_game)}
    assert lan_client.patch(url, json=body).status_code == 403
    client.put("/api/settings/lan-host-actions", json={"enabled": True})
    assert lan_client.patch(url, json=body).status_code == 200
    client.put("/api/settings/lan-host-actions", json={"enabled": False})
    assert lan_client.patch(url, json=body).status_code == 403
