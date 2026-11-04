# Tsumugi: agent instructions

Read this first when you resume work. It is the hand-off: what the project is, where the plan stands, how to run and test it, and the rules the owner has set. Update it when a part finishes (see "Keeping this file true").

## What this is

Tsumugi (named 2026-10-26; the GitHub repo is `reAlpha39/tsumugi`; the local folders are still `game-translator`, the config dir is still `GameTranslator` and the UI title still says "Game Translator") is a local tool that translates Japanese visual novels (Kirikiri, BGI/Ethornell, Yu-ris and Artemis engines) into English and ships the result as a drop-in game patch. It is agent-centric: agents draft, review, check and fix lines; the owner only handles the "Needs you" exceptions, approves setup once, spot-checks a sample, and play-tests. Clean lines auto-accept and ship without per-line approval.

- Backend: Python 3.12+ (FastAPI, SQLAlchemy, SQLite) in `backend/`. Frontend: React, Vite, Tailwind, Lucide in `frontend/`. Bundled Windows tools in `tools/` (Xp3Pack, KirikiriDescrambler, `version.dll`, VNTextPatch, Cxdec_Tools, GARbro console, xp3-brute).
- Windows only. The server binds to the LAN behind an access token. The test game is D.C.5 (CIRCUS, protected Kirikiri Z with `.scn` scenes), imported as project `dc5`. The BGI test games are Happy Weekend and Triple Pairing (both `BurikoCompiledScriptVer1.00`); no BGI project is listed under project state below. The Artemis test games are Aibeya 3 (`E:\OFFICELOVE\[v61200] Aibeya 3\アイベヤ3`, `pf8` archive, 51 `.ast` scripts) and, for the `scenario/*.lua` format, `リアルエロゲシチュエーション！ H×3` (`E:\OFFICELOVE\[v21894] Real Eroge Situation! Hx3\リアルエロゲシチュエーション！ H×3`, `pf6` archives, 303 `scenario/*.lua` in `root.pfs.002`); no Artemis project is listed under project state below either.
- Runners on the owner's machine: `agy-gemini-low`, `-medium` and `-high` (the `agy` agent CLI on Gemini 3.8 Flash at three reasoning levels) and API runners such as `index-translate-35b-a3b` and `deepseek-4-1-1017` (OpenRouter).

## Where the plan stands

Full detail of every part (what it built, field-check runs, test counts at merge) is in `docs/handoff-detail.md` and the part's section of the master plan. This is the summary.

**Done and field-checked:** M0, M1, PK, M4a, M2a, G1, H1, M2b, U1, M2c, M2d1, M2d2, M2e, M2f, M3a1, M3a2, M3b, M3c, M3c2, P1, M3d, R1, L1, X1, X2, A1a, A1b, U2, O1, Yu-ris engine, X7 (both field-checked on `amanee` 2026-11-03, branch `feat/yuris-extract-job`, pushed, not merged to `main`; detail in the master plan); BGI engine and X6 (field-checked on `hpywkd` 2026-11-03; detail in the master plan); A1c, agy as the assistant runner (field-checked on `dc5` 2026-11-03, merged to local `main` `dac3233`, not pushed; detail in the master plan). Artemis engine (field-checked on Aibeya 3 2026-11-04, merged; detail in the master plan). Reference fallback runner (field-checked on `dc5` 2026-11-04, merged to `main` `a120de4`; detail in the master plan). Fallback for lines a runner leaves out (2026-11-04, merged to `main` `74b7270`, pushed, field-checked on `probe-7` with fake runners; detail in the master plan).

**Built, field check outstanding** (run it on the owner's Windows box, then mark the part field-checked here and in the master plan):

- **Control refresh** (merged to local `main`, not pushed). Spec `specs/2026-11-04-control-refresh-design.md`. Windows checks covered Projects and Scripts layout at 896 and 1440 px, Scripts ID and speaker search, and the `/` shortcut; check both themes at both widths and the final Review warning tint and keyboard focus styling on the merged build.
- **Base style guide** (2026-11-04, merged to `main` `e21d76d`, pushed). Spec `specs/2026-11-04-base-style-guide-design.md`. Check: Reference on an empty-guide project (`3pairfd`) writes a guide from the base, the glossary and characters follow it and Rollback empties it; `dc5` runs without a style batch; Settings > Base style guide at 896 and 1440 px in both themes.
- **Artemis scenario Lua** (2026-11-06, merged to `main` `25de3a4`, pushed). Spec `specs/2026-11-06-artemis-lua-scenarios-design.md`, plan `plans/2026-11-06-artemis-lua-scenarios.md`. An older Artemis build (`リアルエロゲシチュエーション！ H×3`) keeps its story in `scenario/*.lua` Lua tables instead of `.ast`; this part reads, translates and installs them, with speaker names left Japanese because the game draws them from image plates. Check: the spike first (does the engine read a loose `scenario/*.lua` before the archived copy? nobody has looked), then on the installed game: extracted 302 scripts (303 listed; `scenario/label.lua` is a label index) and imported 298 of them as 32,156 lines (4 are stubs), one script translated and showing in game with a Japanese name plate and English choices, uninstall clean, `root.pfs.002` hash unchanged, Aibeya 3 unaffected, Real Eroge Situation 2 failing with the corrected message.
- **U3** Projects home and New project page (2026-11-03, branch `feat/u3-projects-home`, not merged). Spec `specs/2026-11-03-projects-home-design.md`. Check: open the link on the owner's box, search and filter the real list, create a project on an encrypted Kirikiri game and see step 3 for both outcomes, Light and Dark at 896 and 1440 px.
- **X5** xp3-brute extraction and blank-line message splitting (2026-11-01; extended `b9d73e9`+ with UTF-8 no-BOM `.ks`, non-`data*` visible script archives + unencrypted fast-path, and PSB root-dict scene naming). Spec `specs/2026-11-01-xp3-brute-extract-design.md`, plan `plans/2026-11-01-x5-xp3-brute-extract.md`. Check: rearo bundled extraction and import (messages, speakers, Stop, game folder unchanged); dc5fl still takes Cxdec first; API agent extraction on rearo.
- **Project deletion** (2026-11-01). Spec `specs/2026-10-31-delete-project-design.md`. Check: confirmation, cancellation, deletion, an installed patch, a busy project.
- **X4** Extract with bundled tools: GARbro, then Cxdec_Tools, then xp3-brute (2026-10-31). Spec `specs/2026-10-31-bundled-extract-chain-design.md`, section "Field check": `jktm` (GARbro passes), `dc5fl` (falls to `recover`), Stop during each, agent extract on `jktm` with an API runner.
- **X3** API agent extraction (2026-10-31). Spec `specs/2026-10-31-api-agent-extract-design.md`. Check on JK Trouble: Allow, Deny, Stop, Yolo.
- **R2** Lines per call and the runner card (2026-10-30). Spec `specs/2026-10-30-lines-per-call-design.md` section 7: `index-translate-35b-a3b` at Lines per call 8, JSON mode off, one file; the card at 896 and 1440 px in both themes.
- **SiglusEngine parts 1 and 2** (2026-11-03, merged to local `main` 2026-11-05, not pushed): detection, Extract with bundled tools as a job, the import, the UI button (part 1); export, build with three checks of its own output, install with a backup, uninstall (part 2). Spec `specs/2026-11-03-siglus-engine-design.md`, plans `plans/2026-11-03-siglus-part1-extract-import.md` and `plans/2026-11-03-siglus-part2-build-install.md`. Check on `E:\vmware\ttt\Kami-machi Sana-chan\setupdata\gamedata` (const profile 2) and `E:\OFFICELOVE\anemoi 体験版\StartData\GameData` (profile 0): detection names Siglus, the job runs and stores the profile, scenes import with text and speakers, the `unreadable` list is empty or explained, Stop kills the tool, a re-extraction keeps a translation, the game folder is byte-identical; then translate one scene, Build (the three checks pass), Install, launch and read the English in game, note how lines wrap, hash-check `Scene.pck.tsumugi-orig`, Uninstall and confirm the game is Japanese again with no leftover file. Add two checks from the review: a message with English letters on both sides of a line break (does the game break at `NLI` or print it?), and a jump into one of the 10 Sana-chan scenes whose name differs from the archive's only in case. Both plans carry the finer list.

**Next:** the owner picks.

**Parked by the owner (2026-10-28)**, reasons in the master plan: F1 (tighter Fluency template), M4b (script search for agy), M2g (translation memory). Candidates later: X1 part 2 (run the game with approval, Recycle Bin cleanup, Dump by playing as fallback), the "Name these speakers" button in Settings, tuning the restore bar in Prompt Studio.

**Last test counts** (Siglus merged on `main`, 2026-11-05, macOS, Python 3.12, `siglus-ssu` installed): backend 4,225 passed, 2 failed, 3 skipped under `-n auto` (the two `test_install.py` cases that record the Scene.pck path with a `\` separator, which only Windows reads as one); frontend 1,851 passed, build passes, lint shows the three existing `set-state-in-effect` warnings; e2e not run. (Artemis merged on `main`, 2026-11-04, macOS): backend 3,715 passed, 3 failed, 3 skipped under `-n auto` (`test_post_routes_honour_after`, the known flake, passes alone; `test_execute_returns_exit_code_and_tail_of_output` and `test_execute_kills_on_its_timeout` fail on `main` too with a uv-managed Python, whose child cannot find its standard library under the scrubbed environment). Frontend 1,793 passed; build passes; lint shows the three existing `set-state-in-effect` warnings in `GetScriptsPanel.tsx`; e2e 106 passed. On `feat/base-style-guide` (2026-11-04, macOS): backend 3,771 passed, 1 failed (the known `test_post_routes_honour_after` flake), 3 skipped; frontend 1,827 passed, build and lint as above. On the Windows box the branch had ten pre-existing failures before and after (CRLF hashes, path handling; `tests/engines/bgi/test_extract_job.py::test_a_failed_kill_keeps_the_work_folder` is flaky there). At the BGI part (2026-11-02) nine backend tests failed on a Windows checkout: five in `tests/extract_agent/test_run_tool.py`, three in `tests/extract_agent/test_tools.py`, `tests/test_script_check.py::test_scrambled_ks_is_descrambled_on_a_copy`, and `tests/test_bundled_tools.py::test_xp3_brute_is_bundled_with_its_license_and_provenance` (the recorded hash of `LICENSE-xp3-brute.txt`, which a CRLF checkout does not match; a tenth, `test_directory_tools_do_not_use_eager_path_iteration`, is environment-dependent). Where they still fail on Windows is unconfirmed.

Source of truth, in this order:

1. `docs/superpowers/plans/2026-10-23-master-plan.md`: order, dependencies, done-when of every remaining part.
2. `docs/superpowers/specs/2026-10-21-game-translator-design.md`: the v1 spec (section 10 has the re-cut table).
3. `docs/superpowers/specs/` and `docs/superpowers/plans/`: one short spec and plan per part.
4. `docs/handoff-detail.md` (part history, behaviour detail, project state) and `docs/known-limits.md` (limits ruled, not fixed).

## How each part is run

1. Short spec in `docs/superpowers/specs/` that only states what the part decides or changes against the v1 spec.
2. Plan in `docs/superpowers/plans/`. A part over about 8 tasks is split first.
3. Run the plan subagent-driven (the `superpowers:subagent-driven-development` skill): implementer, task reviewer, fix rounds, then a final whole-branch review.
4. D.C.5 field check when the part changes what a run does or what a screen shows.
5. Merge to `main`, then set the part's status in the master plan and update this file.

**Every subagent runs on sonnet** (implementers, reviewers, fix rounds, the final review). No opus, no fable; the owner set this on 2026-10-23. Put extra care into the brief (name the risks, ask reviewers to run offline probes) instead of a bigger model.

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

`npm run dev` serves the frontend on Vite and proxies `/api` to the backend on `127.0.0.1:8765`. e2e starts its own backend (seeded by `e2e/seed.py`, config in the OS temp dir under `gt-e2e`, token `e2e-token`) and a fake OpenAI server (`e2e/fake_openai.py`, port 8799); see `playwright.config.ts`. Backend tests get an isolated `GT_CONFIG_DIR`, `GT_WORKSPACE` and an in-memory keyring from `tests/conftest.py`; fakes for the Windows tools (`fake_vntextpatch.py`, `fake_cxdec.py`, `fake_garbro.py`, `fake_xp3brute.py`) let them run on macOS and Linux.

## Owner's standing rules

- **Agent-centric.** When a choice is ambiguous, prefer the option that cuts per-line human work and keeps the agent's reasoning visible. Do not bring per-line approval back as the main path. Every AI action records a short "why" note. The Run screen centres on a live agent log with Decisions/Verbose and Pause/Stop.
- **UI must not look AI-generated.** No gradients or shadows; no emoji, robot or sparkle icons; no all-caps labels. IBM Plex Sans everywhere; monospace only in tag chips, the in-game message window and the revision ids in History. Since the owner's UI redesign (2026-10-25, "Paper Soft") rounded flat cards are allowed (10px radius, 1px rule, no shadow), controls are 6px, status chips are pills, and the app has a Light and Dark theme.
- **Fluency must stay natural but keep cultural terms** (honorifics and the like).
- **Own `.ks` parser in Python.** VNTextPatch handles `.scn` only.
- **Ask before pushing.** Merges to `main` have been local; the owner has pushed themselves.
- **Never store the access token or API keys** (not in memory, files, logs or commits). Ask for the token again each session.
- Repo is private on GitHub (`reAlpha39/tsumugi`, renamed from `game-translator`). Branch `main`; the stale `design/game-translator` branch is fully merged and safe to delete.

## Code conventions that matter here

- Tests first (RED, GREEN, refactor). Each new rule or branch gets a passing and a failing test.
- Immutable updates, small files, errors handled explicitly. Commit messages: `<type>: <description>` (feat, fix, refactor, docs, test, chore, perf, ci).
- A runner must never overwrite a line a human reviewed or approved. Re-extracting scripts must never lose translations. Export changes encoding and speaker names only for translated lines.
- Every subprocess gets an argument list, never a shell. Prompts to `agy` go inline (asking it to read a file stalled it and returned an empty response); an empty response is a failure.
- `tools/VNTextPatch/names.xml` is rewritten by every VNTextPatch run. Do not commit that change.

## Architecture

**Storage.** App settings (runners, LAN token, host flags) are in `settings.json` under `GT_CONFIG_DIR` (`app/core/config.py`); API keys live only in the OS keyring (`app/core/secrets.py`). Each project is a folder under `GT_WORKSPACE/<slug>/` with its own SQLite file `project.db` (WAL). `app/db/session.py` `open_db` caches one sessionmaker per file and migrates on open: it adds missing columns and indexes, seeds and upgrades prompt templates, and fails jobs left running by a crash. There is no migration tool; a new model column or index is picked up by `open_db`. `app/projects.py` `ProjectContext` (slug, folder, sessionmaker) is what routes and jobs receive.

**Server.** `backend/main.py` runs uvicorn on `app/main_app.py` `create_app`: every router except `session` sits behind `require_session` (cookie set from `/?token=`); `require_host` / `require_host_action` in `app/core/security.py` gate host-only routes; unmatched GETs fall through to the built SPA. `ProjectRequests` middleware coordinates project requests with project deletion.

**Engine layer.** `app/engines/base.py` `EngineAdapter` (extract, export, build patch) has five implementations, registered in `engines/__init__.py` `ADAPTERS` with Kirikiri first and Siglus last. `engines/kirikiri/`: the own `.ks` parser (`ks_parser.py`), `.scn` through VNTextPatch (`scn.py`), and `.xp3` reading. `engines/bgi/`: detection by a `BURIKO ARC20` archive (`adapter.py`), story archives picked by decompressing their first entry and each script read with `extractlocal` one file per call (`extract.py`, run by the extraction job `app/bgi_extract.py`, which writes `<entry>.bgi` and `<entry>.bgi.json` into `dump/`), an import that only reads those `.bgi` pairs from `extracted_dir` (no GARbro or VNTextPatch call), `insertlocal` on export, a cp932 check before anything is written (`encoding.py`), and an install that copies loose scripts into the game folder. `engines/yuris/`: detection by a `.ypf` archive, `ypf.py` reads and writes the archive, `extract.py` reads the scripts out with one `extractlocal` call per `.ybn` when the X7 extraction job (`app/yuris_extract.py`) runs, and the import only reads the `<rel>.ybn` + `.json` pairs it wrote. `engines/artemis/`: detection by a `pf6`/`pf8` `.pfs` (`adapter.py`; an older `pf2` is not detected, and a split such as `root.pfs.002` counts because the name and the magic decide, not the suffix), GARbro listing each archive and extracting its `script\*.ast` entries, `extractlocal` one script at a time, and — in the same job, `app/artemis_extract.py` — each `scenario/*.lua` entry parsed in-process by `lua_scenario.py` (no VNTextPatch call: the file is a generated Lua table, read and written by a scanner for exactly that shape); the job writes `<rel>.ast`/`<rel>.lua` and `<rel>.ast.json`/`<rel>.lua.json` into `dump/` at the entry's own path and the import then reads only those pairs; slot 1 of a message's `name`/`names` list is the speaker (`speaker_raw`) and the identity the game looks the face up by, slot 2 is the one the name box shows, `markup.py` masks ruby (`[txruby …]` in an `.ast`, `[ruby …]` in a `.lua`) and `[exfont]` the way `bgi/markup.py` does, the export writes English into slot 2 and edits the written `.ast`'s name tables itself (VNTextPatch refuses a change in slot count), and reads each script back with `extractlocal` to prove what it wrote; the install is loose files through `engines/loose_install.py`, which BGI shares. `engines/siglus/`: detection by `SiglusEngine.exe` + `Scene.pck` (`adapter.py`), every `siglus-ssu` call an argument list behind `tool.py`'s monkeypatchable `PREFIX` (`[sys.executable, "-X", "utf8", "-m", "siglus_ssu", ...]`), `extract.py` running the three extraction steps (`test --report-json` to find the game's const profile, `-x` to unpack, `-m --angou` to write a `.dat.csv` beside every `.dat`) from the job `app/siglus_extract.py`, a pure `.ss` parser (`ss_parser.py`, which is where the line set comes from) and a pure `.dat.csv` reader and matcher (`textmap.py`, which says which rows hold each message). The import stages `source/` with each scene's `.ss` + `.dat.csv` plus every `.dat`, `.inc`, `暗号.dat` and the original `Scene.pck`. `build.py` builds the patch: stage the `.dat`/`.inc`/`暗号.dat` files and every text map, `-m --apply` the filled CSVs, delete them, `-c --dat-repack` to `Scene.pck`, then check its own output three ways (counts against the original's, a payload comparison where every scene row must be `same` or `text_only` plus a summary cross-check, and a read-back of a translated line) and record `original_sha256` and `patch_sha256` in `siglus-build.json`. Install replaces the game's `Scene.pck`, keeping the original beside it as `Scene.pck.tsumugi-orig` (made once, never overwritten), and refuses a `Scene.pck` that is neither the one the patch was built from nor our last patch, or a patch whose hash is not the manifest's; uninstall restores the backup only while the file in place is still ours. Translations go into the compiled string tables through the `.dat.csv` `replacement` column, never into the `.ss`, because a source edit can change compiled structure. Getting raw scripts out of a game is separate (Kirikiri has all three ways, BGI, Yu-ris, Artemis and Siglus only their bundled-tool job): runtime dump (`dumping.py`, `version.dll`), bundled-tool chain (`extracting.py` → `garbro.py`, `cxdec_extract.py`, `xp3brute.py`, each output checked by `extract_checks.py` / `script_check.py`), or an agent (`extract_agent/`, approval-gated tools). `importer.py` matches re-extracted messages onto existing lines so translations survive. `patching.py` collects translated lines, wraps them (`wrap.py`), deletes the previous build's patch first (a refused build leaves nothing for Install), builds the patch (an `.xp3` for Kirikiri, a folder of loose scripts for BGI and Artemis, a repacked `Scene.pck` for Siglus, whose text is plain and unwrapped: `plain_text`, `wraps_text`) and installs, uninstalls or launches; `_adapter(settings, engine)` picks the adapter from `Project.engine`, and `patch_path` picks `build/patch.xp3` against `build/scripts/` (a Yu-ris build is `build/patch.ypf`, installed as `update1.ypf` … `update9.ypf`; an Artemis build keeps the archive's own folders under `build/scripts/script/` for `.ast` or `build/scripts/scenario/` for `.lua`; a Siglus build is `build/Scene.pck`).

**Jobs.** Long work runs on daemon threads started from `app/api/jobs.py` (and the setup, extract and dump routes), recorded as a `Job` row with `JobEvent` rows. The UI follows a job through Server-Sent Events (`GET /jobs/{id}/stream`, `openJobStream` in `frontend/src/services/api.ts`). Pause and Stop are status writes that workers poll; Stop also kills the job's child processes (`app/core/proc.py`, which tracks owners and kills orphans at start-up).

**Translation pipeline.** `app/translation/pipeline.py` `run_pipeline` runs the stages over `Line` rows in chunks (`chunker.py`), files in parallel up to the runner's `max_concurrency`, chunks of one file in order. Each stage has a request builder (`_build_*_request`) and a save function (`_save_*`); per-stage logic lives beside it (`review.py`, `fluency.py` + `fluency_guard.py`, `autofix.py`, `escalate.py` + `escalate_apply.py`, `earlier.py` for the re-review's earlier text). `ladder.py` is the failure ladder (smaller chunks, less context) for blocked or stalled calls. Prompts are DB `PromptTemplate` rows rendered by `prompt.py` (`STAGE_VARIABLES` lists what each stage supplies). Every write goes through a `Revision` (History) and every model answer through an `AiResponse`; a line a person reviewed or approved is never overwritten (`_writable`). QC (`app/qc/`) decides whether a drafted line can be accepted; `needs_reasons.py` derives the Triage reasons from flags, QC issues and responses.

**Runners.** `app/translation/runners.py` defines the `Runner` protocol, `ChunkRequest`, `Reply`, `parse_reply` (tolerant JSON parsing) and `ApiRunner` (OpenAI-compatible HTTP, streaming for chat). `agy_runner.py` drives the `agy` CLI (`app/core/agy.py`). Every agy call passes `--settings` with `AGY_NO_TOOLS` (`app/core/agy.py`): deny rules for agy's own command, read, write and MCP tools, `agentMode` reset and non-workspace access off, because `--settings` replaces only the keys it names and the owner's Windows agy runs in `auto` mode. The assistant drives agy through `app/assistant/agy_chat.py` (stream-json, killed at its first own tool step) and `agy_protocol.py` (one JSON reply per step, tool args as a JSON string); `python -m app.assistant.agy_proof --agy <path> --model <id>` proves the tools stay off. Runner configs live in `settings.json`; each stage picks one by name in project settings.

**Prepare and assistant.** `prepare.py`, `prepare_characters.py` and `prepare_style.py` produce `Proposal` rows (glossary, characters, style guide) shown on Reference (`api/setup.py`). `app/assistant/` is a tool-calling chat: `engine.py` runs the turn, `registry.py` and `tools/` define tools, `policy.py` decides what asks for approval (`cards.py`), `scrub.py` strips secrets; `tests/assistant/test_rights.py` pins the tool-to-route set. An empty style guide is written from the app-wide base guide (`Settings.base_style_guide`, default `app/translation/base_style_guide.md`) and accepted before the glossary and character batches; a project with a guide gets no style batch.

**Frontend.** One splat route (`router.tsx`, data router so `useBlocker` works) renders `App.tsx`, which declares the real routes in nested `<Routes>`; `components/layout/ProjectShell.tsx` holds the project frame, nav rail and assistant panel. All HTTP goes through `request()` in `services/api.ts`. Pages are in `src/pages/` (names are the old ones: `RunPage` is Pipeline, `NeedsYouPage` is Triage, `SetupPage` is Reference, `AllLinesPage` is Scripts), with their parts in `src/components/<area>/`. `/` is `ProjectsPage` (list, search, engine filter) and `/new` is `NewProjectPage` (form, step thread, an explicit "Open project" link). A project opens on Overview (`/p/<slug>/overview`, `OverviewPage`, read-only, one route `GET /api/projects/{slug}/overview`); Pipeline is reached from the nav. Layout is two modes split at Tailwind `xl`, plus container queries; `e2e/layout.spec.ts` sweeps every page and Settings section, so add new ones to its `PAGES` or `SECTION_GROUPS`.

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

- `Character`: `name_jp` key plus aliases, `family_en`, `given_en`, `name_en` (their join, used in the prompt), `speaker_en` (name box), gender, notes, speaking style, `vndb_char_id`, `user_edited_fields`, `auto_named`. Plus `GlossaryEntry`. Speakers resolve onto `Line.character_id` (tags trimmed before comparing).
- Export speaker is `speaker_en`, else `given_en`, else `name_en`, else the original tag. Only translated lines export.
- `Project.engine` is `kirikiri`, `bgi`, `yuris`, `artemis` or `siglus`: `create_project` writes it from `detect()`, `update_game` from the adapter that accepted the new game folder. A folder holding both a `.xp3` and a `Scene.pck` keeps resolving as Kirikiri.
- A Siglus project stores its game's const profile in `Project.parser_config["siglus_const_profile"]` (an int, `0` to `10`), written by the extraction job; `ParserConfig` in `engines/kirikiri/ks_parser.py` declares it so every route that reads the config still works.
- A BGI or Artemis import answers with `unreadable` (the scripts it could not read, including the ones the extraction job could not read; empty for Kirikiri), or fails with `needs_extraction` when `extracted_dir` holds no `.bgi` (BGI) or neither an `.ast` nor a `scenario/*.lua` (Artemis). A BGI or Artemis install records one hash per file in `Project.installed_files` (`{entry name: sha256}`), so uninstall deletes only files still ours; a key ending in `/` marks a folder the install itself made, so uninstall can remove it again without a new column. `ImportResult.unreadable` and `InstallResult.files` are the same two facts on the adapter side.
- VNDB import writes the English name group as one, is blocked by any owner edit and never writes `speaker_en`.
- `run_pipeline` (`POST /pipeline`; not `run_job` / `POST /jobs`) first names speaker tags that have no character (`speakers.name_speakers`, marked `auto_named`).
- Pipeline stages in order: draft, review, fluency, QC, auto-fix, re-review, escalate. Review, fluency and escalate each have their own runner slot with **no fallback** (Off by default); auto-fix falls back to the draft runner.
- D.C.5: scenes are `*.ks.scn` (PSB), reached by a runtime dump (`version.dll` saves opened files to `unencrypted\`). Line breaks are the two characters backslash and `n`. Box is 46 x 3 (`chars_per_line`, `lines_per_box`).
- agy: `agy -p <prompt> --model <id> --output-format json` returns an envelope with `response`; about 24K input tokens of overhead on a run's first call. Stop kills the job's agy process tree at once. Command line checked against 30,000 characters and the Windows 32,766 UTF-16 limit. Google's prompt filter can block a prompt and agy reports `SUCCESS` with 0 tokens.
- `ApiRunner` sends `User-Agent: Tsumugi/1.0`: bilibili's Index-Translate WAF refuses any User-Agent naming python. Its model answers a list, not the asked-for map; keep JSON mode off on that runner.
- History entries carry an `id` (revision id, or `a` plus the AiResponse id), shown as `#id`; a `#id` in a log message links to `/p/<slug>/lines?line=<id>`.
- `ai_response.line_id` is indexed; `open_db` adds any model index an older database lacks.

More (runner key retention, line links, pruning, agent-extract log, assistant streaming): `docs/handoff-detail.md`.

## Known limits

Full list in `docs/known-limits.md`; read the section for the area you touch before changing it. The ones that bite most often:

- `NeedsYou.test.tsx` "a group that empties falls back to All, and stays there" fails about 1 in 6 full-suite runs; `test_a_crash_ends_a_worker_waiting_out_a_pause` flakes rarely. Rerun before blaming a change.
- Fluency cannot see a change of meaning; keep Review on whenever Fluency is on.
- Escalate is the last stage and nothing re-checks its rewrite.
- `pipeline.py` is about 1,570 lines and the review, fluency and escalate save paths are near copies; a refactor is deferred.
- A line agy's prompt filter blocks at every step fails and is retried every run (except in Escalate, which marks it `Blocked by prompt filter`).
- BGI: the pipeline still masks `Line.source_raw` with the Kirikiri parser, so a BGI message holding `[` is skipped as unparseable or read as a phantom tag (no message in either test game has one). A cp932 build exports a draft's em dash `—` as `―`; any other character Shift-JIS lacks still fails the build naming the line.
- Artemis: a slot 2 with no glossary entry stays Japanese (the server console names the line); a speaker name holding `"` or `\` refuses the build because the `.ast` escape is unmeasured; a build has no Stop (a synchronous request, its tool call untracked, so a hung build waits out the 600 s tool timeout); the install is loose files, so a game that ignores them would need the overlay writer the spec describes (not built). A `scenario/*.lua` game never has its speaker names written (the game draws them from image plates, so English would blank them), and although its exported body is joined back to one line, the wrapper and `BOX_OVERFLOW` still apply to a body the game itself draws unwrapped. Full list in `docs/known-limits.md`.

## Field-check access (owner's Windows box)

Server on the LAN at `192.168.1.2:8765`, game at `E:\tl_project\D.C.5`, repo at `D:\Code\oss\game-translator`. The owner gives a URL with `?token=...`; opening it sets the session cookie, after which same-origin `fetch` works (`POST /api/session` needs an `Origin` header matching the host). Launch and Dump by playing are host-only: the owner clicks those. Install, Uninstall, the game paths, a new project and Let an agent extract work from the LAN only while the owner has turned on "Allow host actions from the LAN" at the host (L1); an agent must not try to turn it on from the LAN. Useful routes: `GET /api/projects/dc5/files`, `GET /api/projects/dc5/lines?file_id=N&limit=500`, `POST /api/projects/dc5/pipeline` with `{scope:{file_ids:[N]},options:{}}`, `POST /api/projects/dc5/jobs/{id}/stop`, `GET /api/projects/dc5/jobs/{id}` and `/log`, `PATCH /api/projects/dc5/lines/{id}` with `{translation:""}` to discard a translation. Settings screen: `/p/dc5/settings/game` (and `text-box`, `pipeline`, `style-guide`, `characters`, `glossary`, `speakers`, `access`).

Project state (full history in `docs/handoff-detail.md`):

- **dc5** (D.C.5): 3,580 lines, 3,553 accepted, 1 in Triage (#1478, `Sent back`, already reads Hakarigoto, for the owner to approve). Runners: Draft `index-translate-35b-a3b`, Auto-fix and Fluency `agy-gemini-low`, Review `agy-gemini-medium`, Escalate `agy-gemini-high`. Prompt templates at their defaults.
- **dc5fl** (D.C.5 FL, `E:\Sharing\Circus\D.C.5 FL\DC5FL`, Hxv4): 29,382 lines from 283 scenes, none translated; box still the default 60 x 3 (check in game before drafting); no characters, glossary or style guide yet.
- **amanee** (あまねぇ, Yu-ris, `E:\OFFICELOVE\あまねぇ`): 11,189 lines from 187 scripts (`ysbin/yst00193.ybn` unreadable); draft runner `gemini-4-argon-low`; 21 lines translated for the field check (`yst00020`, `yst00075`, `yst00107`, the quit dialogs); patch uninstalled.
- SSH to the Windows box works as `realpha39@192.168.1.2` (`rec39` does not resolve from the Mac). The login shell is cmd, so run `powershell -NoProfile -EncodedCommand ...`, or `scp` a UTF-8-with-BOM `.ps1` and run it with `-File` (a Japanese path breaks through cmd, and an encoded command over about 8,000 characters is too long). PowerShell 5.1; call the toolchain's `cargo.exe` directly.
- **hpywkd** (Happy Weekend, BGI, `E:\Sharing\ハッピーウィークエンド_Ver101`): 35,455 lines; draft runner `gemini-4-argon-low`; the first 30 lines of `001_prologue_01.bgi` drafted for the field check (4 hand-edited: `—` to `―`); patch uninstalled. **3pairfd** (Triple Pairing FD, BGI, `E:\models\トリプルペアリングFD`): 4,345 lines, none translated. Nine `probe*` projects with game folders under Temp are leftovers of tests.
- **No project yet for the Artemis Lua game.** `リアルエロゲシチュエーション！ H×3` (`E:\OFFICELOVE\[v21894] Real Eroge Situation! Hx3\リアルエロゲシチュエーション！ H×3`) is a disc image, and the field check's first step is installing it (`Input\setup.exe`, default `Documents\自宅すたじお\リアルエロゲシチュエーション！ H×3`) and settling whether the engine reads a loose `scenario/*.lua`. Do not create the project from the disc image: the install is what the loose-file spike needs.

## Keeping this file true

This file is a short map. When a part merges: update the status summary (move it to Done or to the field-check list, set Next, refresh the test counts) and fix any fact here that changed. Put the long detail (what was built, field-check runs, new limits) in the master plan, `docs/handoff-detail.md` and `docs/known-limits.md`, not here. Personal notes in Claude auto memory are not visible to other agents, so anything another agent needs must be here or in `docs/`.
