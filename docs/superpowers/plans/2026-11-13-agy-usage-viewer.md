# AGY Usage Viewer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (the repository's selected method) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the server's current AGY quota in the approved compact navigation panel, with groups and limits determined entirely by `/usage` output.

**Architecture:** A per-app Python service runs the configured AGY executable, validates its tab-separated output and shares a 60-second snapshot and in-flight read across requests. A session-authenticated settings endpoint supplies a React navigation component; opening or manually refreshing the panel reads that endpoint. No project database or pipeline behavior changes.

**Tech Stack:** Existing Python 3.12+, FastAPI, Pydantic, threading/concurrent.futures and subprocess; React, TypeScript, Tailwind and Lucide; pytest, Vitest and Playwright. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-11-13-agy-usage-viewer-design.md`

## Global Constraints

- Windows is the product platform; macOS tests use subprocess fakes. Use the running server's `agy_path`, never a browser-supplied path or model.
- “Read when the panel opens; Refresh requests a new read. No background quota polling.” Cache successful data for 60 seconds; concurrent callers share an in-flight read.
- “Run the fixed usage command in an empty temporary folder, without a shell or project context.” Use a 30-second timeout and existing process tracking/tree cleanup; include the standing `AGY_NO_TOOLS` settings on the command.
- “Render only returned groups and limits.” Replace snapshots on success; malformed or empty output is an explicit error rather than an empty success.
- “A reset timestamp that has passed displays `-`; retain AGY's reported percentage until the next successful read.” Show future durations and exact local timestamps on hover.
- Follow the compact mockup: approximately 360 pixels wide, one row per limit, no progress bars, IBM Plex Sans, Light/Dark, no shadows or gradients.
- No quota history, migrations, new dependencies, account selection, job control, runner changes or API key/token storage. No push without the owner's permission. Preserve existing unrelated working-tree changes.
- Follow `AGENTS.md`: test rules before implementation, isolated implementation workspace, native Sol subagents and independent review.

## Review Focus

- A successful second read omits a model family or individual limit: it must disappear, while unfamiliar returned groups remain visible (Tasks 1 and 2).
- Refresh fails after a recent success: preserve its timestamp/data and mark it stale; do not silently label it fresh through the cache (Tasks 1 and 2).
- Several clients refresh together: launch one child, let every caller finish with the same outcome, and recover after a shared failure (Task 1).
- A reset passes while the panel is open: change the duration to `-`, preserve the percentage, and make no new network call (Task 2).
- A long group/limit name or short viewport: retain readable content without horizontal overflow, clipping the footer or covering the rail control (Task 2).

---

### Task 1: Shared quota reader and authenticated endpoint

**Files:**
- Create: `backend/app/agy_usage.py` (response models, TSV parser, child invocation and shared cache).
- Modify: `backend/app/main_app.py` (`create_app`: allocate one service per app).
- Modify: `backend/app/api/settings.py` (usage route only).
- Create: `backend/tests/test_agy_usage.py` (parser, subprocess and concurrency tests).
- Create: `backend/tests/api/test_agy_usage_api.py` (auth, running settings and response contract).

**Interfaces:**
- `UsageLimit`: Pydantic model `{name: str, remaining_percent: float, resets_at: datetime}`; percentages must be finite in `[0, 100]`, timestamps timezone-aware.
- `UsageGroup`: `{name: str, limits: list[UsageLimit]}` in first-seen output order.
- `UsageSnapshot`: `{groups: list[UsageGroup], checked_at: datetime | None, stale: bool, error: str | None}`. Initial failures have no groups/timestamp; errors with previous data set `stale=true`. These operational states are HTTP 200; normal authentication/validation failures retain existing HTTP behavior.
- `parse_usage(stdout: str) -> list[UsageGroup]`; `read_usage(path: str) -> list[UsageGroup]`; `UsageReadError` for safe user-facing failures.
- `AgyUsageService(read: Callable[[str], list[UsageGroup]] = read_usage, *, clock: Callable[[], float] = time.monotonic, now: Callable[[], datetime] = utc_now)`; `.get(path: str | None, *, refresh: bool = False) -> UsageSnapshot`. `utc_now() -> datetime` returns aware UTC.
- `app.state.agy_usage: AgyUsageService`; `GET /api/settings/agy-usage?refresh=false` returns `UsageSnapshot`. Read the running path under `settings_lock`, then release it before waiting for AGY.

- [x] **Step 1: Write failing reader/service tests.** Cover the measured five-row sample and one unknown group; assert group order and exact parsed percentages. Parameterize CRLF/blank lines, `0%`, `100%`, decimal percentages, invalid/nonfinite/out-of-range percentages, missing fields, naive/bad timestamps and empty output. Reject an unreadable row as a failed whole read. Assert that a successful refresh containing only one previously known group replaces the full old snapshot. Use injected clocks and synchronization Events, without sleeps, to prove the 60-second boundary, forced refresh, overlapping ordinary/forced reads sharing one launch, error recovery, path changes and app-instance isolation. After a failed refresh assert `checked_at` and groups stay identical, `stale is True`, and a cache hit cannot erase the error.
- [x] **Step 2: Run RED.** `cd backend && .venv/bin/python -m pytest tests/test_agy_usage.py -q`; expect failure because `app.agy_usage` does not exist.
- [x] **Step 3: Implement `agy_usage.py`.** Parse tab-separated rows, grouping by exact names. Use a lock plus a shared `Future` for each active read; do not hold the lock while executing the child or awaiting the future. Use monotonic time for TTL and aware UTC for successful completion timestamps. Every path, including exceptions, resolves the shared future. Scope results to the running path; never reuse another path's snapshot. The child argv is `[resolved_agy, '-p', '/usage', '--settings', AGY_NO_TOOLS]`, with UTF-8 replacement decoding, empty temporary cwd, `proc.NEW_GROUP` and `proc.tracked`. Resolve the executable through `resolve_agy`; kill/reap its process tree on timeout or interruption. Return short errors for unset/missing executable, startup failure, timeout, nonzero exit and unreadable output; do not expose raw stdout/stderr.
- [x] **Step 4: Add subprocess tests, then run GREEN.** Fake `Popen` to assert the fixed argv, no shell/model/project context, timeout `30`, tracking and kill/reap on errors; no real network/AGY calls in tests. `cd backend && .venv/bin/python -m pytest tests/test_agy_usage.py tests/core/test_agy.py tests/core/test_proc.py -q`; expect all relevant tests to pass (platform skips allowed).
- [x] **Step 5: Write failing endpoint tests.** Assert unauthenticated access is 401, a LAN session can read it, `refresh=true` reaches the shared service, and changing the saved host path without a restart still uses the running path. Assert response fields match the interfaces, absent-path errors never launch a child, and returned errors expose no raw diagnostics. Assert the service instance is per app and the settings lock is released before `.get()`.
- [x] **Step 6: Wire the service/route and run GREEN.** `create_app` allocates the service; a synchronous settings route returns its model with the existing router session dependency. `cd backend && .venv/bin/python -m pytest tests/test_agy_usage.py tests/api/test_agy_usage_api.py tests/api/test_settings_api.py tests/core/test_agy.py tests/core/test_proc.py -q`; expect all selected tests to pass.
- [x] **Step 7: Commit only Task 1 files.** `git commit -m "feat: expose shared AGY quota snapshot"` after staging the listed Task 1 files. Complete the task's independent review and fixes before Task 2.

### Task 2: Compact navigation panel and visual integration

**Files:**
- Modify: `frontend/src/types.ts` (matching usage interfaces).
- Modify: `frontend/src/services/api.ts` (one typed read helper).
- Create: `frontend/src/components/layout/AgyUsage.tsx` (control, popover, formatting and fetch state).
- Create: `frontend/src/components/layout/AgyUsage.test.tsx`.
- Modify: `frontend/src/components/layout/NavRail.tsx` (insert the component above Settings).
- Modify: `frontend/src/components/layout/NavRail.test.tsx` (entry integration).
- Modify: `frontend/e2e/layout.spec.ts` (panel layout checks).
- Update after verification: `AGENTS.md`, `docs/handoff-detail.md`, `docs/superpowers/plans/2026-10-23-master-plan.md` (concise status/evidence, preserving existing edits).

**Interfaces:**
- Export `AgyUsageLimit`, `AgyUsageGroup`, `AgyUsageSnapshot` matching Task 1 JSON; timestamps are strings, with nullable `checked_at`.
- `getAgyUsage(refresh = false): Promise<AgyUsageSnapshot>` calls `GET /api/settings/agy-usage`, adding `?refresh=true` only when forced, through `request()`.
- `AgyUsage(): JSX.Element` owns the navigation button and nonmodal panel. It needs no project slug, runner or account parameter. Add no new global context/store.

- [x] **Step 1: Write failing component tests.** Assert no request until opening, ordinary read on opening, forced read on Refresh, disabled pending Refresh, and no polling after advancing fake time. Return five rows, then a smaller successful response; assert missing groups/limits disappear and an unfamiliar group/limit remains. Assert initial loading/failure, stale-success response, and a transport failure retaining prior data with a stale notice and unchanged timestamp. A 401 clears the panel data and uses the existing session-expiry message. Assert `0%` is shown, no numeric account-wide percentage appears, and the low-quota cue is set only from observed data at `<=10%`.
- [x] **Step 2: Add reset/interaction assertions, run RED.** Freeze time: a reset 12h44m ahead shows `12h 44m`; exact local time is available through `title`; reset at/past now shows `-` while preserving the percentage. Advance time across a near reset and assert no API call. Assert opening, button toggle, close, Escape, outside click, focus restoration, and no state update from a superseded read after closing/reopening. `cd frontend && npx vitest run src/components/layout/AgyUsage.test.tsx`; expect missing-component/helper failure.
- [x] **Step 3: Implement the interfaces/helper/component.** Use the approved table layout: accessible “AGY usage” button with title/expanded state; title and “Server account · all projects”; columns Limit / Remaining / Resets in; group headers and one row per returned limit. Normalize only the observed weekly/five-hour labels and preserve unknown text. Retain body font size; use existing tokens, flat 1px border, 10px panel radius and 6px controls. Width `360px` capped to viewport space, anchored beside the 208px/56px rail with a viewport height cap and vertical scrolling. Recompute displayed times while open without fetching; at minimum schedule updates each minute and exactly when the nearest reset passes. Bound timers and remove them on close/unmount. Keep percent data untouched when reset passes. Show loading/error/stale copy without hardcoded sample groups, dates or “Check again”.
- [x] **Step 4: Integrate and run GREEN.** Place the component before Settings in `NavRail`; keep the icon-only accessible label at compact widths and existing link order. Add a NavRail test opening it on a non-Pipeline page. `cd frontend && npx vitest run src/components/layout/AgyUsage.test.tsx src/components/layout/NavRail.test.tsx src/components/layout/ProjectShell.test.tsx src/components/layout/QuotaDialog.test.tsx`; expect all selected tests to pass.
- [x] **Step 5: Write layout checks using the existing Playwright fixture.** Mock only the usage endpoint. At Light/Dark × 896/1440px, open the panel and assert five rows, no viewport overflow, panel bounds inside viewport, and reachable Refresh/close controls. Refresh with a smaller set and assert omitted groups vanish. Add a long unfamiliar group/limit and short-height viewport to verify wrapping/scrolling without hiding content. Do not launch real AGY or change live projects.
- [x] **Step 6: Run validation.** `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts -g 'AGY usage'` must pass. Run `npm test` and `npm run lint` once; report any reproduced baseline failure precisely. `cd backend && .venv/bin/python -m pytest -n auto` must pass except independently reproduced documented baseline failures. Use DevTools to inspect the implemented panel in both themes at both widths and verify the visual match, not just the disposable mockup.
- [x] **Step 7: Field-check and record evidence.** If Windows access is available, read the configured `/usage` on the owner's server and verify that the UI groups/percentages match, missing groups are absent, reset dates are local and the endpoint is readable from a normal LAN session. Never print/store credentials or change live runner assignments. If access or deployment is unavailable, explicitly record “Windows field check outstanding”; do not claim deployment. Update the part's status and verification evidence in the listed handoff files, preserving unrelated work.
- [x] **Step 8: Commit only Task 2 changes.** `git commit -m "feat: add compact AGY usage panel"` after staging the listed files. Complete task review and the final whole-branch review, fixing material findings and rerunning only affected checks. Follow the repository integration workflow; never push without the owner's permission.

## Execution handoff

The repository already chooses subagent-driven execution with native Sol agents. Keep that method; do not ask the owner to choose it again. Run the worktree and subagent-driven-development skills at execution time. Each implementer receives this plan, the approved spec and the relevant repository rules; the final reviewer checks the complete feature against both documents. Record actual test results and any remaining Windows/deployment limit before completion.

## Completion record

Completed 2026-11-13 with native Sol implementers, task reviews, one scoped frontend fix/re-review and a clean whole-branch review. Product commits: `5b8d617`, `d6be164`, `9c79e04`; final evidence correction `9e3c9f6`. Merged into local main; not pushed or deployed. Backend: 5,485 passed, nine independently reproduced baseline failures, four skipped. Frontend: 2,033 passed; five final layout checks and build passed. Windows focused copy: 185 passed, one skipped.

The field-check step records a limit rather than a successful live Windows read: the installed AGY command also timed out independently with the owner's plain invocation. Live Windows quota availability, final LAN parity and deployment remain outstanding, as documented in the verification report.
