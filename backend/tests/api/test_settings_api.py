import json

import pytest

from app.core.config import SETTINGS_FILE, config_dir, load_settings
from app.core.secrets import get_key, set_key

RUNNER = {"name": "local", "base_url": "http://127.0.0.1:11434/v1", "model": "qwen"}


def test_runner_key_write_only(lan_client):
    assert lan_client.put("/api/settings/runners", json=[RUNNER]).status_code == 200
    assert lan_client.put("/api/settings/runners/local/key", json={"key": "sk-abc"}).status_code == 204
    body = lan_client.get("/api/settings").text
    assert "sk-abc" not in body and '"has_key":true' in body.replace(" ", "")
    assert "access_token" not in body
    assert get_key("local") == "sk-abc"
    assert "sk-abc" not in (config_dir() / SETTINGS_FILE).read_text(encoding="utf-8")


def test_get_settings_shape(client):
    client.put("/api/settings/runners", json=[RUNNER])
    body = client.get("/api/settings").json()
    assert body["runners"] == [
        {**RUNNER, "type": "api", "json_mode": True, "max_concurrency": 2, "timeout_s": 120, "has_key": False}
    ]
    assert set(body["host"]) == {"bind_host", "port", "workspace_root", "locale_emulator_path"}


def test_duplicate_runner_names_rejected(client):
    assert client.put("/api/settings/runners", json=[RUNNER, RUNNER]).status_code == 422
    assert load_settings().runners == []


@pytest.mark.parametrize(
    "bad",
    [
        {"base_url": "file:///etc/passwd"},
        {"base_url": "ftp://x/v1"},
        {"base_url": "not a url"},
        {"base_url": "http://"},
        {"max_concurrency": 0},
        {"max_concurrency": 9},
        {"name": ""},
    ],
)
def test_invalid_runner_rejected(client, bad):
    assert client.put("/api/settings/runners", json=[{**RUNNER, **bad}]).status_code == 422


def test_removed_runner_key_deleted(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    client.put("/api/settings/runners", json=[])
    assert get_key("local") is None


def test_kept_runner_keeps_key_across_other_edits(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    client.put("/api/settings/runners", json=[{**RUNNER, "model": "other", "max_concurrency": 4}])
    assert get_key("local") == "k"


def test_changed_base_url_drops_key(lan_client):  # a LAN client must not redirect the host's key to its own server
    lan_client.put("/api/settings/runners", json=[RUNNER])
    lan_client.put("/api/settings/runners/local/key", json={"key": "k"})
    lan_client.put("/api/settings/runners", json=[{**RUNNER, "base_url": "http://evil.example/v1"}])
    assert get_key("local") is None


def test_new_runner_does_not_inherit_a_stale_key(client):
    set_key("local", "stale")
    client.put("/api/settings/runners", json=[RUNNER])
    assert get_key("local") is None


def test_key_for_unknown_runner_404(client):
    assert client.put("/api/settings/runners/nope/key", json={"key": "k"}).status_code == 404
    assert get_key("nope") is None


def test_empty_key_rejected(client):
    client.put("/api/settings/runners", json=[RUNNER])
    assert client.put("/api/settings/runners/local/key", json={"key": ""}).status_code == 422


def test_delete_key(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    assert client.delete("/api/settings/runners/local/key").status_code == 204
    assert client.delete("/api/settings/runners/local/key").status_code == 204  # already absent
    assert get_key("local") is None
    assert client.get("/api/settings").json()["runners"][0]["has_key"] is False


def test_host_settings_host_only(client, lan_client):
    assert lan_client.put("/api/settings/host", json={"locale_emulator_path": "C:/x.exe"}).status_code == 403
    assert load_settings().locale_emulator_path is None
    assert client.put("/api/settings/host", json={"bind_host": "127.0.0.1"}).status_code == 200
    assert load_settings().bind_host == "127.0.0.1"


def test_host_settings_partial_update_and_clear(client, app, tmp_path):
    r = client.put(
        "/api/settings/host",
        json={"port": 9000, "workspace_root": str(tmp_path / "w2"), "locale_emulator_path": "C:/LE/LEProc.exe"},
    )
    assert r.status_code == 200
    saved = load_settings()
    assert (saved.port, saved.bind_host, saved.locale_emulator_path) == (9000, "0.0.0.0", "C:/LE/LEProc.exe")
    assert app.state.settings == saved
    assert client.put("/api/settings/host", json={"locale_emulator_path": None}).status_code == 200
    assert load_settings().locale_emulator_path is None and load_settings().port == 9000


@pytest.mark.parametrize("port", [0, 70000])
def test_host_port_validated(client, port):
    assert client.put("/api/settings/host", json={"port": port}).status_code == 422


def test_runner_edits_keep_the_token(client, app):
    token = app.state.settings.access_token
    client.put("/api/settings/runners", json=[RUNNER])
    assert load_settings().access_token == token == app.state.settings.access_token


def test_host_null_fields_other_than_locale_emulator_are_ignored(client):
    body = {"port": None, "bind_host": None, "workspace_root": None}
    assert client.put("/api/settings/host", json=body).status_code == 200
    saved = load_settings()
    assert (saved.port, saved.bind_host) == (8765, "0.0.0.0")


def test_no_endpoint_returns_key(client, project_slug):  # spec 11: no endpoint ever returns an API key
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "sk-zzz"})
    for path in ["/api/settings", "/api/projects", f"/api/projects/{project_slug}", "/api/session"]:
        assert "sk-zzz" not in client.get(path).text
    for r in [client.put("/api/settings/runners", json=[RUNNER]), client.put("/api/settings/host", json={"port": 8765})]:
        assert "sk-zzz" not in r.text
    assert "sk-zzz" not in json.dumps(client.get("/api/settings").json())
