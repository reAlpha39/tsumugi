# Tsumugi: agent instructions

Read this first when you resume work. It is the hand-off: what the project is, where the plan stands, how to run and test it, and the rules the owner has set. Update it when a part finishes (see "Keeping this file true").

## What this is

Tsumugi (named 2026-10-26; the GitHub repo is `reAlpha39/tsumugi`; the local folders are still `game-translator`, the config dir is still `GameTranslator` and the UI title still says "Game Translator") is a local tool that translates Japanese visual novels (Kirikiri, BGI/Ethornell, Yu-ris, Artemis, SiglusEngine, AdvHD, Hibiki, CatSystem2, NScripter2 and TyranoScript engines) into English and ships the result as a drop-in game patch. It is agent-centric: agents draft, review, check and fix lines; the owner only handles the "Needs you" exceptions, approves setup once, spot-checks a sample, and play-tests. Clean lines auto-accept and ship without per-line approval.

- Backend: Python 3.12+ (FastAPI, SQLAlchemy, SQLite) in `backend/`. Frontend: React, Vite, Tailwind, Lucide in `frontend/`. Bundled Windows tools in `tools/` (Xp3Pack, KirikiriDescrambler, `version.dll`, VNTextPatch, Cxdec_Tools, GARbro console, xp3-brute, KrkrPatch).
- Windows only. The server binds to the LAN behind an access token. The test game is D.C.5 (CIRCUS, protected Kirikiri Z with `.scn` scenes), imported as project `dc5`. The BGI test games are Happy Weekend and Triple Pairing (both `BurikoCompiledScriptVer1.00`); no BGI project is listed under project state below. The Artemis test games are Aibeya 3 (`E:\OFFICELOVE\[v61200] Aibeya 3\アイベヤ3`, `pf8` archive, 51 `.ast` scripts) and, for the `scenario/*.lua` format, `リアルエロゲシチュエーション！ H×3` (`E:\OFFICELOVE\[v21894] Real Eroge Situation! Hx3\リアルエロゲシチュエーション！ H×3`, `pf6` archives, 303 `scenario/*.lua` in `root.pfs.002`); no Artemis project is listed under project state below either.
- Runners on the owner's machine (types `api`, `agy` and, from `feat/codex-runner`, `codex`): agy runners `gemini-3.8-flash-low`, `-medium` and `-high` (the `agy` agent CLI on Gemini 3.8 Flash at three reasoning levels), `gemini-4-argon-low`, `gemini-4-argon-medium`, `gemini-4-hydrogen-medium` and `agy-gpt-oss-120b`, and API runners such as `index-translate-35b-a3b`, `deepseek-4-1-1017` (OpenRouter), `vertex-gemini-3.8-flash` and `vertex-deepseek-4.1-flash`. Renamed 2026-11-24 from `agy-gemini-low`/`-medium`/`-high`, `agy-gemini-4-low` and `agy-gemini-4-medium` (older notes below use the old names); every project's stage slots were moved to the new names, and dc5fl's Auto-fix (`agy-gemini-medium-autofix`, `chunk_size` 5) became `gemini-4-hydrogen-medium`.
- **agy no longer serves Gemini 3.8 Flash (owner, 2026-12-01).** Use `gemini-4-hydrogen-medium` for agy work. The owner moved every project's agy stages to `gemini-4-hydrogen-medium` the same day.
- **Every project uses doinaka's runner map (owner, 2026-12-01).** Draft, Review, Fluency and Auto-fix `gemini-4-hydrogen-medium`; Escalate and Judge `gemini-4-neon-medium`; Reference `gemini-4-neon-high`; Fallback `vertex-deepseek-4.1-flash`. Applied to all 35 other projects through `PATCH /projects/{slug}` (an `extract` slot was kept on `rearo` and `s-tran-c-xe`); quota settings unchanged. Previous maps: `.superpowers/runner-sync/before.json` (git-ignored).

## How each part is run

1. Short spec in `docs/superpowers/specs/` that only states what the part decides or changes against the v1 spec.
2. Plan in `docs/superpowers/plans/`. A part over about 8 tasks is split first.
3. Run the plan subagent-driven (the `superpowers:subagent-driven-development` skill): implementer, task reviewer, fix rounds, then a final whole-branch review.
4. D.C.5 field check when the part changes what a run does or what a screen shows.
5. Merge to `main`, then set the part's status in the master plan and update this file.

**Owner override (2026-11-09): use native agents here on Sol; do not use Claude for this work.** This supersedes the older Sonnet-only instruction. Give assessors fresh isolated contexts and precise briefs; keep model/condition identities and earlier labels hidden during translation scoring.

## Run and test

Dev setup in a fresh checkout or worktree:

```
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt   # Windows: backend\.venv\Scripts\
cd frontend && npm ci
```

```
cd backend && .venv/bin/python -m pytest          # backend tests
cd backend && .venv/bin/python -m pytest -n auto  # backend tests in parallel (about 45s, not 3 min); see known-limits for the two timing-sensitive tests
cd frontend && npm test                           # vitest
cd frontend && npm run build                      # tsc -b + vite build
cd frontend && npm run lint                       # oxlint
cd frontend && npm run e2e                        # Playwright smoke (builds first)
python backend/main.py --no-browser               # start the server; prints local and LAN URLs with the token
```

The owner starts the real server on Windows with `start.bat` from the desktop session, because it launches the game. A server started over ssh cannot show the game. After a `git pull` on Windows the server needs a restart. Config lives in `GT_CONFIG_DIR` (default `%APPDATA%\GameTranslator`) and projects in `GT_WORKSPACE`.

Single tests:

```
cd backend && .venv/bin/python -m pytest tests/test_qc.py                  # one file
cd backend && .venv/bin/python -m pytest tests/translation -k escalate     # by keyword
cd frontend && npx vitest run src/pages/RunPage.test.tsx                   # one vitest file
cd frontend && npx vitest run -t "falls back to All"                       # by test name
cd frontend && npm run build && npx playwright test e2e/layout.spec.ts     # one e2e spec
```

`npm run dev` serves the frontend on Vite and proxies `/api` to the backend on `127.0.0.1:8765`. e2e starts its own backend (seeded by `e2e/seed.py`, config in the OS temp dir under `gt-e2e`, token `e2e-token`) and a fake OpenAI server (`e2e/fake_openai.py`, port 8799); see `playwright.config.ts`. Backend tests also read the repo-root `local.env` (git-ignored, `KEY=value`; copy `local.env.example`, which lists the keys; `HIBIKI_REAL_GAME` runs the hibiki tests against an installed game) — see `tools/README.md`, "Machine-local paths". Backend tests get an isolated `GT_CONFIG_DIR`, `GT_WORKSPACE` and an in-memory keyring from `tests/conftest.py`; fakes for the Windows tools (`fake_cxdec.py`, `fake_garbro.py`, `fake_xp3brute.py`) let them run on macOS and Linux.

## Owner's standing rules

- **Agent-centric.** When a choice is ambiguous, prefer the option that cuts per-line human work and keeps the agent's reasoning visible. Do not bring per-line approval back as the main path. Every AI action records a short "why" note. The Run screen centres on a live agent log with Decisions/Verbose and Pause/Stop.
- **UI must not look AI-generated.** No gradients or shadows; no emoji, robot or sparkle icons; no all-caps labels. IBM Plex Sans everywhere; monospace only in tag chips, the in-game message window and the revision ids in History. Since the owner's UI redesign (2026-10-25, "Paper Soft") rounded flat cards are allowed (10px radius, 1px rule, no shadow), controls are 6px, status chips are pills, and the app has a Light and Dark theme.
- **Fluency must stay natural but keep cultural terms** (honorifics and the like).
- **Own `.ks` and `.scn` readers in Python.** The same goes for BGI, AdvHD and Yu-ris. VNTextPatch handles Artemis only.
- **Ask before pushing.** Merges to `main` have been local; the owner has pushed themselves.
- **Never store the access token or API keys** (not in memory, files, logs or commits). Ask for the token again each session.
- Repo is private on GitHub (`reAlpha39/tsumugi`, renamed from `game-translator`). Branch `main`; the stale `design/game-translator` branch is fully merged and safe to delete.

## Code conventions that matter here

- Tests first (RED, GREEN, refactor). Each new rule or branch gets a passing and a failing test.
- Immutable updates, small files, errors handled explicitly. Commit messages: `<type>: <description>` (feat, fix, refactor, docs, test, chore, perf, ci).
- A runner must never overwrite a line a human reviewed or approved. Re-extracting scripts must never lose translations. Export changes encoding and speaker names only for translated lines.
- Every subprocess gets an argument list, never a shell. Prompts to `agy` go inline (asking it to read a file stalled it and returned an empty response); an empty response is a failure.
- `tools/VNTextPatch/names.xml` is rewritten by every VNTextPatch run. Do not commit that change.

## Data model and behaviour worth knowing before you edit

UI names changed; code ids did not. When docs or code say the old name, it is the same thing:

| UI name | Old / code name | URL |
|---|---|---|
| Triage | Needs you (`needs_you`, `NeedsYouPage`) | `/p/<slug>/triage` |
| Reference | Setup / prepare (`SetupPage`, `components/setup/`, `api/setup.py`) | `/p/<slug>/reference` |
| Pipeline | Run screen (`RunPage`, `components/run/`) | `/p/<slug>/pipeline` |
| Scripts | All lines (`AllLinesPage`) | `/p/<slug>/lines` |
| raw scripts | extracted scripts (`extracted_dir`, `GetScriptsPanel`) | |
| Extract with bundled tools | Cxdec extract (`POST /extract/cxdec`, method `cxdec`, `cxdec-work`) | |

An AdvHD project's Extract with bundled tools is its own job (`app/advhd_extract.py`, work folder `advhd-work`) behind the same route; it writes `dump/<archive stem>/<name>.ws2`, `dump/<stem>.arc` and `dump/archives.json`.

- `Character`: `name_jp` key plus aliases, `family_en`, `given_en`, `name_en` (their join, used in the prompt), `speaker_en` (name box), gender, notes, speaking style, `vndb_char_id`, `user_edited_fields`, `auto_named`. Plus `GlossaryEntry`. Speakers resolve onto `Line.character_id` (tags trimmed before comparing).
- Export speaker is `speaker_en`, else `given_en`, else `name_en`, else the original tag. Only translated lines export.
- `Project.engine` is `kirikiri`, `bgi`, `yuris`, `artemis`, `siglus`, `hibiki`, `catsystem2`, `nscripter2`, `tyranoscript` or `advhd`: `create_project` writes it from `detect()`, `update_game` from the adapter that accepted the new game folder. A folder holding both a `.xp3` and a `Scene.pck` keeps resolving as Kirikiri.
- A Siglus project stores its game's const profile in `Project.parser_config["siglus_const_profile"]` (an int, `0` to `10`), written by the extraction job; `ParserConfig` in `engines/kirikiri/ks_parser.py` declares it so every route that reads the config still works.
- An AdvHD project stores its game's script reader in `Project.parser_config["advhd_reader"]` (one of `cp932-1` to `cp932-3`, `utf16-1` to `utf16-3`), picked and written by the import and declared on `ParserConfig`; the export uses it, and a project without one must be imported again before its next Build.
- A BGI or Artemis import answers with `unreadable` (the scripts it could not read, including the ones the extraction job could not read; empty for Kirikiri), or fails with `needs_extraction` when `extracted_dir` holds no `.bgi` (BGI) or neither an `.ast` nor a `scenario/*.lua` (Artemis). A BGI or Artemis install records one hash per file in `Project.installed_files` (`{entry name: sha256}`), so uninstall deletes only files still ours; a key ending in `/` marks a folder the install itself made, so uninstall can remove it again without a new column. `ImportResult.unreadable` and `InstallResult.files` are the same two facts on the adapter side.
- An AdvHD import answers with `unreadable` too, each with a reason (a script `ws2.py` cannot read, a script outside an archive folder, or markup `advhd/markup.py` does not know), reads no `.ws2.json`, and fails with `needs_extraction` when `extracted_dir` holds no `.ws2`. A file's `relative_path` is `<archive stem>/<entry name>` (`Rio1/01_00.ws2`). An AdvHD install records two hashes per archive in `Project.installed_files` (`{rel: patch sha256, rel + ".tsumugi-orig": original sha256}`), `installed_patch_name` is `"advhd"` and names no path, and `installed_patch_sha256` is the sha256 of `json.dumps(files, sort_keys=True)`.
- VNDB import writes the English name group as one, is blocked by any owner edit and never writes `speaker_en`.
- `run_pipeline` (`POST /pipeline`; not `run_job` / `POST /jobs`) first names speaker tags that have no character (`speakers.name_speakers`, marked `auto_named`).
- Pipeline stages in order: draft, review, fluency, QC, auto-fix, re-review, escalate. Review, fluency and escalate each have their own runner slot with **no fallback** (Off by default); auto-fix falls back to the draft runner.
- D.C.5: scenes are `*.ks.scn` (PSB), reached by a runtime dump (`version.dll` saves opened files to `unencrypted\`). Line breaks are the two characters backslash and `n`. Box is 46 x 3 (`chars_per_line`, `lines_per_box`).
- agy: `agy -p <prompt> --model <id> --output-format json` returns an envelope with `response`; about 24K input tokens of overhead on a run's first call. Stop kills the job's agy process tree at once. Command line checked against 30,000 characters and the Windows 32,766 UTF-16 limit. Google's prompt filter can block a prompt and agy reports `SUCCESS` with 0 tokens.
- `ApiRunner` sends `User-Agent: Tsumugi/1.0`: bilibili's Index-Translate WAF refuses any User-Agent naming python. Its model answers a list, not the asked-for map; keep JSON mode off on that runner.
- History entries carry an `id` (revision id, or `a` plus the AiResponse id), shown as `#id`; a `#id` in a log message links to `/p/<slug>/lines?line=<id>`.
- **Never run a script that calls `open_db` on a live project while the server runs.** `open_db` reaps orphans (`kill_orphans` kills every child in the server's pid file under `GT_CONFIG_DIR`, so live agy calls die) and fails that project's running jobs ("server restarted"). This ended dc5t4lm job 15 on 2026-12-08. Use the HTTP API, or stop the jobs and point `GT_CONFIG_DIR` at a temp folder.
- `ai_response.line_id` is indexed; `open_db` adds any model index an older database lacks.

More (runner key retention, line links, pruning, agent-extract log, assistant streaming): `docs/handoff-detail.md`.

## Known limits

Full list in `docs/known-limits.md`; read the section for the area you touch before changing it. The ones that bite most often:

- `NeedsYou.test.tsx` "a group that empties falls back to All, and stays there" fails about 1 in 6 full-suite runs; `test_a_crash_ends_a_worker_waiting_out_a_pause` flakes rarely. Rerun before blaming a change.
- Fluency sees each line's source but can still change meaning; keep Review on whenever Fluency is on.
- Escalate is the last stage and nothing re-checks its rewrite.
- `pipeline.py` is about 1,570 lines and the review, fluency and escalate save paths are near copies; a refactor is deferred.
- A line agy's prompt filter blocks at every step fails and is retried every run (except in Escalate, which marks it `Blocked by prompt filter`).
- BGI: the pipeline still masks `Line.source_raw` with the Kirikiri parser, so a BGI message holding `[` is skipped as unparseable or read as a phantom tag (no message in either test game has one). A cp932 build exports a draft's em dash `—` as `―`; any other character Shift-JIS lacks still fails the build naming the line.
- Artemis: a slot 2 with no glossary entry stays Japanese (the server console names the line); a speaker name holding `"` or `\` refuses the build because the `.ast` escape is unmeasured; a build has no Stop (a synchronous request, its tool call untracked, so a hung build waits out the 600 s tool timeout); the install is loose files, so a game that ignores them would need the overlay writer the spec describes (not built). A `scenario/*.lua` game never has its speaker names written (the game draws them from image plates, so English would blank them), and although its exported body is joined back to one line, the wrapper and `BOX_OVERFLOW` still apply to a body the game itself draws unwrapped. Full list in `docs/known-limits.md`.

## Field-check access (owner's Windows box)

Server on the LAN at `192.168.1.2:8765`, game at `E:\tl_project\D.C.5`, repo at `D:\Code\oss\game-translator`. The owner gives a URL with `?token=...`; opening it sets the session cookie, after which same-origin `fetch` works (`POST /api/session` needs an `Origin` header matching the host). Launch and Dump by playing are host-only: the owner clicks those. Install, Uninstall, the game paths, a new project and Let an agent extract work from the LAN only while the owner has turned on "Allow host actions from the LAN" at the host (L1); an agent must not try to turn it on from the LAN. Useful routes: `GET /api/projects/dc5/files`, `GET /api/projects/dc5/lines?file_id=N&limit=500`, `POST /api/projects/dc5/pipeline` with `{scope:{file_ids:[N]},options:{}}`, `POST /api/projects/dc5/jobs/{id}/stop`, `GET /api/projects/dc5/jobs/{id}` and `/log`, `PATCH /api/projects/dc5/lines/{id}` with `{translation:""}` to discard a translation. Settings screen: `/p/dc5/settings/game` (and `text-box`, `pipeline`, `runners`, `prompts`, `assistant`, `base-style-guide`, `access`). Glossary, characters, speaker names and the style guide are on `/p/dc5/reference` (`?tab=characters`, `?tab=style-guide`, `?tab=audit`); the old Settings paths redirect there.

Project state (full history in `docs/handoff-detail.md`):

- **niizumalc** (Niizuma Lovely × Cation, Hibiki): 53,898 untranslated lines. The project guide now uses bare company names and preserves misunderstandings until the Japanese resolves them. Honoka's speaking-style note keeps “Daddy” and her playful self-naming. On copies, a first-person macro trial produced grammatical English for all eight sampled `[一人称]` lines and kept both player-name tags. On the separate runtime copy, the owner confirmed 俺 and selected given-name substitution after a missing `arc/patch_system.dat` was copied back to restore dialogue position. The unwrapped probe split “doors” across rows; 僕, surname and a complete translated export remain unchecked. The 2026-11-18 investigation traced the mandatory-placeholder/QC/Fluency conflict and recommended a project-scoped semantic policy; no product fix. Cached Draft/direct-export checks and 156 focused tests passed. The 28 macros are in the opening scene; the frozen full game has 4,026, including plural usages. Report: `docs/2026-11-18-meaningful-macros-investigation.md`. Design `docs/superpowers/specs/2026-11-18-meaningful-macros-design.md` passed an independent native Sol builder check and was owner-approved. The seven-task plan `docs/superpowers/plans/2026-11-18-meaningful-macros.md` is self-reviewed and awaits plan review; implementation has not begun. The broader re-review trial missed meaning shifts. A targeted rewrite passed the initial cases and still needs a held-out check. Live parser and default prompts are unchanged. Evidence is in `.superpowers/niizumalc-followup/results.md`.
- **dc5** (D.C.5): 3,580 lines, 3,553 accepted, 1 in Triage (#1478, `Sent back`, already reads Hakarigoto, for the owner to approve). Runners: doinaka's map since 2026-12-01 (see the top of this file). Prompt templates at their defaults.
- **dc5fl** (D.C.5 FL, `E:\Sharing\Circus\D.C.5 FL\DC5FL`, Hxv4): 29,382 lines from 283 scenes, none translated; box still the default 60 x 3 (check in game before drafting); no characters, glossary or style guide yet.
- **amanee** (あまねぇ, Yu-ris, `E:\OFFICELOVE\あまねぇ`): 11,189 lines from 188 scripts; the game shows two rows of text, so its text box is 60 x 2; draft runner `gemini-4-argon-low`; 21 lines translated for the field check (`yst00020`, `yst00075`, `yst00107`, the quit dialogs); patch uninstalled.
- SSH to the Windows box works as `realpha39@rec39` (confirmed 2026-11-09 outside the sandbox); `realpha39@192.168.1.2` is the direct-address fallback. The login shell is cmd, so run `powershell -NoProfile -EncodedCommand ...`, or `scp` a UTF-8-with-BOM `.ps1` and run it with `-File` (a Japanese path breaks through cmd, and an encoded command over about 8,000 characters is too long). PowerShell 5.1; call the toolchain's `cargo.exe` directly.
- **hpywkd** (Happy Weekend, BGI, `E:\Sharing\ハッピーウィークエンド_Ver101`): 35,455 lines; draft runner `gemini-4-argon-low`; the first 30 lines of `001_prologue_01.bgi` drafted for the field check (4 hand-edited: `—` to `―`); patch uninstalled. **3pairfd** (Triple Pairing FD, BGI, `E:\models\トリプルペアリングFD`): 4,345 lines, none translated. Nine `probe*` projects with game folders under Temp are leftovers of tests.
- **No project yet for the Artemis Lua game.** `リアルエロゲシチュエーション！ H×3` (`E:\OFFICELOVE\[v21894] Real Eroge Situation! Hx3\リアルエロゲシチュエーション！ H×3`) is a disc image, and the field check's first step is installing it (`Input\setup.exe`, default `Documents\自宅すたじお\リアルエロゲシチュエーション！ H×3`) and settling whether the engine reads a loose `scenario/*.lua`. Do not create the project from the disc image: the install is what the loose-file spike needs.

## Keeping this file true

This file is a short map. When a part merges: update the status summary (move it to Done or to the field-check list, set Next, refresh the test counts) and fix any fact here that changed. Put the long detail (what was built, field-check runs, new limits) in the master plan, `docs/handoff-detail.md` and `docs/known-limits.md`, not here. Personal notes in Claude auto memory are not visible to other agents, so anything another agent needs must be here or in `docs/`.
