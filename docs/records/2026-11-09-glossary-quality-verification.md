# Glossary quality verification

Scope: first two recommendations authorized after the translation-quality review. Spec and plan: `docs/superpowers/{specs,plans}/2026-11-09-glossary-quality*`.

## Execution notes

- Sonnet CLI probe returned `Not logged in · Please run /login`. No substitute-model subagents were used. Implementation and initial review were local; the owner later selected an independent Codex review here, recorded below.
- Local branch creation was blocked by filesystem permissions; automatic approval review then timed out. The single retry succeeded: work is on `fix/glossary-quality`. No merge or push.
- The initial focused regression run observed lost Fluency notes. Its replacement uses the existing bilingual glossary formatter, preserving notes and pending status. Task 1: 16 request tests passed (later extended for distinct fixed entries sharing an English form).
- Source matching and API tests observed the printout false positive and English substring false negative before implementation. Source exclusions and shared matching now cover both prompts and QC; migration and recheck tests pass.
- The Auto-fix regression observed the rejected candidate being accepted again before the guard. Rejection evidence is captured only from new, proven Auto-fix restorations; legacy history is deliberately not guessed. Human/fresh-draft/source/baseline changes permit reconsideration.
- Additional RED tests exposed duplicate English terms losing separate notes and the lowercase `auto-fix` label in combined-stage restorations. Both were fixed.
- Focused combined run: 193 backend tests passed, 36 frontend glossary editor/form tests passed. Frontend build passed; lint reports only the three existing `GetScriptsPanel.tsx` warnings.

## Preflight

| Task(s) | Shared interface or internal check | Result |
| --- | --- | --- |
| 1 | Existing formatter versus required notes/status | Compatible; change legacy tests that explicitly require stripped metadata. |
| 2 | Shared occurrence matcher, model/API/editor field | Empty migration default and omitted legacy input remain compatible. |
| 3 | Restoring Revision owns source/candidate evidence | Nullable migration avoids inventing legacy evidence. |
| 1–2 | Fluency uses occurrence exclusions before rendering | English relevance retained; only covered source mentions are suppressed. |
| 2–3 | Model changes and QC-aware Auto-fix save | Independent columns; guard retains current text/QC rather than clearing issues. |
| 4 | Verification and external gates | No credentials available for Windows field checks; Sonnet login absent. |

## Original field-check checklist (completed on isolated Windows copies below)

On the Windows build, render Fluency for a flexible entry with direct-address and descriptive forms: both when-notes and the Japanese term appear. In Settings > Glossary add `プリント` and `プリンセス` as exclusions for `プリン`, save/reload, clear and save, and verify QC and prompts ignore only the covered mentions. Re-run an Auto-fix/Review restoration and confirm the identical repair is kept out with its why-note; a different repair remains eligible. Check the editor in Light/Dark at 896/1440 px. Do not infer general translation quality gains from these mechanical regression checks.

## Initial verification before the independent local review

- Backend `pytest -n auto -q --tb=short`: **5,337 passed, 9 failed, 4 skipped**. The nine are the documented Siglus failures: five require unavailable `siglus-ssu`; four use Windows separators in differently-spelled install records on macOS. No new failing tests.
  - `tests/api/test_siglus_extract_job_api.py::{test_a_lan_device_without_host_actions_starts_siglus_extraction,test_get_extract_reports_the_siglus_job_as_cxdec,test_start_refuses_while_a_run_is_active}`
  - `tests/engines/siglus/test_extract_job.py::{test_start_refuses_while_a_run_is_active,test_start_creates_an_extract_job_and_its_thread}`
  - `tests/engines/siglus/test_install.py::{test_uninstall_restores_the_original_through_a_differently_spelled_record,test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record}`, each for `subfolder` and `game-root`.
- Frontend `npm test`: **2,013 passed, 1 failed**. The failure is the previously documented `EventList.test.tsx` long-log timeout while backend tests ran concurrently. Rerun of EventList plus both glossary components: **38 passed**. Final Fluency and rejection regressions: **26 passed**.
- Frontend `npm run build`: passed after final editor changes. `npm run lint`: passed with three existing `GetScriptsPanel.tsx` set-state-in-effect warnings.
- Playwright initially could not bind loopback ports inside the sandbox; permitted local execution passed. The glossary/forms layout test sweeps Light and Dark at 896 and 1440 px, now including the exclusions textarea with long Japanese phrases and two rows.
- `git diff --check`: passed.
- Final review: **author self-review**, not independent Sonnet review. Checked migration defaults, API patch atomicity, overlapping exclusion spans, shared prompts/QC decisions, whole-term English matches, save/dirty normalization and rejection reset boundaries. No open correctness finding from that pass. Independent Sonnet review and Windows field checks remain outstanding; do not merge based on an implied independent review.

Task 1: complete (rendered glossary notes and separate fixed-entry notes tested).
Task 2: complete (matching, API/editor, migration and QC rechecks tested).
Task 3: complete (exact repetition, combined stages and reset boundaries tested).
Task 4: verification and handoff complete; independent review was subsequently completed here at the owner's request (see post-review section below). Windows results follow.

## Windows field check — 2026-11-09, code ea7eb36

SSH to `realpha39@rec39` succeeds as `rec39\realpha39`. The production checkout is at `8acad617` with owner changes in `.gitignore`, `tools/VNTextPatch/names.xml` and untracked files; it was not modified. Code and the built frontend from `ea7eb36` were unpacked in `C:\Users\realpha39\AppData\Local\Temp\tsumugi-glossary-field-ea7eb36\code`. The existing Python 3.14.7 virtualenv ran that isolated code. Production settings, access token and API keys were never read.

SQLite's backup API read the live databases using read-only connections and wrote isolated project copies. Opening the copies migrated empty source exclusions without changing entry text: `daunyasan` had 8,892 lines and 8 glossary entries, `dc5` 38,119 lines and 91 entries. Live line/translation/status/QC/flag and glossary digests were equal before and after the probes.

- **Fluency:** on the daunyasan copy, the aunt entry was given separate direct-address and descriptive forms/notes. Prompt Studio's API rendered real **#272** with the Japanese source and both when-notes, **10,509 characters**.
- **Exclusions:** API save/reload, clear and re-add passed for `プリント`/`プリンセス`. The source-exclusion warnings were absent on real **#3678** and **#2065**, while a control with both `プリント` and a separate `プリン` still required Purin.
- **Repair loop:** an actual Auto-fix/Review restoration pair from **#345** was replayed on the copy with controlled replies and current QC. First Auto-fix: **fixed**; Review: **restored**; exact retry: **kept**, with the why-note, baseline preserved and QC still open. This is a real-history replay, not a new model translation assessment.
- **Windows regression suite:** **195 passed in 23.07 s**, covering matching, API, names, Fluency requests, QC, rejected repairs, Auto-fix, Review application and pipeline Auto-fix.
- **Windows Chromium:** an isolated server on `127.0.0.1:18766` used only the copied workspace and a public test-fixture login. Light/Dark × 896/1440 px all passed exclusions save/reload/clear and Fluency rendered-note checks, with no page overflow. A narrow dark screenshot was inspected locally. No game launch or in-game rendering was needed for these glossary/pipeline changes.

The test server was stopped. Production port 8765 still belonged to the original PID **20532**, and the checkout's original status and commit remained unchanged. Temporary copies and probe artifacts are retained under the Windows Temp directory above; sanitized result files and one screenshot were copied to `/tmp/tsumugi-glossary-windows-ea7eb36/` locally. No real project modifications were made.

At the time of the Windows check, independent review was outstanding: the Windows CLI returned `OAuth session expired and could not be refreshed`, and the local CLI was not logged in. Field checks passed for this code on isolated real-project copies; the live installation was not deployed, and broader translation-quality gains remain unmeasured. The owner subsequently requested review here, recorded below.

## Independent review here and correction

The owner requested “use review here.” A fresh Codex reviewer with no implementation history reviewed `991b621..6064952`, found one P2, and re-reviewed the correction clean. Full report: `docs/2026-11-09-glossary-quality-review.md`.

The finding: exclusion-only owner edits were absent from the proposal comparison, so Reference still reported Accepted and could roll back/delete the customized entry. Nonempty exclusions now count as an owner edit, appear in the live comparison, and block rollback with 409. Clearing them restores the accepted baseline and permits normal rollback. API and UI regressions failed before the fix and passed afterward.

Post-correction verification:

- macOS backend: **173 passed** across proposal, rollback, setup/glossary API and matching tests.
- Frontend: **62 passed** across Reference comparison/detail/list and glossary editor tests; build passed.
- Reference comparison layout, including long excluded phrases: **1 passed**, sweeping both themes at 896/1440 px.
- Windows: **80 passed in 13.83 s** across `tests/api/test_setup_api.py` and `tests/test_proposals_rollback.py`. Only the existing isolated Temp code checkout was updated; live projects, server and checkout were not touched.
- Independent scoped re-review: **clean**, with a separate in-memory replay of protection, entry retention, live serialization, clearing and subsequent rollback. No remaining actionable findings.

The earlier author-only review and Sonnet authentication failures above are history, not an outstanding review gate. The owner's local-review choice applies to this review only. Integration after the owner's merge/push authorization is recorded below; the owner handles the live pull and restart.

## Main integration

The owner authorized pushing so they can pull and restart the Windows server. The current local main already contained Kirikiri choice merge `0cd1394`; it was preserved. The reviewed glossary work through `ea8f222` merged without conflicts as **e35e63c**, and the separate clean main worktree was fast-forwarded to that merge. No force push or rewrite is needed.

Combined backend verification: **5,344 passed, 9 failed, 4 skipped** in 62.54 s. The nine failures are exactly the previously documented Siglus dependency/platform failures listed above. Frontend build passes; lint has the same three existing warnings. Frontend full rerun: **2,015 passed** across 140 files (`npm test -- --maxWorkers=2`, 46.91 s). The first run had a pre-existing asynchronous count-callback assertion race in GlossaryEditor (it asserted before the effect ran); its 24-test focused rerun and the full rerun both passed without a code or test change.

The owner will pull `main` and restart with `start.bat`, which rebuilds the frontend when its inputs are stale. The agent did not modify or restart the live Windows checkout during this integration.
