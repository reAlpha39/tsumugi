# Host actions from the LAN (L1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A host-only switch lets LAN sessions create projects, change game paths, install and uninstall the patch and start Let an agent extract; Launch, Dump by playing, host settings, the token and the switch stay host-only.

**Architecture:** A second FastAPI dependency `require_host_action` (loopback, or `settings.lan_host_actions`) replaces `require_host` on five routes. The switch is a `Settings` field written by a host-only route that also replaces `app.state.settings` at once. `GET /api/session` reports both flags; the frontend adds `HostActionsContext` next to `IsHostContext`.

**Tech Stack:** FastAPI, Pydantic, pytest; React, Vitest, Testing Library.

**Spec:** `docs/superpowers/specs/2026-10-29-lan-host-actions-design.md`

## Global Constraints

- The switch is off by default; only a loopback request may change it.
- A refused check answers 403 with detail `host only`.
- Copy, verbatim: checkbox label `Allow host actions from the LAN`; risk note under it `Anyone with the access token can then create projects, set the game exe, install files into the game folder and start an agent that may download tools, from another device.`; LAN hint `Turn on Allow host actions from the LAN in Settings › Host and access on that machine to use it here.`; `Dump by playing works only on the machine that runs the server.`; `Launch works only on the machine that runs the server.`
- UI rules (AGENTS.md): no all-caps labels, no icons added, IBM Plex Sans, existing `fieldLabel`/button classes.
- Commits: `<type>: <description>`. Tests first.

## Review Focus

1. A `settings.json` written before L1 (no `lan_host_actions` key) loads with the switch off. Test in Task 1.
2. A runners save or a token regenerate after the switch was turned on keeps it on, live and saved (both do `model_copy` of `app.state.settings` or `save_changes`). Test in Task 1.
3. Turning the switch off refuses the next LAN request at once, with no restart. Test in Task 2.
4. A LAN client that sends `Host: 127.0.0.1` is still not the host (the check reads the client address, not the header). Test in Task 1 on the switch route.
5. A dump started at the host shows Finish dump disabled on a LAN device even with the switch on. Test in Task 4.

---

### Task 1: The switch, the new check and the session flags (backend)

**Files:**
- Modify: `backend/app/core/config.py` (`Settings`)
- Modify: `backend/app/core/security.py`
- Modify: `backend/app/api/session.py` (`whoami`)
- Modify: `backend/app/api/settings.py` (`_host_view`, new route)
- Test: `backend/tests/core/test_security.py`, `backend/tests/api/test_settings_api.py`

**Interfaces:**
- Produces: `Settings.lan_host_actions: bool = False`; `require_host_action(request: Request) -> None` in `app.core.security` (raises `HTTPException(403, "host only")` unless `is_host(request)` or `request.app.state.settings.lan_host_actions`); `GET /api/session` returns `{"is_host": bool, "host_actions": bool}`; `PUT /api/settings/lan-host-actions` body `{"enabled": bool}` returns `_host_view` of the saved settings; `_host_view` gains `"lan_host_actions"`.

- [ ] **Step 1: Write the failing tests**

In `test_security.py`, change the session assertion in `test_token_exchange_sets_strict_httponly_cookie` to `{"is_host": False, "host_actions": False}` and add:

```python
def test_session_reports_host_actions(client, lan_client):
    assert client.get("/api/session").json() == {"is_host": True, "host_actions": True}
    assert lan_client.get("/api/session").json() == {"is_host": False, "host_actions": False}
    assert client.put("/api/settings/lan-host-actions", json={"enabled": True}).status_code == 200
    assert lan_client.get("/api/session").json() == {"is_host": False, "host_actions": True}
```

In `test_settings_api.py` add:

```python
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
```

(Import `json`, `config_dir`, `SETTINGS_FILE` from `app.core.config` as the file needs.)

- [ ] **Step 2: Run them, expect failures**

Run: `cd backend && .venv/bin/python -m pytest tests/core/test_security.py tests/api/test_settings_api.py -q`
Expected: the new tests FAIL (404 on the route, missing field, missing `host_actions`).

- [ ] **Step 3: Implement**

Add the field, `require_host_action`, the `host_actions` key in `whoami`, the `lan_host_actions` key in `_host_view`, and the route: `PUT /lan-host-actions` behind `Depends(require_host)`, body model `LanSwitchBody(enabled: bool)`; under `settings_lock`, `saved = save_changes(lan_host_actions=body.enabled)`, set `app.state.settings = app.state.settings.model_copy(update={"lan_host_actions": body.enabled})`, return `_host_view(saved)`. Update the module docstring of `settings.py` to say this one host setting applies at once.

- [ ] **Step 4: Run the backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add backend/app/core/config.py backend/app/core/security.py backend/app/api/session.py backend/app/api/settings.py backend/tests
git commit -m "feat: add the host-only switch that allows host actions from the LAN"
```

### Task 2: Move five routes to the new check (backend)

**Files:**
- Modify: `backend/app/api/projects.py` (`create`, `update_game`), `backend/app/api/patch.py` (`install`, `uninstall`), `backend/app/api/extract.py` (`start`)
- Test: `backend/tests/core/test_security.py`

**Interfaces:**
- Consumes: `require_host_action` and the switch route from Task 1.

- [ ] **Step 1: Write the failing test**

One table-driven test in `test_security.py` that walks the app's routes (as `test_every_api_route_requires_session` does) and checks each route's dependency, so a route added later is caught too:

```python
HOST_ONLY = {
    ("POST", "/api/projects/{slug}/launch"), ("POST", "/api/projects/{slug}/dump/start"),
    ("POST", "/api/projects/{slug}/dump/finish"), ("PUT", "/api/settings/host"),
    ("POST", "/api/settings/token/regenerate"), ("PUT", "/api/settings/lan-host-actions"),
}
HOST_ACTION = {
    ("POST", "/api/projects"), ("PATCH", "/api/projects/{slug}/game"),
    ("POST", "/api/projects/{slug}/patch/install"), ("POST", "/api/projects/{slug}/patch/uninstall"),
    ("POST", "/api/projects/{slug}/extract"),
}

def test_host_checks_per_route(app):
    found = {}
    for route in iter_route_contexts(app.routes):
        if isinstance(route.original_route, APIRoute):
            calls = {d.call for d in route.dependant.dependencies}  # adjust to how the route context exposes dependencies
            for method in route.methods:
                if require_host in calls: found[(method, route.path)] = "host"
                elif require_host_action in calls: found[(method, route.path)] = "action"
    assert {k for k, v in found.items() if v == "host"} == HOST_ONLY
    assert {k for k, v in found.items() if v == "action"} == HOST_ACTION
```

And a behaviour test with the real game fixtures, in `backend/tests/api/test_patch_api.py` next to `test_build_install_uninstall_and_lan_restrictions`:

```python
def test_lan_install_follows_the_switch(client, lan_client, project_slug, sample_game, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool",
                        lambda s, n, a, cwd=None: Path(a[0]).with_suffix(".xp3").write_bytes(b"XP3"))
    url = f"/api/projects/{project_slug}"
    assert lan_client.post(f"{url}/patch/build").status_code == 200
    client.put("/api/settings/lan-host-actions", json={"enabled": True})
    assert lan_client.post(f"{url}/patch/install").json()["name"] == "patch.xp3"
    assert lan_client.post(f"{url}/launch").status_code == 403
    assert lan_client.post(f"{url}/dump/start").status_code == 403
    assert lan_client.post(f"{url}/patch/uninstall").status_code == 204
    client.put("/api/settings/lan-host-actions", json={"enabled": False})
    assert lan_client.post(f"{url}/patch/install").status_code == 403  # Review Focus 3: no restart
```

- [ ] **Step 2: Run, expect failure**

Run: `cd backend && .venv/bin/python -m pytest tests/core/test_security.py tests/api/test_patch_api.py -q`
Expected: both new tests FAIL (the five routes still use `require_host`).

- [ ] **Step 3: Implement**

Swap `Depends(require_host)` for `Depends(require_host_action)` on the five routes; fix imports; nothing else changes.

- [ ] **Step 4: Run the backend suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all pass (existing LAN 403 tests still hold with the switch off).

- [ ] **Step 5: Commit**

```bash
git add backend/app/api backend/tests
git commit -m "feat: let LAN sessions create projects, set game paths, install and extract when the switch is on"
```

### Task 3: Session, context and the switch on Host and access (frontend)

**Files:**
- Modify: `frontend/src/services/session.ts`, `frontend/src/context.ts`, `frontend/src/App.tsx`, `frontend/src/types.ts` (`HostSettings`), `frontend/src/services/api.ts`, `frontend/src/components/settings/HostAccess.tsx`
- Test: `frontend/src/components/settings/HostAccess.test.tsx`, a session test next to `session.ts` if one exists (else add `frontend/src/services/session.test.ts`)

**Interfaces:**
- Consumes: Task 1's `GET /api/session` and `PUT /api/settings/lan-host-actions`.
- Produces: `Session = { ok: true; isHost: boolean; hostActions: boolean } | { ok: false }`; `export const HostActionsContext = createContext<boolean>(false)` in `context.ts` (doc comment: true on the host, or on a LAN device when the switch is on); `App` provides it from `session.hostActions`; `putLanHostActions(enabled: boolean): Promise<HostSettings>` in `api.ts`; `HostSettings.lan_host_actions: boolean`.

- [ ] **Step 1: Write the failing tests**

- `bootstrapSession` maps `{is_host: false, host_actions: true}` to `{ok: true, isHost: false, hostActions: true}`.
- `HostAccess` shows an unchecked checkbox labelled `Allow host actions from the LAN` for `lan_host_actions: false`, with the risk note text; clicking it calls `putLanHostActions(true)` and the box shows checked after it resolves; a rejected call unchecks it again and shows the error with `role="alert"`. The checkbox saves on click, so it does not count toward the form's unsaved state (the Save button stays for the other fields).

- [ ] **Step 2: Run, expect failure**

Run: `cd frontend && npx vitest run src/components/settings/HostAccess.test.tsx src/services`
Expected: FAIL.

- [ ] **Step 3: Implement** the types, the context, the provider in `App` (nest `HostActionsContext.Provider` inside `IsHostContext.Provider`), the API call and the checkbox (above the token block; disabled while its request is out).

- [ ] **Step 4: Run frontend tests, lint and build**

Run: `cd frontend && npm test && npm run lint && npm run build`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: show the LAN host actions switch on Host and access"
```

### Task 4: Screens follow the switch (frontend)

**Files:**
- Modify: `frontend/src/components/projects/NewProjectFlow.tsx`, `frontend/src/pages/settings/GamePage.tsx` (`GameSection`, `GetScriptsSection`), `frontend/src/components/projects/ImportPanel.tsx`, `frontend/src/components/projects/GetScriptsPanel.tsx`, `frontend/src/pages/PatchPage.tsx`
- Test: `NewProjectFlow.test.tsx`, `ImportPanel.test.tsx`, `PatchPage.test.tsx`, `SettingsPage.test.tsx` (or a new `GetScriptsPanel.test.tsx`)

**Interfaces:**
- Consumes: `HostActionsContext` and `IsHostContext` from Task 3.

- [ ] **Step 1: Write the failing tests** (render with both providers; a helper `renderWith(isHost, hostActions)` per test file)

- NewProjectFlow: `(false, true)` shows the form; `(false, false)` shows today's text plus the LAN hint.
- PatchPage: `(false, true)` has Install and Uninstall enabled, Launch disabled, and the text `Launch works only on the machine that runs the server.`; `(false, false)` keeps all three disabled with today's text plus the LAN hint; `(true, true)` all enabled.
- GamePage Game section: `(false, true)` shows the three path fields and Save game.
- Get the scripts (Settings and the panel under Import after an encrypted import): `(false, true)` shows the panel with Let an agent extract enabled and Dump by playing disabled plus `Dump by playing works only on the machine that runs the server.`; with a running dump (`getDump` resolving `running: true`) Finish dump is disabled on `(false, true)` (Review Focus 5); `(false, false)` shows today's text plus the LAN hint.

- [ ] **Step 2: Run, expect failure**

Run: `cd frontend && npm test`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement**

Each gate that guards a `require_host_action` route reads `HostActionsContext`; Launch, Dump by playing and Finish dump read `IsHostContext`. In `PatchPage`, split `hostProps` into the two checks. Append the LAN hint to each LAN text shown when `hostActions` is false. Update the doc comments that say "Host only" where they now mean the switch.

- [ ] **Step 4: Run frontend tests, lint, build and e2e**

Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add frontend/src
git commit -m "feat: enable host actions on LAN screens when the switch is on"
```

### After the tasks

Final whole-branch review (sonnet), then the field check in spec section 5.3 from a LAN device against the owner's Windows server (the owner restarts it after the pull). Then merge to `main`, add L1 to the master plan as done, and update AGENTS.md (Where the plan stands, test counts, and the "Install, Uninstall, Launch, dump and extract are host-only" line in Field-check access).
