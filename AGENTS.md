# Tsumugi: agent instructions

Read this first when you resume work: what the project is, the owner's rules, how to run and test it, and what is still open. It is a short map and must stay under 32 KiB, because Codex stops reading there. History and detail live in `docs/`:

| File | What it holds |
|---|---|
| `docs/status-log.md` | One entry per finished part: what, why, tests, field check. Search it, do not read it whole. |
| `docs/architecture.md` | How each layer works. Read the paragraph for the area you touch. |
| `docs/known-limits.md` | Limits that were ruled, not fixed. Read the section for the area you touch before changing it. |
| `docs/handoff-detail.md` | Older part history, behaviour detail, project state. |
| `docs/records/` | Dated experiment protocols, results and field-check reports; put new ones here. Do not edit an old one: hashes were taken of the protocols. An older `docs/<date>-...` path, wherever you find it, means this folder. |
| `docs/superpowers/plans/2026-10-23-master-plan.md` | Order, dependencies and done-when of the parts. |
| `docs/superpowers/specs/`, `plans/` | One short spec and plan per part. The v1 spec is `2026-10-21-game-translator-design.md` (section 10 has the re-cut table). |

## What this is

Tsumugi (named 2026-10-26; the GitHub repo is `reAlpha39/tsumugi`; the local folders are still `game-translator`, and the OS keyring service stays `GameTranslator`, because a new name would lose the saved API keys) is a local tool that translates Japanese visual novels (Kirikiri, BGI/Ethornell, Yu-ris, Artemis, SiglusEngine, AdvHD, Hibiki, CatSystem2, NScripter2 and TyranoScript engines) into English and ships the result as a drop-in game patch. It is agent-centric: agents draft, review, check and fix lines; the owner only handles the Triage exceptions, approves setup once, spot-checks a sample, and play-tests. Clean lines auto-accept and ship without per-line approval.

- Backend: Python 3.12+ (FastAPI, SQLAlchemy, SQLite) in `backend/`. Frontend: React, Vite, Tailwind, Lucide in `frontend/`. Bundled Windows tools in `tools/` (see `tools/README.md`).
- Windows only. The server binds to the LAN behind an access token. The first test game is D.C.5 (protected Kirikiri Z with `.scn` scenes), project `dc5`.
- The GitHub repo is public. Commit nothing private.
- **Runners** are of type `api`, `agy` or `codex`. agy no longer serves Gemini 3.8 Flash: use `gemini-4-hydrogen-medium` for agy work (owner, 2026-12-01). Notes from before 2026-11-24 use older runner names.
- **Runner map of every project (owner, 2026-12-01):** Draft, Review, Fluency and Auto-fix `gemini-4-hydrogen-medium`; Escalate and Judge `gemini-4-neon-medium`; Reference `gemini-4-neon-high`; Fallback `vertex-deepseek-4.1-flash`. Some projects have changed since (`one-night-after` and `dc5t4lm` run on Codex), so read the project's settings. agy refuses `gemini-4-neon-medium` since at least 2026-12-30 ("invalid model selection"): a Reference run or Judge set to it goes to the fallback, and Escalate has none.

## Owner's standing rules

- **Agent-centric.** When a choice is ambiguous, prefer the option that cuts per-line human work and keeps the agent's reasoning visible. Do not bring per-line approval back as the main path. Every AI action records a short "why" note. The Run screen centres on a live agent log with Decisions/Verbose and Pause/Stop.
- **UI must not look AI-generated.** No gradients or shadows; no emoji, robot or sparkle icons; no all-caps labels. IBM Plex Sans everywhere; monospace only in tag chips, the in-game message window and the revision ids in History. Since the owner's UI redesign (2026-10-25, "Paper Soft") rounded flat cards are allowed (10px radius, 1px rule, no shadow), controls are 6px, status chips are pills, and the app has a Light and Dark theme. This rule wins over any general design rule loaded from outside this repo, such as one asking for shadows, depth or layering.
- **Fluency must stay natural but keep cultural terms** (honorifics and the like).
- **Own `.ks` and `.scn` readers in Python.** The same goes for BGI, AdvHD, Yu-ris and Artemis; VNTextPatch is gone from the app and the repo.
- **Ask before pushing.** Merges to `main` have been local; the owner has pushed themselves.
- **Never store the access token or API keys** (not in memory, files, logs or commits). Ask for the token again each session.
- The repo is `reAlpha39/tsumugi` on GitHub (renamed from `game-translator`), branch `main`. The stale `design/game-translator` branch is fully merged and safe to delete.
- **Never Install from `dc5fl-test` or `one-night-after-orig`.** Each shares its game folder with the project it was copied from, where the owner's patch is installed. Use `hpywkd` for an install test.

## How each part is run

1. Short spec in `docs/superpowers/specs/` that only states what the part decides or changes against the v1 spec.
2. Plan in `docs/superpowers/plans/`. A part over about 8 tasks is split first.
3. Run the plan subagent-driven (the `superpowers:subagent-driven-development` skill): implementer, task reviewer, fix rounds, then a final whole-branch review.
4. D.C.5 field check when the part changes what a run does or what a screen shows.
5. Merge to `main`, then record the part as "Keeping this file true" says.

**Which model subagents run on depends on the work: ask the owner before starting any (owner, 2026-12-26).** This replaces the Sonnet-only (2026-10-23) and Sol-only (2026-11-09) rules. One answer covers the part it was given for, not the next one. Give assessors fresh isolated contexts and precise briefs; keep model/condition identities and earlier labels hidden during translation scoring.

## Run and test

Dev setup in a fresh checkout or worktree:

```
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt   # Windows: backend\.venv\Scripts\
cd frontend && npm ci
```

```
cd backend && .venv/bin/python -m pytest -n auto  # all backend tests, about 3 minutes (7 without -n auto); see known-limits for the two timing-sensitive tests
cd frontend && npm test                           # vitest
cd frontend && npm run build                      # tsc -b + vite build
cd frontend && npm run lint                       # oxlint
cd frontend && npm run e2e                        # Playwright smoke (builds first)
python backend/main.py --no-browser               # start the server; prints local and LAN URLs with the token
```

The owner starts the real server on Windows with `start.bat` from the desktop session, because it launches the game. A server started over ssh cannot show the game. After a `git pull` on Windows the server needs a restart. Settings and projects lie in one data folder: `GT_CONFIG_DIR`, else `data` beside `Tsumugi.exe` (release), else `%LOCALAPPDATA%\Tsumugi` (checkout); `GT_WORKSPACE` moves only the projects.

Single tests:

```
cd backend && .venv/bin/python -m pytest tests/test_qc.py                  # one file
cd backend && .venv/bin/python -m pytest tests/translation -k escalate     # by keyword
cd frontend && npx vitest run src/pages/RunPage.test.tsx                   # one vitest file
cd frontend && npx vitest run -t "falls back to All"                       # by test name
cd frontend && npm run build && npx playwright test e2e/layout.spec.ts     # one e2e spec
```

`npm run dev` serves the frontend on Vite and proxies `/api` to the backend on `127.0.0.1:8765`. e2e starts its own backend (seeded by `e2e/seed.py`, config in the OS temp dir under `gt-e2e`, token `e2e-token`) and a fake OpenAI server (`e2e/fake_openai.py`, port 8799); see `playwright.config.ts`. Backend tests also read the repo-root `local.env` (git-ignored, `KEY=value`; copy `local.env.example`, which lists the keys; `HIBIKI_REAL_GAME` runs the hibiki tests against an installed game) — see `tools/README.md`, "Machine-local paths". Backend tests get an isolated `GT_CONFIG_DIR`, `GT_WORKSPACE` and an in-memory keyring from `tests/conftest.py`; fakes for the Windows tools (`fake_cxdec.py`, `fake_garbro.py`, `fake_xp3brute.py`) let them run on macOS and Linux.

**Last test counts** (macOS, 2027-01-01): backend 10,650 passed, 9 failed (all Siglus, below), 17 skipped; frontend 3,458 passed; lint with three existing `set-state-in-effect` warnings in `GetScriptsPanel.tsx`; e2e 342 passed; a test that changes the project's own answer (Characters page, VNDB popup) sometimes fails in its request mock ("Response has been disposed", "Test ended").

- **Known failures on macOS, all Siglus:** five extract-job tests that need `siglus-ssu` (three in `tests/api/test_siglus_extract_job_api.py`, two in `tests/engines/siglus/test_extract_job.py`) and the four `...differently_spelled_record` cases in `tests/engines/siglus/test_install.py`.
- **Flakes under `-n auto`, run them alone before blaming a change:** `test_post_routes_honour_after`, `test_a_crash_ends_a_worker_waiting_out_a_pause`, `test_open_outside_the_server_leaves_jobs_and_live_processes_alone`, `test_a_worker_parked_on_the_fallback_gate_makes_no_call_after_stop`, `test_two_files_meeting_the_quota_open_one_hit_wait_and_resend_unchanged`, `test_stop_during_msg_tool`, `test_processes_opening_one_fresh_database_all_succeed`, `test_a_stop_ends_an_open_job_stream`, `test_message_out_has_label_for_tool_and_card_rows`, and teardown errors all through `test_route_agy_session.py` when `test_codex_usage.py` ran on the same worker; in the frontend, the `NeedsYou.test.tsx` case under "Known limits", "a BGI extraction that fails" in `NewProjectFlow.test.tsx` and "a long log shows the newest rows" in `EventList.test.tsx` on a busy machine and "the router forgets ?token=" in `App.test.tsx` (1 of 20 runs on its own, 2026-12-26).

## Code conventions that matter here

- Tests first (RED, GREEN, refactor). Each new rule or branch gets a passing and a failing test.
- Immutable updates, small files, errors handled explicitly. Commit messages: `<type>: <description>` (feat, fix, refactor, docs, test, chore, perf, ci).
- A runner must never overwrite a line a human reviewed or approved. Re-extracting scripts must never lose translations. Export changes encoding and speaker names only for translated lines.
- Every subprocess gets an argument list, never a shell. Prompts to `agy` go inline (asking it to read a file stalled it and returned an empty response); an empty response is a failure.

## Rules for translation experiments

- **Only the owner's blind read decides English quality.** Codex, Claude and Gemini judges do not match the owner's taste. Give whole scenes, not snippets, and never tell the owner which traits mark which version before the read.
- **For meaning errors**, use two assessors and an adjudicator, and give them the whole scene; a five-line window misreads who "he" is.
- Re-review undoes a Fluency rewrite only for a material error against the Japanese, not for tone, filler or a lost hedge (owner, 2026-12-04). Judge restores by that rule.
- Freeze the bars before the run, work on copies of the databases, and leave h-scene files out of the draw (`daunyasan` `*h.ks`).
- **Closed, do not reopen without the owner:** English readability variants (reopen only for a clearly stronger model at Flash-class cost), another model for Fluency, a memory or story-order feature for Draft.
- The Mac's agy account has been disabled since 2026-12-15, so agy experiments cannot run there.

## Architecture

`docs/architecture.md` has the detail. The map:

- **Storage:** settings in `settings.json` in the data folder, which holds no full path to itself, API keys in the OS keyring only, one SQLite `project.db` per project. `app/db/session.py` `open_db` adds missing columns and indexes and upgrades untouched prompt templates; there is no migration tool.
- **Server:** `backend/main.py` runs `app/main_app.py`; every router but `session` needs the session cookie, host-only routes use `require_host` in `app/core/security.py`.
- **Engines:** `app/engines/<engine>/`, one `EngineAdapter` each (`base.py`), registered in `engines/__init__.py`, AdvHD last because its detection is the loosest. `importer.py` matches re-extracted lines so translations survive; `patching.py` builds, installs and uninstalls.
- **Jobs:** daemon threads recorded as `Job` and `JobEvent` rows, followed over Server-Sent Events. Pause and Stop are status writes that workers poll; `app/core/proc.py` tracks and kills child processes.
- **Pipeline:** `app/translation/pipeline.py` `run_pipeline`; one builder and one save function per stage, `route_stage.py` for Route review; `ladder.py` for failures, `quota.py` for quota hits, `app/qc/` decides what can be accepted. Every write is a `Revision`, every model answer an `AiResponse`.
- **Runners:** `app/translation/runners.py` (API), `agy_runner.py`, `codex_runner.py` with `codex_sessions.py`.
- **Reference and assistant:** `prepare*.py` make `Proposal` rows; `app/assistant/` is the tool-calling chat.
- **Frontend:** `App.tsx` declares the routes, all HTTP goes through `services/api.ts`, pages are in `src/pages/` and load on demand (`lazyPage`, which also takes the page's address). A page never waits blank: it shows its title and what does not depend on the data, and `WaitBars` for the rest. Add every new page to `PAGES` or `SECTION_GROUPS` in `e2e/layout.spec.ts`. A notice that stays uses `NoticeBox.tsx`; the answer to a button (success, warning, error, info) is a toast (`components/common/toast.ts`). A page that holds unsaved edits renders `LeaveGuard.tsx`.

## Data model and behaviour worth knowing before you edit

UI names changed; code ids did not. When docs or code say the old name, it is the same thing:

| UI name | Old / code name | URL |
|---|---|---|
| Triage | Needs you (`needs_you`, `NeedsYouPage`) | `/p/<slug>/triage` |
| Reference | Setup / prepare (`ReferencePage`, `components/reference/`, `components/setup/`, `api/setup.py`; `SetupPage` in older docs) | `/p/<slug>/reference`; its five pages in the sidebar, once tabs: `?tab=glossary`, `characters`, `style-guide`, `audit`, `routes` |
| Pipeline | Run screen (`RunPage`, `components/run/`) | `/p/<slug>/pipeline` |
| Scripts | All lines (`AllLinesPage`) | `/p/<slug>/lines` |
| Group scripts | Suggest routes (`suggest_routes`) | `/p/<slug>/reference?tab=routes` |
| Link routes | Check reading order (slot `reading_order`, `order_check.py`, `route_order.py`) | `/p/<slug>/reference?tab=routes` |
| Read-through | Route review (`route_review`, `route_stage.py`) | a stage of the Pipeline |
| raw scripts | extracted scripts (`extracted_dir`, `GetScriptsPanel`) | |
| Extract with bundled tools | Cxdec extract (`POST /extract/cxdec`, method `cxdec`, `cxdec-work`) | |

An AdvHD project's Extract with bundled tools is its own job (`app/advhd_extract.py`, work folder `advhd-work`) behind the same route; it writes `dump/<archive stem>/<name>.ws2`, `dump/<stem>.arc` and `dump/archives.json`.

- `Character`: `name_jp` key plus aliases, `family_en`, `given_en`, `name_en` (their join, used in the prompt), `speaker_en` (name box), gender, notes, speaking style, `vndb_char_id`, `user_edited_fields`, `auto_named`. Plus `GlossaryEntry`. Speakers resolve onto `Line.character_id` (tags trimmed before comparing).
- Export speaker is `speaker_en`, else `given_en`, else `name_en`, else the original tag. Only translated lines export.
- `Project.engine` is `kirikiri`, `bgi`, `yuris`, `artemis`, `siglus`, `hibiki`, `catsystem2`, `nscripter2`, `tyranoscript` or `advhd`: `create_project` writes it from `detect()`, `update_game` from the adapter that accepted the new game folder. A folder holding both a `.xp3` and a `Scene.pck` keeps resolving as Kirikiri.
- A Siglus project stores its game's const profile in `Project.parser_config["siglus_const_profile"]` (an int, `0` to `18`), written by the extraction job; `ParserConfig` in `engines/kirikiri/ks_parser.py` declares it so every route that reads the config still works.
- An AdvHD project stores its game's script reader in `Project.parser_config["advhd_reader"]` (one of `cp932-1` to `cp932-3`, `utf16-1` to `utf16-3`), picked and written by the import and declared on `ParserConfig`; the export uses it, and a project without one must be imported again before its next Build. Beside it, `game_symbols` holds the characters of the game's own message text that the cp932 check would refuse (such as `❤`; absent when there are none): QC and Build accept those in message text.
- A BGI or Artemis import answers with `unreadable` (the scripts it could not read, including the ones the extraction job could not read; empty for Kirikiri), or fails with `needs_extraction` when `extracted_dir` holds no `.bgi` (BGI) or neither an `.ast` nor a `scenario/*.lua` (Artemis). A BGI or Artemis install records one hash per file in `Project.installed_files` (`{entry name: sha256}`), so uninstall deletes only files still ours; a key ending in `/` marks a folder the install itself made, so uninstall can remove it again without a new column. `ImportResult.unreadable` and `InstallResult.files` are the same two facts on the adapter side.
- An AdvHD import answers with `unreadable` too, each with a reason (a script `ws2.py` cannot read, a script outside an archive folder, or markup `advhd/markup.py` does not know), reads no `.ws2.json`, and fails with `needs_extraction` when `extracted_dir` holds no `.ws2`. A file's `relative_path` is `<archive stem>/<entry name>` (`Rio1/01_00.ws2`). An AdvHD install records two hashes per archive in `Project.installed_files` (`{rel: patch sha256, rel + ".tsumugi-orig": original sha256}`), `installed_patch_name` is `"advhd"` and names no path, and `installed_patch_sha256` is the sha256 of `json.dumps(files, sort_keys=True)`.
- VNDB import writes the English name group as one, is blocked by any owner edit and never writes `speaker_en`.
- `run_pipeline` (`POST /pipeline`; not `run_job` / `POST /jobs`) first names speaker tags that have no character (`speakers.name_speakers`, marked `auto_named`).
- Pipeline stages in order: draft, review, fluency, QC, auto-fix, re-review, escalate. Review, fluency and escalate each have their own runner slot with **no fallback** (Off by default); auto-fix falls back to the draft runner. With Route review on (`Project.route_review`, off by default) the lines of a route go draft, fluency, QC, auto-fix, route review: one session per route, on the Review runner of any type (good with Sol; DeepSeek found 5 of 35 known mistakes, see known-limits).
- D.C.5: scenes are `*.ks.scn` (PSB), reached by a runtime dump (`version.dll` saves opened files to `unencrypted\`). Line breaks are the two characters backslash and `n`. Box is 46 x 3 (`chars_per_line`, `lines_per_box`).
- agy: `agy -p <prompt> --model <id> --output-format json` returns an envelope with `response`; about 24K input tokens of overhead on a run's first call. Stop kills the job's agy process tree at once. Command line checked against 30,000 characters and the Windows 32,766 UTF-16 limit. Google's prompt filter can block a prompt and agy reports `SUCCESS` with 0 tokens.
- `ApiRunner` sends `User-Agent: Tsumugi/1.0`: bilibili's Index-Translate WAF refuses any User-Agent naming python. Its model answers a list, not the asked-for map; keep JSON mode off on that runner.
- History entries carry an `id` (revision id, or `a` plus the AiResponse id), shown as `#id`; a `#id` in a log message links to `/p/<slug>/lines?line=<id>`.
- **Never run a script that calls `open_db` on a live project while the server runs.** It runs the column, index and prompt-template upgrades of the script's own checkout on the live database. Only the server's own process fails leftover jobs and kills orphans (`mark_server_process`). Use the HTTP API, or stop the jobs and point `GT_CONFIG_DIR` at a temp folder.
- `ai_response.line_id` is indexed; `open_db` adds any model index an older database lacks.

More (runner key retention, line links, pruning, agent-extract log, assistant streaming): `docs/handoff-detail.md`.

## Known limits

Full list in `docs/known-limits.md`; read the section for the area you touch before changing it. The ones that bite most often:

- `NeedsYou.test.tsx` "a group that empties falls back to All, and stays there" fails about 1 in 6 full-suite runs; `test_a_crash_ends_a_worker_waiting_out_a_pause` flakes rarely. Rerun before blaming a change.
- Fluency sees each line's source but can still change meaning; keep Review on whenever Fluency is on.
- Escalate is the last stage and nothing re-checks its rewrite.
- `pipeline.py` is about 2,920 lines and the review, fluency and escalate save paths are near copies; a refactor is deferred.
- A line agy's prompt filter blocks at every step fails and is retried every run (except in Escalate, which marks it `Blocked by prompt filter`).
- BGI: the pipeline still masks `Line.source_raw` with the Kirikiri parser, so a BGI message holding `[` is skipped as unparseable or read as a phantom tag (no message in either test game has one). A cp932 build exports an em dash `—` as `―` and an accented letter as its plain letter; any other character Shift-JIS lacks is an Encoding error in QC and that line ships as Japanese, but in a speaker name it refuses the Build.
- Artemis: a slot 2 with no glossary entry stays Japanese (the server console names the line); a build has no Stop, but it runs no tool and takes seconds; the name box cuts an English name over about 11 letters; the install is loose files, so a game that ignores them would need the overlay writer the spec describes (not built). A `scenario/*.lua` game never has its speaker names written (the game draws them from image plates, so English would blank them), and although its exported body is joined back to one line, the wrapper and `BOX_OVERFLOW` still apply to a body the game itself draws unwrapped. Full list in `docs/known-limits.md`.
- The content guard is a word list and has let h-scene lines through to Codex (field check 2026-12-16).

## Field-check access (owner's Windows box)

Server on the LAN at `192.168.1.2:8765`, game at `E:\tl_project\D.C.5`, repo at `D:\Code\oss\game-translator`. The owner gives a URL with `?token=...`; opening it sets the session cookie, after which same-origin `fetch` works (`POST /api/session` needs an `Origin` header matching the host). Launch and Dump by playing are host-only: the owner clicks those. Install, Uninstall, the game paths, a new project and Let an agent extract work from the LAN only while the owner has turned on "Allow host actions from the LAN" at the host (L1); an agent must not try to turn it on from the LAN. Useful routes: `GET /api/projects/dc5/files`, `GET /api/projects/dc5/lines?file_id=N&limit=500`, `POST /api/projects/dc5/pipeline` with `{scope:{file_ids:[N]},options:{}}`, `POST /api/projects/dc5/jobs/{id}/stop`, `GET /api/projects/dc5/jobs/{id}` and `/log`, `PATCH /api/projects/dc5/lines/{id}` with `{translation:""}` to discard a translation. Settings screen: `/p/dc5/settings/game` (and `text-box`, `pipeline`, `runners`, `prompts`, `assistant`, `base-style-guide`, `access`). Glossary, characters, speaker names and the style guide are on `/p/dc5/reference` (`?tab=glossary`, `?tab=characters`, `?tab=style-guide`, `?tab=audit`, `?tab=routes`); the old Settings paths redirect there.

- SSH to the Windows box works as `realpha39@rec39` (confirmed 2026-11-09 outside the sandbox); `realpha39@192.168.1.2` is the direct-address fallback. The login shell is cmd, so run `powershell -NoProfile -EncodedCommand ...`, or `scp` a UTF-8-with-BOM `.ps1` and run it with `-File` (a Japanese path breaks through cmd, and an encoded command over about 8,000 characters is too long). PowerShell 5.1; call the toolchain's `cargo.exe` directly.

## Where things stand

- The Windows server runs `9f5421a6` (2027-01-01). No experiment is scheduled; next are the checks below.
- **Local branches not on `main`:** `feat/escalate-meaning-check` and `feat/overflow-glossary-part-c` (measured, kept unmerged), `feat/ai-studio-web-runner` (last commit 2026-11-25).
- **Parked by the owner:** F1 (tighter Fluency template), M4b (script search for agy), M2g (translation memory across projects). Later candidates: X1 part 2, the "Name these speakers" button, a restore bar in Prompt Studio.

### Open field checks

Each bold name starts an entry in `docs/status-log.md` that has the steps. All but **Overview by route** and the glossary note wordings is deployed. When one is checked, delete it here and add the result at the end of its entry.

**Play or patch a game**

- **BGI scripts in our own Python**, **BGI font size**: a heart in a real scene (`ran_a_01`, `nana_a_05`), a choice, message 73 of `prologue_01`, an old save, any scene of `3pairfd`, Uninstall.
- **Accented letters on cp932 engines**: Re-check QC on each cp932 project; line 56 of `prologue_01` in the game.
- **Yu-ris `.ybn` in our own Python**: an English name in the name box; any scene of `galpapa`.
- **Yu-ris games with a `.ypf` our reader could not open**: import one of the two Japanese games it opens, then a Build and a scene.
- **NScripter2 text checks, build and install**: every game but 絶頂病棟2, a choice, a save from before the install.
- **CatSystem2 build and install**: アマカノ+, 黒獣外伝, a line from the scene `UPDATE01` replaces.
- **TyranoScript build, install and uninstall**, **TyranoScript games with file hashes**: a second game, a choice, a game with hashes.
- **Kirikiri `.scn` in our own Python**: a save from before the new Install; a row that starts with a quote.
- **Kirikiri: the archive key from the game's own exe**: Extract with bundled tools on `dc4fd`, then a Build, an Install and a scene.
- **KrkrPatch install**: the plan's list on `dc5t4lm`, Uninstall included.
- **Kirikiri eval choices**, **Kirikiri `.ks` speaker detection**: display and branch of a choice; Detect speakers on `clayedpain` and `s-tran-c-xe`.
- **Meaningful first-person macros**: read them in the game after the first Install of `niizumalc`.
- **Patch page in two cards**: Launch (host only).
- **Artemis scenario Lua**: first check whether the engine reads a loose `scenario/*.lua`.
- **Siglus full-game import**, **SiglusEngine parts 1 and 2**: the case-renamed scenes. (Sana-chan, the trial and the full anemoi were extracted again on 2026-12-26: see the `siglus-ssu` 0.6.1 entry.)
- **X3**, **X4**, **X5**, **Project deletion**: extraction by an API agent, the tool chain, xp3-brute on `rearo`; deleting a project.
- **GARbro-Mod in place of GARbro**: a game no tool could open before; an extract agent run that uses msg-tool.
- **GARbro and msg-tool when our own reader fails**: a real game our reader cannot open and a tool can.

**Server and runners**

- **One portable data folder**: set `GT_CONFIG_DIR` first; the server's first start on this build, no job running (copies 2.4 GB); a project's Import again.
- **Run pipeline by route**: one short route, with its name in the Routes row; an accepted-line option ticked on a project with such lines; the popup on a real phone.
- **The stage list names Review and Read-through only when they have lines**: a run with every script on a route shows no Review from Draft on.
- **Read-through asks the Judge**: the next run with both on; read each `Judge allowed` log row and the new wording on Reference, Glossary.
- **Route review on API and agy runners**: on the server, one route without h-scenes, agy runner and content guard on; read the weekly limit before and after.
- **Group scripts, Link routes and a clearer route panel**: the panel on the server; its arrows and "Move" on a real phone or tablet.
- **Check reading order** (the button is now Link routes): a press on the page itself with whole routes, then on a game with a harem or epilogue route.
- **Scripts of a route are numbered and dragged**: a drag with a real mouse; a long-press drag on a phone.
- **The release zip has no `python.exe`**: a patched game started from the zip keeps running after Quit; the Windows Firewall question says Tsumugi.
- **Ctrl+C stops the server at once**: during a run with its Pipeline page open; no `agy` or `codex` process stays, and Resume continues.
- **Host settings apply on Save**: the pages in a browser and a Save on the owner's server.
- **Context line from spread samples**: the block check first, before a Reference run relies on it; set the `context` slot to `vertex-gemini-3.8-flash` (empty sends the samples to the Reference runner).
- **Review and Fluency by OpenRouter batch**, **Error details for every failure**, **Runner salvage**, **Faster box and parser saves**: the steps in each entry.
- **agy calls through a bare agent**: with Custom agent on, count blocked calls per 1,000; stop if it doubles.

**Reference**

- **Address candidates led by the word before**, **Kinship addresses and shortened names**: a Rescan of `one-night-after`.
- **Name reading checks**, **Suggestions for older flags**, **Judge suggestion on a flag**: a Rescan of a `dc5t4lm` copy with the Judge on.
- **One person under two names**: a Reference run on a `dc5fl` copy.
- **A Reference run corrects the names and terms the app chose itself**: a run on a Siglus project with split tags; the name box in the game.
- **Global Reference discovery**, **Base style guide**: a Reference run on a project with an empty guide.
- **Import from VNDB in a popup**, **Reference fit fixes**: the popup; a new character from the form and from an unnamed tag; the Scripts speaker link.
- **Wordings that only a glossary note allows**: a Rescan; read the new wordings.
- **Glossary notes layer**, **Glossary judge**: a second form on entry 46 of `dc5`, then Keep and Roll back; a judge question in a run.

**Read in the next run**

- **A line counts once in a run's Files list**: no finished script shows "1 of 2".
- **Review keeps a heroine's narration as "I"**, **Material-only restore rule**: after the first Hydrogen Review, read lines whose person changed and some kept rewrites.
- **Draft narrator sentence**: after a new project's Draft, run `pov_all.py` again. If "I" stands where "he" or "she" belongs, revert the template.
- **Certainty rule in first Review**, **Narration quotes**, **Fluency guard follows the line's Japanese**: hedged lines, quotes around narration, "Dropped ..." notes.
- **Auto-fix skips lines it already kept**, **A source with no text is kept at Draft**, **Codex quota reset**: their log lines appear.
- **The re-review check (Verify)**: a full pass, and with Custom agent on.

**Screens, Light and Dark at 896 and 1440 px**

- **Logs lists every run kind**, **Projects table header sort**, **Runner type in runner selection**, **Collapsible nav rail**, **CLI custom agent switch**, **Control refresh**, **U3**, **R2**, **Source-aware Fluency**, **Triage lists glossary lines by term** (only Re-check QC left).
- **Empty Triage and Spot-check pages, and Re-check QC in a popup**: on a real project, Cancel, then Move.
- **Include explicit scripts is a setting of Read-through**: Group scripts on a real project; a one-route run with the switch off (log names it); the notice on a phone.
- **Reference as six pages**, **The Reference group folds**: pills and "Waiting for you" in a real Reference run, audit and Link routes, each stopped once; Windows: icon sidebar (hidden scrollbar), arrow, menu; real phone: drawer, its arrow, double tap on Link routes; tablet or sideways phone: first tap on the icon only opens the menu.
- **Overview by route**: projects with and without saved routes, and a fresh one; time `GET /overview` on the server during a run.
- **The Live log stays on its newest row past 500 rows**: a live run (a replayed one passed).
- On a real phone: **Phone layout pass**, **Pipeline page on a phone** during a run, **Name popup on Characters**, **Every button answers with a toast** (is one in the way).

## Keeping this file true

This file is a short map; `backend/tests/test_agents_md.py` fails when it passes 32 KiB. When a part merges:

1. Add its entry at the top of "Where the plan stands" in `docs/status-log.md`: what it does, why, tests, what was checked. An entry is not rewritten later (a field-check result is added at its end), so leave out "not pushed" and "not deployed".
2. Here, change only the part's line under "Open field checks" (add it, or delete it once checked), the test counts, and facts that became wrong.
3. Put new limits in `docs/known-limits.md`, changes to how something works in `docs/architecture.md`, and the part's status in the master plan.

Personal notes in Claude auto memory are not visible to other agents, so anything another agent needs must be here or in `docs/`.
