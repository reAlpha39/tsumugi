# Bounded shortening retry: verification

Implementation: `ac2924d`, with the fresh review's reduced-context provenance fix in `311264a`. Evidence below distinguishes product tests, controlled Windows replay and model-quality observations.

## Product behavior

Auto-fix gets one extra logical attempt when its ordinary reply has only BOX_OVERFLOW and makes no strict QC progress on an overflow-only baseline. The retry includes the masked rejected candidate and the application's QC failure message, alongside normal source, context, glossary and style. It does not add measured row payloads.

Only eligible IDs are resent. Fallback answers, reduced-context answers and exact candidates previously restored by Review do not qualify. Owner edits, approvals, dismissed QC, changed source and changed parser/box settings are checked before the extra call or final save. Existing transport, missing-ID, fallback and blocked-prompt handling remain; these can involve additional physical calls within the single logical QC retry.

Both replies contribute usage events, while only the final decision is saved per line. An unsuccessful retry keeps the baseline under the existing QC/restore guards. Successful fixes still go through re-review and existing acceptance rules. No default runner, prompt template, threshold, UI or dependency changed.

## Local checks

- RED: three tests failed because the extra attempt did not exist.
- Concurrent source/box changes: two additional RED failures, then protected before saving.
- Initial translation suite: 1,461 passed.
- Expanded focused checks: 73 passed; after the review fix, 83 Auto-fix/fallback/restore tests passed.
- First full backend run: 5,357 passed, ten failed, four skipped. Nine are the documented Siglus dependency/platform failures below; the additional `tests/api/test_assistant_api.py::test_post_routes_honour_after` timing flake passed alone (1 passed).
- Final full run after the review fix: **5,359 passed, nine documented Siglus failures, four skipped**. The assistant timing test passed in this run.

The nine baseline failures are:

1. `tests/api/test_siglus_extract_job_api.py::test_a_lan_device_without_host_actions_starts_siglus_extraction`
2. `tests/api/test_siglus_extract_job_api.py::test_get_extract_reports_the_siglus_job_as_cxdec`
3. `tests/api/test_siglus_extract_job_api.py::test_start_refuses_while_a_run_is_active`
4. `tests/engines/siglus/test_extract_job.py::test_start_refuses_while_a_run_is_active`
5. `tests/engines/siglus/test_extract_job.py::test_start_creates_an_extract_job_and_its_thread`
6. `tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[subfolder]`
7. The same test's `[game-root]` case.
8. `tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[subfolder]`
9. The same test's `[game-root]` case.

No frontend code changed.

## Fresh review

A fresh Codex reviewer inspected the whole product diff and surrounding save/solver paths. It found one Important issue: generic blocked-ladder steps did not set `answered_with`, so an actual reduced-context answer could enter the full-context QC retry. A real-flow test reproduced three calls instead of two. Auto-fix ladder replies now carry provenance; that test passes. No Critical or Minor findings.

The reviewer did not judge Windows deployment, configuration changes, model faithfulness or the full suite. Those are verified separately here. Fake-runner tests prove control flow and guards, not translation quality.

## Windows

On `realpha39@rec39`, final source was expanded into a private temporary directory. The live checkout and project translations were not used as test destinations. Final focused Windows tests: **55 passed** (new retry tests plus existing Auto-fix, templates, pipeline and restored-candidate tests).

No jobs were active before the authorized workaround. All six AGY configurations were updated through the running server's settings API to `max_concurrency=1`, then verified both in saved settings and the running API. API-runner configurations were retained. This limits each run; it does not prevent overlapping jobs on different projects, so avoid those while this environment workaround is in use. It does not establish the underlying CLI cause.

Controlled replay on a `dc5` copy, line #36492: the first Review keep and first unsuccessful shortening were frozen replay replies, explicitly marked as controlled. The second Auto-fix call and re-review used real `agy-gemini-low` / `agy-gemini-medium` runners on the final product code. No live project was a destination.

The retry proposed a QC-clean three-row sentence, but dropped the immediate/unhesitating decision. Re-review identified that loss and **restored the faithful four-row baseline**. One Auto-fix decision was saved, two calls' usage was recorded, the re-review selected only the repaired line, and **zero lines were accepted**. The final status is `drafted` with BOX_OVERFLOW, so this particular line remains unresolved. Public IDs, request/result hashes and counts are in `docs/2026-11-09-overflow-retry-field.json`; raw text and calls remain private.

This verifies the retry and restoration path, not a successful faithful repair on this line. It is an additional counterexample to treating the earlier 4/4 plain-feedback probes as a guarantee. Keep guards and re-review; do not force acceptance or claim an overall quality gain from the small sample.

## Review method experiment

The serial fact-checklist comparison completed 20/20 calls, with unchanged live project input digests. It repaired one of two observed meaning errors versus zero for the current request, retained the other, and both methods repaired both synthetic foils. The checklist also made one source-compatible change to a previously labelled faithful counterpart. Known cases, targeted checklist, one repeat and one unblinded AI assessment: keep the live Review assignment/template. Details: `docs/2026-11-09-fact-review-results.md`.

## Deployment

Product code is merged to `main`; the Windows live checkout/server were left on the owner's existing version during verification. A final SSH read-only check confirmed both live project input digests still match and the live checkout remains `e047e63`. The concurrency setting is already active. The product retry becomes live after pulling the published main branch and restarting the server.


### Owner restart verified

After the owner's pull/restart, SSH verification found live Windows HEAD `2d15b45c044bd1172df1061eb9c3fe62283434f7`. Both product files match HEAD; importing the deployed checkout confirms the bounded retry and reduced-context provenance fix. The port 8765 listener is PID 20720, started 2026-11-09 12:40:48 UTC, after the updated product files. The supplied LAN address returned frontend HTTP 200; authentication and Settings API succeeded. All six running AGY configurations remain at concurrency 1. This deployment check was read-only for project data and did not start a translation job.
