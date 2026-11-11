# Address honorific prompt verification

2026-11-11. The owner requested updating all related prompts, testing and verification before commit.

## Cause and changes

Live `dc5fl` line 23277, Review run 28, changed “little servant” into “servant-chan”. Its saved guide explicitly required that change. `dc5` held the same guide instruction while glossary entries 42 and 51 already required “little servant” and “servant”. The shipped base guide instead drops Japanese suffixes from translated address nouns. The model's recorded explanation accurately described the conflicting saved project rule.

Glossary setup and the assistant now defer honorific/address decisions to the project guide. Auto-fix still preserves facts, names and placeholders, and now follows that guide for honorifics/address. The base guide gives the servant example while preserving Japanese-name/romanized-address honorifics and the separate self-styled-title rule. Draft, Review, Fluency and Escalate already defer to the guide and their rendered requests are covered by tests.

Independent review found that the pipeline Judge received no guide. Its builder, allowed variables and default prompts now carry the guide too, including after evidence trimming. Prompt Studio exposes and renders the variable. Judge verdict/write rules and existing over-budget handling are unchanged.

Database open upgrades only exact, active previous Auto-fix and Judge default system/user pairs. Historical strings and literal fixtures establish compatibility. Edited system prompts, edited user templates and inactive rows remain unchanged; repeated opens preserve row identity and counts. No QC, Fluency guard, acceptance, re-review, runner or dependency behavior changed.

## Automated verification

- Initial regression RED: 8 expected failures and 3 preservation controls passed. Identical GREEN: 11 passed.
- Initial focused preparation, templates, builders and assistant suite: 708 passed twice.
- Judge fix RED: 5 expected failures and 3 preservation controls passed. Identical GREEN: 8 passed.
- Judge/pipeline/Studio/API/migration focused suite: 238 passed.
- Final full backend: **5,377 passed, 9 failed, 4 skipped**, `cd backend && .venv/bin/python -m pytest -n auto`, 64.28 seconds.
- All nine failures reproduced against unchanged `4d5cf326a93edf9bb71bc3146e78dc67c9235e40` in a separate temporary baseline checkout. Five need the missing `siglus-ssu` package; four depend on Windows path spelling.
- The initial full run also hit `tests/api/test_assistant_api.py::test_post_routes_honour_after` and `tests/translation/test_pipeline.py::test_a_crash_ends_a_worker_waiting_out_a_pause`; both passed together on immediate rerun and in the final full suite.
- Final Windows disposable-overlay regression/migration/guard/API checks: **197 passed**, one existing FastAPI/Starlette TestClient deprecation warning. Product files in the live checkout were not deployed or changed.
- Frontend Prompt Studio: **30 passed**, `cd frontend && npx vitest run src/pages/settings/PromptsPage.test.tsx`.
- `git diff --check -- backend` passed. A fresh native Sol review found the missing Judge guide; after the fix, scoped re-review closed it and approved the complete product diff.

The nine baseline failures, reported without hiding the platform/layout parameters:

```text
tests/api/test_siglus_extract_job_api.py::test_a_lan_device_without_host_actions_starts_siglus_extraction
tests/api/test_siglus_extract_job_api.py::test_get_extract_reports_the_siglus_job_as_cxdec
tests/api/test_siglus_extract_job_api.py::test_start_refuses_while_a_run_is_active
tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[subfolder]
tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[game-root]
tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[subfolder]
tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[game-root]
tests/engines/siglus/test_extract_job.py::test_start_refuses_while_a_run_is_active
tests/engines/siglus/test_extract_job.py::test_start_creates_an_extract_job_and_its_thread
```

## Saved project guides

Both `dc5` and `dc5fl` now require “little servant” for 下僕ちゃん, “servant” for plain 下僕, and suffixes only after Japanese names or romanized address words. Each edit replaced exactly one conflicting guide sentence after verifying the expected prior guide under a SQLite write lock. Read-only snapshots retain the previous guides for rollback.

Before committing either transaction, every other project field and all 15 non-project tables in each database matched their pre-edit hashes. A later read-only connection verified the persisted guide and every protected-table hash again. Global settings matched their original hash. `dc5fl` job 28 remained paused. No translation, history, glossary, proposal, template or job state was changed by these guide edits. Existing translated lines were not rerun.

The single contradictory sentence in the local untracked `style-guide.md` was also corrected. Its unrelated experimental content is excluded from the commit. Existing saved product templates need the updated code and a database reopen to upgrade; edited templates retain their owner's instructions. The live guides themselves were already corrected before deployment. At the implementation commit, no product deployment, restart or push had been performed; the owner's later deployment is verified below.

## Real-runner verification

The owner explicitly approved six invocations carrying the copied sentence, nearby Japanese and reference context to the configured Gemini Review runner. The first five sequential invocations used disposable copies and the reviewed prompt overlay: original-sentence keep, hybrid-form repair, name-honorific controls, glossary setup and Auto-fix. Each failed without a usable reply after roughly 62–64 seconds; no semantic success is inferred from these failures.

The sixth and final approved invocation covered the Judge choice on the original sentence. The shell launcher did not start it; a direct temporary process executed it once, with an exclusive marker preventing duplicate calls. It failed after 62.110 seconds with `RunnerError`, reason `failed`, prefix `agy exited with code 1`.

Final outcome: **six invocations, zero usable replies**, approximately 375 total call-seconds. These attempts do not establish model obedience or translation-quality improvement. Automated request-content, migration, Windows and API checks passed as listed above. The runner failure is outside this prompt-only change; no runner assignment/settings were changed and no additional calls were made.

Automatic approval review initially blocked the private-context calls; none ran before explicit user approval. It separately rejected a scheduled-task launcher, so no task was created; the authorized final call uses a temporary process instead.

Private requests, snapshots, runner results, test logs and hashes stay under `.superpowers/address-honorific-prompts-2026-11-11/` and the corresponding Windows temporary directory. These are prompt delivery/persistence tests and a small runner smoke check, not a broad translation-quality evaluation.

## Deployment after owner pull/restart

Verified read-only on Windows at **2026-11-11 06:12:03 UTC**:

- Checkout is `main` at `ee88436964526fd4b3c0df3d185ee00b64a12ae2`. All six changed product files match the reviewed local fix and Windows HEAD.
- Port 8765 listener PID **38680** started at **06:10:25 UTC**, after the most recent product-file update. Frontend `/` returns 200; unauthenticated `/api/session` returns the expected 401. No authenticated API behavior is claimed from this check.
- Both `dc5` and `dc5fl` retain the corrected “little servant” rule and no longer require “servant-chan”. Their one active Auto-fix and one active Judge template each match the current defaults, establishing that the exact-default migrations ran. Neither project has a queued/running/paused job at this check.
- Verification made no project writes, restart or model call. Raw evidence is in the private `deployment-verification.json`. The earlier one-attempt retry also failed after 62.480 seconds with `agy exited with code 1`; no post-restart model test has run, so model behavior remains unverified.

Only documentation changed after this deployment verification; it requires no additional server restart.
