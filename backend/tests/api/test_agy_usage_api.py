from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.agy_usage import AgyUsageService, UsageReadError, parse_usage
from app.main_app import create_app

URL = "/api/settings/agy-usage"
ROWS = "Unknown group\tOdd limit\t12.5%\t2026-11-14T01:00:00Z"
NOW = datetime(2026, 11, 13, tzinfo=timezone.utc)


def test_usage_requires_session(app):
    with TestClient(app, base_url="http://127.0.0.1:8765") as anonymous:
        assert anonymous.get(URL).status_code == 401


def test_lan_session_reads_running_path_refresh_and_released_settings_lock(app, client, lan_client):
    calls = []
    def read(path):
        assert app.state.settings_lock.acquire(blocking=False)
        app.state.settings_lock.release()
        calls.append(path)
        return parse_usage(ROWS)
    app.state.settings = app.state.settings.model_copy(update={"agy_path": "running-agy"})
    app.state.agy_usage = AgyUsageService(read, now=lambda: NOW)
    response = lan_client.get(URL)
    assert response.status_code == 200
    expected = {"groups": [{"name": "Unknown group", "limits": [{"name": "Odd limit",
        "remaining_percent": 12.5, "resets_at": "2026-11-14T01:00:00Z", "disabled": False, "description": None}]}],
        "checked_at": "2026-11-13T00:00:00Z", "stale": False, "error": None, "unset": False}
    assert response.json() == expected
    assert lan_client.get(URL).json() == expected
    assert calls == ["running-agy"]
    assert lan_client.get(URL + "?refresh=true").json() == expected
    assert calls == ["running-agy", "running-agy"]
    assert client.put("/api/settings/host", json={"agy_path": "saved-agy"}).status_code == 200
    assert lan_client.get(URL).json() == expected  # a saved path is read at once, not from the old path's snapshot
    assert calls == ["running-agy", "running-agy", "saved-agy"]


def test_no_running_path_reports_unset_without_child(app, lan_client, monkeypatch):
    app.state.settings = app.state.settings.model_copy(update={"agy_path": None})
    def forbidden(*args, **kwargs):
        pytest.fail("absent running path must not launch a child")
    monkeypatch.setattr("subprocess.Popen", forbidden)
    response = lan_client.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert body["groups"] == [] and body["checked_at"] is None and body["stale"] is False
    assert body["unset"] is True and body["error"] is None  # the panel leaves agy out on a machine without it


def test_failed_refresh_retains_data_and_safe_error_on_cache_hit(app, lan_client):
    calls = []
    def read(path):
        calls.append(path)
        if len(calls) > 1:
            raise RuntimeError("private stderr stdout diagnostic")
        return parse_usage(ROWS)
    app.state.settings = app.state.settings.model_copy(update={"agy_path": "agy"})
    app.state.agy_usage = AgyUsageService(read, now=lambda: NOW)
    good = lan_client.get(URL).json()
    response = lan_client.get(URL + "?refresh=true")
    assert response.status_code == 200
    failed = response.json()
    assert failed["groups"] == good["groups"] and failed["checked_at"] == good["checked_at"]
    assert failed["stale"] is True and failed["error"]
    assert "private" not in response.text
    assert lan_client.get(URL).json() == failed
    assert calls == ["agy", "agy"]


def test_service_belongs_to_app_not_module(app):
    other = create_app(app.state.settings)
    assert isinstance(app.state.agy_usage, AgyUsageService)
    assert other.state.agy_usage is not app.state.agy_usage


def test_invalid_refresh_retains_request_validation(lan_client):
    assert lan_client.get(URL + "?refresh=perhaps").status_code == 422
