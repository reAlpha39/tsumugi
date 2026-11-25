# AI Studio Web Runner, Part A: Browser Lifecycle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Provide the host-controlled Python browser service, including safe capture, cancellation and deletion, before exposing a Web translation runner.

**Architecture:** One application-owned thread/event loop attaches to normal Chrome and serializes immutable calls. A provider page adapter handles AI Studio's visible controls; a small journal records only unresolved cleanup. API/agy startup does not import or start Playwright.

**Tech Stack:** Python 3.12+, FastAPI, Python Playwright 1.64.1 as the initial pin, pytest, React/TypeScript and existing frontend tests.

**Spec:** `docs/superpowers/specs/2026-11-24-ai-studio-web-runner-design.md` (approved 2026-11-24).

**Execution status:** Plan only. The owner explicitly requested that implementation not begin after these plans are created (2026-11-24).

## Global Constraints

- Read the spec and `AGENTS.md`. Execute in an isolated worktree; use native Sol implementers/reviewers, never Claude. Ask before pushing.
- Windows desktop Chrome, same user as Tsumugi; `chromium.connect_over_cdp("chrome", no_defaults=True)`. No browser launch, profile copying, external endpoint or browser download.
- Host enablement is off by default. Chrome owns authentication; no cookie/storage-state export or account/credential logging.
- One request at a time across all Web users. FIFO queue wait is at most `timeout_s`; active deadline is separately `timeout_s`; cleanup has 10 additional seconds.
- Raw Mode is on; native website tools are off; terminal output must settle for 800 ms. Structured output follows the call: on with the call's schema, read back off when the call has none (amended 2026-11-25: the runner setting is optional, spec §8.1).
- Capture before deleting through the chat's three-dot menu and confirmation. Never delete another chat, empty Trash, close Chrome or silently discard a captured result after cleanup failure.
- No project database sessions in the worker; cancellation is per request. No implementation of later parts until Task A1's real Windows gate passes.
- The initial pin exists on [PyPI](https://pypi.org/project/playwright/1.64.1/), including Windows wheels. If its Windows gate fails, record the failure and resolve a compatible pin before proceeding; do not silently change browser approach.

## Review Focus

- A backend/Chrome restart between submission and capture must leave cleanup required, not submit Run again (A2/A4).
- Switching runner settings while a call waits must not change that call's captured configuration (A4).
- Stop arriving just before Run must prevent submission; Stop after capture must prevent a later application action (A3/A4; consumer proof in Parts B/C).
- A user changing the owned page must not cause another page's result to be returned or chat to be deleted (A3).
- A stale host acknowledgement must not clear a newer cleanup entry, and a LAN caller must not acknowledge anything (A5).
- A queue timeout is request-scope: it must not latch browser health or look like an outage to consumers (A4).
- The automatic cleanup retry deletes only the exact recorded chat after its ownership check, once, at the next admission (A4).

---

## File structure and shared interfaces

Create `backend/app/web_browser/` with focused `types.py`, `connection.py`, `proof.py`, `journal.py`, `page.py`, `service.py`, and a lazy `__init__.py`. The package has one provider, not a plugin registry. Create `backend/tests/web_browser/` with corresponding tests and `fakes.py`; synthetic DOM/state fixtures belong there, never copied Google account/source data.

The following names are the contract for Parts B/C:

- `types.WebCall`: frozen dataclass with `request_id: str`, `system: str`, `user: str`, `response_schema: str | None` (the JSON text typed into the editor; `None` means structured output off), `model: str`, `reasoning: Literal['low','medium','high']`, `max_output_tokens: int`, `timeout_s: float`, `allow_partial: bool`. Every field is an immutable value, so a queued call needs no copy. The browser layer does not validate reply IDs or fields; it returns settled text, and `WebRunner` (Parts B/C) validates it (spec §8.2).
- `types.WebCapture`: frozen dataclass with `text: str`, `latency_ms: int`, `truncated: bool = False`, `cleanup_warning: str | None = None`.
- `types.WebBrowserStatus`: safe serializable dataclass with `state` from spec §5.3, `enabled: bool`, `reason: str | None`, `queued: int`, `pending_request_id: str | None`. No prompt path, title, account, content or debugger URL in the status response.
- `types.RunnerUnavailable(RunnerError)`: `reason='unavailable'`, `scope: Literal['browser','configuration','request']`, safe message. Extend `translation.runners.Reason` with `unavailable`; API/agy never emit it. `browser` faults latch globally; configuration faults are cached by the complete model/reasoning/output fingerprint; request faults such as queue timeout do not latch global health.
- `service.WebBrowserService(*, enabled: bool, journal_path: Path, adapter_factory=None, clock=time.monotonic)`. Methods: `complete(call: WebCall) -> WebCapture`, `snapshot() -> WebBrowserStatus`, `set_enabled(enabled: bool) -> WebBrowserStatus`, `check() -> WebBrowserStatus`, `disconnect() -> WebBrowserStatus`, `acknowledge_cleanup(request_id: str) -> WebBrowserStatus`, `close() -> None`.
- `page.AiStudioPage` methods, all worker-thread async: `connect() -> None`, `check() -> str` (ready/sign-in/connection state), `generate(call: WebCall, cancel: threading.Event) -> WebCapture`, `recover() -> None`, `disconnect() -> None`. It receives the journal and owns only its newly created page. `generate` includes bounded cleanup in `finally`; `WebCapture.latency_ms` ends at capture, not cleanup.
- `tests.web_browser.fakes.ScriptedStudio`: implements that async adapter interface; controllable completion, disconnect, cleanup, cancellation and thread-recording barriers. `scripted_page` is a local fake of the visible page/locator boundary for page-adapter tests. Neither uses the real Google account.

Use injected adapter/clock/barriers for scheduling tests, not real sleeping or Google's live UI. `complete` registers its request event through `proc.on_cancelled` before queueing; the event is visible to the worker independently of context variables.

### Task A1: Prove Python attachment on Windows

**Files:** Create `backend/app/web_browser/__init__.py`, `types.py`, `connection.py`, `proof.py`; create `backend/tests/web_browser/test_connection.py`; modify `backend/requirements.txt` and `backend/app/translation/runners.py` for the unavailable reason; create `docs/2026-11-24-ai-studio-web-runner-verification.md`.

**Interfaces:** Produces the shared types above, `async attach_chrome() -> ChromeConnection` and `async ChromeConnection.disconnect() -> None`. `ChromeConnection` exposes the existing browser context for owned-page creation only. Playwright imports occur inside attachment. The proof CLI is `python -m app.web_browser.proof`, outputs only `{connected, signed_in, unrelated_tabs_preserved}`, and never generates a model answer.

- [ ] **Step 1:** Add tests with these assertions:

```python
def test_attach_uses_normal_chrome_without_context_overrides(fake_playwright):
    connection = run_attach(fake_playwright)
    assert fake_playwright.cdp_arguments == ('chrome', {'no_defaults': True})
    assert fake_playwright.launch_calls == 0
    disconnect(connection)
    assert fake_playwright.unrelated_tabs_open

def test_missing_playwright_is_an_unavailable_error_with_lazy_import(monkeypatch):
    deny_playwright_import(monkeypatch)
    assert importlib.import_module('app.web_browser.connection') is not None
    assert connection_error().reason == 'unavailable'
```

`run_attach`/`disconnect` are helpers in `test_connection.py` wrapping the async calls, with fake Playwright supplied by the lazy import boundary; `connection_error` attempts attachment and returns the caught error. A5 separately pins whole-app startup without the dependency.

- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/web_browser/test_connection.py -q`; confirm the new contract fails before implementation.
- [ ] **Step 3:** Implement the connection/proof interfaces and pin `playwright==1.64.1`. The service thread must use a Windows asyncio loop supporting subprocess pipes, not inherit Uvicorn's incompatible selector-loop choice. The proof opens/closes one owned AI Studio tab, checks sign-in without printing account text, and disconnects without closing the default context or Chrome.
- [ ] **Step 4:** Run the focused tests. On the owner's Windows desktop, install the pinned dependency into the isolated checkout's venv without `playwright install`, then run the proof after the owner enables Chrome debugging/sign-in. Repeat after Chrome restart and verify an unrelated tab remains open. Record actual Python/package versions and outcomes, no credentials. **Stop this part if attachment/disconnection fails.**
- [ ] **Step 5:** Commit only this task's package/dependency/tests/evidence files: `git commit -m "feat: prove Python attachment to normal Chrome"`.

### Task A2: Own and recover one pending chat

**Files:** Create `backend/app/web_browser/journal.py` and `backend/tests/web_browser/test_journal.py`.

**Interfaces:** Consumes A1 types/connection errors; produces `journal.PendingChat` and `CleanupJournal(path: Path).load() -> PendingChat | None`, `.save(chat: PendingChat) -> None`, `.clear(request_id: str) -> None`. `PendingChat` contains only request ID, non-content ownership title, canonical `/prompts/<id>` path or `None`, creation time and phase (`created|configuring|submitting|generating|captured|cleanup`).

- [ ] **Step 1:** Add `test_journal_rejects_foreign_paths_and_unknown_keys`, `test_clear_requires_current_request_id`, `test_replace_is_atomic`, and `test_corrupt_or_unknown_identity_requires_cleanup`. Assert URL query/token/account/source/response fields cannot be serialized; clearing `old` leaves a pending `new` entry; interruption leaves old or new valid JSON, never half JSON; an unknown saved path cannot trigger a History scan or be silently forgotten.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/web_browser/test_journal.py -q`; confirm RED.
- [ ] **Step 3:** Implement atomic same-directory replacement and a single outstanding entry. Validate canonical provider paths and explicit phases. Record ownership before prompt input and update saved identity as soon as visible. Recover only the exact recorded path with matching ownership title; unknown identity stays cleanup-required for host acknowledgement.
- [ ] **Step 4:** Run the journal and connection tests; all new assertions must pass with no new real browser access.
- [ ] **Step 5:** Commit: `git commit -m "feat: track owned AI Studio chat cleanup"`.

### Task A3: Configure, capture and delete through the visible UI

**Files:** Create `page.py`, `backend/tests/web_browser/fakes.py`, `test_page.py`, and `fixtures/studio.html` (minimal synthetic accessible controls, not a Google DOM snapshot).

**Interfaces:** Consumes `WebCall`, `WebCapture`, `CleanupJournal`, A1 attachment; produces `AiStudioPage` from the shared contract. `generate` emits a capture only after terminal/stable reading; terminal truncation is returned only when `call.allow_partial=True`. Errors map to existing blocked/quota/too_long/timeout or `RunnerUnavailable` as in spec §11.

- [ ] **Step 1:** Add named scripted-page tests with these exact assertions: `test_run_once_after_config_readback` (`run_clicks == 1`, input system/user equal call strings, output cap read back, native tools false); `test_raw_mode_is_idempotent` (an already-checked mode is not toggled); `test_terminal_is_not_enough_until_text_settles` (no capture at 799 ms or from thought/user blocks, valid final capture at 800 ms); `test_saved_schema_allows_property_ordering_only` (added ordering passes, lost required field fails before Run); `test_no_schema_reads_structured_output_off` (`response_schema=None`: the schema editor is never opened, an inherited on state is switched off, and the off state is read back before Run); `test_fenced_reply_without_schema_is_complete` (`response_schema=None`: a reply wrapped in a code fence settles at 800 ms and is captured as complete, not partial; completeness without a schema is the first whole JSON object found by `parse_reply`'s scan); `test_owner_edit_invalidates_capture_and_deletion` (no capture and no Delete on mismatched identity); `test_cancel_before_run_submits_nothing`; `test_delete_uses_menu_and_confirmation` (toast tied to owned chat, not merely an empty page); `test_cleanup_failure_preserves_capture` (same text, warning present, journal retained).
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/web_browser/test_page.py -q`; confirm RED.
- [ ] **Step 3:** Implement the adapter, keeping selectors together. Use the observed controls (`View more actions`, `Toggle viewing raw output`, `Enter a JSON schema`, `Save the current schema`, `System instructions`, `Close panel`, `Enter a prompt`, `Maximum output tokens`), with updated observation if the site changed. Set/verify model, reasoning, schema (or structured output off), tool switches and exact input. Watch owned page identity/settings throughout generation; do not use hidden stores or network payloads. Bound terminal Stop and cleanup inside the 10-second cleanup budget. Preserve the original error or captured result if cleanup fails.
- [ ] **Step 4:** Run page/journal tests; also test strict complete chat-envelope handling versus allowed terminal partial chunks, explicit quota reset parsing, refusal versus sign-in, schema size rejection and a browser disconnect with uncertain submission. Assert no automatic second Run.
- [ ] **Step 5:** Commit: `git commit -m "feat: capture and delete structured AI Studio requests"`.

### Task A4: Serialize calls and implement cancellation/lifecycle

**Files:** Create `service.py`, `backend/tests/web_browser/test_service.py`; extend `fakes.py` only with adapter barriers/clock controls.

**Interfaces:** Consumes A3 adapter, A1 types and A2 journal; produces all `WebBrowserService` methods above. `complete` is synchronous and safe for concurrent job threads; all adapter methods run on the sole worker loop. `WebCall` is immutable, so enqueueing needs no copy. After a cleanup failure, the next admission first retries the journaled deletion once (exact recorded path, same ownership-title check, inside the 10-second cleanup bound): success clears `cleanup_required` and the request proceeds; failure keeps the latch and fails that request as browser-unavailable. An entry with no recorded path is never retried automatically. Check/enable/disconnect/reset run through the same worker; a status GET only reads a snapshot. An enabled new service may make one initial attachment attempt on Check/first call; a failed attempt stays latched until host recovery. Configuration-cache keys include model/reasoning/output settings, and reset on successful Check or changed configuration.

- [ ] **Step 1:** Write the following contract tests (thread barriers, no wall-clock sleeps):

```python
def test_cross_project_fifo_and_config_snapshot(service_harness):
    h = service_harness
    h.submit_blocked('a', model='one')
    h.enqueue('b', model='two')
    h.change_source_config('b', model='changed')
    h.release_all()
    assert h.adapter.started == [('a', 'one'), ('b', 'two')]
    assert h.adapter.max_active == 1
    assert len(set(h.adapter.thread_ids)) == 1

def test_queued_stop_and_active_stop_are_independent(service_harness):
    h = service_harness
    h.submit_blocked('active')
    h.enqueue('queued')
    h.cancel('queued')
    assert h.adapter.submitted == ['active']
    h.cancel('active')
    assert h.adapter.cleaned == ['active']
    assert h.adapter.chrome_closed is False
```

Also pin independent queue/active deadlines (`test_queue_timeout_is_request_scope`: the waiting call raises `RunnerUnavailable(scope='request')`, submits nothing, and the next `snapshot()` is not latched), 10-second cleanup bound, `test_one_automatic_cleanup_retry_before_next_request` (a retried deletion that succeeds lets the next call run; one that fails latches and makes no second retry until host Check), `test_unrecorded_path_is_not_retried`, latched disconnect recovery without resubmission, corrupt journal quarantine and shutdown during generation. Define `service_harness` in `fakes.py` with the methods used above; it drives the real service with `ScriptedStudio`, not a replacement scheduler.

- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/web_browser/test_service.py -q`; confirm RED.
- [ ] **Step 3:** Implement the service using standard-library thread/queue/future primitives and one async worker loop. Register cancellation before admission; wake both queued and active waiters. Catch cancellation without cancelling cleanup itself. A cleanup warning latches browser health before releasing the slot; the one automatic retry happens at the next admission, never by itself in the background. Check does not interrupt an active generation; disable/disconnect cancels admitted/queued work. Store no Chrome PID in process tracking.
- [ ] **Step 4:** Run `tests/web_browser` and the existing process-owner/cancellation tests. Assert no queued call starts after its owner Stop, caller settings mutation cannot affect queued input, configuration-only failures do not poison other models, and closing the service reaps its driver while unrelated Chrome stays open.
- [ ] **Step 5:** Commit: `git commit -m "feat: serialize and cancel Web browser requests"`.

### Task A5: Add application lifecycle and host-only controls

**Files:** Modify `backend/app/core/config.py`, `backend/app/main_app.py`, `backend/tests/core/test_security.py`; create `backend/app/api/web_browser.py`, `backend/tests/api/test_web_browser_api.py`, `backend/tests/web_browser/test_lifecycle.py`.

**Interfaces:** Produces `app.state.web_browser: WebBrowserService` and persisted `Settings.web_browser_enabled: bool = False`. Authenticated `GET /api/settings/web-browser` returns the safe status. Host-only `PUT /api/settings/web-browser` accepts `{enabled: bool}`; `POST .../check`, `POST .../disconnect`, and `POST .../acknowledge` (body `{request_id: str}`) call the matching service methods. Settings apply immediately. Mismatched acknowledgements return 409.

- [ ] **Step 1:** Add parametrized `test_lan_cannot_change_browser_connection` asserting 403 for all four mutations even with LAN host actions on; `test_status_contains_only_safe_fields`; `test_old_settings_start_without_playwright`; `test_stale_ack_preserves_new_pending_chat`; `test_lifespan_disconnects_without_closing_chrome`. Use existing logged-in host/LAN fixtures and an injected fake service; do not connect real Chrome.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/api/test_web_browser_api.py tests/web_browser/test_lifecycle.py -q`; confirm RED.
- [ ] **Step 3:** Construct a lazy service in `create_app`, register the router under `require_session`, and add bounded lifespan teardown. Apply `require_host` to mutations and add them to the existing security route matrix; do not change the Assistant tool allowlist or the ordinary HostBody's restart-only semantics. Persist enablement under the existing settings lock without doing browser I/O under that lock. Keep disabled startup and status reads free of Playwright import/connection.
- [ ] **Step 4:** Run the new tests plus `tests/api/test_settings_api.py`, `tests/core/test_config.py`, `tests/core/test_security.py` and `tests/assistant/test_rights.py`. Assert status reads generate zero model calls and GET never reconnects automatically.
- [ ] **Step 5:** Commit: `git commit -m "feat: add host controls for the Web browser"`.

### Task A6: Show browser readiness in existing settings

**Files:** Create `frontend/src/components/settings/WebBrowserControls.tsx` and its test; modify `HostAccess.tsx`, `frontend/src/types.ts`, `frontend/src/services/api.ts`, and `frontend/e2e/layout.spec.ts` only for the new controls' checks.

**Interfaces:** Export `WebBrowserControls(): JSX.Element`; API helpers `getWebBrowserStatus(): Promise<WebBrowserStatus>`, `putWebBrowserEnabled(enabled: boolean): Promise<WebBrowserStatus>`, `checkWebBrowser(): Promise<WebBrowserStatus>`, `disconnectWebBrowser(): Promise<WebBrowserStatus>`, `acknowledgeWebCleanup(requestId: string): Promise<WebBrowserStatus>`. `WebBrowserStatus` in TypeScript mirrors the safe API shape. Mount host mutations only inside the existing host-only Access section; ordinary runner consumers may show read-only status later.

- [ ] **Step 1:** Add `test_enables_and_checks_browser_without_a_model_call`, `test_cleanup_ack_uses_current_request_id`, `test_failed_enable_restores_previous_value`, `test_busy_status_does_not_expose_other_projects`. Assert accessible names, immediate-save behaviour, separate Check/Disconnect buttons, a clear sign-in/debugging instruction and no endpoint/account inputs. Add Light/Dark narrow-width checks using existing layout helpers.
- [ ] **Step 2:** Run `cd frontend && npx vitest run src/components/settings/WebBrowserControls.test.tsx`; confirm RED.
- [ ] **Step 3:** Implement with existing flat controls/copy conventions. The manual cleanup action says that the owner deleted the pending chat; never present it as successful automatic deletion. Disable duplicate submissions and refuse stale acknowledgements without clearing the warning.
- [ ] **Step 4:** Run focused frontend tests, build and lint; run the targeted Access layout checks. Do not broaden the page redesign.
- [ ] **Step 5:** Commit: `git commit -m "feat: show Web browser readiness in settings"`.

### Task A7: Verify Part A and record the Windows browser gate

**Files:** Update `docs/2026-11-24-ai-studio-web-runner-verification.md`, `docs/known-limits.md`, and the relevant part status in `AGENTS.md` only when this part finishes.

**Interfaces:** Produces a usable host browser service, the exact A1–A6 contracts consumed by Part B, and the recorded structured-off check and schema-gate results (the gate decides whether Web runners may keep Structured output on); no selectable Web translation runner yet.

- [ ] Run `cd backend && .venv/bin/python -m pytest tests/web_browser tests/api/test_web_browser_api.py tests/api/test_settings_api.py tests/core/test_config.py -q` and the affected frontend tests/build/lint. Then run required full backend/frontend/layout checks per `AGENTS.md`; identify baseline failures with evidence rather than rewriting them.
- [ ] On Windows, exercise host enable/check/disconnect, missing login, Chrome restart, owned tab versus unrelated tab, cancellation and pending-cleanup recovery. Use a synthetic structured prompt through the service only after the connection gate passes; delete it through the real menu. Prove the foreign tab and Chrome remain alive. No live project assignments or text changes.
- [ ] **Structured-off check (spec §8.1; blocks Part B).** Through the service, send the actual Draft builder's strings for `daunyasan` #690 from a read-only copy with `response_schema=None`, as the spike did with the schema on. Record that structured outputs read back off, and that `parse_reply` reads the Raw Mode reply with the ID present. Run one synthetic chat-envelope prompt the same way and record whether the reply is fenced and whether the whole envelope lands inside `text` (agy's parser recovers that case; Web's strict decoder does not). Delete the chat through the real menu. If the reply cannot be read, stop and bring it to the owner.
- [ ] **Schema gate (spec §8.1; decides the setting, does not block Part B).** Through the service, with synthetic prompts only, Run one schema per case and record saved/read-back/Run outcome: 100 numbered required string keys; optional properties the model leaves out; string enums; a nested numbered map like `term_notes`; an array of objects like Judge ask options; the flat app-action envelope (`kind` enum, tool-name enum, optional `tool`/`args`/`text`, no `anyOf`); `propertyOrdering` added on save. Every chat is deleted through the real menu. If any case is refused, bring the measured shape to the owner, who keeps Structured output off on Web runners until it is settled; do not work around it.
- [ ] **Autosave probe (spec §10; owner decision).** Record whether AI Studio still has an Autosave setting and, with the owner switching it, whether a Run chat with Autosave off appears in History or Google Drive. Restore the owner's setting afterwards. Deletion stays mandatory in this design whatever the result; bring the finding to the owner, who decides whether to amend cleanup.
- [ ] Record exact results, unresolved limitations and baseline failures; do not claim Python/Windows success from the Mac spike. Finish the normal task/whole-part review before integration. Commit evidence/status updates without pushing.

**Next:** `2026-11-24-ai-studio-web-runner-b-consumers.md`.

**Planning self-review:** Spec §§5/7/10/11 are assigned to A1–A5; settings presentation to A6; Windows proof, the §8.1 structured-off check and schema gate, and evidence to A1/A7. The seven Review Focus cases have tests in their named tasks, and shared type definitions precede their consumers. This is a plan, not an execution record.
