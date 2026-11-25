# AI Studio Web Runner, Part C: Assistant and Extraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the approved full scope by supporting Assistant and app-managed agent extraction through Web without changing tool rights or approval policy.

**Architecture:** Each model step returns one app-action envelope (as a schema when the runner's Structured output setting is on, by the protocol instruction alone when it is off); Tsumugi executes the requested tool through its existing loop. A shared chat factory injects Part A's browser service. Every step captures and deletes its remote chat before returning to the app, so tools and owner approval never reserve the browser queue.

**Tech Stack:** Python 3.12+, the existing `ChatRunner` protocol and tool loops, Python Playwright from Part A, pytest and existing React/Vitest/Playwright UI tests.

**Spec:** `docs/superpowers/specs/2026-11-24-ai-studio-web-runner-design.md` (approved 2026-11-24).

**Execution status:** Plan only. The owner explicitly requested that implementation not begin after these plans are created (2026-11-24).

## Global Constraints

- Parts A/B and their field gates pass first. Read their exact shared interfaces; do not create another browser service or queue.
- One model step requests at most one app action. Google-native tools remain off; all execution, permissions, file roots, network restrictions and approval cards remain in Tsumugi.
- Envelope is `kind=tool` with allowed `tool` and JSON-object-encoded string `args`, or `kind=answer` with nonempty `text`. No executable tool call from partial JSON or invalid arguments.
- The Web transcript carries complete tool definitions and existing messages. Apply only the consumer's current history/result trimming; do not inherit agy's command-line cap or 3,000-character result truncation.
- Raw Mode, output cap, 800 ms terminal stability and capture-before-deletion remain as approved. Structured output follows the runner's setting (amended 2026-11-25: optional, spec §9). `allow_partial=False` for chat/tool calls.
- One Web connection is shared with Pipeline/Reference. Cleanup warning is not permission to repeat a tool action; a later step fails unavailable until cleanup is resolved.
- Preserve API/agy chat behaviour and native agy extraction. Extraction remains limited to its current eligible engines and ordinary host/LAN rights.
- Use isolated worktrees and native Sol task/whole-branch reviewers. No push without asking; no live project assignments or game writes for verification.

## Review Focus

- A user-facing answer containing a JSON-looking tool example must remain an answer, never become an executable action (C1).
- A lookup returning more than 3,000 characters in the current turn must reach Web intact under existing consumer limits (C1/C2).
- A pending Assistant approval must release Chrome so a Pipeline request can run; resuming must not execute the approved action twice (C3/C5).
- Extraction Stop/deadline can land while a model call waits behind another project; no tool or import may follow (C4).
- Cleanup failure after a valid action must preserve its outcome and warn, while blocking the next browser generation rather than replaying the action (C2–C5).

---

## File structure and interfaces

- Create `backend/app/translation/app_protocol.py` for Web's app-action schema/render/strict decoder and the small argument-decoding helper shared with agy where safe. Do not move or rewrite agy's existing renderer/history logic.
- Functions: `reply_schema(tool_names: Sequence[str]) -> dict`; `render_chat_request(req: ChatRequest) -> tuple[str, str]`; `parse_web_reply(text: str, tools: Sequence[dict]) -> tuple[str | None, ToolCall | None]`; `decode_tool_args(raw: object) -> tuple[dict | None, str]` (same behaviour as today's agy `_args`).
- `render_chat_request` returns `req.system + app-action instructions` as system and `json.dumps({'messages': req.messages, 'tools': req.tools}, ensure_ascii=False)` as user. Full function argument schemas travel as data. No extra trimming occurs here.
- Extend Part B `WebRunner` with `chat(req: ChatRequest, on_retry: RetryHook | None = None, on_text: Callable[[str], None] | None = None) -> ChatResult`. Append `cleanup_warning: str | None = None` to `ChatResult`. One call to Part A `complete` with `response_schema=schema_text(reply_schema(tool_names))` when `config.structured_output` is on, else `None`; `chat` validates the envelope itself with `parse_web_reply` (no numbered-ID map). Do not publish partial JSON/thoughts through `on_text`.
- Create `backend/app/translation/chat_factory.py`: `chat_runner_named(settings: Settings, name: str, *, web_browser: WebBrowserService | None = None) -> ChatRunner`. It selects API, agy-chat or Web explicitly; batch remains refused. API alone looks up a key. A missing Web service is an unavailable error.
- Extend `assistant.engine.resolve_chat_runner(settings, *, web_browser=None)` to delegate to the factory while retaining its current missing-runner errors. The engine passes the service from `app.state`.
- Extend `extracting.start_extract(ctx: ProjectContext, settings: Settings, *, web_browser: WebBrowserService | None = None) -> int`, `run_extract(ctx: ProjectContext, settings: Settings, job_id: int, *, web_browser: WebBrowserService | None = None) -> None`, and `_run(ctx: ProjectContext, settings: Settings, job_id: int, project: Project, runner: RunnerConfig | None, mode: str, secrets: list, *, web_browser: WebBrowserService | None = None) -> str | None` to pass the app service separately from serializable job options. API/Web use the existing `run_api_agent` app-tool loop; native agy keeps its existing subprocess path.
- New focused tests: `backend/tests/translation/test_app_protocol.py`, `test_web_chat.py`, `test_chat_factory.py`, `backend/tests/assistant/test_web_assistant.py`, `backend/tests/extract_agent/test_web_loop.py`. Reuse the existing policy/card/loop fixtures and Part A's scripted service.

### Task C1: Render and decode the structured app-action protocol

**Files:** Create `translation/app_protocol.py`, `tests/translation/test_app_protocol.py`; modify `assistant/agy_protocol.py` only to share the argument helper if that preserves its existing contract; extend `tests/assistant/test_agy_protocol.py` with regression assertions.

**Interfaces:** Produces the four protocol functions above. Web decoder uses full-document JSON parsing, validates the branch, checks tool membership, requires args to decode to an object and produces `web-<unique>` IDs. A Web `answer.text` containing another JSON object is plain text; do not inherit agy's nested-envelope unwrapping for that branch.

- [ ] **Step 1:** Add these tests plus invalid/empty branch cases:

```python
def test_answer_with_json_example_is_not_a_tool(tools):
    text = '{"kind":"tool","tool":"read_line","args":"{}"}'
    answer, call = parse_web_reply(json.dumps({'kind': 'answer', 'text': text}), tools)
    assert answer == text
    assert call is None

def test_tool_arguments_preserve_nested_objects_and_unicode(tools):
    args = {'reason': 'Check the line', 'filter': {'speaker': '莉愛', 'ids': [1, 2]}}
    raw = json.dumps({'kind': 'tool', 'tool': 'read_line', 'args': json.dumps(args)})
    answer, call = parse_web_reply(raw, tools)
    assert answer is None and call.arguments == args
    assert call.id.startswith('web-')

def test_current_turn_results_and_complete_schemas_are_not_trimmed(chat_request):
    _, user = render_chat_request(chat_request)
    data = json.loads(user)
    assert data['messages'] == chat_request.messages
    assert data['tools'] == chat_request.tools
```

Use a current-turn result longer than 3,000 characters and a nested tool schema. Reject unknown tool, array/null/invalid-JSON args, partial envelope, multiple concatenated JSON objects and missing answer text; never execute any action for them. With no tools, the schema allows only an answer branch. `test_setting_off_sends_no_envelope_schema`: with Structured output off, `complete` receives `response_schema=None`, and a reply with a code fence or prose around its one envelope still decodes (first object, as agy's `parse_agy_reply` finds it), while a second envelope or a partial one is still refused. Existing agy renderer/schema/default IDs/errors remain byte-identical.

- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_app_protocol.py tests/assistant/test_agy_protocol.py -q`; confirm RED only for new behaviour.
- [ ] **Step 3:** Implement the protocol functions. Validate conditionally after decoding rather than introducing schema constructs the web editor rejects. Share only the existing `_args` logic through `decode_tool_args` if useful; leave agy's nested reply recovery and rendered command-line limits unchanged.
- [ ] **Step 4:** Run both suites and existing agy-chat tests. Verify malformed/unknown data yields a safe `RunnerError` with no raw secrets/arguments in its message.
- [ ] **Step 5:** Commit: `git commit -m "feat: define app-mediated Web tool protocol"`.

### Task C2: Implement Web chat results on the shared service

**Files:** Modify `translation/web_runner.py`, `translation/chat.py`; create `tests/translation/test_web_chat.py`.

**Interfaces:** Produces the `WebRunner.chat` signature and optional `ChatResult.cleanup_warning` above. Consume Part A `WebCall`/`WebCapture` and C1 protocol functions. Each call uses fresh chat data, the runner's captured config and `allow_partial=False`. Existing consumers receive a tuple containing zero or one `ToolCall`.

- [ ] **Step 1:** Test `test_web_chat_answer`, `test_web_chat_tool`, `test_web_chat_has_no_partial_stream`, `test_web_chat_uses_no_agy_cap`, `test_web_chat_rejects_terminal_partial_envelope`, `test_web_chat_cleanup_warning_preserves_tool_once`. Assert model/latency match the capture, token/cost fields are `None`, exactly one `complete` is called, `_api_key` is absent/None and a long already-trimmed transcript reaches the service intact. A warning preserves the same tool ID/arguments and the service latch, not another model call.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_web_chat.py -q`; confirm RED.
- [ ] **Step 3:** Implement `chat`. Decode only the final complete capture; ignore `on_text` for partial generation as agy does. Let the existing engine store/show the final answer. Do not add an internal model retry or execute tools in this class.
- [ ] **Step 4:** Run Web translate/chat/protocol tests plus existing API chat and agy-chat suites. Confirm the appended default result field preserves positional legacy callers.
- [ ] **Step 5:** Commit: `git commit -m "feat: support Web chat and tool envelopes"`.

### Task C3: Resolve Web chat for the Assistant without changing rights

**Files:** Create `translation/chat_factory.py`; modify `assistant/engine.py`, `api/assistant.py`, `api/settings.py`, `assistant/tools/line_repair.py`; create `test_chat_factory.py`, `tests/assistant/test_web_assistant.py`; extend existing card/rights/usage/end-to-end tests.

**Interfaces:** Produces `chat_runner_named` and the keyword-only `resolve_chat_runner` injection above. Remove Part B's temporary Web Assistant refusal. The shared Assistant validity helper from B4 (used by `api/assistant.py:runner_state`, which gates turn start, and by the `api/settings.py` Assistant view) reports a saved non-batch Web runner as valid. The turn-start secrets tuple (`api/assistant.py:116`) keeps the access token and looks up a key for API only. Surface `ChatResult.cleanup_warning` as a separate ordinary Assistant note; preserve optional warnings returned by line-repair tools instead of dropping them in `_outcome`.

- [ ] **Step 1:** Add factory tests for each kind, missing Web service, unchanged API key handling and batch refusal. `test_web_assistant_turn_starts` posts a message through the real Assistant route with a saved Web runner and gets no 409. Assistant tests cover lookup → answer, protected write approval, allow/deny continuation, invalid action, normal max-tool count and Stop after capture. `test_assistant_tool_can_call_web_retranslation_without_deadlock` uses the same service for the outer chat and its approved line-repair tool's inner translation; assert exactly one action and queue release between calls. Assert the existing policy/rights matrix is unchanged, no browser enable/check action is available as a model tool, and no second model/action call is made merely because cleanup warned.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_chat_factory.py tests/assistant/test_web_assistant.py tests/assistant/test_rights.py -q`; confirm new cases fail before integration.
- [ ] **Step 3:** Resolve through the shared factory and pass `app.state.web_browser`. Keep the tool registry, policy, snapshot checks, cards and stop checks intact. Capture cleanup warnings before tool execution, write a safe note once, and let the next attempted model step fail unavailable if cleanup is still pending. Do not reinterpret this as an EmptyAnswer retry.
- [ ] **Step 4:** Run the new tests plus `tests/assistant` and `tests/api/test_settings_api.py`. Verify agy-specific errors and API behaviour remain unchanged.
- [ ] **Step 5:** Commit: `git commit -m "feat: connect Assistant to the Web runner"`.

### Task C4: Route Web extraction through the existing app tool loop

**Files:** Modify `backend/app/extracting.py`, `backend/app/api/extract.py`, `extract_agent/loop.py`; create `tests/extract_agent/test_web_loop.py`; extend `tests/test_extracting.py`, `tests/api/test_extract_api.py`, `tests/extract_agent/test_loop.py`.

**Interfaces:** Produces the extraction keyword-only service injection above. API/Web use `chat_runner_named`; `write_instructions(..., api=True)` means the existing app-mediated instructions for both. Keep the old parameter name and native agy branch to avoid unrelated churn. Job options hold the runner config but never the service/browser. Web does no key lookup. Existing access-token/result scrubbing applies to Web's app-tool transcript too. Concretely in `extracting.py`: remove B4's refusal from `start_extract` (the agy check at `:296` stays for agy and no runner only); `run_extract` (`:324`) starts `secrets` with the access token for API and Web; `_run` (`:354`) takes the app-managed branch for API and Web, with only API appending a key.

- [ ] **Step 1:** Test lookup/result loop, approval-required program allow and deny, unknown/malformed tool, queue Stop, active deadline, callback cleanup, and no import after cancellation/failure. Assert Web never invokes `agy_command`, never reads an API key, scrubs the access token from a failure message (`test_web_extract_failure_scrubs_access_token`), uses the same `TOOL_SCHEMAS`/Roots/run-tool policy and preserves engine eligibility. An action completed before a cleanup failure is not repeated; the next Web step fails unavailable and output checks follow the ordinary failed-run path.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/extract_agent/test_web_loop.py tests/extract_agent/test_loop.py tests/test_extracting.py tests/api/test_extract_api.py -q`; confirm RED for Web cases.
- [ ] **Step 3:** In `api/extract.py`, pass `functools.partial(extracting.start_extract, web_browser=request.app.state.web_browser)` to the existing `_host_action` wrapper, retaining its host checks/error mapping; do not add browser parameters to unrelated patch actions. Pass the service into the extraction thread through `kwargs`. Choose the app-managed branch explicitly for API/Web; use the shared chat factory, preserve existing transcript trimming, stop owner/deadline and approval logic, and log cleanup warnings separately from model summaries. Keep API's credential lookup and agy's native subprocess tracking unchanged.
- [ ] **Step 4:** Run extraction/API/rights/run-tool suites. Assert no replay after timeout/cleanup, no native website tools and no broadened file/network/host permissions. Do not perform a real extraction in these tests.
- [ ] **Step 5:** Commit: `git commit -m "feat: support Web in app-managed extraction"`.

### Task C5: Enable the final pickers and prove cross-consumer behaviour

**Files:** Modify `frontend/src/components/settings/AssistantSettingsForm.tsx`, `components/projects/GetScriptsPanel.tsx` and their tests to remove temporary guards; extend `backend/tests/assistant/test_web_assistant.py`, `tests/extract_agent/test_web_loop.py`, `tests/translation/test_web_consumers.py`; update `frontend/e2e/layout.spec.ts` only for affected controls.

**Interfaces:** Web is now selectable throughout the spec's consumer table. It is always the same injected application service. Ordinary authenticated LAN use is allowed after host opt-in; browser administration remains host-only and extraction still needs its existing host-action authorization.

- [ ] **Step 1:** Add `test_pipeline_can_run_while_assistant_awaits_approval` and `test_approval_resume_does_not_repeat_the_action`. Use the real Assistant/card and Pipeline entry points with the same scripted service, not separate fake queues. Assert active generation count never exceeds 1, Pipeline can finish while a card waits, resumed/denied action counts are correct and per-owner cancellation does not affect another consumer. Add UI tests selecting Web for Assistant/extract and disabled-batch behaviour remaining intact.
- [ ] **Step 2:** Run these new cases; confirm RED for any remaining picker/capability guard before removing it.
- [ ] **Step 3:** Remove only temporary guards whose C3/C4 capabilities now pass. Wire optional status/warning copy through existing UI conventions, with no API-key/endpoint fields or new approval flow.
- [ ] **Step 4:** Run focused backend/frontend tests, build, lint and relevant Light/Dark desktop/phone layout checks. Verify all consumers in spec §4 resolve the same service instance and no fallback branch silently changes to API/agy.
- [ ] **Step 5:** Commit: `git commit -m "feat: enable Web runners across all consumers"`.

### Task C6: Verify the full feature and finish the handoff

**Files:** Update `docs/2026-11-24-ai-studio-web-runner-verification.md`, `docs/known-limits.md`, `AGENTS.md`, and the part status in `docs/superpowers/plans/2026-10-23-master-plan.md` when integration actually finishes.

**Interfaces:** Completes the approved full scope; no optional consumer is silently left unsupported. Previously recorded Part A/B results remain evidence, not a substitute for C's tool-loop checks.

- [ ] Run all focused new suites, existing `tests/assistant`, `tests/extract_agent`, extraction/API and affected translation suites, then required full backend/frontend/build/lint/layout checks. Document baseline failures and obtain the repository's final whole-branch review with native Sol before integration.
- [ ] On disposable Windows copies, perform spec §13 field checks 6–10: Assistant read/answer/action/allow/deny/Stop, app-managed extraction tool/approval/deadline/output checks, competing consumers, queued cancellation, browser loss, forced cleanup failure and recovery. The owner handles direct Chrome sign-in/consent. Verify every owned chat is deleted or explicitly flagged pending, and unrelated Chrome remains open. Do not change live assignments/translations or exhaust a live quota for a test.
- [ ] Record real results and limits. Update the master-plan/AGENTS status only to match actual implementation, review, merge/deployment and field-check state. Commit the final handoff; no push or deployment without the owner's authorization.

## Plan self-review record

Completed during plan authoring: checked cross-part types/signatures, a RED → GREEN → commit sequence for each code task, the Review Focus tests in each plan and this coverage map. Amended after review (2026-11-24): schema gate, queue-timeout rule, `api/assistant.py` and the extraction start/secrets/branch lines; then schema as JSON text, one key check in `WebRunner`, no `expected_ids`, one automatic cleanup retry, the Autosave probe, Overview usage and the B2/B3/B5 split. Amended 2026-11-25 (owner: "just make it optional"): structured output is the runner's optional setting, the structured-off check is added to A7, and B3a/B3b moved out to API structured output part 2. Keep the plans as one dependency chain, not parallel implementation against unstabilized interfaces.

| Approved spec requirement | Owning tasks |
|---|---|
| Windows/Python proof, dependency and Chrome preservation | A1, A4, A7 |
| Host opt-in, safe status, check/disconnect/acknowledgement | A4–A6 |
| Single FIFO, config snapshot, cancellation and lifecycle | A3–A5, C5 |
| Raw Mode, optional structured output, exact input and stable final capture | A3, B1, B8, C1 |
| Structured-off check before Part B; schema gate deciding the setting | A7 |
| Owned deletion, journal recovery and cleanup warnings | A2–A5, B5a/B5b/B7, C2–C4 |
| Runner defaults, API-key isolation, groups and capability guards | B1, B4/B6, C3/C5 |
| Pipeline/naming schemas (built by API structured output; Reference/audit untyped until its part 2) and unchanged shared budgets | B1, B4, B7 |
| All non-chat factories, saves, QC and Studio | B4/B5a/B5b/B7/B8 |
| Unavailable, queue timeout, quota/refusal/size distinction and fallback lifetime | A3/A4, B5a/B5b |
| App tool envelopes, strict decoding and unchanged agy | C1/C2 |
| Assistant tools, approvals, reentrant calls and rights | B4 (interim refusal), C3/C5 |
| App-managed extraction, approvals, limits and safe import | B4 (interim refusal), C4/C6 |
| Overview usage label for Web | B7 |
| Full regressions, field checks, final review and handoff | A7, B8, C6 |

No production code, dependency installation, browser generation or product-test execution is part of this plan-writing turn. Implementation remains stopped at the owner's explicit request.
