# AI Studio Web Runner, Part B: Pipeline and Reference Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Web usable for every existing non-chat runner consumer with complete reply schemas and normal save/QC/fallback behaviour.

**Architecture:** Builders attach response-schema metadata while retaining their current prompt strings and shared budgets. A thin `WebRunner` uses Part A's single browser service and returns existing reply objects. Explicit factory injection makes every route share the same service; no module-global browser singleton or generic provider registry.

**Tech Stack:** Python 3.12+, SQLAlchemy, pytest, React/TypeScript/Vitest and the browser service from Part A.

**Spec:** `docs/superpowers/specs/2026-11-24-ai-studio-web-runner-design.md` (approved 2026-11-24).

**Execution status:** Plan only. The owner explicitly requested that implementation not begin after these plans are created (2026-11-24).

## Global Constraints

- Part A and its real Windows/Python gate must pass first. Read its shared interfaces and the spec before implementing.
- Web defaults: High reasoning, 30 lines per call, 600-second timeout, 65,536 output tokens, parallel fixed at 1. Output range 1–65,536; lines range 1–100. No key/base URL/batch; structured output always on.
- Schema metadata must not change API/agy system or user bytes. Preserve existing Escalate/Judge/Reference/audit shared budgets and batching.
- All numeric request IDs are explicit required schema keys. Preserve optional term notes, Judge asks, suggestions and audit renderings; do not force non-empty straightforward notes or fabricate edits.
- Only terminal partial replies may use the existing tolerant parser. Ordinary saves, guards, QC, owner locks and explicit single-line user-action semantics remain unchanged.
- An unavailable browser never walks a source-line retry ladder. Existing independent fallback may answer each original request once until host recovery; same-browser fallback is not independent for a browser-wide outage.
- A cleanup warning preserves the captured result, visibly reports cleanup required and blocks subsequent Web requests; it must not cause regeneration.
- Native Sol task/whole-part review, isolated worktree, no push without asking. Production game passages remain outside tracked fixtures.

## Review Focus

- Restores, Judge asks and flexible term notes have different nested protocols; no field may disappear under a Draft-only schema (B2/B3).
- Reference uses locally numbered IDs and audit uses nested sample IDs; neither is the project line-ID set (B3).
- A latched outage during a long job may route later chunks to an existing paid fallback; do not reconnect, replay successes or change saved assignments (B5).
- Scripts/Triage single-line actions use the same factories but lack a Job log; report cleanup warnings without throwing away their successful result (B4/B5/B7).
- A stale custom prompt/schema or unsupported Web capability must fail clearly instead of being interpreted as API or native agy extraction (B1/B4/B6).

---

## File structure and shared interfaces

- Create `backend/app/translation/response_schemas.py`: small schema constructors, no browser/database lookup or prompt inference. `numbered_schema(ids: Iterable[int], item: dict) -> dict` and `map_schema(keys: Iterable[int], value: dict) -> dict` enumerate string keys without `additionalProperties`. `map_schema([], ...)` yields an explicit empty-object shape; the website compatibility gate from Part A must prove it.
- Extend `ChunkRequest` with `response_schema: dict | None = None`, appended to preserve positional callers. Extend `RunnerResult` with `cleanup_warning: str | None = None`.
- Create `backend/app/translation/web_runner.py`: `WebRunner(config: RunnerConfig, browser: WebBrowserService)`, attributes matching `Runner`, and `translate(req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult`. It copies config on construction, assigns `author='web:'+config.model`, makes one `WebCall`, and never queries project data.
- Extend `RunnerConfig` with `type='web'` and `max_output_tokens: int | None = None`; Web omissions normalize to the exact defaults above before ordinary field defaults are applied. Non-Web defaults remain unchanged and ignore this Web-only setting.
- Factory signatures: `runner_named(settings: Settings, name: str, *, web_browser: WebBrowserService | None = None) -> Runner`; `runner_for(settings: Settings, project: Project, stage: str, *, web_browser: WebBrowserService | None = None) -> Runner`; `prepare_runner_for(settings: Settings, project: Project, *, web_browser: WebBrowserService | None = None) -> Runner`. Existing callers without Web remain source-compatible; a Web factory without its injected service raises `RunnerUnavailable`, never instantiates its own service.
- Create `backend/tests/translation/test_response_schemas.py`, `test_web_runner.py`, `test_web_request_schemas.py`, `test_web_reference_schemas.py`, `test_web_consumers.py`, `test_web_unavailable.py`; reuse existing real-consumer fixtures and fake browser service.
- For successful no-Job actions, add optional `cleanup_warning` to their response bodies/types, not to stored line text. Existing fields/shape remain compatible (`retranslate`: line object plus optional field; `autofix`: existing envelope plus optional field). Studio Try cells gain the same optional warning.

### Task B1: Configure Web and adapt captured replies

**Files:** Modify `backend/app/core/config.py`, `translation/runners.py`, `api/settings.py`; create `response_schemas.py`, `web_runner.py`; test `tests/core/test_config.py`, `tests/api/test_settings_api.py`, `test_response_schemas.py`, `test_web_runner.py`.

**Interfaces:** Produces the config, request/result, schema-core and `WebRunner` interfaces above; consumes Part A `complete(WebCall) -> WebCapture` and `RunnerUnavailable`.

- [ ] **Step 1:** Add the following assertions, plus parametrized invalid-setting cases:

```python
def test_web_defaults_and_old_runner_defaults():
    web = RunnerConfig(name='web', type='web', model='gemini-4-neon')
    assert (web.reasoning, web.chunk_size, web.timeout_s) == ('high', 30, 600)
    assert (web.max_concurrency, web.max_output_tokens) == (1, 65536)
    assert RunnerConfig(name='old', model='m', base_url='http://localhost').timeout_s == 120

def test_schema_lists_only_requested_keys():
    schema = numbered_schema([690, 702], {'type': 'string'})
    assert set(schema['properties']) == {'690', '702'}
    assert schema['required'] == ['690', '702']
    assert 'additionalProperties' not in json.dumps(schema)

def test_capture_warning_is_not_a_retry(fake_browser, typed_request, web_config):
    fake_browser.result = WebCapture('{"690":{"text":"Hello","note":""}}', 16000,
                                     cleanup_warning='Chat needs cleanup')
    result = WebRunner(web_config, fake_browser).translate(typed_request)
    assert result.replies[690].text == 'Hello'
    assert result.cleanup_warning == 'Chat needs cleanup'
    assert len(fake_browser.calls) == 1
    assert result.tokens_in is result.tokens_out is result.cost is None
```

Explicit invalid values include parallel 2, output 0/65,537/noninteger, nonfinite/nonpositive timeout, reasoning default/off, nonempty URL, batch true and JSON mode false. Key PUT refuses Web, a Web view never looks up a key, API/agy omission decoding stays as before. Missing schema fails before `complete`; terminal partial content recovers only complete entries and records bounded diagnostics.

- [ ] **Step 2:** Run the named new tests and affected config/settings suites; confirm the new contracts fail before implementation.
- [ ] **Step 3:** Implement the interfaces. Web always sends structured output; no request-text modification or internal retry. Preserve `review`, `restore` and `note_optional` parser flags. Capture latency/unknown usage faithfully; never mistake UI total tokens for API usage. Keep existing API/agy encoding/parsing tests unchanged.
- [ ] **Step 4:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_response_schemas.py tests/translation/test_web_runner.py tests/core/test_config.py tests/api/test_settings_api.py tests/translation/test_runners.py tests/translation/test_agy_runner.py -q`; all new assertions pass.
- [ ] **Step 5:** Commit: `git commit -m "feat: configure and parse Web runner calls"`.

### Task B2: Type every Pipeline and naming request

**Files:** Modify `translation/pipeline.py`, `review.py`, `fluency.py`, `autofix.py`, `escalate.py`, `judge.py`, `speakers.py`, `response_schemas.py`; create `test_web_request_schemas.py`; extend existing stage request tests as needed.

**Interfaces:** Add schema constructors `translation_item(*, term_entry_ids: Sequence[int] = ()) -> dict`, `review_item(*, allow_restore: bool, note_optional: bool, ask_entry_ids: Sequence[int] = ()) -> dict`, `judge_item() -> dict`, `speaker_item() -> dict`. Compose them with `numbered_schema`; inputs come from the builder's selected context/entries, not prompt-string inspection. The stage's precise allowed actions and required fields follow its existing parser/flags; a shared helper must not broaden them accidentally.

- [ ] **Step 1:** Pin tests for Draft/Auto-fix text+note, Draft optional `term_notes`, Review restore, Fluency/Escalate optional `ask`, Judge verdict and speaker-name strings. Include exact valid example payloads:

```python
ASK = {'entry': 7, 'options': [
    {'text': 'a different form', 'form': 'different form', 'reason': 'Fits here',
     'make_flexible': False}]}
JUDGE = {'text': 'Fits the source', 'verdict': {
    'pick': 1, 'action': 'add', 'when_note': 'In this sense', 'suggestion': ''}}

def test_schema_metadata_keeps_rendered_bytes(request_case):
    request, frozen_system, frozen_user = request_case.build()
    assert (request.system, request.user) == (frozen_system, frozen_user)
    assert set(request.response_schema['properties']) == set(map(str, request.line_ids))
```

`request_case` parametrizes actual builders with synthetic database fixtures; freeze expected strings before editing them. Assert `ask.entry`, option `text/form/reason/make_flexible`, Judge `pick/action/when_note/suggestion`, note optionality and restore permission all survive. Split/rebuilt requests enumerate only their actual IDs. Read `parse_verdict` and its existing template when building the Judge example; `entry` is optional at verdict level and must remain permitted.

- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_web_request_schemas.py -q`; confirm RED.
- [ ] **Step 3:** Attach schemas in each actual request builder without changing its render values, system/user text, masking, shared budgets, evidence trimming or context windows. Enumerate nested glossary entry IDs from the same matched data; names use numbered string values, not text/note objects. Review's parsed optional `ask` and `verdict` must not be reduced to an enum-only placeholder.
- [ ] **Step 4:** Run new tests plus `test_pipeline_review.py`, `test_pipeline_fluency.py`, `test_pipeline_autofix.py`, `test_pipeline_escalate.py`, `test_pipeline_judge.py`, `test_speakers.py` and `test_studio.py`. Verify byte-parity fixtures and schema shapes on reduced/single-line requests.
- [ ] **Step 5:** Commit: `git commit -m "feat: add structured schemas to pipeline requests"`.

### Task B3: Type Reference, suggestions and term audits

**Files:** Modify `translation/prepare.py`, `prepare_characters.py`, `prepare_style.py`, `prepare_judge.py`, `style_judge.py`, `audit.py`, `audit_judge.py`, `response_schemas.py`; create `test_web_reference_schemas.py`.

**Interfaces:** Add `glossary_item()`, `character_item()`, `style_item()`, `glossary_judge_item()`, `style_judge_item()`, `audit_item(sample_ids: Sequence[int])`, `audit_judge_item()`, all returning schema dictionaries. Numbered maps retain the existing per-request candidate numbering. For audit, build each numbered item's nested `renderings` map from that term's actual sample IDs; do not use one union of all terms' samples.

- [ ] **Step 1:** Parametrize examples from each current consumer parser: glossary text/note/category/marker/entry_note/kind; character text/note/name for new and existing speakers; guide text/note including `text='-'`; judge verdict with optional edit/suggestion fields; style judge replacement; audit boolean/category/renderings; audit judge flexible edit. Assert all optional fields remain possible without being required. `test_old_flag_variant_keeps_suggestion_fields` covers `replace(..., system=JUDGE_SUGGEST_SYSTEM)`. `test_two_audit_terms_use_separate_rendering_ids` asserts term 1 permits `812/903` and term 2 permits `44`, with no cross-term keys. Include empty optional maps and noncontiguous numbers.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_web_reference_schemas.py -q`; confirm RED.
- [ ] **Step 3:** Add the schema metadata at the existing builders/variants. Preserve all existing proposal decisions, guide-addition behaviour, name gates and judge writes; metadata never changes owner-edit protection or auto-accept rules. Keep current shared `split_to_fit` budgets and local numbering.
- [ ] **Step 4:** Run new tests and existing `test_prepare_requests.py`, `test_prepare_characters.py`, `test_prepare_style.py`, `test_prepare_judge.py`, `test_audit_request.py`, `test_audit_judge.py`, `test_name_job.py`. Parse the example payloads through the real consumers and assert their meaningful fields, not just schema JSON strings.
- [ ] **Step 5:** Commit: `git commit -m "feat: preserve Reference and audit Web reply fields"`.

### Task B4: Inject the shared service into all non-chat factories

**Files:** Modify `translation/pipeline.py` factory functions, `translation/prepare.py:prepare_runner_for`, `api/jobs.py`, `api/setup.py`, `api/lines.py`, `api/prompts.py`; update `api/settings.py`, `assistant/engine.py`, `extracting.py` only to refuse not-yet-enabled Web chat/extraction explicitly; create `test_web_consumers.py`, extend `test_runner_named.py`.

**Interfaces:** Produces the three factory signatures in the shared interface section. Every app route passes `web_browser=request.app.state.web_browser` (or `app.state...` in helper calls). Existing background jobs receive the already-constructed runner and no new app/database objects. `prompt_limit` reports no additional Web transport cap while builders retain their existing shared budgets.

- [ ] **Step 1:** Add `test_all_nonchat_routes_use_the_app_browser` across run/job/setup/audit/name/Studio/retranslate/autofix entry points; `test_two_web_names_share_one_service`; `test_missing_service_never_creates_a_global_browser`; `test_web_cannot_fall_through_to_api_or_native_agy`; `test_api_agy_factory_calls_are_unchanged`. Assert the fake service receives the expected schema/request once and no key lookup occurs for Web.
- [ ] **Step 2:** Run `cd backend && .venv/bin/python -m pytest tests/translation/test_runner_named.py tests/translation/test_web_consumers.py -q`; confirm RED.
- [ ] **Step 3:** Implement the explicit keyword-only injection. Update all callers found by `rg -n 'runner_named\(|runner_for\(|prepare_runner_for\(' backend/app`. Keep API/agy wrappers/signatures backward-compatible. Until Part C lands, choosing Web for Assistant/extraction returns a clear capability error instead of an API/native-agy call; no browser-based tool execution is implemented here.
- [ ] **Step 4:** Run the factory/consumer tests and the affected API tests. Verify existing authenticated LAN entry points retain their current rights and host setup remains host-only.
- [ ] **Step 5:** Commit: `git commit -m "feat: route translation consumers through shared Web service"`.

### Task B5: Handle outages and cleanup warnings at consumer boundaries

**Files:** Modify `backend/app/translation/pipeline.py`, `prepare.py`, `audit_job.py`, `name_job.py`, `speakers.py`, `studio_try.py`, `backend/app/api/lines.py`; extend `backend/tests/translation/test_web_unavailable.py`, `test_pipeline_fallback.py`, `test_prepare_fallback.py`, `test_studio_try.py` and `backend/tests/api/test_lines_api.py`. Extend `Naming` with optional `cleanup_warning` so its callers can surface it.

**Interfaces:** Consume `RunnerUnavailable.scope` and `RunnerResult.cleanup_warning`; produce one unavailable handling branch before source-reduction ladders in each consumer. Append `cleanup_warning` to `TryCell` and optional direct-action response fields; log warnings for Job consumers without changing model notes or translation text. No new fallback assignment or retry option.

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
```

`outage_run` is a fixture in `test_web_unavailable.py` driving the real Pipeline/Reference entry points with scripted service/fallback replies and inspecting actual job events, revisions and saved settings, not a replacement routing implementation. Also test a request-scope queue timeout does not globally latch health; configuration faults are keyed by config snapshot; host recovery affects the next request only; cleanup warning yields one saved result plus a log/warning, never another generation. Pin naming, Reference halves, audit, Studio and no-Job route warning propagation. Stop after capture suppresses a write. Preserve existing fallback-failure policy and unknown-reset quota rules.

- [ ] **Step 2:** Run the new unavailable/warning tests; confirm RED before changing ladders.
- [ ] **Step 3:** Implement the unavailable branches and warning propagation, using the existing logging/save paths and per-job halt checks. Browser-wide outages cannot fall back to another Web name sharing that service; configuration/request faults do not automatically disable other models. API/agy ordinary failures still take their existing paths.
- [ ] **Step 4:** Run new tests and existing pipeline fallback/quota/missing, prepare fallback, naming, audit and Studio suites. Assert successful previous chunks are not replayed, ordinary notes stay unchanged and no database write is made by the browser worker.
- [ ] **Step 5:** Commit: `git commit -m "feat: handle Web outages without source-line retry storms"`.

### Task B6: Add Web runner editing and explicit type groups

**Files:** Modify `frontend/src/types.ts`, `frontend/src/components/settings/RunnerEditor.tsx`, `frontend/src/components/common/runnerType.ts`, `frontend/src/components/common/RunnerChoices.tsx`, `frontend/src/components/settings/AssistantSettingsForm.tsx`, `frontend/src/components/projects/GetScriptsPanel.tsx`, and their colocated tests. The latter two apply the temporary Part-C capability guard.

**Interfaces:** Frontend `RunnerConfig.type` includes `web`; `max_output_tokens: number | null` mirrors the backend. Group order is AGY, API, Web. Web editor fields expose Model, Low/Medium/High, Lines per call, timeout and output cap; parallel is fixed at 1 and incompatible key/URL/batch/JSON toggles are absent. Reuse Part A read-only browser status; no Chrome setup from a LAN picker.

- [ ] **Step 1:** Add `test_web_kind_sets_exact_defaults`, `test_web_saves_no_key_or_api_fields`, `test_kind_switch_discards_typed_key`, `test_output_limit_validation`, and `test_web_group_and_accessible_tag_in_every_picker`. Assert Web is never classified by the old “anything not agy is API” branch. Assistant/extraction selection remains visibly unavailable until Part C; Pipeline/Reference/Studio choices work.
- [ ] **Step 2:** Run focused runner editor/choices tests; confirm RED.
- [ ] **Step 3:** Implement explicit kind handling for conversion, snapshots/dirty-state tracking, defaults and API body encoding. Retain existing saved custom values where appropriate; switching to Web enforces its valid defaults. Do not expose a misleading parallel setting or alter existing runner assignments.
- [ ] **Step 4:** Run runner editor/choices tests, build and lint. Verify Light/Dark and long names/narrow widths with the existing tag layout checks.
- [ ] **Step 5:** Commit: `git commit -m "feat: configure and select AI Studio Web runners"`.

### Task B7: Prove end-to-end non-chat behaviour and show action warnings

**Files:** Extend `backend/tests/translation/test_web_consumers.py`, `test_pipeline_fluency_order.py`, `test_studio_try.py` and `backend/tests/api/test_lines_api.py`; modify `frontend/src/services/api.ts`, `frontend/src/types.ts`, `frontend/src/components/lines/LineCard.tsx`, `LineGrid.tsx`, `frontend/src/components/needs/NeedsDetail.tsx`, `frontend/src/components/prompts/TryTable.tsx` and their colocated tests only for optional successful-action warnings.

**Interfaces:** Existing line/autofix responses gain optional `cleanup_warning`; render it through current non-destructive status/note presentation. Model text, approval state, normal response fields and API/agy behaviour do not change. No separate approval flow.

- [ ] **Step 1:** Add deterministic fake-service pipeline tests covering Draft → Review → Fluency → Auto-fix → re-review → Escalate and a Judge ask, including locked lines and restore. Add Reference/audit tests that save their ordinary proposals/judgments from Web-shaped replies, and Studio two-column Stop with zero project writes. For UI warnings, assert successful text remains displayed, one warning is shown and no second API request occurs. Retain the existing explicit-user retranslate exception to job locks.
- [ ] **Step 2:** Run the added tests; confirm RED for the warning presentation and any unconnected consumer before implementation.
- [ ] **Step 3:** Connect only missing warning-display/consumer plumbing exposed by the tests. Do not rewrite stage decisions or assert translation quality from QC success.
- [ ] **Step 4:** Run focused backend/frontend tests and layout checks for affected Scripts/Triage/Studio pages; all new assertions pass.
- [ ] **Step 5:** Commit: `git commit -m "feat: report Web cleanup warnings without losing results"`.

### Task B8: Verify and field-check all non-chat consumers

**Files:** Update `docs/2026-11-24-ai-studio-web-runner-verification.md`, `docs/known-limits.md` and part status in `AGENTS.md` when complete.

**Interfaces:** Produces usable Web Pipeline/Reference/naming/audit/Fallback/Studio and direct line actions; Part C adds chat/tool capabilities.

- [ ] Run focused new schema/runner/consumer suites and all existing stage/Reference/audit/Studio regression suites. Then run required full backend, frontend, build, lint and layout checks. Record baseline failures separately; do not keep rerunning passed suites without a new reason.
- [ ] On disposable Windows project copies, perform spec §13 field checks 2–5, relevant competing-consumer/outage/cleanup checks from item 8 and desktop/phone picker checks. Use actual project request builders, including a 30-line Draft, optional Judge/restore fields, distinct audit rendering IDs and a two-template Studio Try. Verify deletion after every call and no live assignments/text writes.
- [ ] Record actual results and any capability still blocked. Do the required whole-part review, commit evidence/status updates and integrate locally only under the repo's normal branch workflow. Do not push.

**Next:** `2026-11-24-ai-studio-web-runner-c-tools.md`.

**Planning self-review:** Spec §§4/6/8/11 map to B1–B7; non-chat field evidence to B8. Pipeline, Reference, audit, naming, Studio and direct line-action entry points are all included. Shared factory/schema/result names match Part A/C, all five Review Focus cases have assigned tests, and no API/agy prompt or shared-budget change is planned.
