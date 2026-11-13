# AGY usage viewer verification

2026-11-13 · branch `feat/agy-usage-viewer` · built, not merged or deployed.

The [approved design](superpowers/specs/2026-11-13-agy-usage-viewer-design.md) and [implementation plan](superpowers/plans/2026-11-13-agy-usage-viewer.md) cover a shared usage reader and the compact panel above Settings. The backend implementation is `5b8d617`; its independent task review approved the code. The frontend uses the existing authenticated request helper, local component state, shared tokens and Lucide icons, without new dependencies.

## Behavior checked

- Ordinary read on opening; forced read on Refresh; Refresh disabled while pending; no quota polling. Concurrent backend reads coalesce and successful snapshots cache for 60 seconds.
- Only returned groups and limits appear. Later successful reads remove omitted groups and individual limits; unfamiliar names remain. Only the three observed weekly/five-hour labels are shortened.
- Initial loading and unavailable states; server stale responses and transport errors preserve the prior successful timestamp and data. A 401 clears the data and shows the shared session-expiry message.
- Zero percentages remain visible; the low-quota cue uses observed limits at or below 10%, with no account-wide percentage.
- Future durations and exact browser-local hover timestamps; resets at/past now show `-` and keep their reported percentage. A single bounded display timer updates each minute and at the nearest reset, including after a delayed reply, without fetching.
- Toggle, close, Escape, outside click, focus restoration, and superseded-response protection after close/reopen; timer cleanup on close/unmount.
- Light/Dark × 896/1440 pixels: five limit rows, 360-pixel width, 13-pixel body text, 10-pixel radius, no shadow, panel bounds inside viewport, no horizontal overflow, reachable Refresh and close buttons. A smaller refresh removes all missing groups. Long unfamiliar names wrap and twelve limits scroll at 896 × 460 while header/footer controls remain reachable.

## Automated evidence

All frontend commands below run in the isolated worktree's `frontend/`; backend commands were already run by the controller at unchanged backend HEAD, so Task 2 did not repeat them.

| Check | Result |
| --- | --- |
| Component RED: `npx vitest run src/components/layout/AgyUsage.test.tsx` before implementation | Expected missing `./AgyUsage` import failure |
| Navigation RED: component plus NavRail tests before integration | Expected missing “AGY usage” navigation button |
| Actual CLI label RED before normalization correction | Expected missing shortened `Weekly` label |
| Delayed-reset RED before timing correction | Expected missing `-` exactly when the reset passes |
| Focused GREEN: `npx vitest run src/components/layout/AgyUsage.test.tsx src/components/layout/NavRail.test.tsx src/components/layout/ProjectShell.test.tsx src/components/layout/QuotaDialog.test.tsx` | 61 passed |
| `npm test` | 2,032 passed, 141 files; final-code confirmation recorded in the Task 2 report |
| `npm run build` | Passed, TypeScript and Vite |
| `npm run lint` | Exit 0; only three existing `react(set-state-in-effect)` warnings in `GetScriptsPanel.tsx` at 233:31, 414:5 and 426:123 |
| `npx playwright test e2e/layout.spec.ts -g 'AGY usage'` | 5 passed on final build; isolated existing e2e fixture, only usage endpoint mocked |
| Backend full `pytest -n auto` (controller) | 5,485 passed, nine exact baseline failures below, four skipped |
| Isolated Windows focused backend checks (controller) | 185 passed, one skipped; existing Starlette/httpx deprecation warning |

Playwright emits the environment's `NO_COLOR`/`FORCE_COLOR` warning. No new frontend warnings or test failures remain. A jsdom focus selectionchange timeout was flushed before asserting display timer cleanup; no product timer was excluded.

The backend's nine failures were independently reproduced on the baseline and are unchanged:

- `tests/api/test_siglus_extract_job_api.py::test_a_lan_device_without_host_actions_starts_siglus_extraction`
- `tests/api/test_siglus_extract_job_api.py::test_get_extract_reports_the_siglus_job_as_cxdec`
- `tests/api/test_siglus_extract_job_api.py::test_start_refuses_while_a_run_is_active`
- `tests/engines/siglus/test_extract_job.py::test_start_refuses_while_a_run_is_active`
- `tests/engines/siglus/test_extract_job.py::test_start_creates_an_extract_job_and_its_thread`
- `tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[subfolder]`
- `tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[game-root]`
- `tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[subfolder]`
- `tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[game-root]`

## Actual app and platform limits

The controller uses DevTools against the actual app in an isolated configuration on port 8766, with a synthetic seven-line project `agy-usage-preview`. A session-authenticated request to `/api/settings/agy-usage` returned HTTP 200 from real local AGY: three groups/five limits, `stale=false`, `error=null`, `checked_at=2026-11-13T05:54:16Z`. Final DevTools inspection used the exact final asset `index-6EWZ--QL.js`: Light/Dark × 896/1440 at 900px height; the 360 × 372 panel sits at x=68 (compact) or x=220 (wide), y=508/bottom=880, inside the viewport with no horizontal overflow and IBM Plex Sans loaded. Exact local reset and checked timestamps are present in hover titles. Opening, outside click while changing theme, Escape and focus return worked. Manual Refresh issued `?refresh=true`, returned HTTP 200 and the three real groups/five limits. Existing resource 404s were exclusively no-job-fixture `/projects/agy-usage-preview/jobs/latest` polling; the usage endpoint always returned 200 and no viewer JavaScript exception was observed.

**Windows field check outstanding.** The installed AGY 1.5.8 usage command times out after 30 seconds even from an empty temporary directory. The owner's exact plain `agy -p /usage` independently has the same timeout, without product flags. Process trees were cleaned. The local no-tools argv succeeds. This does not establish working Windows usage availability, LAN output parity or deployment, and the command/timeout were not changed. The product exposes unavailable/stale states. No live project, runner assignment or job-control behavior changed. No push or merge.
