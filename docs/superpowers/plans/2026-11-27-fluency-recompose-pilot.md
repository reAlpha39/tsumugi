# Fluency recompose pilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the frozen pilot in `docs/2026-11-27-fluency-recompose-protocol.md`: draw 12 dc5fl windows, run a shared Draft+Review checkpoint, fork control/candidate Fluency arms, gate mechanically, build the owner's blind read, then (only if it passes) the meaning gate and the score.

**Architecture:** Experiment tooling only, no product change. Local scripts in `.superpowers/fluency-recompose/` (git-ignored; raw game text stays there) draw, freeze, build packets and score. A Windows harness imports the backend and calls the pipeline in-process on copies of dc5fl kept outside the server's workspace. It starts the pipeline the same way `app/api/jobs.py` does (lines ~180–285), but wraps the Fluency runner so every reply is recorded. It runs as a hidden scheduled task, because runner keys live in Windows Credential Manager and an SSH logon cannot read them.

**Tech Stack:** Python 3.12 (backend venv on Windows `D:\Code\oss\game-translator\backend\.venv`, local `backend/.venv`), SQLite backup API, PowerShell 5.1 over SSH (`realpha39@rec39`), `schtasks`.

**Spec:** `docs/2026-11-27-fluency-recompose-protocol.md`

## Global Constraints

- **Live data:**
  - Never write live dc5fl.
  - Snapshots use the SQLite backup API.
  - Windows temp copies live under `%TEMP%\tsumugi-fx\` and are deleted at the end.
  - Afterwards, confirm the live dc5fl `project.db` sha256 equals the one recorded at freeze.
- **Seeds:** draw 20261203, read order and A/B 20261204, arm order 20261205, X/Y 20261206.
- **Windows:**
  - 12 windows, 30 lines each, on 30-line boundaries from the file start.
  - Quotas: 6 dialogue-heavy (speaker share at least 0.70), 4 mixed, 2 narration-heavy (speaker share at most 0.40).
  - At most 2 per file, at least 6 files.
  - No reserves.
- **Candidate prompt:** the verbatim text in the protocol, plus `RUBY_RULE`.
- **Control prompt:** the active dc5fl Fluency system template, which must equal the `FLUENCY_SYSTEM` default.
- **Job options:**
  - Checkpoint Draft: `include_drafted` true; everything else below false. dc5fl is fully translated, so the window files are re-drafted on the copy.
  - Arm jobs: `include_drafted`, `overwrite_reviewed`, `review_again`, `fluency_again`, `fluency_accepted`, `review_accepted`: all false.
  - Eligible files: no `reviewed` or `approved` line and no human-authored revision, instead of untranslated.
  - Scope: `{"file_ids": <window files>}`.
- **Gates before the read:**
  - no candidate-only export omission;
  - candidate Triage at most control Triage plus 3 on scored lines;
  - at least 10 of 12 pairs differ after normalization.
- **Decision:** at least 10 of 12 wins, at least 6 clear, and the meaning gate passes.
- **Who judges:**
  - The owner's read is the only style judge.
  - Codex sessions do the meaning work; Claude only builds files and tallies.
  - Nothing about the arms is shared with the owner before the read.
- **Git:** commit only when the owner asks. The `.superpowers/` content is never committed.

## Review Focus

- **The checkpoint leaves lines the arm job would re-draft or re-review.** The harness must assert empty Draft and Review selections before either arm, and stop otherwise (Task 3).
- **A scratch copy accidentally opened from the server workspace, or the live path.** The harness must refuse any DB path under the workspace root (Task 3).
- **The scheduled task fires twice, or resumes mid-arm.** A second start must refuse when the arm's job row already exists (Task 3).
- **Normalization that touches wording.** The normalizer's self-check must show it changes only quotes, ellipsis, spaces and tags (Task 4).
- **An unbalanced A/B seal, or a window whose pair is identical.** Balance asserted at 6/6; identical pairs counted as ties and checked by the early stop (Tasks 1 and 4).

---

### Task 1: Snapshot, inventory, draw and seals

**Files:**
- Create: `.superpowers/fluency-recompose/draw.py`
- Create: `.superpowers/fluency-recompose/inventory.json` (known dc5fl experiment manifests)
- Output: `db/dc5fl.db`, `windows.json`, `SEAL-read-do-not-share.json`, `SEAL-xy-do-not-share.json`, `arm-order.json`

**Interfaces:**
- Produces: `windows.json`, with `[{window: 1..12, file_id, relative_path, line_ids: [30], stratum, speaker_share}]`, plus `seed` and `eligible_files`.
- Produces: `SEAL-read-do-not-share.json`, `{order: [window ids], candidate_is_A: {position: bool}}`, 6 true and 6 false.
- Produces: `SEAL-xy-do-not-share.json`, `{X_is_candidate: {window: bool}}`.
- Produces: `arm-order.json`, `{first: "control"|"candidate"}`.

- [ ] **Step 1: Snapshot live dc5fl (needs the Windows box).**
  - Back it up to `%TEMP%\tsumugi-fx\snap\project.db`, scp it to `db/dc5fl.db` and delete the temp copy.
  - Record its sha256 and the live file's sha256 in `FROZEN.txt`.
- [ ] **Step 2: Write `inventory.json`.**
  - List each dc5fl experiment record and its dc5fl line ids. Start from the files that mention dc5fl: `docs/2026-11-12-restore-feedback-manifest.json`, and the `docs/2026-11-24-*-protocol.md`, `2026-11-25-draft-rsp-protocol.md`, `2026-11-25-fluency-economy-protocol.md`, `2026-11-11-server-address-protocol.md` and `2026-11-12-restore-feedback-protocol.md` (`grep -l dc5fl docs/*`).
  - Add the dc5fl line ids each names, from its manifest or the ids in its text.
  - Treat a line id as exposed with its 10 lines before and 3 after.
- [ ] **Step 3: Write `draw.py`.**
  - **Functions:**
    - `eligible_files(db, exposed: set[int]) -> list[int]`
    - `windows_of(db, file_id) -> list[list[int]]`
    - `stratum(share: float) -> str`
    - `draw(db, seed) -> list[dict]`
  - **Eligible files** meet all of these:
    - no line has a non-null translation;
    - no line id is in the exposed set;
    - no line matches the H screen. A strong keyword excludes the file at one hit: エッチ, セックス, 挿入, 射精, 精液, 乳首, 愛液, 膣, ペニス, 絶頂, 喘. Weak keywords exclude it at three hits in all: 裸, 胸, 下着, 濡れ, 舐め. Record the hits per file.
  - **A window is eligible** when every line has `source_raw`, its `line_type` is message text, and it parses.
  - **Draw:** follow the protocol's Draw rule exactly. If a quota can't be filled, raise.
  - **Seals:** written from their own seeds. The A/B seal shuffles a list of 6 True and 6 False.
- [ ] **Step 4: Self-check, in the `__main__` section of `draw.py`.**
  - It asserts:
    - 12 windows, 30 ids each;
    - quotas 6/4/2;
    - at most 2 per file and at least 6 files;
    - no exposed id;
    - all files untranslated;
    - A/B balance 6/6.
  - Run: `backend/.venv/bin/python .superpowers/fluency-recompose/draw.py`
  - Expected: it prints the 12 windows by stratum and `self-check ok`.

### Task 2: Briefs, candidate text and the freeze

**Files:**
- Create: `.superpowers/fluency-recompose/prompts/`, containing:
  - `candidate-fluency-system.txt` (the protocol text plus `RUBY_RULE`);
  - `assessor-brief.md` (the DOINAKA `gate1-brief.md` with "10 chunks" changed to 6, and an error line of `chunk <n> | X or Y | <line id> | <class> | <what the Japanese says> | <offending English> | <discrepancy> | <quoted Japanese span>`);
  - `single-version-brief.md`;
  - `adjudicator-brief.md`;
  - `owner-read.md`.
- Create: `FROZEN.txt`.

**Interfaces:**
- Produces: the briefs that Tasks 5 and 6 send; the frozen hashes.

- [ ] **Step 1: The candidate text.** Write `candidate-fluency-system.txt` with the exact protocol text, a newline, then `RUBY_RULE` from `backend/app/translation/prompt.py`. Assert that the file equals that string built in Python.
- [ ] **Step 2: Single-version brief.** One line of English with its Japanese and context. The answer is `line <id> | error | <class> | <what the Japanese says> | <offending English> | <discrepancy> | <span>`, or `line <id> | fine`, or `line <id> | insufficient context | <what is missing>`. It uses the Gate 1 classes and the "not errors" list.
- [ ] **Step 3: Adjudicator brief.**
  - **Input per line:** the Japanese with context, X and Y English, and anonymized allegations (`a1`, `a2`, …) with their fields.
  - **Answers, one line per allegation:**
    - `<line> | <allegation> | same-as <other allegation or none>`;
    - `<line> | <allegation> | confirmed | yes or no or insufficient`;
    - `<line> | <allegation> | other-version | absent or equal or worse`.
  - It rules only on what it is asked, and does not judge style.
- [ ] **Step 4: Owner read instructions.** The answer format from the protocol, plus: read the whole passage before picking; "clear" means a passage-level preference.
- [ ] **Step 5: Freeze.** Append the sha256 of each of these to `FROZEN.txt`, before any model call:
  - the protocol, `draw.py`, `inventory.json`, `windows.json`;
  - every seal and `arm-order.json`;
  - every brief and the candidate text.
  - Run: `shasum -a 256 <files> >> FROZEN.txt`.
  - Expected: every line present; `shasum -c` passes.

### Task 3: Windows harness (checkpoint, fork, arms, capture)

**Files:**
- Create: `.superpowers/fluency-recompose/win/fx_harness.py`, `run.bat`, `run.ps1`

**Interfaces:**
- Consumes: `windows.json` (file ids), `prompts/candidate-fluency-system.txt`, `arm-order.json`.
- Produces: in `%TEMP%\tsumugi-fx\`:
  - `base\project.db`, `checkpoint\project.db`, `control\project.db`, `candidate\project.db`;
  - `records\<arm>-fluency-replies.jsonl`, one object per line per call: `{line_id, action, text, note, author, request_line_ids, history_ids, preview_ids}`;
  - `records\<arm>-job.json` and `records\state.json`.

- [ ] **Step 1: Context and runners.**
  - **Context:** `ctx_for(folder: Path) -> ProjectContext`, as `ProjectContext(slug="dc5fl", dir=folder, Session=open_db(folder / "project.db"))`. It refuses any folder under `load_settings().workspace_root`.
  - **Runners:** `runners_for(settings, project) -> dict[str, Runner | None]` mirrors `app/api/jobs.py` (the `runner_for` calls for draft, autofix, review, fluency, escalate, fallback and judge). If a Review or Fluency slot is empty, use `vertex-gemini-3.8-flash` and record that.
- [ ] **Step 2: The recorder.**
  - `class RecordingRunner` wraps a `Runner`. It forwards `author`, `name`, `model`, `max_concurrency` and `chunk_size`. `translate(req, on_retry=None)` calls the inner runner and appends one JSON line per reply to the arm's JSONL, flushing after each call.
  - Self-check: a fake runner returning two replies gives two JSONL lines with the right ids.
- [ ] **Step 3: `checkpoint` command.**
  0. Before any model call, write `records\inputs.json` with:
     - the Windows `git rev-parse HEAD`;
     - the sha256 of every active prompt template, the style guide, character rows and glossary rows (entries and forms);
     - parser and box settings;
     - each runner's config with keys omitted;
     - the fallback runner, quota action, Judge slot and the frozen job options.
     Fetch it and append its sha256 to `FROZEN.txt`.
  1. Back up `base` from the dc5fl snapshot, and assert the live sha256 is unchanged.
  2. Run speaker naming the way `run_pipeline` does (`speakers.name_speakers` over the window files' lines), or assert every speaker resolves.
  3. Create a Job with the frozen options (stage `draft`, options as in the API, `pipeline` false).
  4. Run `run_job(ctx, job_id, draft_runner, stage="draft", finish=False)`, then `run_job(..., stage="review", finish=False)`.
  5. Set the job `done` without `accept_clean`.
  6. Assert completeness: every window-file line has a translation and a review answer later than its latest draft revision. Use `needs_review_filter` and count `select_review_lines` returning zero.
  7. Copy to `checkpoint` with the backup API and record its sha256.
- [ ] **Step 4: `fork` command.**
  1. Backup-copy `checkpoint` to `control` and `candidate`, and assert equal sha256.
  2. In both, assert `chunker.select_lines` (draft) and `select_review_lines` return nothing for the frozen options and scope.
  3. Assert both `select_fluency_lines` id sets are equal and non-empty. Record exposure per window.
  4. In `candidate`, replace the active Fluency system template text with the candidate file.
  5. Assert control's active Fluency system equals `FLUENCY_SYSTEM`.
- [ ] **Step 5: `arm <name>` command.**
  - Refuses if `records\<arm>-job.json` exists.
  - Creates a pipeline Job exactly like `app/api/jobs.py` (stage `draft`, options with `pipeline: true` and the stage flags, summary runners), with Fluency wrapped by `RecordingRunner`.
  - Calls `run_pipeline(ctx, job_id, draft_runner, autofix_runner=…, review_runner=…, fluency_runner=…, escalate_runner=…, fallback_runner=…, judge_runner=…)` in-process.
  - Writes `<arm>-job.json`: final job status and summary, plus the per-line final text, status, `qc_status` and flags for the window files.
- [ ] **Step 6: Scheduled-task wrapper.**
  - `run.ps1` starts `run.bat` hidden; `run.bat` appends to `log.txt`.
  - The task is created with `/sd 01/01/2030 /st 00:00` and started with `schtasks /run`, one command per start: `checkpoint`, `fork`, then the two arms in the order from `arm-order.json`.
  - Delete the task afterwards.
- [ ] **Step 7: Offline self-check on the Mac.**
  - Run `fx_harness.py selfcheck`, which runs the recorder check and the workspace-path refusal.
  - Run: `backend/.venv/bin/python .superpowers/fluency-recompose/win/fx_harness.py selfcheck`
  - Expected: `self-check ok`.

### Task 4: Run, fetch, gates and the read packet

**Files:**
- Create: `.superpowers/fluency-recompose/build.py`
- Output: `db/control.db`, `db/candidate.db`, `records/`, `gates.json`, `packets/owner-read.md`, `packets/owner-read.csv`

**Interfaces:**
- Consumes: the Task 3 outputs; `windows.json`; `SEAL-read-do-not-share.json`.
- Produces: `versions.json`, as `{window: {lines: [{id, speaker_en, ja, control, candidate}]}}`.

- [ ] **Step 1: Run on Windows.**
  1. Deploy the harness with scp.
  2. Run `checkpoint`; check the log for `checkpoint complete`. Then run `fork`; check for `fork ok`.
  3. Run the two arms in the seeded order.
  4. Fetch the snapshots and records, then delete `%TEMP%\tsumugi-fx\`.
  5. Confirm the live dc5fl sha256.
  - **Failure handling** follows protocol Procedure step 6. Log any infrastructure restart with its cause.
- [ ] **Step 2: `normalize(text: str) -> str`.**
  - Applies only: curly quotes and apostrophes to straight; `…` to `...`; space runs to one space; engine tags removed; the player-name macro or tag to `[Name]`.
  - Self-check asserts that a sentence with a dash, `!?`, `~` and `-chan` keeps them unchanged.
- [ ] **Step 3: Gates.**
  - **Export:** scored lines with `status in EXPORTED_STATUSES` (`backend/app/patching.py`), `qc_status != "error"` and a non-null translation, per arm. A candidate-only omission is a fail; shared omissions are listed.
  - **Triage:** use `app.queries.needs_you_filter(db)` on each arm snapshot, restricted to the scored ids. The candidate must be at most control plus 3.
  - **Pair difference:** compare the normalized passages per window; there must be at least 10 differing windows.
  - Write `gates.json`.
  - If any gate fails, stop and report.
- [ ] **Step 4: The read packet.**
  - `owner-read.md`: 12 windows in sealed order. Each has Version A and Version B, as complete passages of `<speaker_en or (narration)> | <normalized English>` lines, with no ids or status.
  - `owner-read.csv`: utf-8-sig.
  - Grep both files for `candidate`, `control`, `fluency`, `Tsumugi`, and expect story-text hits only.
- [ ] **Step 5: Records.** Compute the descriptive counts from the protocol, from the records and snapshots. Write them to `descriptive.json`, and don't show it to the owner before the read.

### Task 5: Lock the read, then the meaning packets (only if the read passes)

**Files:**
- Create: `.superpowers/fluency-recompose/meaning.py`
- Output: `answers/owner-read.txt`, `packets/meaning-file{1,2}.md`, `codex/<session>/`

**Interfaces:**
- Consumes: the owner's answers; `SEAL-xy-do-not-share.json`; `versions.json`.

- [ ] **Step 1: Lock the read.**
  - Save the owner's answers verbatim and append their sha256 to `FROZEN.txt`.
  - Unseal only the A/B seal, and score against the decision rule's read part.
  - If it misses the bar, stop: write the results and do not build meaning packets.
- [ ] **Step 2: Assessor files.**
  - Windows 1–6 and 7–12 go into `meaning-file1.md` and `meaning-file2.md`.
  - Each window shows the Japanese before (10 lines), the window lines (id | speaker | Japanese), the Japanese after (3 lines), then Version X and Version Y by the X/Y seal.
  - Make 4 Codex session folders, each holding only `PROMPT.md` (the assessor brief) and one file.
- [ ] **Step 3: Single-assessor lines (B).**
  - From the two assessors' answers, list each line and version that only one assessor named.
  - Build `codex/check-1/` with one block per item: context, Japanese and that version's English, unlabelled. It shows no allegation.
  - Insufficient-context items go in `check-2/`, with the expanded context from the protocol. Newly found distinct errors go in `check-3/`.
- [ ] **Step 4: Adjudication (C).** Build `codex/adjudicate/`. For every line with any allegation, it holds the Japanese with context, X and Y English, and the allegations anonymized as `a1…an`. Identical X/Y English under identical context appears once and is marked shared.

### Task 6: Score and write the results

**Files:**
- Create: `.superpowers/fluency-recompose/score.py`
- Create: `docs/2026-11-27-fluency-recompose-results.md`

- [ ] **Step 1: `score.py`.**
  - Parse the adjudicator's lines into confirmed errors per version, with their other-version status.
  - Unseal X/Y.
  - Apply the pass rule: no confirmed candidate error absent from control, no "worse" error, no unresolved item.
  - Combine with the gates and the read into the decision.
  - Self-check with a synthetic ledger: one shared error passes; a candidate-only error fails; a "worse" error fails.
- [ ] **Step 2: Results doc.**
  - Lead with the decision, then the read with reasons and strata, the gates, and the meaning ledger summary.
  - Then the descriptive counts, any deviations from the protocol, and the limits.
  - No raw game text beyond short quoted examples.
- [ ] **Step 3: Hand off.** Report to the owner. Commit the results doc only when asked.
