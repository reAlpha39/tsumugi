# X2: Extract with Cxdec_Tools, a button beside Dump by playing

Date: 2026-10-29. Status: draft for the owner's approval.

## Why

X1 taught the extract agent to start with the bundled Cxdec_Tools, and on dc5fl (job 3) it did exactly that: copy the
exe and `data.xp3`, run `recover xp3hnp`, copy the 283 `.scn` scenes to `dump\`, import. It took the agent 5 min 46 s
and a signed-in agy for steps that need no judgment except one (which files are the story). By hand over SSH the same
steps took 6 seconds of tool time. The owner wants that path as its own button in Get the scripts, next to Dump by
playing and Let an agent extract, with no agent involved.

## Goals

1. A third way in Get the scripts (Settings › Game and the new-project flow, wherever `GetScriptsPanel` shows):
   **Extract with Cxdec_Tools**, an app job that runs the X1 steps itself and imports.
2. The same live log, Stop and outcome the agent's way has, and the same rule for who may start it.
3. A fixed rule for which files are the story, with what it left out said in the log.

## Non-goals

- Changing Let an agent extract, Dump by playing, X1's agent instructions or the import.
- xp3-brute, running the game, name recovery for unnamed files (X1 part 2).
- Choosing archives in the UI. The job takes the `data*.xp3` archives; anything else is the agent's way.

## Decisions

### The job

- `POST /api/projects/{slug}/extract/cxdec`, behind `require_host_action` (the LAN host-actions switch, as
  `POST /extract`), answers 201 `{"job_id": n}`. It refuses like `start_extract` does: 409 while any job is queued,
  running or paused, 409 while a dump is running, the game inputs checked (`check_inputs` with the project's
  `game_exe`, so the exe-in-the-game-folder rule runs), and also 409 "set the game exe first" when the project has no
  `game_exe` (the key comes from the exe), 409 "no data*.xp3 in the game folder" when there is none, 409 with the
  numbers when the workspace drive has less free space than 2.2 times the size of the archives (`shutil.disk_usage`),
  and 424 when `tools/Cxdec_Tools/cxdec-tools.exe` is missing (`tool_path`, as other missing tools answer). The 409s
  are raised as `HTTPException` directly, as `start_extract` does (`_host_action` would map a `ValueError` to 422). It
  holds the project lock only while it checks and inserts the job, like `start_extract`; the run itself takes the lock
  only for the import (`run_import(..., except_job_id=...)`), as the agent's run does. The dump route's refusal text
  "an agent is extracting" becomes "an extract is running", since the query covers both kinds.
- The job is a `Job` with `stage="extract"` and `options={"extract": True, "method": "cxdec"}`, so the existing
  one-extract-at-a-time query (`active_extract_job_id`) and the jobs routes (stop, stream, log) cover it. A job with no
  `method` is the agent's (old jobs). `GET /extract` answers `{"job_id": n, "method": "agent" | "cxdec"}` (`job_id`
  null and `method` null when none), so a page opened later follows the running job in the right section.
- Steps, each logged as an event (stage `extract`):
  1. Remove any `<project>\cxdec-work\` an earlier run left (link-safe), make `cxdec-work\in\` and copy into it the
     game exe and every archive whose lower-cased name starts with `data` and ends with `.xp3` (the case-insensitive
     match is done on names, not with `glob`), in the adapter's archive load order (`_archive_order` in
     `adapter.py`, made public). Copy in chunks of about 64 MB and check the job's status between chunks, so Stop
     works during a long copy. Log `info`: "Copied DC5FL.exe and data.xp3 (671 MB) into the work folder; other
     archives are not read". Copying, not linking: the tool reads the folder it is given and the game folder stays
     untouched. A full disk or other `OSError` here ends the run `done_with_errors` with the reason, not as an
     internal error.
  2. Run `cxdec-tools.exe recover xp3hnp <work>\in <work>\out` as a process wrapped in `procs.tracked`, with an
     argument list, no shell and `procs.NEW_GROUP`, like agy. The loop polls the job's status once a second, as the
     agent's `_follow` does, and calls `procs.kill_tree` on Stop; that is how Stop reaches it (the stop route only
     writes the status). A 10-minute deadline counted from the tool's start (the copy is not counted) kills it and
     fails the job ("Cxdec_Tools timed out after 10 minutes"). Output is decoded as UTF-8 with `errors="replace"`,
     split on `\r` and `\n`, colour codes stripped, empty lines dropped. Each line becomes an `output` event, up to
     300 per run; after that only lines containing `error`, `warn`, `fail` or `summary` are kept, and one event says
     "N more lines not shown". (On dc5fl the tool printed about 40 lines, one per stage, so the cap is a guard.)
     The last 10 lines are kept in memory for the failure message. The `final summary ... restored_files=N
     unrestored_files=M` line becomes an `info` event: "Cxdec_Tools named N of N+M entries". This loop is written
     small in the new module, with its own patchable `POLL_S` and `CXDEC_TIMEOUT_S`; the agent's `_follow`, which
     reads agy's JSON, is not reused.
  3. Pick the scripts in `<work>\out`: every `.scn` file (recursive); when there is none, every `.ks` file. Copy them
     flat into `dump\` by file name. The tool writes `out\<archive file name>\<path inside>`; the folders are matched
     to the archives case-insensitively and walked in load order, so when two archives hold the same name the later
     one wins (as the agent's rule says). `dump\` is never cleared (no translation may be lost): a same-name file is
     overwritten, others stay; the log says how many scripts were already there. Log `info`: "283 .scn taken; 28
     .ks left out (a game with .scn keeps its story there)", or "N .ks taken" when there was no `.scn`.
  4. Count possible scenes left unnamed in `<work>\out` (suffix-less files starting `PSB\0` or `mdf\0`, with X1's
     scan and its 50,000-file cap) and log the same `guard` warning X1 uses when there are any.
  5. Remove `cxdec-work` with X1's link-safe removal (never follow a link or junction, ignore errors, warn if it is
     still there) and log "The app removed cxdec-work (N MB)". This runs after every run, also a stopped or failed one,
     after `proc.wait` on a killed tool, and tries up to 3 times one second apart before the warning (a killed exe on
     Windows can hold its handles briefly).
  6. With scripts taken, import as the agent's way does (`dump\` becomes the extracted folder, earlier scripts seeded,
     `run_import(..., encrypted=True)`), and log the import line. A stopped run imports nothing.
- Outcome: `done` after an import; `done_with_errors` when the tool failed (non-zero exit, `restored_files=0`) or no
  script was found, with a `failed` event that quotes the tool's last 10 output lines and says "Try Let an agent
  extract or Dump by playing."; `cancelled` on Stop; `failed` on the deadline or an unexpected error.
- Code: a new module `backend/app/cxdec_extract.py` (start, run, the steps above). It reuses, not copies: X1's scan,
  size and link-safe removal from `extract_checks.py`, made public with a folder argument (`after_run_events` and
  X1's tests stay as they are); `dumping.SCRIPT_SUFFIXES`/`dump_dir`; the agent run's job bookkeeping
  (`_fails_job_on_error`, `_finish_job`, `_locked_job`, `_log`) and import step (`_import_dump`, which already seeds
  earlier scripts and sets the extracted folder), made importable from `extracting.py` without changing them.

### The screen

- `GetScriptsPanel` gets a third section after Let an agent extract, in the same style: the text "Unpacks the
  scripts from the game's archives with the bundled Cxdec_Tools, without playing the game. Works for games
  protected the way D.C.5 is.", a primary button **Extract with Cxdec_Tools**, Stop while it runs, the live log
  (`ActivityLog` in the same 384 px box) and the outcome block (the import summary, or the failure text).
- `AgentExtract` becomes one `ExtractJob` section used twice, with the method, its texts, its start call and its
  outcome texts as props, so both ways share the follow-on-load, log, Stop and outcome code. The cxdec outcome has no
  "agent's notes" block and its failure line reads "Cxdec_Tools could not extract the scripts." instead of "The agent
  run failed."
- `GetScriptsPanel` reads `GET /extract` once on load and owns the lock: each section follows only a job of its own
  method (a missing `method` is the agent's, which covers old jobs and old test mocks), and while any extract or a
  dump runs, the other buttons are disabled. A page opened while someone else's job runs shows it in the right
  section with the others locked.
- On a LAN device with the host-actions switch off, the button is disabled with the same note the agent's button has.
- `onImported` is called with the import summary when the job ends `done`, as the agent's way does.

## Done when

- Tests run on macOS with a fake tool: a small Python script run through `sys.executable` that writes an
  `out\<archive>\...` tree and prints a `final summary` line, wired in through one patchable command builder (the
  real path still goes through `tool_path`, so the 424 test uses a `tool_dir` without the exe). Junction removal and
  `taskkill` are Windows-only and are covered by the field check.
- Backend tests: the route's refusals (each 409, the disk-space 409, the 424, the LAN rule), the job's happy path with a fake tool that
  writes an `out` tree (`.scn` taken, `.ks` left out and logged, two archives with the same name and the later
  winning), the `.ks`-only case, a failed tool and `restored_files=0` (done_with_errors with the last lines), Stop
  and the deadline (process killed, nothing imported, `cxdec-work` removed), Stop during the copy, a full disk during
  the copy, the output cap, a link inside `cxdec-work` not followed, a leftover `cxdec-work` from an earlier run
  removed first, `dump\` keeping an earlier script it did not overwrite, `GET /extract` giving the method for both
  kinds of job and for an old job with no method, and the dump route's new refusal text.
- Frontend tests: the section renders, starts the job, shows the log, disables the other two while running (and is
  disabled while they run), follows a running cxdec job found by `GET /extract` on load, and shows the outcome.
- Field check on dc5fl, in both themes: the button, the live log, `Imported: 0 new, 29382 kept`, `cxdec-work`
  removed, the game folder unchanged, and the time taken.

## Left to the builder

- Wording of log lines not quoted above, and of the failure text, within the owner's UI rules (no all-caps, no emoji).

## Calls made by the author (for the owner to check)

- Only `data*.xp3` archives are read; patch and other archives are not (the log says so). A game whose scripts live
  elsewhere uses Let an agent extract.
- `dump\` is never cleared before the copy.
- Free space of 2.2 times the archives is required before starting.
- Up to 300 tool output lines are logged per run; after that only error, warning and summary lines.
- The two extract sections become one shared component.
- The project lock is not held while the tool runs, as with the agent's run.
- The field check runs on dc5fl, whose scenes are already imported, so a correct run shows 0 new and 29,382 kept.
