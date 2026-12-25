# Host settings that apply on Save

Date: 2026-12-25. The owner asked to change host settings without a server restart, and picked option A the same day.

## What was wrong

Settings > Host and access saved all seven fields to `settings.json` only. The running server kept its old values until a restart, which ends running jobs. The server already reads its settings from memory (`app.state.settings`) on each request, so for five of the seven fields nothing stood in the way.

## Approaches

| | What applies on Save | Trade-off |
|---|---|---|
| **A** | **The five paths. Bind host and port wait for a restart.** | **Picked.** Small, and no change to how the server starts. |
| B | A, then bind host and port through a new listener | Must never lock the owner out when the new address fails, needs a Windows test, and touches `main.py`, which `feat/tray-icon` rewrites. Possible later as its own part. |
| C | A "Restart server" button | Ends running jobs. |

## The design

**Applies on Save:** Workspace root, Locale Emulator, agy path, Codex path, Extra tools folder. A job, an assistant turn or a prompt try that is already going keeps the paths it started with.

**Still waits for a restart:** Bind host and Port. "Bind host and port take effect after restart." stands under those two fields and nowhere else. After Save the page says "Saved."

**A changed workspace root** has its own rules. They run only when the value differs from the one in use, because the form sends every field on each Save:

- It must be a full path, and not a file. A folder that does not exist yet is fine: the first project makes it. Otherwise 422, "Workspace root must be the full path to a folder".
- It is refused (409) while a job is queued, running, paused or stopping, or while an assistant turn or a prompt try works, in any project. That work would go on in the old workspace, where no page can show or stop it.
- The server closes the old workspace's databases, so Windows lets the owner move or delete that folder.
- The page goes to Projects, because the open project may not be in the new workspace.
- When the database of an open project cannot be read, the change is allowed only if the old workspace folder is gone. Otherwise another project there could hold a live job.
- Stop marks of the old workspace's jobs are dropped, because job ids start again in each project's database.

**The way back** (added while building). Settings lives inside a project, so a workspace with no projects, or a typo, would leave no page to change it on. Host and access therefore also has a page of its own, `/settings/access`. Projects links to it, for the host only, when the workspace has no projects or cannot be read. The page has no question about unsaved changes.

A refused Save writes nothing, the other fields included.

The route stays host-only.
