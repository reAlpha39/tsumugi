# Scripts redesign, Plan A verification

Date: 2026-11-16. Worktree: `/private/tmp/tsumugi-scripts-redesign`. Branch: `feat/scripts-redesign`. Product range: `f26c9ba3..eef2c75e`. Not merged, pushed or deployed. Plans B and C remain unstarted pending the owner's go-ahead.

Plan A adds the shared live-line scope and Agent changes filter, scene progress and Triage counts, one chip/search counts route, export-resolved English speaker names and latest stages, and a read-only typed-text preview. Search and the human edit/approve paths retain their existing semantics.

## Commits

| Commit | Message |
|---|---|
| `2cb8e8ff` | feat: Agent changes filter on the lines window, through one shared scope query |
| `da78c4dd` | test: strengthen shared line scope filter coverage |
| `4ab28de1` | feat: per-scene status and Triage counts on /files |
| `e585cbb0` | feat: one counts request for the Scripts chips and search matches |
| `472c7a99` | feat: English speaker name and last change on every line |
| `eef2c75e` | feat: preview route for a translation being typed |

## Test-first evidence

| Task | Expected RED observed | GREEN |
|---|---|---|
| 1: shared scope / Agent changes | 2 failed, 1 passed (ignored agent parameter, missing module) | 64 passed; independent search/orphan expectations added after review, then 65 passed |
| 2: scene progress | 2 failed (`KeyError: 'by_status'`) | 6 passed, 760 deselected |
| 3: counts | 4 failed (404) | 8 passed |
| 4: speaker and latest stage | 5 failed (missing keys) | 5 new tests; 814 API and patching tests passed |
| 5: preview | 4 failed (405) | 4 passed |
| 6: integrated verification | Verification-only task; no artificial failing test or product edit | Full backend result below |

Focused commands followed the plan. Existing `tests/api/test_lines_api.py` baseline was 61 passed. The new tests cover each Review Focus case: lines without revisions; a file containing only orphaned lines; orphan `#id` agreement between counts and live/explicit-orphan windows; speaker tags with surrounding spaces; glossary overrides taking precedence over character names. Preview tests also verify unchanged approved status, flags, translation and revision history.

## Full verification

| Check | Result |
|---|---|
| Backend `.venv/bin/python -m pytest -n auto -q` | **5,756 passed, 4 known failures, 4 skipped**, 87.53 seconds |
| Frontend `npm test` | **2,085 passed**, 143 files |
| Frontend `npm run build` | Passed |
| Frontend `npm run lint` | Exit 0, only the three existing `react(set-state-in-effect)` warnings in `GetScriptsPanel.tsx` at lines 233, 414 and 426 |
| Layout `npx playwright test e2e/layout.spec.ts` (after build) | **117 passed, 1 known failure**, 1.8 minutes |
| `git diff --check f26c9ba..HEAD` | Passed |

The four backend failures are all in `tests/engines/siglus/test_install.py`, documented in AGENTS.md as macOS Windows-path cases:

- `test_uninstall_restores_the_original_through_a_differently_spelled_record[subfolder]`
- `test_uninstall_restores_the_original_through_a_differently_spelled_record[game-root]`
- `test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[subfolder]`
- `test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[game-root]`

Representative known errors: `InstallConflict: scene.pck.tsumugi-orig is missing or is not the original this project backed up; nothing was changed` and `InstallConflict: the Scene.pck in the game folder is not the patch we installed; nothing was changed`. The five optional Siglus dependency failures did not occur.

The known layout failure is `log prose stays whole while paths wrap inside a narrow pane`, at `frontend/e2e/layout.spec.ts:251`: `TypeError: Cannot read properties of undefined (reading 'textContent')`. All Scripts grid checks at 896, 1024, 1280 and 1440 pixels passed. No new failures occurred, so no failure reruns were needed.

## Reviews

Fresh Terra implementers and reviewers were used for each implementation task. Task 1's reviewer requested independent expected IDs because parity with the shared query alone could not detect predicate regressions. The added tests passed and the scoped re-review approved them. Tasks 2–5 had no findings. Task 6 is verification only; its evidence is reviewed together with the whole Plan A branch.

Whole-branch Terra review of `f26c9ba..eef2c75e`: approved, with no Critical, Important or Minor findings. Task 6 verification is approved against the documented baseline. No review findings were left open.

Validation limits: the latest-stage subquery aggregates project-wide revisions even for one-line serialization; interactive latency on representative large histories is unmeasured and should be checked while integrating the page. Previous-revision row-note wording, draft preservation, keyboard behavior and layouts remain Plan B/C work. No Windows field check, live runner call or redesigned-page end-to-end check was performed in Plan A. The known-failure classifications use the documented baseline; no additional baseline rerun was needed.

## Clarifications and deviations

- System `python3` is Python 3.9; the fresh virtualenv was recreated with the installed Python 3.13.12 to satisfy the project requirement. All pinned requirements remain unchanged.
- Chrome MCP was occupied by another session. The committed mockup was instead opened in an isolated Playwright browser and inspected at desktop and phone widths in Light, plus desktop Dark.
- Triage retains its existing filter block in `window` to preserve its distinct orphan handling, as Task 1 directs. Normal window requests and the new counts route share `scope_query`. This implementation choice is recorded in Task 1's commit body.
- The orphan-only scene test retains a translation, since the existing `needs_you_filter` excludes orphans whose translations were discarded. This fixture clarification is recorded in Task 2's commit body; existing Triage behavior is unchanged.
- Review added one test-only commit beyond the plan's five feature commits.
- Task 6 specifies only a full test run and no commit message; it received verification rather than an invented RED test or product commit. An extra serial backend run during Task 2 was interrupted after 260 passes and is not used as verification evidence; Task 6 completed the prescribed parallel run.
- Some initial test commands used incorrect relative paths and collected no tests; each was corrected before the recorded RED/GREEN runs.

No spec/plan conflict was found, and no interface name or type changed from the plan. No owner-visible behavior decisions were needed beyond the approved spec.
