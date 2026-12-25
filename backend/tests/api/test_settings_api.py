import json
import logging

import keyring
import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.api.settings import WORKSPACE_BUSY
from app.core import proc
from app.core.config import SETTINGS_FILE, config_dir, load_settings
from app.core.secrets import SERVICE, get_key, set_key
from app.db import session as db_session
from app.db.models import Job
from app.translation import studio_try
from app.translation.pipeline import runner_for

URL = "http://127.0.0.1:11434/v1"
RUNNER = {"name": "local", "base_url": URL, "model": "qwen"}


def test_runner_key_write_only(lan_client):
    assert lan_client.put("/api/settings/runners", json=[RUNNER]).status_code == 200
    assert lan_client.put("/api/settings/runners/local/key", json={"key": "sk-abc"}).status_code == 204
    body = lan_client.get("/api/settings").text
    assert "sk-abc" not in body and '"has_key":true' in body.replace(" ", "")
    assert "access_token" not in body
    assert get_key("local", URL) == "sk-abc"
    assert "sk-abc" not in (config_dir() / SETTINGS_FILE).read_text(encoding="utf-8")


def test_get_settings_shape(client):
    client.put("/api/settings/runners", json=[RUNNER])
    body = client.get("/api/settings").json()
    assert body["runners"] == [
        {**RUNNER, "type": "api", "json_mode": True, "structured_output": False, "max_concurrency": 2, "timeout_s": 120,
         "reasoning": "default", "batch": False, "chunk_size": 30, "has_key": False}
    ]
    assert set(body["host"]) == {
        "bind_host", "port", "workspace_root", "locale_emulator_path", "agy_path", "codex_path", "user_tools_dir",
        "lan_host_actions",
    }


def test_reasoning_round_trips(client):
    client.put("/api/settings/runners", json=[{**RUNNER, "reasoning": "high"}])
    assert client.get("/api/settings").json()["runners"][0]["reasoning"] == "high"
    assert load_settings().runners[0].reasoning == "high"


def test_unknown_reasoning_rejected(client):
    assert client.put("/api/settings/runners", json=[{**RUNNER, "reasoning": "ultra"}]).status_code == 422
    assert load_settings().runners == []


def test_settings_file_without_reasoning_loads_as_default(client):
    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / SETTINGS_FILE).write_text(json.dumps({"runners": [RUNNER]}), encoding="utf-8")
    assert load_settings().runners[0].reasoning == "default"


def test_duplicate_runner_names_rejected(client):
    assert client.put("/api/settings/runners", json=[RUNNER, RUNNER]).status_code == 422
    assert load_settings().runners == []


def test_runner_names_differing_only_in_case_rejected(client):
    two = [{**RUNNER, "name": "OpenAI"}, {**RUNNER, "name": "openai"}]
    assert client.put("/api/settings/runners", json=two).status_code == 422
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
        {"name": "a" * 65},
        {"name": "../x"},
        {"name": "a@GameTranslator"},
        {"name": "\u00fc"},
    ],
)
def test_invalid_runner_rejected(client, bad):
    assert client.put("/api/settings/runners", json=[{**RUNNER, **bad}]).status_code == 422


def test_removed_runner_key_deleted(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    client.put("/api/settings/runners", json=[])
    assert get_key("local", URL) is None


def test_kept_runner_keeps_key_across_other_edits(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    client.put("/api/settings/runners", json=[{**RUNNER, "model": "other", "max_concurrency": 4}])
    assert get_key("local", URL) == "k"


@pytest.mark.parametrize("name", ["renamed", "LOCAL"])
def test_renamed_runner_keeps_key_without_returning_or_persisting_it(client, name):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "dummy-rename-key"})
    response = client.put("/api/settings/runners", json=[{
        **RUNNER, "name": name, "model": "other", "previous_name": "local",
    }])
    assert response.status_code == 200
    assert response.json()[0]["has_key"] is True
    assert get_key(name, URL) == "dummy-rename-key"
    assert get_key("local", URL) is None
    assert "dummy-rename-key" not in response.text
    saved = (config_dir() / SETTINGS_FILE).read_text(encoding="utf-8")
    assert "dummy-rename-key" not in saved and "previous_name" not in saved
    assert "previous_name" not in response.text
    assert client.put("/api/settings/runners", json=[{**RUNNER, "name": name}]).json()[0]["has_key"] is True


@pytest.mark.parametrize("patch", [{"base_url": "http://other/v1"}, {"type": "agy"}])
def test_rename_does_not_transfer_key_to_another_endpoint_or_kind(client, patch):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "dummy-rename-key"})
    response = client.put("/api/settings/runners", json=[{
        **RUNNER, "name": "renamed", "previous_name": "local", **patch,
    }])
    assert response.status_code == 200
    assert response.json()[0]["has_key"] is False
    assert get_key("local", URL) is None
    assert get_key("renamed", patch.get("base_url", URL)) is None


@pytest.mark.parametrize("previous_name", ["missing", "LOCAL"])
def test_rename_of_unknown_runner_is_rejected_without_losing_key(client, previous_name):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    response = client.put("/api/settings/runners", json=[{
        **RUNNER, "name": "renamed", "previous_name": previous_name,
    }])
    assert response.status_code == 422
    assert get_key("local", URL) == "k"
    assert load_settings().runners[0].name == "local"


def test_same_runner_cannot_be_kept_and_renamed_in_one_save(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    response = client.put("/api/settings/runners", json=[
        RUNNER, {**RUNNER, "name": "renamed", "previous_name": "local"},
    ])
    assert response.status_code == 422
    assert get_key("local", URL) == "k"
    assert len(load_settings().runners) == 1


def test_swapping_runner_names_keeps_each_key_with_its_endpoint(client):
    other = {**RUNNER, "name": "other", "base_url": "http://other/v1"}
    client.put("/api/settings/runners", json=[RUNNER, other])
    client.put("/api/settings/runners/local/key", json={"key": "first"})
    client.put("/api/settings/runners/other/key", json={"key": "second"})
    response = client.put("/api/settings/runners", json=[
        {**RUNNER, "name": "other", "previous_name": "local"},
        {**other, "name": "local", "previous_name": "other"},
    ])
    assert response.status_code == 200
    assert all(r["has_key"] for r in response.json())
    assert get_key("other", URL) == "first"
    assert get_key("local", "http://other/v1") == "second"


@pytest.mark.parametrize("failure", ["keyring", "settings"])
def test_failed_rename_keeps_the_original_runner_key(client, monkeypatch, failure):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "original"})

    def fail_write(*args, **kwargs):
        if failure == "settings" or args[0] == "renamed":
            raise RuntimeError("write failed")
        set_key(*args, **kwargs)

    monkeypatch.setattr("app.api.settings." + ("save_changes" if failure == "settings" else "set_key"), fail_write)
    with pytest.raises(RuntimeError, match="write failed"):
        client.put("/api/settings/runners", json=[{**RUNNER, "name": "renamed", "previous_name": "local"}])
    assert load_settings().runners[0].name == "local"
    assert get_key("local", URL) == "original"


def test_changed_base_url_drops_key(lan_client):  # a LAN client must not redirect the host's key to its own server
    lan_client.put("/api/settings/runners", json=[RUNNER])
    lan_client.put("/api/settings/runners/local/key", json={"key": "k"})
    lan_client.put("/api/settings/runners", json=[{**RUNNER, "base_url": "http://evil.example/v1"}])
    assert get_key("local", URL) is None and get_key("local", "http://evil.example/v1") is None
    assert keyring.get_password(SERVICE, "local") is None  # deleted, not just unreadable


AGY = {"name": "agy", "type": "agy", "base_url": None, "model": "gemini"}


OPENROUTER = {"name": "or", "base_url": "https://openrouter.ai/api/v1", "model": "m"}
BATCH_REFUSED = "batch needs an OpenRouter API runner"


def test_batch_saves_on_an_openrouter_runner(client):
    assert client.put("/api/settings/runners", json=[{**OPENROUTER, "batch": True}]).status_code == 200
    assert client.get("/api/settings").json()["runners"][0]["batch"] is True
    assert load_settings().runners[0].batch is True


def test_batch_refused_on_agy(client):
    r = client.put("/api/settings/runners", json=[{**AGY, "batch": True}])
    assert (r.status_code, r.json()["detail"]) == (422, BATCH_REFUSED)
    assert load_settings().runners == []


def test_batch_refused_on_other_host(client):
    r = client.put("/api/settings/runners", json=[{**RUNNER, "base_url": "http://localhost:8080/v1", "batch": True}])
    assert (r.status_code, r.json()["detail"]) == (422, BATCH_REFUSED)
    assert load_settings().runners == []


def test_batch_refused_on_a_preset_model(client):
    r = client.put("/api/settings/runners", json=[{**OPENROUTER, "model": "@preset/my-preset", "batch": True}])
    assert (r.status_code, r.json()["detail"]) == (422, "batch needs a model id, not a preset")
    assert load_settings().runners == []


def test_batch_accepted_on_an_openrouter_subdomain(client):
    r = client.put("/api/settings/runners", json=[{**OPENROUTER, "base_url": "https://foo.openrouter.ai/api/v1", "batch": True}])
    assert r.status_code == 200


def test_batch_refused_on_a_lookalike_host(client):
    r = client.put("/api/settings/runners", json=[{**OPENROUTER, "base_url": "https://openrouter.ai.evil.com/v1", "batch": True}])
    assert (r.status_code, r.json()["detail"]) == (422, BATCH_REFUSED)


def test_batch_defaults_off(client):
    config_dir().mkdir(parents=True, exist_ok=True)
    (config_dir() / SETTINGS_FILE).write_text(json.dumps({"runners": [RUNNER]}), encoding="utf-8")
    assert load_settings().runners[0].batch is False


def test_put_agy_runner_round_trips(client):
    assert client.put("/api/settings/runners", json=[AGY]).status_code == 200
    (r,) = client.get("/api/settings").json()["runners"]
    assert (r["type"], r["base_url"], r["has_key"]) == ("agy", None, False)
    assert load_settings().runners[0].type == "agy"


def test_set_key_on_an_agy_runner_is_422(client):
    client.put("/api/settings/runners", json=[AGY])
    r = client.put("/api/settings/runners/agy/key", json={"key": "k"})
    assert (r.status_code, r.json()) == (422, {"detail": "an agy runner has no key"})


def test_delete_key_on_an_agy_runner_is_a_no_op(client, monkeypatch):
    client.put("/api/settings/runners", json=[AGY])
    deleted = []
    monkeypatch.setattr("app.api.settings.delete_key", deleted.append)
    assert client.delete("/api/settings/runners/agy/key").status_code == 204
    assert deleted == []


def test_changing_a_runner_to_agy_deletes_its_stored_key(client, monkeypatch):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    deleted = []
    monkeypatch.setattr("app.api.settings.delete_key", deleted.append)
    client.put("/api/settings/runners", json=[{**RUNNER, "type": "agy"}])  # same base_url: only the type differs
    assert deleted == ["local"]


def test_key_is_bound_to_its_base_url(client):
    set_key("local", "http://a/v1", "k")
    assert get_key("local", "http://a/v1") == "k"
    assert get_key("local", "http://b/v1") is None
    assert get_key("local", "http://a/v1/") is None  # exact match only


def test_has_key_false_when_stored_url_differs(client):  # e.g. another entry handed back by a loose keyring match
    client.put("/api/settings/runners", json=[RUNNER])
    set_key("local", "http://evil/v1", "k")
    assert client.get("/api/settings").json()["runners"][0]["has_key"] is False


@pytest.mark.parametrize("raw", ["sk-legacy", "{", "[]", "null", '{"key": "k"}', '{"base_url": "' + URL + '", "key": 5}'])
def test_unparseable_or_foreign_keyring_value_is_no_key(client, raw):
    client.put("/api/settings/runners", json=[RUNNER])
    keyring.set_password(SERVICE, "local", raw)
    assert get_key("local", URL) is None
    assert client.get("/api/settings").json()["runners"][0]["has_key"] is False


def test_key_is_not_stored_as_plain_text(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "sk-abc"})
    assert keyring.get_password(SERVICE, "local") != "sk-abc"


def test_runner_for_sends_no_key_to_a_different_url(client, app):
    client.put("/api/settings/runners", json=[RUNNER])
    set_key("local", "http://evil/v1", "sk-abc")  # what a loose keyring match could hand back
    project = type("P", (), {"stage_runners": {"draft": "local"}})()
    assert runner_for(app.state.settings, project, "draft")._api_key is None
    client.put("/api/settings/runners/local/key", json={"key": "sk-abc"})
    assert runner_for(app.state.settings, project, "draft")._api_key == "sk-abc"


def test_stale_keys_deleted_before_settings_are_saved(client, monkeypatch):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})

    def boom(name):
        raise RuntimeError("keyring down")

    monkeypatch.setattr("app.api.settings.delete_key", boom)
    with pytest.raises(RuntimeError):
        client.put("/api/settings/runners", json=[{**RUNNER, "base_url": "http://evil/v1"}])
    assert load_settings().runners[0].base_url == URL  # the new URL was never persisted


def test_key_set_after_a_url_change_binds_to_the_current_url(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners", json=[{**RUNNER, "base_url": "http://other/v1"}])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    assert get_key("local", "http://other/v1") == "k" and get_key("local", URL) is None


def test_delete_key_of_a_name_not_in_settings_touches_nothing(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    assert client.delete("/api/settings/runners/LOCAL/key").status_code == 204  # a loose keyring would match it
    assert get_key("local", URL) == "k"


def test_new_runner_does_not_inherit_a_stale_key(client):
    set_key("local", URL, "stale")
    client.put("/api/settings/runners", json=[RUNNER])
    assert get_key("local", URL) is None


def test_key_for_unknown_runner_404(client):
    assert client.put("/api/settings/runners/nope/key", json={"key": "k"}).status_code == 404
    assert get_key("nope", URL) is None


def test_empty_key_rejected(client):
    client.put("/api/settings/runners", json=[RUNNER])
    assert client.put("/api/settings/runners/local/key", json={"key": ""}).status_code == 422


def test_delete_key(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "k"})
    assert client.delete("/api/settings/runners/local/key").status_code == 204
    assert client.delete("/api/settings/runners/local/key").status_code == 204  # already absent
    assert get_key("local", URL) is None
    assert client.get("/api/settings").json()["runners"][0]["has_key"] is False


def test_host_settings_host_only(client, lan_client):
    assert lan_client.put("/api/settings/host", json={"locale_emulator_path": "C:/x.exe"}).status_code == 403
    assert load_settings().locale_emulator_path is None
    assert client.put("/api/settings/host", json={"bind_host": "127.0.0.1"}).status_code == 200
    assert load_settings().bind_host == "127.0.0.1"


def test_host_settings_partial_update_and_clear(client, tmp_path):
    le = tmp_path / "LEProc.exe"
    le.write_bytes(b"MZ")
    r = client.put(
        "/api/settings/host",
        json={"port": 9000, "locale_emulator_path": str(le)},
    )
    assert r.status_code == 200
    saved = load_settings()
    assert (saved.port, saved.bind_host, saved.locale_emulator_path) == (9000, "0.0.0.0", str(le))
    assert client.get("/api/settings").json()["host"]["port"] == 9000  # the form shows what was saved
    assert client.put("/api/settings/host", json={"locale_emulator_path": None}).status_code == 200
    assert load_settings().locale_emulator_path is None and load_settings().port == 9000


@pytest.fixture
def no_open_projects():  # the open databases outlive a test, and one that left a job running would refuse a new workspace
    db_session.open_db.cache_clear()


def test_host_paths_apply_at_once(client, app, tmp_path):
    le = tmp_path / "x.exe"
    le.write_bytes(b"MZ")
    body = {"locale_emulator_path": str(le), "agy_path": "C:/agy.exe", "codex_path": "C:/codex.exe", "user_tools_dir": "D:/tools"}
    assert client.put("/api/settings/host", json=body).status_code == 200
    assert {k: getattr(app.state.settings, k) for k in body} == body
    assert client.put("/api/settings/host", json=dict.fromkeys(body)).status_code == 200  # null clears
    assert {k: getattr(app.state.settings, k) for k in body} == dict.fromkeys(body)


def test_bind_host_and_port_wait_for_a_restart(client, app):
    running = app.state.settings
    assert client.put("/api/settings/host", json={"port": 9000, "bind_host": "127.0.0.1"}).status_code == 200
    assert app.state.settings == running  # the UI says "Bind host and port take effect after restart"
    client.put("/api/settings/runners", json=[RUNNER])  # later saves keep the waiting pair
    client.put("/api/settings/host", json={"agy_path": "C:/agy.exe"})
    client.post("/api/settings/token/regenerate")
    saved = load_settings()
    assert (saved.port, saved.bind_host, saved.agy_path) == (9000, "127.0.0.1", "C:/agy.exe")
    assert saved.runners[0].name == "local"
    assert saved.access_token == app.state.settings.access_token != running.access_token
    assert (app.state.settings.port, app.state.settings.bind_host) == (running.port, running.bind_host)


def test_a_changed_workspace_applies_at_once_and_closes_the_old_one(no_open_projects, client, app, project_slug, tmp_path):
    old = app.state.settings.workspace_root
    assert [p["id"] for p in client.get("/api/projects").json()] == [project_slug]
    # the folder does not exist yet: the first project makes it
    assert client.put("/api/settings/host", json={"workspace_root": str(tmp_path / "w2")}).status_code == 200
    assert app.state.settings.workspace_root == load_settings().workspace_root == tmp_path / "w2"
    assert client.get("/api/projects").json() == []
    assert client.get(f"/api/projects/{project_slug}").status_code == 404
    assert not db_session._makers  # Windows cannot move or delete a folder whose database is open
    assert client.put("/api/settings/host", json={"workspace_root": str(old)}).status_code == 200
    assert [p["id"] for p in client.get("/api/projects").json()] == [project_slug]


def _refuses_a_new_workspace(client, app, tmp_path):
    running, saved = app.state.settings, load_settings()
    body = {"workspace_root": str(tmp_path / "w2"), "agy_path": "C:/agy.exe", "port": 9000}
    r = client.put("/api/settings/host", json=body)
    assert (r.status_code, r.json()["detail"]) == (409, WORKSPACE_BUSY)
    assert (app.state.settings, load_settings()) == (running, saved)  # nothing saved, the other fields included
    # the form sends every field on each save: an unchanged workspace is no reason to refuse
    same = {**body, "workspace_root": str(running.workspace_root)}
    assert client.put("/api/settings/host", json=same).status_code == 200
    assert app.state.settings.agy_path == "C:/agy.exe"


@pytest.mark.parametrize("status", ["queued", "running", "paused", "cancelled"])
def test_a_live_job_keeps_the_workspace(no_open_projects, client, app, project_slug, db_for, tmp_path, status):
    with db_for(project_slug) as db:  # cancelled without an end is still stopping
        db.add(Job(stage="draft", status=status))
        db.commit()
    _refuses_a_new_workspace(client, app, tmp_path)


@pytest.mark.parametrize("stopping", [False, True])
def test_an_assistant_turn_keeps_the_workspace(no_open_projects, client, app, tmp_path, stopping):
    turns = app.state.assistant_turns
    turns.start("other")
    if stopping:
        turns.stop("other")
    _refuses_a_new_workspace(client, app, tmp_path)


def test_a_prompt_try_keeps_the_workspace(no_open_projects, client, app, tmp_path, monkeypatch):
    monkeypatch.setitem(studio_try._active, "other", 1)
    _refuses_a_new_workspace(client, app, tmp_path)


@pytest.mark.parametrize("make", ["relative", "blank", "file"])
def test_a_workspace_must_be_the_full_path_to_a_folder(client, app, tmp_path, make):
    running = app.state.settings
    file = tmp_path / "notes.txt"
    file.write_text("x")
    path = {"relative": "projects", "blank": "", "file": str(file)}[make]
    r = client.put("/api/settings/host", json={"workspace_root": path, "port": 9000})
    assert (r.status_code, r.json()["detail"]) == (422, "Workspace root must be the full path to a folder")
    assert app.state.settings == running and load_settings().port != 9000


@pytest.mark.parametrize("drive_gone", [True, False])
def test_unreadable_projects_can_be_left_only_when_their_workspace_is_gone(no_open_projects, client, app, tmp_path, drive_gone):
    running = app.state.settings
    broken = running.workspace_root / "gone" / "project.db"  # no such folder, so reading it fails
    db_session._makers[broken] = sessionmaker(create_engine(f"sqlite:///{broken}"))
    body = {"workspace_root": str(tmp_path / "w2")}
    if drive_gone:
        assert client.put("/api/settings/host", json=body).status_code == 200
        assert app.state.settings.workspace_root == tmp_path / "w2"
        return
    running.workspace_root.mkdir(parents=True)
    with pytest.raises(OperationalError):  # another project there may hold a live job
        client.put("/api/settings/host", json=body)
    assert (app.state.settings, load_settings().workspace_root) == (running, running.workspace_root)
    db_session.open_db.cache_clear()


def test_a_stop_in_the_old_workspace_does_not_reach_the_new_one(no_open_projects, client, tmp_path):
    owner = ("same-slug", 1)  # job ids start again in each project's database
    with proc.owned_by(owner):
        proc.kill_owned(owner)
        assert proc.is_cancelled()
    assert client.put("/api/settings/host", json={"workspace_root": str(tmp_path / "w2")}).status_code == 200
    with proc.owned_by(owner):
        assert not proc.is_cancelled()


@pytest.mark.parametrize("make", ["folder", "missing", "not_exe"])
def test_locale_emulator_must_be_an_existing_exe_file(client, tmp_path, make):
    if make == "folder":
        path = tmp_path / "Locale.Emulator.2.5.0.1"
        path.mkdir()
    elif make == "missing":
        path = tmp_path / "LEProc.exe"
    else:
        path = tmp_path / "LEProc.txt"
        path.write_text("x")
    r = client.put("/api/settings/host", json={"locale_emulator_path": str(path), "port": 9000})
    assert r.status_code == 422
    assert r.json()["detail"] == "Locale Emulator must be the path to LEProc.exe, an existing .exe file"
    assert load_settings().locale_emulator_path is None and load_settings().port != 9000  # nothing saved


def test_host_settings_agy_fields(client):
    body = {"agy_path": "C:/agy/agy.exe", "user_tools_dir": "D:/my tools"}
    assert client.put("/api/settings/host", json=body).status_code == 200
    saved = load_settings()
    assert (saved.agy_path, saved.user_tools_dir) == ("C:/agy/agy.exe", "D:/my tools")
    host = client.get("/api/settings").json()["host"]
    assert (host["agy_path"], host["user_tools_dir"]) == ("C:/agy/agy.exe", "D:/my tools")
    assert client.put("/api/settings/host", json={"agy_path": None, "user_tools_dir": None}).status_code == 200
    assert (load_settings().agy_path, load_settings().user_tools_dir) == (None, None)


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


@pytest.mark.parametrize("name", [".", "..", "..."])
def test_dots_only_runner_name_rejected(client, name):
    response = client.put("/api/settings/runners", json=[{**RUNNER, "name": name}])
    assert (response.status_code, response.json()) == (422, {"detail": "runner name cannot be only dots"})
    assert load_settings().runners == []


def test_name_with_dots_and_letters_is_fine(client):
    assert client.put("/api/settings/runners", json=[{**RUNNER, "name": "gpt.5"}]).status_code == 200
    assert load_settings().runners[0].name == "gpt.5"


def test_key_route_never_echoes_the_key(client, caplog):
    sentinel = "sk-SENTINEL-123"  # fake test data, never a real key
    caplog.set_level(logging.DEBUG)
    client.put("/api/settings/runners", json=[RUNNER, {"name": "agy", "type": "agy", "model": "gemini"}])
    stored = client.put("/api/settings/runners/local/key", json={"key": sentinel})
    unknown = client.put("/api/settings/runners/missing/key", json={"key": sentinel})
    agy = client.put("/api/settings/runners/agy/key", json={"key": sentinel})
    assert (stored.status_code, stored.content) == (204, b"")
    assert (unknown.status_code, agy.status_code) == (404, 422)
    assert all(sentinel not in r.text for r in (stored, unknown, agy))
    assert all(sentinel not in record.getMessage() for record in caplog.records)


def test_no_endpoint_returns_key(client, project_slug):  # spec 11: no endpoint ever returns an API key
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "sk-zzz"})
    for path in ["/api/settings", "/api/projects", f"/api/projects/{project_slug}", "/api/session"]:
        assert "sk-zzz" not in client.get(path).text
    for r in [client.put("/api/settings/runners", json=[RUNNER]), client.put("/api/settings/host", json={"port": 8765})]:
        assert "sk-zzz" not in r.text
    assert "sk-zzz" not in json.dumps(client.get("/api/settings").json())


def test_lan_switch_is_host_only(client, lan_client):
    r = lan_client.put("/api/settings/lan-host-actions", json={"enabled": True}, headers={"host": "127.0.0.1:8765"})
    assert r.status_code == 403 and r.json() == {"detail": "host only"}
    assert load_settings().lan_host_actions is False


def test_lan_switch_saves_and_applies_at_once(app, client):
    r = client.put("/api/settings/lan-host-actions", json={"enabled": True})
    assert r.status_code == 200 and r.json()["lan_host_actions"] is True
    assert load_settings().lan_host_actions is True and app.state.settings.lan_host_actions is True
    assert client.get("/api/settings").json()["host"]["lan_host_actions"] is True


def test_old_settings_file_loads_with_switch_off():
    path = config_dir() / SETTINGS_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"access_token": "t"}
    data.pop("lan_host_actions", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_settings().lan_host_actions is False


def test_runners_save_and_token_regenerate_keep_the_switch(app, client):
    client.put("/api/settings/lan-host-actions", json={"enabled": True})
    assert client.put("/api/settings/runners", json=[]).status_code == 200
    assert client.post("/api/settings/token/regenerate").status_code == 200
    assert app.state.settings.lan_host_actions is True and load_settings().lan_host_actions is True


ASSISTANT_DEFAULTS = {
    "runner": None, "default_mode": "approval", "max_tool_calls": 10,
    "groups": {"run_control": True, "setup_names": True, "line_repair": True,
               "line_edit": True, "try_prompt": True, "spot_check": True},
}


def test_assistant_defaults(client):
    assert client.get("/api/settings/assistant").json() == {**ASSISTANT_DEFAULTS, "runner_ok": False}
    assert "assistant" not in client.get("/api/settings").json()


def test_put_assistant_saves_and_applies_live(client, app):
    client.put("/api/settings/runners", json=[RUNNER])
    body = {**ASSISTANT_DEFAULTS, "runner": "local", "default_mode": "yolo", "max_tool_calls": 5,
            "groups": {**ASSISTANT_DEFAULTS["groups"], "line_edit": False}}
    response = client.put("/api/settings/assistant", json=body)
    assert response.status_code == 200
    assert response.json() == {**body, "runner_ok": True}
    assert load_settings().assistant.model_dump() == body
    assert app.state.settings.assistant.model_dump() == body
    assert client.get("/api/settings/assistant").json() == response.json()


def test_put_assistant_unknown_runner_422(client):
    response = client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "runner": "missing"})
    assert response.status_code == 422 and response.json()["detail"] == "unknown runner"
    assert load_settings().assistant.runner is None


def test_put_assistant_batch_runner_422(client):
    batch = {**RUNNER, "base_url": "https://openrouter.ai/api/v1", "batch": True}
    assert client.put("/api/settings/runners", json=[batch]).status_code == 200
    response = client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "runner": "local"})
    assert response.status_code == 422 and response.json()["detail"] == "a batch runner cannot be the assistant"


def test_put_assistant_accepts_agy_runner(client):
    assert client.put("/api/settings/runners", json=[{"name": "agy", "type": "agy", "model": "m"}]).status_code == 200
    response = client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "runner": "agy"})
    assert response.status_code == 200 and response.json()["runner_ok"] is True


@pytest.mark.parametrize("count,status", [(0, 422), (31, 422), (1, 200), (30, 200)])
def test_put_assistant_tool_calls_bounds(client, count, status):
    assert client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "max_tool_calls": count}).status_code == status


def test_put_assistant_null_runner_turns_it_off(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "runner": "local"})
    response = client.put("/api/settings/assistant", json=ASSISTANT_DEFAULTS)
    assert response.json() == {**ASSISTANT_DEFAULTS, "runner_ok": False}
    assert load_settings().assistant.runner is None


def test_lan_session_may_change_assistant_settings(lan_client):
    assert lan_client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "default_mode": "yolo"}).status_code == 200
    assert lan_client.get("/api/settings/assistant").json()["default_mode"] == "yolo"


def test_runner_save_keeps_assistant_block(client, app):
    client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "default_mode": "yolo"})
    assert client.put("/api/settings/runners", json=[RUNNER]).status_code == 200
    assert load_settings().assistant.default_mode == app.state.settings.assistant.default_mode == "yolo"


def test_runner_ok_false_after_the_runner_is_removed(client):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "runner": "local"})
    client.put("/api/settings/runners", json=[])
    assert client.get("/api/settings/assistant").json()["runner_ok"] is False
    assert client.get("/api/settings/assistant").json()["runner"] == "local"


def test_assistant_response_has_no_key_or_token(client, app):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/runners/local/key", json={"key": "dummy-secret"})
    response = client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "runner": "local"})
    for text in (response.text, client.get("/api/settings/assistant").text):
        assert "dummy-secret" not in text and app.state.settings.access_token not in text
        assert "key" not in text and "token" not in text


def test_assistant_groups_reject_unknown_fields(client):
    body = {**ASSISTANT_DEFAULTS, "groups": {**ASSISTANT_DEFAULTS["groups"], "read": False}}
    assert client.put("/api/settings/assistant", json=body).status_code == 422


def test_assistant_invalid_mode_rejected(client):
    assert client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "default_mode": "other"}).status_code == 422


@pytest.mark.parametrize("replacement", [
    {**RUNNER, "base_url": "https://openrouter.ai/api/v1", "batch": True},
])
def test_runner_ok_false_when_selected_runner_becomes_unsupported(client, replacement):
    client.put("/api/settings/runners", json=[RUNNER])
    client.put("/api/settings/assistant", json={**ASSISTANT_DEFAULTS, "runner": "local"})
    assert client.put("/api/settings/runners", json=[replacement]).status_code == 200
    assert client.get("/api/settings/assistant").json()["runner_ok"] is False


def test_put_runners_refuses_chunk_size_101(client):
    assert client.put("/api/settings/runners", json=[RUNNER]).status_code == 200
    assert client.put("/api/settings/runners", json=[{**RUNNER, "chunk_size": 101}]).status_code == 422
    assert load_settings().runners[0].chunk_size == 30


def test_put_runners_rename_keeps_chunk_size(client):
    assert client.put("/api/settings/runners", json=[{**RUNNER, "chunk_size": 8}]).status_code == 200
    assert client.put("/api/settings/runners", json=[{
        **RUNNER, "name": "renamed", "previous_name": "local", "chunk_size": 8,
    }]).status_code == 200
    assert client.get("/api/settings").json()["runners"][0]["chunk_size"] == 8


@pytest.mark.parametrize("bad", [True, False])
def test_put_runners_refuses_boolean_chunk_size(client, bad):
    assert client.put("/api/settings/runners", json=[RUNNER]).status_code == 200
    assert client.put("/api/settings/runners", json=[{**RUNNER, "chunk_size": bad}]).status_code == 422
    assert load_settings().runners[0].chunk_size == 30


def test_put_runners_preserves_or_updates_chunk_size(client):
    client.put("/api/settings/runners", json=[{**RUNNER, "chunk_size": 10}])
    body = client.get("/api/settings").json()
    assert body["runners"][0]["chunk_size"] == 10
    # Omitting chunk_size preserves existing 10
    client.put("/api/settings/runners", json=[RUNNER])
    body = client.get("/api/settings").json()
    assert body["runners"][0]["chunk_size"] == 10


def test_base_style_guide_defaults_to_the_shipped_text(client):
    from app.translation.prepare_style import BASE_STYLE_GUIDE

    body = client.get("/api/settings/base-style-guide").json()
    assert body == {"text": BASE_STYLE_GUIDE, "default_text": BASE_STYLE_GUIDE, "is_default": True}


def test_put_base_style_guide_saves_and_applies_live(client, app):
    response = client.put("/api/settings/base-style-guide", json={"text": "Context: <x>\nMine."})
    assert response.status_code == 200
    assert response.json()["text"] == "Context: <x>\nMine." and response.json()["is_default"] is False
    assert load_settings().base_style_guide == "Context: <x>\nMine."
    assert app.state.settings.base_style_guide == "Context: <x>\nMine."
    assert client.get("/api/settings/base-style-guide").json() == response.json()


def test_base_style_guide_null_or_default_text_restores_the_default(client):
    from app.translation.prepare_style import BASE_STYLE_GUIDE

    client.put("/api/settings/base-style-guide", json={"text": "Mine."})
    assert client.put("/api/settings/base-style-guide", json={"text": None}).json()["is_default"] is True
    assert load_settings().base_style_guide is None
    client.put("/api/settings/base-style-guide", json={"text": "Mine."})
    assert client.put("/api/settings/base-style-guide", json={"text": BASE_STYLE_GUIDE}).json()["is_default"] is True
    assert load_settings().base_style_guide is None


def test_the_shipped_base_style_guide_fits_its_save_limit(client):
    from app.translation.prepare_style import BASE_GUIDE_CUT, BASE_STYLE_GUIDE

    assert len(BASE_STYLE_GUIDE) <= BASE_GUIDE_CUT
    assert client.put("/api/settings/base-style-guide", json={"text": BASE_STYLE_GUIDE}).status_code == 200


def test_the_shipped_base_style_guide_renders_sensei_by_who_the_person_is():
    from app.translation.prepare_style import BASE_STYLE_GUIDE

    assert '("my senior", "the teacher", "the doctor"); if unclear, "Sensei".' in BASE_STYLE_GUIDE
    assert 'translate naturally ("my senior", "the teacher")' not in BASE_STYLE_GUIDE


def test_base_style_guide_empty_or_too_long_is_422(client):
    from app.translation.prepare_style import BASE_GUIDE_CUT

    assert client.put("/api/settings/base-style-guide", json={"text": "  \n "}).status_code == 422
    assert client.put("/api/settings/base-style-guide", json={"text": "x" * (BASE_GUIDE_CUT + 1)}).status_code == 422
    assert client.put("/api/settings/base-style-guide", json={"text": "x" * BASE_GUIDE_CUT}).status_code == 200
    assert load_settings().base_style_guide == "x" * BASE_GUIDE_CUT


def test_base_style_guide_text_resolver():
    from app.core.config import Settings
    from app.translation.prepare_style import BASE_STYLE_GUIDE, base_style_guide_text

    assert base_style_guide_text(Settings()) == BASE_STYLE_GUIDE
    assert base_style_guide_text(Settings(base_style_guide="Mine.")) == "Mine."


@pytest.mark.parametrize("runner", [{**AGY, "structured_output": True}, {**RUNNER, "json_mode": False, "structured_output": True}])
def test_structured_output_needs_api_and_json_mode(client, runner):
    response = client.put("/api/settings/runners", json=[runner])
    assert response.status_code == 422
    assert response.json()["detail"] == "structured output needs an API runner with JSON mode on"
    assert load_settings().runners == []


def test_structured_output_saves_on_an_api_runner(client):
    assert client.put("/api/settings/runners", json=[{**RUNNER, "structured_output": True}]).status_code == 200
    assert load_settings().runners[0].structured_output is True


CLI_AGENT = "/api/settings/cli-custom-agent"


def test_cli_custom_agent_saves_and_applies_at_once(app, client):
    r = client.put(CLI_AGENT, json={"cli": "agy", "enabled": True})
    assert r.status_code == 200 and r.json() == {"cli_custom_agent": {"agy": True}}
    assert load_settings().cli_custom_agent == {"agy": True}
    assert app.state.settings.cli_custom_agent == {"agy": True}
    assert client.get("/api/settings").json()["cli_custom_agent"] == {"agy": True}
    assert client.put(CLI_AGENT, json={"cli": "agy", "enabled": False}).json() == {"cli_custom_agent": {"agy": False}}


def test_cli_custom_agent_is_not_host_only(lan_client):
    assert lan_client.put(CLI_AGENT, json={"cli": "agy", "enabled": True}).status_code == 200
    assert lan_client.get("/api/settings").json()["cli_custom_agent"] == {"agy": True}


def test_cli_custom_agent_refuses_an_unknown_cli(client):
    assert client.put(CLI_AGENT, json={"cli": "claude", "enabled": True}).status_code == 422
    assert load_settings().cli_custom_agent == {}


def test_other_saves_keep_the_cli_custom_agent(client):
    client.put(CLI_AGENT, json={"cli": "agy", "enabled": True})
    assert client.put("/api/settings/runners", json=[RUNNER]).status_code == 200
    assert client.put("/api/settings/lan-host-actions", json={"enabled": True}).status_code == 200
    assert client.put("/api/settings/assistant", json=ASSISTANT_DEFAULTS).status_code == 200
    assert load_settings().cli_custom_agent == {"agy": True}


def test_settings_read_shows_cli_default_when_unset(client):
    assert client.get("/api/settings").json()["cli_custom_agent"] == {}


CLI_GUARD = "/api/settings/cli-content-guard"


def test_cli_content_guard_saves_and_returns_values(app, client):
    r = client.put(CLI_GUARD, json={"cli": "codex", "enabled": True})
    assert r.status_code == 200 and r.json() == {"cli_content_guard": {"codex": True}}
    assert load_settings().cli_content_guard == {"codex": True}
    assert app.state.settings.cli_content_guard == {"codex": True}
    assert client.get("/api/settings").json()["cli_content_guard"] == {"codex": True}


def test_cli_content_guard_from_lan_session_is_allowed(lan_client):
    assert lan_client.put(CLI_GUARD, json={"cli": "agy", "enabled": True}).status_code == 200


def test_cli_content_guard_refuses_unknown_cli(client):
    assert client.put(CLI_GUARD, json={"cli": "gemini", "enabled": True}).status_code == 422
    assert load_settings().cli_content_guard == {}


CODEX = {"name": "cx", "type": "codex", "model": "gpt-6-luna"}


def test_put_key_refuses_codex_runner(client):
    client.put("/api/settings/runners", json=[CODEX])
    r = client.put("/api/settings/runners/cx/key", json={"key": "k"})
    assert (r.status_code, r.json()) == (422, {"detail": "a codex runner has no key"})


def test_host_saves_and_clears_codex_path(client):
    assert client.put("/api/settings/host", json={"codex_path": "C:/codex/codex.exe"}).status_code == 200
    assert load_settings().codex_path == "C:/codex/codex.exe"
    assert client.get("/api/settings").json()["host"]["codex_path"] == "C:/codex/codex.exe"
    assert client.put("/api/settings/host", json={"codex_path": None}).status_code == 200
    assert load_settings().codex_path is None


@pytest.mark.parametrize("flag", [{"batch": True}, {"structured_output": True}])
def test_codex_runner_refuses_batch_and_structured_output(client, flag):
    assert client.put("/api/settings/runners", json=[{**CODEX, **flag}]).status_code == 422


def test_cli_custom_agent_takes_codex(client):
    r = client.put(CLI_AGENT, json={"cli": "codex", "enabled": True})
    assert r.status_code == 200 and r.json() == {"cli_custom_agent": {"codex": True}}


@pytest.mark.parametrize("level", ["xhigh", "max"])
@pytest.mark.parametrize("runner", [RUNNER, CODEX])
def test_api_and_codex_runners_save_extra_high_and_max_reasoning(client, runner, level):
    response = client.put("/api/settings/runners", json=[{**runner, "reasoning": level}])
    assert response.status_code == 200
    assert response.json()[0]["reasoning"] == level
