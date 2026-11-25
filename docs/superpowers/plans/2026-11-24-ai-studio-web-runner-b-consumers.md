# AI Studio Web Runner, Part B: Pipeline and Reference Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Web usable for every existing non-chat runner consumer, sending the existing request schemas when its Structured output setting is on, with normal save/QC/fallback behaviour.

**Architecture:** The builders that already attach response-schema metadata keep it; the rest run prompt-only, as on agy. A thin `WebRunner` uses Part A's single browser service and returns existing reply objects. Explicit factory injection makes every route share the same service; no module-global browser singleton or generic provider registry.

**Tech Stack:** Python 3.12+, SQLAlchemy, pytest, React/TypeScript/Vitest and the browser service from Part A.

**Spec:** `docs/superpowers/specs/2026-11-24-ai-studio-web-runner-design.md` (approved 2026-11-24).

**Execution status:** Plan only. The owner explicitly requested that implementation not begin after these plans are created (2026-11-24).

## Global Constraints

- Part A and its real Windows/Python gate must pass first, including the A7 structured-off check (spec §8.1). The A7 schema gate decides whether Web runners may keep Structured output on; a shape it refused is an owner decision, not a workaround. Read its shared interfaces and the spec before implementing.
- Web defaults: High reasoning, 30 lines per call, 600-second timeout, 65,536 output tokens, parallel fixed at 1. Output range 1–65,536; lines range 1–100. No key/base URL/batch; JSON mode fixed on. Structured output (`structured_output`) is optional, on for a new Web runner (amended 2026-11-25, owner: "just make it optional").
- Schema metadata must not change API/agy system or user bytes. Preserve existing Escalate/Judge/Reference/audit shared budgets and batching.
- When a schema is sent, all numeric request IDs are explicit required schema keys. Preserve optional term notes, Judge asks, suggestions and audit renderings; do not force non-empty straightforward notes or fabricate edits.
- Only terminal partial replies may use the existing tolerant parser. Ordinary saves, guards, QC, owner locks and explicit single-line user-action semantics remain unchanged.
- An unavailable browser never walks a source-line retry ladder. Existing independent fallback may answer each original request once until host recovery; same-browser fallback is not independent for a browser-wide outage.
- A queue timeout (`RunnerUnavailable(scope='request')`) fails only its own request: no ladder, no fallback, no latch, no job halt by itself; its lines stay untouched, it is logged once and counts toward existing failure streaks (spec §11).
- A cleanup warning preserves the captured result, visibly reports cleanup required and blocks subsequent Web requests unless Part A's one automatic deletion retry succeeds at the next admission; it must not cause regeneration.
- Native Sol task/whole-part review, isolated worktree, no push without asking. Production game passages remain outside tracked fixtures.

## Review Focus

- With the setting off, or for an untyped request (Reference proposals, Scan judges, the term audit), Web sends no schema and runs no key check; Reference's local numbering and audit's nested sample IDs must parse as they do on agy (B1/B7).
- A latched outage during a long job may route later chunks to an existing paid fallback; do not reconnect, replay successes or change saved assignments (B5a/B5b).
- Scripts/Triage single-line actions use the same factories but lack a Job log; report cleanup warnings without throwing away their successful result (B4/B5b/B7).
- A stale custom prompt/schema or unsupported Web capability must fail clearly instead of being interpreted as API or native agy extraction (B1/B4/B6). Today `extracting.py:354` sends any non-API kind to the native agy branch, and `api/assistant.py:64` reports anything but API/agy as "no assistant runner set" (B4).
- Contention behind another project, Studio or the Assistant must not halt a long job or spend paid fallback (B5a/B5b).

---

## File structure and shared interfaces

- `backend/app/translation/response_schemas.py` exists (amendment below): small schema constructors, no browser/database lookup or prompt inference. `numbered_schema(ids: Iterable[int], item: dict) -> dict` and `map_schema(keys: Iterable[int], value: dict) -> dict` enumerate string keys without `additionalProperties`. An optional map with no possible keys is left out of its item schema by the caller; `map_schema` refuses an empty key set rather than emitting an empty object (spec §8.1). `schema_text(schema: dict) -> str` returns `json.dumps(schema, ensure_ascii=False, separators=(',', ':'))` with key order kept (numbered keys stay in line order); builders attach only this text.
- `ChunkRequest.response_schema: str | None = None` exists (JSON text, so the frozen request stays hashable and truly immutable). Extend `RunnerResult` with `cleanup_warning: str | None = None`.
- Create `backend/app/translation/web_runner.py`: `WebRunner(config: RunnerConfig, browser: WebBrowserService)`, attributes matching `Runner`, and `translate(req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult`. It copies config on construction, assigns `author='web:'+config.model`, makes one `WebCall`, and never queries project data. It decides the call's schema by the `ApiRunner._schema` rule, shared rather than copied: the request's schema only when `config.structured_output` is on and the request carries one, else `None`. Only when a schema is sent does it refuse, with a plain `RunnerError` and no browser call, a schema whose top-level `properties` keys differ from `str(id)` for `req.line_ids`. It alone validates replies after capture (spec §8.2); a reply sent without a schema goes to `parse_reply` as agy's does. The browser layer only returns settled text.
- Extend `RunnerConfig` with `type='web'` and `max_output_tokens: int | None = None`; Web omissions normalize to the exact defaults above (including `structured_output=True`) before ordinary field defaults are applied. Non-Web defaults remain unchanged and ignore this Web-only setting.
- Factory signatures: `runner_named(settings: Settings, name: str, *, web_browser: WebBrowserService | None = None) -> Runner`; `runner_for(settings: Settings, project: Project, stage: str, *, web_browser: WebBrowserService | None = None) -> Runner`; `prepare_runner_for(settings: Settings, project: Project, *, web_browser: WebBrowserService | None = None) -> Runner`. Existing callers without Web remain source-compatible; a Web factory without its injected service raises `RunnerUnavailable`, never instantiates its own service.
- Create `backend/tests/translation/test_web_runner.py`, `test_web_consumers.py`, `test_web_unavailable.py`; reuse existing real-consumer fixtures and fake browser service.
- For successful no-Job actions, add optional `cleanup_warning` to their response bodies/types, not to stored line text. Existing fields/shape remain compatible (`retranslate`: line object plus optional field; `autofix`: existing envelope plus optional field). Studio Try cells gain the same optional warning.

> **Amended 2026-11-24 (structured output on API runners, `plans/2026-11-24-api-structured-output.md`):** the schema core and the B2a and B2b builder schemas are built. `ChunkRequest.response_schema`, `response_schemas.py` (`numbered_schema`, `map_schema`, `schema_text`, `typed`, `translation_item`, `speaker_item`, `ask_item`, `new_form_item`, `review_item`, `judge_item`) and the schema-key check (`ApiRunner._schema`) exist, with tests in `tests/translation/test_request_schemas.py`. The names differ from those planned below: `review_item(*, restore, judge_on, new_form=False)`, and `ask_item()` takes no entry ids (`entry` is an integer). Web reuses them; if the A7 gate refuses a shape they use, adjust the shared helper for all runners. B1's Web runner work and everything after remain. **Amended 2026-11-25:** structured output is optional on Web (spec §8.1), so B3a and B3b moved out (see below) and Part B has seven tasks.

### Task B1: Configure Web and adapt captured replies

**Files:** Modify `backend/app/core/config.py`, `translation/runners.py`, `api/settings.py`; create `web_runner.py`; test `tests/core/test_config.py`, `tests/api/test_settings_api.py`, `test_web_runner.py`.

**Interfaces:** Produces the config, request/result, schema-core and `WebRunner` interfaces above; consumes Part A `complete(WebCall) -> WebCapture` and `RunnerUnavailable`.

- [ ] **Step 1:** Add the following assertions, plus parametrized invalid-setting cases:

```python
def test_web_defaults_and_old_runner_defaults():
    web = RunnerConfig(name='web', type='web', model='gemini-4-neon')
    assert (web.reasoning, web.chunk_size, web.timeout_s) == ('high', 30, 600)
    assert (web.max_concurrency, web.max_output_tokens, web.structured_output) == (1, 65536, True)
    old = RunnerConfig(name='old', model='m', base_url='http://localhost')
    assert (old.timeout_s, old.structured_output) == (120, False)

def test_capture_warning_is_not_a_retry(fake_browser, typed_request, web_config):
    fake_browser.result = WebCapture('{"690":{"text":"Hello","note":""}}', 16000,
                                     cleanup_warning='Chat needs cleanup')
    result = WebRunner(web_config, fake_browser).translate(typed_request)
    assert result.replies[690].text == 'Hello'
    assert result.cleanup_warning == 'Chat needs cleanup'
    assert len(fake_browser.calls) == 1
    assert result.tokens_in is result.tokens_out is result.cost is None

def test_schema_keys_must_match_line_ids(fake_browser, web_config):  # web_config has structured_output on
    req = ChunkRequest('s', 'u', (690, 702), response_schema=schema_text(
        numbered_schema([690], {'type': 'string'})))
    with pytest.raises(RunnerError):
        WebRunner(web_config, fake_browser).translate(req)
    assert fake_browser.calls == []

def test_no_schema_when_setting_off_or_request_untyped(fake_browser, typed_request, untyped_request, web_config):
    fake_browser.result = WebCapture('{"690":{"text":"Hello","note":""}}', 16000)
    off = web_config.model_copy(update={'structured_output': False})
    assert WebRunner(off, fake_browser).translate(typed_request).replies[690].text == 'Hello'
    WebRunner(web_config, fake_browser).translate(untyped_request)
    assert [call.response_schema for call in fake_browser.calls] == [None, None]
```

Explicit invalid values include parallel 2, output 0/65,537/noninteger, nonfinite/nonpositive timeout, reasoning default/off, nonempty URL, batch true and JSON mode false. Key PUT refuses Web, a Web view never looks up a key, API/agy omission decoding stays as before. Saving `structured_output` stays refused on agy and on API with JSON mode off, and is allowed on Web. A request without a schema reaches `complete` with `response_schema=None`; terminal partial content recovers only complete entries and records bounded diagnostics.

- [ ] **Step 2:** Run the named new tests and affected config/settings suites; confirm the new contracts fail before implementation.
- [ ] **Step 3:** Implement the interfaces. Web sends a schema only by the `ApiRunner._schema` rule; allow `structured_output` on Web in `api/settings.py` `put_runners`. No request-text modification or internal retry. Preserve `review`, `restore` and `note_optional` parser flags. Capture latency/unknown usage faithfully; never mistake UI total tokens for API usage. Keep existing API/agy encoding/parsing tests unchanged.
- [ ] **Step 4:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_request_schemas.py tests/translation/test_web_runner.py tests/core/test_config.py tests/api/test_settings_api.py tests/translation/test_runners.py tests/translation/test_agy_runner.py -q`; all new assertions pass.
- [ ] **Step 5:** Commit: `git commit -m "feat: configure and parse Web runner calls"`.

### Tasks B2a–B3b: built elsewhere or moved out (2026-11-25)

B2a and B2b were built by API structured output (see the amendment above): the pipeline stages and speaker naming carry schemas, and Web sends them when its Structured output setting is on. B3a and B3b (Reference proposals, Scan judges, the term audit) moved out with the owner's 2026-11-25 change: they are API structured output part 2, shared by both runner kinds. Web runs those requests prompt-only until then, so nothing in this plan waits on them. Their task text is in git history (`36c4a810`). Checkpoint B-1 went with them.

### Task B4: Inject the shared service into all non-chat factories

**Files:** Modify `translation/pipeline.py` factory functions, `translation/prepare.py:prepare_runner_for`, `api/jobs.py`, `api/setup.py`, `api/lines.py`, `api/prompts.py`; update `api/settings.py`, `api/assistant.py`, `assistant/engine.py`, `extracting.py` only to refuse not-yet-enabled Web chat/extraction explicitly; create `test_web_consumers.py`, extend `test_runner_named.py`, `tests/test_extracting.py` and the Assistant API tests.

**Interfaces:** Produces the three factory signatures in the shared interface section. Every app route passes `web_browser=request.app.state.web_browser` (or `app.state...` in helper calls). Existing background jobs receive the already-constructed runner and no new app/database objects. `prompt_limit` reports no additional Web transport cap while builders retain their existing shared budgets.

- [ ] **Step 1:** Add `test_all_nonchat_routes_use_the_app_browser` across run/job/setup/audit/name/Studio/retranslate/autofix entry points; `test_two_web_names_share_one_service`; `test_missing_service_never_creates_a_global_browser`; `test_web_cannot_fall_through_to_api_or_native_agy`; `test_api_agy_factory_calls_are_unchanged`; `test_web_extract_refused_before_job_row` (the refusal comes from `extracting.start_extract` right after `resolve_extract_runner`, before the agy check at `extracting.py:296` and before any `Job` row is written; no thread starts, no agy command is built); `test_web_assistant_refused_with_capability_message` (a saved Web Assistant runner gives a clear "not supported yet" 409 from `api/assistant.py` and the settings view, not "no assistant runner set"). Assert the fake service receives the request once, with its schema when the setting is on and the request is typed and `None` otherwise, and no key lookup occurs for Web.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_runner_named.py tests/translation/test_web_consumers.py -q`; confirm RED.
- [ ] **Step 3:** Implement the explicit keyword-only injection. Update all callers found by `rg -n 'runner_named\(|runner_for\(|prepare_runner_for\(' backend/app`. Keep API/agy wrappers/signatures backward-compatible. Until Part C lands, choosing Web for Assistant/extraction returns a clear capability error instead of an API/native-agy call; no browser-based tool execution is implemented here. Put the Assistant validity rule in one helper used by both `api/assistant.py:runner_state` and the `api/settings.py` Assistant view, so C3 changes it once.
- [ ] **Step 4:** Run the factory/consumer tests and the affected API tests. Verify existing authenticated LAN entry points retain their current rights and host setup remains host-only.
- [ ] **Step 5:** Commit: `git commit -m "feat: route translation consumers through shared Web service"`.

### Shared rules for B5a–B5b

Consume `RunnerUnavailable.scope` and `RunnerResult.cleanup_warning`; produce one unavailable handling branch before source-reduction ladders in each consumer. In that branch, `scope='request'` (queue timeout) fails only that request (no fallback, no halt, lines untouched, one log line, counted toward existing failure streaks); `browser` and `configuration` scopes take the fallback-once-or-halt path. Browser-wide outages cannot fall back to another Web name sharing that service; configuration/request faults do not disable other models. Log warnings for Job consumers without changing model notes or translation text. No new fallback assignment or retry option. API/agy ordinary failures keep their existing paths. Preserve existing fallback-failure policy and unknown-reset quota rules. `outage_run` is a fixture in `test_web_unavailable.py` driving the real entry points with scripted service/fallback replies and inspecting actual job events, revisions and saved settings, not a replacement routing implementation.

### Task B5a: Pipeline outages, queue timeouts and cleanup warnings

**Files:** Modify `backend/app/translation/pipeline.py`; create `backend/tests/translation/test_web_unavailable.py`; extend `test_pipeline_fallback.py`.

**Interfaces:** The shared unavailable branch in the Pipeline's stage calls (Draft through Escalate and the Judge), ahead of `ladder.py` splitting and the blocked steps.

- [ ] **Step 1:** Add these contract cases:

```python
def test_outage_routes_each_original_chunk_once_without_reconnect(outage_run):
    result = outage_run(chunks=[[1, 2], [3, 4]], fallback='api')
    assert result.browser_connect_attempts == 1
    assert result.fallback_requested_ids == [(1, 2), (3, 4)]
    assert result.split_attempts == 0
    assert result.saved_runner_assignments_unchanged

def test_no_independent_fallback_halts_without_line_failures(outage_run):
    result = outage_run(chunks=[[1, 2], [3, 4]], fallback='same-browser')
    assert result.model_calls == 0
    assert result.remaining_line_states_unchanged
    assert result.setup_error_count == 1

def test_queue_timeout_fails_only_its_own_request(outage_run):
    result = outage_run(chunks=[[1, 2], [3, 4]], fallback='api', queue_timeout_on=[(1, 2)])
    assert result.fallback_requested_ids == []
    assert result.split_attempts == 0
    assert result.saved_ids == [3, 4]
    assert result.untouched_ids == [1, 2]
    assert result.job_halted is False
```

Also test that a request-scope queue timeout does not globally latch health; configuration faults are keyed by config snapshot; host recovery affects the next request only; a cleanup warning yields one saved result plus a job log line, never another generation; Stop after capture suppresses a write.

- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_web_unavailable.py -q`; confirm RED before changing ladders.
- [ ] **Step 3:** Implement the Pipeline branch and warning log using the existing logging/save paths, `Streaks` and per-job halt checks.
- [ ] **Step 4:** Run new tests and existing pipeline fallback/quota/missing suites. Assert successful previous chunks are not replayed, ordinary notes stay unchanged and no database write is made by the browser worker.
- [ ] **Step 5:** Commit: `git commit -m "feat: handle Web outages in the pipeline without retry storms"`.

### Task B5b: Reference, audit, naming, Studio and line-action outages and warnings

**Files:** Modify `backend/app/translation/prepare.py`, `audit_job.py`, `name_job.py`, `speakers.py`, `studio_try.py`, `backend/app/api/lines.py`; extend `test_web_unavailable.py`, `test_prepare_fallback.py`, `test_studio_try.py` and `backend/tests/api/test_lines_api.py`. Extend `Naming` with optional `cleanup_warning` so its callers can surface it.

**Interfaces:** The same shared branch for the Scan halves, judges, term audit, Name speakers, Studio Try and the Scripts/Triage retranslate and Auto-fix routes. Append `cleanup_warning` to `TryCell` and to the optional direct-action response fields.

- [ ] **Step 1:** Extend `outage_run` to the Reference Scan (proposals, judges, older-flag suggestions), term audit and Name speakers job, with the same three contracts as B5a (outage fallback once per original request, same-browser halt, queue timeout fails one request). Pin warning propagation for naming, each Reference half, audit, Studio and the two no-Job routes (successful result kept, one warning, no second request).
- [ ] **Step 2:** Run the new cases; confirm RED.
- [ ] **Step 3:** Implement the branch and warning propagation in each consumer using its existing logging, `_Stopped`/halt checks and response shapes.
- [ ] **Step 4:** Run new tests plus existing prepare fallback, naming, audit, Studio and lines API suites.
- [ ] **Step 5:** Commit: `git commit -m "feat: handle Web outages in Reference, audit, naming and line actions"`.

### Task B6: Add Web runner editing and explicit type groups

**Files:** Modify `frontend/src/types.ts`, `frontend/src/components/settings/RunnerEditor.tsx`, `frontend/src/components/common/runnerType.ts`, `frontend/src/components/common/RunnerChoices.tsx`, `frontend/src/components/settings/AssistantSettingsForm.tsx`, `frontend/src/components/projects/GetScriptsPanel.tsx`, and their colocated tests. The latter two apply the temporary Part-C capability guard.

**Interfaces:** Frontend `RunnerConfig.type` includes `web`; `max_output_tokens: number | null` mirrors the backend. Group order is AGY, API, Web. Web editor fields expose Model, Low/Medium/High, Lines per call, timeout and output cap; parallel is fixed at 1 and incompatible key/URL/batch/JSON toggles are absent. The existing Structured output checkbox is shown for Web without the JSON mode condition, ticked for a new Web runner. Reuse Part A read-only browser status; no Chrome setup from a LAN picker.

- [ ] **Step 1:** Add `test_web_kind_sets_exact_defaults`, `test_web_saves_no_key_or_api_fields`, `test_kind_switch_discards_typed_key`, `test_output_limit_validation`, `test_web_structured_output_checkbox` (shown, ticked on switching to Web, saved when cleared), and `test_web_group_and_accessible_tag_in_every_picker`. Assert Web is never classified by the old “anything not agy is API” branch. Assistant/extraction selection remains visibly unavailable until Part C; Pipeline/Reference/Studio choices work.
- [ ] **Step 2:** Run focused runner editor/choices tests; confirm RED.
- [ ] **Step 3:** Implement explicit kind handling for conversion, snapshots/dirty-state tracking, defaults and API body encoding. Retain existing saved custom values where appropriate; switching to Web enforces its valid defaults. Do not expose a misleading parallel setting or alter existing runner assignments.
- [ ] **Step 4:** Run runner editor/choices tests, build and lint. Verify Light/Dark and long names/narrow widths with the existing tag layout checks.
- [ ] **Step 5:** Commit: `git commit -m "feat: configure and select AI Studio Web runners"`.

### Task B7: Prove end-to-end non-chat behaviour and show action warnings

**Files:** Extend `backend/tests/translation/test_web_consumers.py`, `test_pipeline_fluency_order.py`, `test_studio_try.py` and `backend/tests/api/test_lines_api.py`; modify `frontend/src/services/api.ts`, `frontend/src/types.ts`, `frontend/src/components/lines/LineCard.tsx`, `LineGrid.tsx`, `frontend/src/components/needs/NeedsDetail.tsx`, `frontend/src/components/prompts/TryTable.tsx` and their colocated tests only for optional successful-action warnings. For Overview usage, modify `backend/app/translation/events.py` (`runner_record` docstring only), `frontend/src/types.ts` (`UsageRow.kind`), and extend the backend Overview usage tests and `UsageCard.test.tsx`/`format.test.ts`.

**Interfaces:** Existing line/autofix responses gain optional `cleanup_warning`; render it through current non-destructive status/note presentation. Model text, approval state, normal response fields and API/agy behaviour do not change. No separate approval flow. Overview usage: `runner_record` already records kind `web` from the `web:` author prefix; `overview_usage.py` keeps labelling it `not_reported` (Web has no measured tokens or cost, spec §8.2), and `UsageRow.kind` becomes `'api' | 'agy' | 'web' | null`. Web is never labelled `subscription`. UsageCard does not branch on kind, so it needs no change; it shows Web's unreported tokens the way it already shows any runner that reports none (stored as `None`, never written as zero).

- [ ] **Step 1:** Add deterministic fake-service pipeline tests covering Draft → Review → Fluency → Auto-fix → re-review → Escalate and a Judge ask, including locked lines and restore. Add Reference/audit tests that save their ordinary proposals/judgments from Web-shaped replies, and Studio two-column Stop with zero project writes. For UI warnings, assert successful text remains displayed, one warning is shown and no second API request occurs. For usage, `test_web_runner_usage_is_not_reported` (a Web job row has kind `web`, `cost_label` `not_reported`, calls counted, tokens/cost not invented) and a UsageCard test rendering a `web` row. Retain the existing explicit-user retranslate exception to job locks.
- [ ] **Step 2:** Run the added tests; confirm RED for the warning presentation and any unconnected consumer before implementation.
- [ ] **Step 3:** Connect only missing warning-display/consumer plumbing exposed by the tests. Do not rewrite stage decisions or assert translation quality from QC success.
- [ ] **Step 4:** Run focused backend/frontend tests and layout checks for affected Scripts/Triage/Studio pages; all new assertions pass.
- [ ] **Step 5:** Commit: `git commit -m "feat: report Web cleanup warnings without losing results"`.

### Task B8: Verify and field-check all non-chat consumers

**Files:** Update `docs/2026-11-24-ai-studio-web-runner-verification.md`, `docs/known-limits.md` and part status in `AGENTS.md` when complete.

**Interfaces:** Produces usable Web Pipeline/Reference/naming/audit/Fallback/Studio and direct line actions; Part C adds chat/tool capabilities.

- [ ] Run focused new schema/runner/consumer suites and all existing stage/Reference/audit/Studio regression suites. Then run required full backend, frontend, build, lint and layout checks. Record baseline failures separately; do not keep rerunning passed suites without a new reason.
- [ ] On disposable Windows project copies, perform spec §13 field checks 2–5, relevant competing-consumer/outage/cleanup checks from item 8 and desktop/phone picker checks. Use actual project request builders, including a 30-line Draft with Structured output on and again off, optional Judge/restore fields, distinct audit rendering IDs and a two-template Studio Try. Verify deletion after every call and no live assignments/text writes.
- [ ] Record actual results and any capability still blocked. Do the required whole-part review, commit evidence/status updates and integrate locally only under the repo's normal branch workflow. Do not push.

**Next:** `2026-11-24-ai-studio-web-runner-c-tools.md`.

**Planning self-review:** Spec §§4/6/8/11 map to B1 and B4–B7 (B2a/B2b were built by API structured output; B3a/B3b moved out 2026-11-25; B5a/B5b split for subagent size), seven tasks in all; non-chat field evidence to B8. Pipeline, Reference, audit, naming, Studio and direct line-action entry points are all included. Shared factory/schema/result names match Part A/C, all five Review Focus cases have assigned tests, and no API/agy prompt or shared-budget change is planned.
