# Host settings that apply on Save: plan

**Spec:** `docs/superpowers/specs/2026-12-25-live-host-settings-design.md`. Run natively in one session on `feat/live-host-settings`.

## Review Focus

- A Save of another field during a run must not be refused because the form also sends the unchanged workspace.
- A refused Save must leave `settings.json` and the running settings as they were.
- A workspace drive that is gone must not stop the owner from choosing another workspace.
- The unsaved-changes prompt must not appear when the page leaves for Projects after a Save.
- A later save of runners or the token must still keep a waiting bind host and port.

## Task 1: Server

**Files:** `backend/app/api/settings.py`, `backend/app/db/session.py`, `backend/app/assistant/engine.py`, `backend/app/translation/studio_try.py`, `backend/app/core/config.py` (docstring); test `backend/tests/api/test_settings_api.py`.

- [x] Tests: the five paths apply at once and the bind host and port wait; a runner save keeps the waiting pair; a changed workspace lists the new folder's projects and closes the old databases; 409 for a live job (each status), a turn and a try, with nothing saved; the same workspace saves during a live job; 422 for a relative path and for a file; an unreadable old workspace can be left.
- [x] `has_live_job() -> bool` in `db/session.py`, word for word as on `feat/tray-icon`, so that merge is trivial.
- [x] `TurnRegistry.busy() -> bool` (a turn running or stopping) and `has_active_try(slug: str | None = None)` (none: any project).
- [x] `put_host` checks a changed workspace, saves, then copies the sent path fields onto `app.state.settings`.

## Task 2: Page

**Files:** `frontend/src/components/settings/HostAccess.tsx`, `frontend/src/pages/settings/AccessPage.tsx`; tests `HostAccess.test.tsx`, `SettingsPage.test.tsx`.

- [x] Tests: the restart line stands once, under Bind host and Port; "Saved." after Save; `onWorkspaceChange` fires only when the saved workspace differs; through the real router the page lands on `/` with no unsaved prompt.
- [x] `HostAccess` takes `onWorkspaceChange?: () => void`; `AccessPage` passes `() => navigate('/')`.

## Task 2b: The way back from an empty workspace (added from the review)

**Files:** create `frontend/src/pages/HostSettingsPage.tsx`, `frontend/src/components/settings/HostAccessSection.tsx` (shared with `AccessPage`); modify `App.tsx`, `ProjectsPage.tsx`, `e2e/layout.spec.ts`, `backend/app/core/proc.py` (`drop_all_owners`).

- [x] Tests: from an empty Projects page to Host and access and back with the projects listed, without a project read; the link shows for the host only, and also when the list cannot be read; an unreadable database refuses the change while the old folder exists; a Stop mark does not reach the new workspace.

## Task 3: Docs and checks

- [x] `docs/known-limits.md` section "Host settings", the AGENTS.md entry, full backend and frontend suites, build, lint, the e2e layout checks for Host and access, a real server check of a Save.
