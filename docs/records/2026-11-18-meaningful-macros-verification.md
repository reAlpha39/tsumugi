# Meaningful first-person macros: software verification

2026-11-18. The tests use a disposable synthetic Hibiki game and database, fake stage replies and production masking, save, QC, export and archive code. They do not establish game runtime behavior or translation quality. The copied-game and real-runner field check remains open; no live settings, game, deployment or push was changed. Task reviews closed; the whole-branch review is recorded below.

The integrated regression imports six messages from a synthetic CP932 `common.ks` (SHA-256 `dd38056f8e1e79fa1b1ddcdb704431930e81ac68d96c3cc1c4e9780c65293cb1`). Draft, Review, Fluency, Auto-fix, Escalate and re-review save paths write subject, object, possessive and plural realizations while preserving name and unknown controls. It seeds and compares real earlier revisions, exports through `collect_exports`, builds with `HibikiAdapter`, reads the packed archive and checks the bodies, the exact packed long English sentence with word-boundary breaks, unresolved Japanese row and unchanged source bytes, source identities and seeded history. A second synthetic archive test runs `run_pipeline` with fake replies through production request builders, selection, saves and QC. It checks the SELF instruction and markers, auto-accepts the clean line, observes the unresolved sibling selected for repair and held back, and reads the packed archive with its Japanese intact. Stale-install refusal remains covered separately by the relevant suite. Separate raw-tag and SELF assertions cover dialogue and narration.

Two integration regressions were exposed and corrected. The first full backend run exposed assistant line-edit cards failing because `_views` had gained an engine parameter; a focused semantic card test reproduced the missing-argument failure before passing after the caller was fixed. The same full run exposed AdvHD re-extraction failing on an unrelated old parser-config key when semantic policy was inactive; that test passed at unchanged baseline `241b5c21`, failed on the branch, and passed after limiting the added semantic import validation to active mappings. Enabled policies retain the engine and collision checks. Existing assistant tests also needed their direct private helper calls updated for the changed signature.

Evidence was collected at parent revision `79b0327af9bf7b0d67e5323f5c90902ed78653fd` plus the Task 6 working changes. Commands from `backend` used `.venv/bin/python` (3.13):

- Requested focused suite: `-m pytest tests/engines/test_tags.py tests/engines/test_semantic_macros.py tests/engines/test_parser_keys_schema.py tests/translation tests/api/test_semantic_macro_activation.py tests/api/test_lines_api.py tests/api/test_line_preview.py tests/api/test_projects_api.py tests/test_semantic_macro_qc.py tests/test_qc.py tests/test_qc_recheck.py tests/test_build_policy.py tests/test_patching.py tests/test_overview.py tests/engines/hibiki -q`: 2,210 passed, 4 skipped before the two fixes and added integrated regression.
- Post-fix affected scopes: `-m pytest tests/assistant/test_line_edit_tools.py tests/assistant/test_end_to_end.py tests/translation/test_semantic_macro_export.py tests/engines/advhd/test_extract_job.py::test_a_re_extraction_replaces_the_reader_and_keeps_other_config_keys tests/api/test_semantic_macro_activation.py tests/api/test_projects_api.py -q`: 122 passed.
- Separate raw/SELF and narration assertions: `-m pytest tests/engines/test_semantic_macros.py tests/test_semantic_macro_qc.py -q`: 47 passed.
- Final `-m pytest -n auto`: 6,059 passed, 8 skipped, 9 failed (the nine baseline-reproduced Siglus failures below).
- First `-m pytest -n auto`: 6,039 passed, 8 skipped, 25 failed. Fifteen failures shared the assistant missing-argument defect; one was the AdvHD regression. Nine Siglus failures reproduced individually at unchanged archived baseline `241b5c21`: five require missing `siglus-ssu`, four rely on case-insensitive Windows paths. Baseline AdvHD test passed.

Frontend `npm test`: 2,096 passed, one EventList timeout; that test passed in isolation on this branch and baseline, without reproducing the timeout on baseline. `npm run build` passed; `npm run lint` passed with the three existing `GetScriptsPanel` warnings. No layout change was made. Captured outputs are in `/private/tmp/tsumugi-task6-{focused,full,full-final,fix2,deferred,frontend,frontend-failure,baseline-frontend,baseline-backend,build,lint}.log` on this machine.

Follow-up at `2ff70f4d`: `.venv/bin/python -m pytest tests/translation/test_semantic_macro_export.py -q` from `backend`: 2 passed after the fake-runner pipeline proof was added. No product code changed in this follow-up.

Review fix at `20d6393e`: `.venv/bin/python -m pytest tests/translation/test_semantic_macro_export.py -q` from `backend`: 2 passed in 0.25s with an explicit packed sentence and exact `[r]` break positions. The copied follow-up checklist item 1 was updated locally and remains untracked for the controller to preserve and sync.

## Whole-branch review (2026-11-19)

The planned native Sol whole-branch review stopped at an account usage limit without a verdict. At the owner's explicit choice for this session, against AGENTS.md's standing Sol rule, three fresh-context Claude reviewers read `241b5c21..488cc4f9`: a call-site sweep of every masking, QC and policy caller for the engine and line type it receives; masking, QC and export correctness; and stale writes, locks and build policy. No CRITICAL or HIGH finding. Each fix below was verified against the code and has a RED test first:

- MEDIUM, fixed in `20843986`: Install held a SQLite write transaction across `adapter.install_patch`, so a running job's save could fail as `database is locked` during a long archive copy. Install now reads the project plainly under the project lock, which every policy change also needs.
- LOW, fixed in `20843986`: a SELF annotation copied from a neighbour into a choice line passed QC and then failed the cp932 build. It is now `UNRESOLVED_MACRO` whenever the project has a mapping; the raw tag on a choice stays required code.
- LOW, fixed in `116ae4bc`: a literal `⟪SELF` in an eligible source now refuses activation or import with its file and line; a source that no longer parses is skipped by the collision check (it already waits for a re-import) instead of answering 500.
- Follow-up to the MEDIUM fix, in `ff790d53`: with Install off the database lock, a game-folder change could land mid-install and strand the patch. A folder change now takes the project lock, as an engine change already did, so it answers 409 while Install, Build, import or a dump step runs. The Install and activation race test now pins the refusal deterministically (40 of 40 looped runs).
- A fresh reviewer then enumerated the interleavings of Install, Build, policy and non-policy settings changes, game-folder changes, import, job saves, Prompt Studio tries and uninstall against `488cc4f9..ff790d53`. It confirmed each writer of `engine`, `parser_config`, `game_path`, `patch_built_at` and the build record goes through the project lock where the policy or folder can change, and found one branch-introduced MEDIUM, fixed in the next commit: `update_game` held the SQLite write lock while detecting the engine, which can walk the whole game tree. It now detects first, then takes the write lock and answers 409 if the project changed meanwhile.

Accepted, not fixed:
- An unclosed SELF prefix keeps the rest of its line inert, so `⟪SELF0 meet [[T1]]` stores `[[[[T1]]` rather than `[名前]`. Earlier tests pin annotation contents as inert by design; the line fails QC and cannot export, so a repair stage rewrites it.
- Prompt Studio's Judge preview shows a choice line's raw-tag baseline where a run sends `[[Tn]]` (preview only).
- A Judge `suggest` hint is not scanned for SELF text; the spec only requires excluding invalid asks.
- Starting a Prompt Studio try now takes the project lock, so it answers 409 while a Build, Install, import or dump holds it, on every project.
- Reference, speaker-naming and audit samples mask with the full project config and no SELF explanation; the spec's same-view requirement names only the translation stages.
- Older risks the branch did not add: Install's final commit can still fail if a long Re-check QC or non-semantic settings recheck holds the write lock past the busy timeout; import can overwrite a non-semantic parser change committed during the import; an import that changes the engine holds the write lock across `import_scripts`.
- A build-time policy mismatch would be reported as `nothing_to_export` by the build route; it is unreachable while Build holds the project lock.

After the fixes, from `backend`: `.venv/bin/python -m pytest -n auto`: 6,066 passed, 8 skipped, 10 failed on the first run (the nine baseline Siglus failures plus one that did not recur); the immediate rerun failed only the nine Siglus tests. No frontend file changed. Task 7 (matched real-runner run and copied-game check) remains open.

## Task 1 to 3 review (2026-11-19)

At the owner's request, three fresh Claude reviewers each read one of Tasks 1 to 3 (parser and masking, QC and Triage, stage requests). None found a correctness defect. They named behaviour that held but no test pinned, so these tests were added; each was run against a temporary mutation of the named production line, failed there, and passed again once the line was restored:

- `tests/engines/test_semantic_macros.py::test_macro_problems_ignores_parameterized_and_whitespace_variants`: `[一人称 x=1]` and `[一人称 ]` are not semantic problems. Kills `macro_problems` matching any tag by name instead of the exact `[name]` form (`_semantic`). The truthiness-only `macro_problems` assertions in `test_line_policy_and_problems` and `test_annotation_in_valid_unknown_tag_attribute_does_not_break_tokenization` now compare exact tuples.
- `tests/test_qc_recheck.py::test_semantic_mapping_leaves_a_hibiki_choice_with_its_raw_macro_clean`: an accepted Hibiki choice line holding the raw macro stays clean and accepted through `preview` and `recheck_lines`. Kills `apply_qc` dropping `line_type=` (the line was then read as narration and sent back), and, separately, `preview` dropping it.
- `tests/test_qc_recheck.py::test_unresolved_macro_reads_as_a_tag_problem_in_triage`: a drafted line with an unresolved macro has exactly the Triage reason "Untranslated game macro", grouped as `tag-problem`. Kills removing the `UNRESOLVED_MACRO` branch of `qc_label`, and removing its `_TAG_PREFIXES` entry in `needs_reasons.py`.
- `tests/translation/test_semantic_macro_flow.py::test_choice_line_requests_keep_the_macro_as_required_code`, over Review, Review with an earlier text, Fluency, Auto-fix, Auto-fix with a restore block, Escalate, Escalate with a restore block, and the Judge: a Hibiki choice line in a project with a mapping shows `[[T0]]` for its source, draft, earlier text and rejected candidate, and no `⟪SELF` anywhere in the request. Kills a raw `mask(line.source_raw, config)` in place of `mask_for_line` in the Auto-fix builder (`autofix.py`), in Review's earlier text (`review.py`), in `restore_block` (`earlier.py`), and in `context_line` (`chunker.py`, which Review, Fluency, Escalate and the Judge read).
- `tests/translation/test_semantic_macro_flow.py::test_choice_line_overflow_retry_candidate_keeps_the_macro_as_required_code`: the overflow retry's `rejected_candidate` for a choice line keeps `[[T0]]`. Kills the same raw-mask swap in `overflow_feedback`.
- `tests/translation/test_semantic_macro_flow.py::test_legacy_raw_macro_in_a_rejected_candidate_shows_as_self`, for Auto-fix and Escalate: a rejected candidate stored with the raw `[一人称]` before the mapping existed reaches the request as `⟪SELF0:first-person⟫` on a dialogue line. Kills `restore_block` masking as Kirikiri instead of the project's engine.

Accepted LOW limits, not fixed:

- A closed unknown annotation with a real tag inside, such as `⟪SELF9:[名前]⟫`, changes on a save that otherwise changes nothing, because the annotation is inert and its bracket is escaped. The line already fails QC.
- `@一人称` on a later physical line of a raw API write is not flagged as an unresolved macro.
- A whitespace variant `[一人称 ]` in the English would pass the export precheck if the stored QC result were stale or ignored. This cannot be reached from the UI, and `TAG_PRESERVATION` still reports it as an error.
- Reviewed or approved lines with `UNRESOLVED_MACRO` do not appear in Triage, and the backend approve route does not refuse a line with QC errors; only the Scripts line card does.
- The SELF instruction says the macro "may disappear into natural English", and nothing checks for a dropped subject.

Still untested:

- The `apply_fix` save path's masking of a choice line (`autofix.py`, the `mask_for_line` call in `apply_fix`): swapping it for a raw `mask` left all of `tests/translation`, `tests/test_qc.py` and `tests/test_semantic_macro_qc.py` passing. It only differs when a model writes a SELF annotation for a choice line.
- The Judge's baseline is masked by `collect_asks`, not by the request builder, so the Judge case above checks only the source.
- The overflow retry cannot carry a legacy raw macro: its candidate is the current reply, so only the restore block was checked for that case.

From `backend`: the touched files with `tests/test_semantic_macro_qc.py` and `tests/test_needs_reasons.py`, 136 passed; `.venv/bin/python -m pytest tests/translation tests/test_qc.py -n auto`, 1,796 passed. No file under `backend/app` or `frontend/src` changed.
