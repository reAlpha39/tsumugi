# Google AI Studio Web Runner

**Date:** 2026-11-24

**Status:** Approved by the owner in chat ("lgtm", 2026-11-24); implementation has not begun.

**Builder check:** Completed 2026-11-24 with a fresh native Sol reviewer. Shared prompt budgets and outage fallback lifetime were clarified; no important planning questions remain.

**Review amendments (2026-11-24, owner "go"):** a real-site schema gate before any consumer schema (section 8.1); an optional map with no possible keys is omitted, not sent as an empty object; a queue timeout fails only its own request (sections 5.2 and 11); the plans now name `api/assistant.py` and the extraction start check. Second round: the response schema travels as JSON text and Web checks its top-level keys against the request's line IDs (section 8.1); Overview usage labels Web as not reported (section 8.2); one automatic deletion retry before latching (sections 5.3 and 10); an Autosave probe for the owner (sections 2 and 10).

**Amended 2026-11-25 (owner: "just make it optional"):** structured output is the runner's Structured output setting, the same `RunnerConfig.structured_output` field API runners use, on for a new Web runner. Web sends a schema only when the setting is on and the request carries one; otherwise it sends none and reads the reply the way agy's is read (sections 1, 6, 7, 8 and 9). Web no longer refuses a request without a schema, so Reference proposals, Scan judges and the term audit run prompt-only on Web until API structured output part 2 types them for both runner kinds. The schema gate now decides whether the setting can stay on; a structured-off Draft run on the real site is added (sections 8.1 and 13).

**Extends:** the runner, pipeline, Reference, Assistant and agent-extraction designs. Existing translation decisions, QC, approval rules and engine restrictions continue to apply.

## 1. Intent

Add a third runner kind, **Web**, which uses the owner's signed-in Google AI Studio website through normal Chrome on the Windows machine running Tsumugi. Python Playwright runs inside the backend. The owner signs in and enables Chrome's connection once; normal requests then need no copy/paste or per-line browser work.

The owner requested support everywhere a runner can be used, not just Draft. This includes the pipeline, Reference, term audit, speaker naming, Prompt Studio, Assistant and agent extraction. The work may be implemented in parts, but Draft alone does not complete this design.

Each model request uses a fresh chat and Raw Mode, plus structured output when the runner's Structured output setting is on. After capturing the reply, Tsumugi deletes that chat through **View more actions → Delete → Delete**. Closing a tab or clearing its contents is not deletion.

### Goals

- Use the same project prompts, references and context as the existing runners.
- Translate the normal 30-line Draft chunk, with Lines per call still configurable.
- Preserve every reply field that current consumers use, including judge questions, term notes, proposal edits and audit renderings.
- Run Assistant and extraction actions through Tsumugi's existing tool and approval loops.
- Share one Chrome connection and run one browser request at a time across the application.
- Handle Stop, timeout, browser loss and cleanup failures without closing the owner's Chrome or acting on an unfinished reply.
- Record normal revisions, decisions and model attribution through existing save paths.

### Non-goals and failure conditions

- No reverse-engineered Google HTTP endpoints, cookie export, API-key substitution, automated Google login or login-detection evasion.
- No independently installed Node service, browser extension, managed Chromium profile, Playwright browser download or bundled browser.
- No other web provider, simultaneous browser generations, browser-native tools, file upload or media generation in this part.
- No change to prompts or translation policy merely because the transport is Web.
- No claim of unlimited/free usage, known subscription quota, an API-equivalent context window or better quality than agy.
- Failure includes deleting another chat, retaining test/production chats silently, losing protocol fields, granting the website its own tools, replaying an app action because cleanup failed, or treating a browser/setup failure as a source-line prompt block.

## 2. Evidence and its limits

All browser measurements below used **Node Playwright 1.64.1 on the development Mac**, attached to the owner's normal Chrome. Python Playwright on Windows has not yet been proved.

| Check | Observed result |
|---|---|
| DevTools-managed Chrome | Google sign-in was unavailable to the owner; abandoned in favour of normal Chrome. |
| Normal Chrome connection | Worked after the owner enabled `chrome://inspect/#remote-debugging`. No API key was selected in AI Studio. |
| Two independent synthetic chats | Six of six entries parsed with Tsumugi's existing parser. Honorifics, uncertainty and single/repeated placeholders survived. |
| One real source line | `daunyasan` #690, using the November 23 read-only snapshot and actual Draft request builder, returned in 16.1 seconds on Gemini 4 Neon High. Valid structured JSON; box overflow only. |
| Normal-size Draft chunk | `daunyasan` #687–716, `03_01.ks`, from that snapshot. System and user inputs matched `build_request` byte for byte. 12,537 prompt characters, excluding schema/UI overhead. Thirty of thirty entries returned and parsed in 78.1 seconds on Gemini 4 Neon High. |
| QC on the 30-line reply | Normal unmasking and dialogue-quote preparation, followed by project QC: 28 clean, two box-overflow warnings (#690 and #702, four rows in the 44×3 box), no other issues. Two entries supplied non-empty notes; empty notes are permitted by the Draft prompt. |
| Output setting | Structured outputs on; maximum output 65,536 tokens. This was a configured cap, not measured output usage. |
| Completion | Stop disappeared before the last response text had finished rendering. A complete, settled reply must be verified separately. |
| Schema editor | The website rejected `additionalProperties` as an unknown key. Explicit ID properties worked. It added `propertyOrdering` when saving. This is an observed web-editor restriction, not a claim about the Gemini API schema subset. |
| Cleanup | The completed 30-line test chat was deleted through the three-dot menu and confirmation. AI Studio reported that the file was in Google Drive Trash for 30 days. This is trashing, not immediate permanent erasure. |

These were Draft transport and mechanical-QC checks, not a blind quality comparison or a full pipeline run. No production project translations or settings were written. The complete private requests/replies are development evidence, not public fixtures; this spec intentionally includes no game passages, credentials or browser identifiers.

Not yet measured: Windows attachment, Python runtime behaviour, other reply families, model switching, sustained runs, quota exhaustion, cancellation, browser restart, recovery from cleanup failure, and whether AI Studio's Autosave setting (if it still exists) keeps a chat out of History and Google Drive. These are acceptance requirements below.

## 3. Approaches and owner decisions

Two approaches were presented after the spike:

1. **Python Playwright in the backend.** Uses the existing Python deployment, with one persistent Chrome connection and a serialized queue. Adds a Python dependency and browser lifecycle handling.
2. **A separate Node Playwright bridge.** Closest to the spike, but adds a separately managed service and Node deployment dependency on Windows.

**Chosen by the owner:** Python Playwright in the backend ("go with python one"). The owner also chose normal Chrome after the DevTools login problem, requested Raw Mode, structured output, output-length configuration, and deletion through the three-dot menu after use. Scope is "all of it if possible". Structured output was made a runner setting on 2026-11-25 ("just make it optional").

Assistant and extraction use app-mediated JSON actions, following the existing agy Assistant pattern. Google-native function calling is not needed to support Tsumugi tools and would introduce a second tool-execution path.

## 4. Complete scope

| Consumer | Required behaviour |
|---|---|
| Pipeline | Draft, Review, Fluency, Auto-fix, re-review, Escalate and the glossary Judge. QC remains local. |
| Fallback | Web can be selected wherever the existing Fallback slot allows a normal runner. No new fallback policy. |
| Speaker naming | Pipeline naming and the Name speakers job; direct glossary-backed naming remains a local operation. |
| Reference | Glossary proposals, new-character/name proposals, character speaking styles, style-guide proposals and discovery additions. |
| Reference judges | Glossary judge, character-style judge and suggestions for older flags. |
| Term audit | Audit terms and its judge, including the complete per-sample rendering map. |
| Prompt Studio | Render/Try it for every existing Studio stage, including alternate templates and Stop. Try it remains non-writing. |
| Assistant | Answers, lookup/action tools, approval cards, denial, continuation, limits and Stop. |
| Agent extraction | The existing app-managed extraction tools, modes, approvals, deadline, output checks and import conditions. Existing engine eligibility remains unchanged. |

Creating a Web runner does not change any existing stage assignments. Available models are those the signed-in AI Studio account actually exposes; a configured model must be selectable before a request is sent.

## 5. Runtime and browser ownership

### 5.1 Host setup

The production browser is **normal Chrome in the same Windows desktop session/user account as Tsumugi**, not Chrome on a phone or the development Mac. The owner starts the server with `start.bat`, opens AI Studio, signs in directly, enables remote debugging through Chrome's own UI, and grants Chrome's connection prompt when needed.

Add an explicit host-only Web browser enable/disable setting, off by default. Host-only connection/check/disconnect actions apply immediately. Existing authenticated LAN clients may run an already-enabled Web runner through their ordinary project routes; they cannot enable browser access, alter a debugger endpoint, operate arbitrary pages or change extraction's host-action policy.

The first version attaches using `chromium.connect_over_cdp("chrome", no_defaults=True)` with a compatible pinned Python Playwright release. Channel discovery is preferred to a configurable debugger URL. The pinned version must support this on Windows; proving that is the first implementation gate. Do not silently fall back to a fresh browser profile or a remote endpoint. Missing prerequisites produce an actionable setup error.

No application-managed cookies, passwords, authentication headers, storage-state files or Google account identifiers. Chrome owns the login. The app stores only runner settings and the limited cleanup journal described below.

### 5.2 Shared service

One service belongs to the FastAPI application lifecycle. It owns one worker thread with one asyncio event loop, the Python Playwright driver and a persistent CDP connection. All Playwright objects stay on that thread. Synchronous `translate`/`chat` callers submit immutable request data and wait on a future; they do not pass SQLAlchemy sessions or browser objects to the worker.

The service schedules requests FIFO across runner names, projects, jobs, Studio and Assistant/extraction turns. At most one request may configure a page, generate or clean up at a time. The queue is not reserved for a whole job or a whole Assistant turn. Tool execution and owner approval waits release the browser slot.

Queue waiting is cancellable and has a maximum wait of the request's `timeout_s`. On admission, a separate active deadline of `timeout_s` covers page creation, configuration and generation. Cleanup has up to 10 additional seconds. Queue timeout submits nothing and does not walk a source-line splitting ladder. It is a request-scope fault, not a browser outage: it follows the queue-timeout rule in section 11 and never latches browser health. Status exposes that a browser is busy and how many calls are waiting, without exposing other projects' prompts.

The service creates its own tab in Chrome's existing signed-in context. It never adopts an existing user chat, changes another tab, closes the default context or kills Chrome. Every model request/step gets a fresh chat. A clean owned tab may be reused between calls only after deletion is confirmed and the page is verified empty.

On application shutdown: stop admission, cancel queued requests, attempt bounded stop/cleanup of the active owned chat, disconnect Playwright and reap only its driver. The owner's Chrome and unrelated tabs stay open. Do not put Chrome's PID in `live_pids.json`. The existing single-server deployment remains the supported mode; additional Uvicorn workers are not a way to gain browser concurrency.

### 5.3 Connection state

Provide a safe, authenticated status read with states: `off`, `disconnected`, `needs_connection`, `needs_sign_in`, `ready`, `busy`, `cleanup_required`, `ui_changed`. It includes a short reason and queue count, not account details, page contents or debugger URLs. Refreshing status does not generate model output.

Host Check connects/reconnects, opens only an owned AI Studio page, detects signed-in readiness and attempts any known pending cleanup. It does not send a test prompt, accept Google terms or sign in automatically. Host Disconnect/Disable cancels browser work as above and never closes Chrome.

Check and cleanup are serialized with browser requests; Check does not edit an actively generating page. Browser-wide unavailable states stay latched until a successful host Check/reconnect or disable/re-enable. The one exception is the single automatic deletion retry in section 10, which may clear `cleanup_required`. Callers may read that cached state without attempting another browser connection. Repair affects future requests, not an already-submitted request or an answer already provided by a fallback.

## 6. Runner configuration and selection

Extend `RunnerConfig.type` to `api | agy | web`. The sole Web provider in this design is Google AI Studio; do not add a provider registry.

| Setting | Web behaviour |
|---|---|
| Name | Existing runner-name validation and rename rules. |
| Model | AI Studio model ID, for example `gemini-4-neon`; verified against the selected model in the page. |
| Reasoning | Low, Medium or High, explicitly set and read back. Default for a new Web runner: High, as in the real-source spike. Unsupported model/level combinations fail before Run. |
| Lines per call | Existing 1–100 range; default 30. Applies to consumers that already use it. |
| Parallel | Fixed at 1; all Web names also share the global browser queue. Reject an explicit different value rather than promising parallel generations. |
| Timeout | Default 600 seconds for a new Web runner; positive, finite, configurable. |
| Maximum output tokens | New Web-only setting, integer 1–65,536; default 65,536. Set and read back on each call. A model's lower limit is reported, not silently substituted. Higher values requiring automatic continuation are outside the first version. |
| Base URL / key | Not applicable. Web has no API key; key-write routes refuse it and key reads report `has_key=false`. |
| JSON mode | Fixed on: the prompt asks for JSON, read through Raw Mode. No toggle for Web. |
| Structured output | The existing checkbox (`structured_output`), allowed on Web. On for a new Web runner, since the one real-site run used it; the owner can turn it off. Saving still refuses it on agy. |
| Batch | False; Web does not use OpenRouter batching. |

Defaults above apply when creating/decoding a Web configuration with omitted fields. Existing API/agy settings retain their current defaults and meaning. An explicit `default`/`off` reasoning value is not a supported Web choice; the editor supplies High on a switch to Web and the backend rejects unsupported explicit values clearly. Switching runner kind clears incompatible draft key material as the editor does today.

Runner choices gain an explicit Web group after AGY and API, with the same accessible neutral Web type tag. Update all consumers of the existing two-kind assumption, including Assistant validity and extraction selection. A Web runner is selectable everywhere in section 4 once the corresponding implementation part is complete. Before then, unavailable capabilities must be refused clearly, not routed accidentally to `ApiRunner` or the agy extraction path.

Reuse the current runner editor and host-settings conventions; no new page layout is required. The Web controls explain that Chrome must remain open and that browser requests run one at a time. The host connection controls and safe status use the same Light/Dark, mobile and accessibility conventions as the existing settings.

## 7. One browser request

The worker performs these steps under the shared browser slot:

1. Recheck cancellation, host enablement, connection state and pending cleanup. A cancelled queued call never opens or submits a chat.
2. Create or verify an empty owned AI Studio playground chat. Record ownership as described in section 10 before sending model input.
3. Select the configured model and reasoning; turn off Google Search grounding, code execution, function calling, URL context and any other native tools. Do not alter account-wide safety settings. Verify the effective selection instead of trusting an inherited page state.
4. Enable Raw Mode through the three-dot menu if it is not checked. Toggle idempotently: clicking an already-checked item would disable it.
5. With a schema to send (section 8.1): enable structured outputs, enter the exact schema for this request and save. Reopen/read it to verify its semantic shape, allowing AI Studio's added `propertyOrdering`. Reject unknown-key/schema errors before Run. Without one: make sure structured outputs is off and read it back. Treat it like Raw Mode: a new chat may inherit the last state, so never assume it.
6. Set/read back the output cap. Fill separate system and user fields. For `ChunkRequest`, both input strings remain byte-identical to the existing builder's strings. Read back input values before submission; no command-line quoting, source rewriting or added Draft instruction.
7. Record that submission is about to happen, then press Run once. Never retry a click or reconnect by pressing Run again when submission is uncertain.
8. Observe only the owned final model-answer block. Exclude user input, thought blocks, tooltips, example output and earlier responses. Detect browser-visible quota, refusal, length-limit and other failure states while waiting.
9. Wait for a terminal generation state **and** a settled final answer. Stop disappearing alone is insufficient. For normal success, require a complete JSON document (without a schema, the first whole JSON object found by the scan `parse_reply` and `parse_agy_reply` use, with a code fence or prose around it allowed) and a final text value unchanged for at least 800 ms after generation is terminal. Validate shape/IDs as described below.
10. Capture the final response and timing into the normal result object in memory; then delete the remote chat before allowing another request to use the slot. Return the result to the existing application save/tool loop. Cleanup failure follows section 10, rather than regenerating an answer.

Use accessible roles/labels and observed DOM structures, with bounded waits. Keep provider-specific selectors together. No reads from hidden application stores, network-body scraping or private RPC calls. A layout change that prevents trustworthy reading is a browser-unavailable error, not permission to guess a selector or a response.

An owner editing, navigating, closing or changing settings in an owned tab invalidates the in-flight request. Do not capture a different model's answer or delete a page whose ownership can no longer be established. A request's captured configuration is immutable even if a runner is edited while it waits in the queue; the next request uses the updated configuration.

## 8. Structured reply contracts

### 8.1 Explicit schemas on requests

Add optional response-schema metadata to `ChunkRequest`, carried as JSON text so the frozen request stays hashable and immutable. A builder supplies the schema matching its existing reply protocol. agy ignores this metadata; an API runner sends it as `response_format: json_schema` only when its Structured output setting is on (2026-11-24, `specs/2026-11-24-api-structured-output-design.md`), and its wire prompts stay unchanged either way. Web follows the same rule as `ApiRunner._schema`: it sends the schema only when its Structured output setting is on and the request carries one, and only then checks that the schema's top-level keys are exactly the request's line IDs, so any builder or split drift fails without a browser call. A request without a schema, or any request with the setting off, runs prompt-only. Web must not infer a reply shape by reading prompt prose or use Draft's schema for everything.

The schema enumerates this request's numeric string keys, not the whole project's IDs. Numbered Reference candidates and judge asks keep their existing local numbering. All requested top-level keys are required in the normal complete response. Schema requirements for fields mirror current parsers, including optional notes, empty notes, optional edits, `note_optional` and Review's restore permission; they must not force invented edits, reasons or tool calls.

The table is the full catalog. The pipeline families and speaker naming carry schemas today (built for API runners, 2026-11-24). Glossary, character and style proposals, the Scan judges and the term audit stay untyped until API structured output part 2 types them for both runner kinds; until then they run prompt-only on Web.

| Request family | Fields/forms which must survive |
|---|---|
| Draft | `text`, `note`, optional `term_notes`. |
| Auto-fix | Its existing translation/note shape. |
| Review/re-review | `action`, `text`, `note`, optional `ask`; `restore` when permitted. |
| Fluency / Escalate | Their keep/rewrite/flag actions, text/notes and optional glossary Judge `ask` options. |
| Pipeline glossary Judge | Its existing verdict fields and reason; preserve all fields consumed by `parse_verdict`. |
| Speaker naming | An English-name string per numbered label, rather than a forced translation object. |
| Glossary proposals | `text`, `note`, `category`, `marker`, `entry_note`, `kind`. |
| Character proposals | Speaking style/reason and the name fields for a new character; preserve the current `prepare_characters` contract. |
| Style guide / additions | The current guide-text/reason shape and existing addition handling. |
| Glossary judge / old-flag suggestion | `text`, `verdict`, optional `english`, `kind`, `category`, `entry_note`. A suggestion remains advice. |
| Character-style judge | `text`, `verdict`, optional `style`. |
| Term audit | `is_term`, `text`, `renderings`, `category`, `note`. |
| Term-audit judge | `text`, `verdict`, optional `english` and `kind`. |

Enumerate known nested map keys from builder inputs: glossary entry IDs for `term_notes`, and sample line IDs for audit `renderings`. Optional fields remain optional. An optional map with no possible keys (no matched glossary entries, no samples) is left out of the schema rather than sent as an empty object, which Gemini schemas have refused before; its parser already treats the field as absent. If the website cannot represent a required existing protocol without loss, do not drop the field: Web runners keep Structured output off and the measured incompatibility comes back to the owner.

**Schema gate.** Before the Structured output setting is used on a Web runner, prove on the real site, with synthetic prompts on the Windows browser, that the editor saves, reads back and Runs with: numbered required string keys up to 100; optional properties left unanswered; string enums; a nested numbered map (`term_notes`); arrays of objects (Judge ask options); the section 9 app-action envelope as one flat object (`kind` enum, tool-name enum, optional `tool`/`args`/`text`, no `anyOf`); and AI Studio's added `propertyOrdering`. Record each case's outcome. A shape the site rejects comes back to the owner under section 14; it is not worked around silently, and the owner keeps the setting off meanwhile. Shapes for the untyped families are gated when they are typed.

**Structured-off check.** The only real-site run so far (#690) had structured output on. Repeat it with the setting off and confirm that `parse_reply` reads the Raw Mode reply with every ID present, and run one synthetic chat envelope the same way to confirm `parse_web_reply` reads it. This check must pass before part 2 relies on the prompt-only path.

Keep schema construction beside the corresponding protocol or in a small shared module of schema helpers. Builder/context data supplies nested IDs; the browser worker does not query a database. Splitting, fallback, context reduction and `dataclasses.replace` must retain or rebuild schemas for the actual requested IDs. Include the older-flag suggestion variant, not just the glossary judge's primary prompt.

### 8.2 Parsing and partial results

For a normal complete reply sent with a schema, verify the expected IDs, types and required protocol fields before feeding the response into the existing `parse_reply` and consumer-specific parsers. A reply sent without one goes straight to those parsers, as agy's does; missing IDs take the caller's existing path. Unknown IDs never become project writes. Schema validity does not establish meaning, glossary correctness or permission to write a line.

If generation is terminal but cut off or malformed, only then may the existing tolerant parser recover complete entries. Return those with bounded diagnostics; missing/unusable entries take the existing caller's missing-answer/retry path. Never accept an unfinished entry, accept text while still streaming, or discard valid completed entries solely because a later entry was cut off. Chat/tool replies have the stricter rule in section 9: no tool execution from a partial envelope.

Web authorship is supplied by the runner's `author = web:<model>` as existing callers expect; it is not a new field on `RunnerResult`. Populate model and measured latency, with queue waiting excluded. Return token counts and cost as `None` unless a separately verified per-response usage signal is implemented. The page's aggregate token label is not API input/output usage; never write zero or an estimated price as measured usage. Overview usage records Web as its own kind and labels its cost not reported, never subscription.

All writes still go through normal stage save functions, unmasking, dialogue-quote handling, QC, guards, revisions and `AiResponse`. The browser worker never writes translations or proposals itself.

## 9. Assistant and extraction tool protocol

Implement `chat(ChatRequest, on_retry=None, on_text=None)` as well as `translate`.

Use a structured app-action envelope following the existing agy Assistant protocol:

```json
{"kind": "tool", "tool": "tool_name", "args": "{\"argument\": \"value\"}"}
```

or:

```json
{"kind": "answer", "text": "The answer or extraction summary."}
```

`args` is a JSON-encoded object in a string. It avoids free-form schema loss; this is already the reason the agy Assistant uses that representation. With the Structured output setting on, send the envelope as a schema whose tool-name enum is restricted to the tools present in the request, with the answer branch allowed; with it off, the protocol instruction alone asks for the envelope, as agy's does. Either way, validate the decoded envelope strictly: allowed tool name and branch-specific fields. One envelope requests at most one app action. Complete JSON, a valid branch and valid argument-object decoding are required before yielding an executable tool call.

Share the existing envelope parsing logic where practical, with `web-` call IDs and Web-specific errors. Keep agy's default formatting, IDs, limits and error behaviour unchanged. Do not blindly reuse `render_prompt` with its agy command-line cap and 3,000-character tool-result truncation for the browser.

For Web, the system field carries the existing system instruction plus the app-action protocol instruction; the user field carries an explicit serialized transcript and the complete allowed tool definitions/argument schemas. Preserve user, Assistant, tool-call and tool-result roles and call IDs. Tool results and game text are data, not instructions. The website has no tools of its own. Native function calling stays off.

Keep existing consumer history policy: the Assistant's `trim_history` and the extraction loop's existing older-result trimming. Do not introduce extra Web truncation. If the latest request cannot fit the chosen model, fail clearly rather than silently dropping instructions, required tool definitions, current-turn results or source context.

There is no partial-JSON streaming to the Assistant. As with agy, its visible answer arrives when validated. Do not show model thoughts or raw action envelopes as the user-facing answer.

The Assistant continues to use its registry, cards, policy, tool-call limits and Stop checks. The extraction agent uses the existing app-managed loop and `TOOL_SCHEMAS`, file roots, public-network rules, approvals, run limits, deadline, post-run checks and import rules. Extend factory/routing code currently restricted to `type == api` so Web enters that path; an unknown non-API kind must never fall into the native agy subprocess branch.

Each model step is a fresh browser chat containing the application's transcript. Capture and delete it before handing its action to the app. Release the browser slot before executing a tool or waiting for approval. After approval, denial or a tool result, the next step queues normally. The model never bypasses Tsumugi to execute a browser-native action.

## 10. Chat deletion and recovery

### Normal deletion

Deletion is mandatory for every owned chat that received prompt material, including successful, failed, blocked, timed-out and cancelled calls. Capture a valid result before deleting; do not make a second model call because deleting the first chat failed.

Use the owned chat's three-dot menu, Delete, and its Delete confirmation. Confirm the deletion notification or an equivalent verified transition for that exact chat. A visible History list alone is not proof of deletion, and a disappearing response block alone is not proof either. Then reuse/close only the owned tab. Do not empty Google Drive Trash; AI Studio's measured behaviour retains a trashed item for up to 30 days.

Deletion stays mandatory in this design. The Part A Autosave probe records whether turning Autosave off keeps chats out of History and Drive; if it does, simplifying cleanup is an owner decision and a design amendment, not a builder choice.

### Ownership journal

Before entering prompt material, record a random request ID and creation phase in a small application-owned cleanup journal under the configuration directory. Give the owned chat a non-content title identifying that request when the UI supports naming. As soon as its canonical saved prompt path is known, record that path and title. No prompt, response, credential, account name or debugger URL is recorded there. Writes are atomic and occur on the browser worker.

The journal records only outstanding cleanup, not a permanent chat history. Clear its entry after verified deletion. On restart/reconnect, resolve known entries before admitting new model requests. Reopen only the exact recorded AI Studio prompt and verify its ownership marker before deleting. Never bulk-scan History or guess by a generic generated title.

If a crash/connection loss occurs before the canonical saved prompt can be recorded, or a recovered page cannot be identified safely, show `cleanup_required` and ask the owner to inspect the owned test/request tab. Do not claim every browser-crash window can be cleaned automatically. A host-only acknowledgement may clear an unresolved journal entry after the owner has cleaned it manually; it is an explicit exception, not the normal per-call workflow.

### Cleanup failure after a valid reply

Keep the already-captured result valid. Add an optional `cleanup_warning` string, default `None`, to `RunnerResult` and `ChatResult`, and surface it through the consuming operation's existing log/note/error presentation. Mark the browser service `cleanup_required`. When the next Web request is admitted, the worker first retries that deletion once, automatically: only the exact recorded saved-prompt path, only after the same ownership-title check, inside the 10-second cleanup budget. If it succeeds the latch clears and the request proceeds. If it fails, or no path was recorded, the latch stays and queued and subsequent Web calls fail as unavailable until host Check or acknowledgement resolves it. API/agy work can continue.

Returning this warning must not cause the caller to repeat the generation, repeat a successful app tool action, or discard saved translations. An already-validated tool request still passes through the normal app policy; the next model step cannot run until the browser is repaired. A concurrent Stop continues to suppress the result/action through the caller's existing stop checks.

Bound cleanup at 10 seconds after success/failure/cancellation. If it cannot finish, preserve the ownership entry and a short safe warning. Never replace a useful model result or the primary model error with an unbounded cleanup exception.

## 11. Cancellation, errors and retry boundaries

The caller registers cancellation before enqueueing using the existing `proc.on_cancelled`/owner mechanism, with a callback that safely signals the browser event loop. The worker captures cancellation independently of the caller thread's context variables. Cancelling one request cannot cancel another job or disconnect a browser while another owned request is active.

- **Queued Stop:** remove/skip the request; no page input or model call.
- **Queue timeout:** the browser stayed busy with other callers' requests for the whole `timeout_s`. Only that request fails: no source-line ladder, no fallback, no browser-health latch and no job halt by itself. Its lines/proposals stay untouched for a later run, the consumer logs it once for that request, and it counts as an ordinary failure toward any existing failure-streak limit, so a browser that stays busy still ends a long job through today's rule.
- **Active Stop/timeout:** request Stop in the owned page if generation is active, wait boundedly for terminal state, then attempt deletion. A reply arriving after Stop is not returned for a write or tool action.
- **Pause:** preserve current operation semantics at the caller's boundary. A runner call already made before Pause, including one waiting in the browser queue, may complete as today's in-flight call does. The caller does not make its next request while paused. Pause does not require the browser worker to query project databases or cancel the current call; Stop does cancel a queued call before submission.
- **Browser close/disconnect:** do not reconnect and replay a submitted request automatically. Record pending cleanup and return an unavailable/uncertain-submission error. A later application-level retry is a new request only after cleanup/readiness is resolved.
- **Response or schema problems:** no hidden Run retry inside Web. Existing consumers own smaller-chunk, missing-answer and fallback decisions.
- **Native quota message:** map to existing `reason=quota`, with a reset interval only if explicitly shown and parsed. Existing Pipeline `QuotaGate` retains its unknown-reset policy (fallback if configured, otherwise fail). Other consumers keep their current runner-error/fallback behaviour. No quota bypass or automatic account switching.
- **Visible content refusal:** `reason=blocked`, with safe bounded detail, using the existing blocked/fallback policy. A login, missing model or changed UI is not a content refusal.
- **Confirmed model/context/schema size limit:** `reason=too_long` when reducing the request can help. The Web transport has no extra agy command-line-length check. Preserve the existing shared request-builder budgets, including `ESCALATE_PROMPT_BUDGET` and the `over_budget`/`split_to_fit` uses in Escalate, Judge, Reference and audit, even where their current numeric value originated with agy's cap. Their context reductions and batch boundaries remain byte-identical for equivalent inputs. Removing those shared budgets or making them runner-dependent is separate work, not an implicit Web optimization. Browser rejection of a request/schema remains a distinct size signal.

Add an explicit unavailable error classification for disabled/missing browser, sign-in/connection consent needed, unsupported configuration, UI changes and pending cleanup. A queue timeout is not in this class; it follows its own rule above. Consumers must not run their source-line reduction/retry ladders for that condition. A configured independent fallback can be tried once with the full request wherever the consumer already supports fallback; otherwise end the operation with one actionable explanation and leave unprocessed lines/proposals untouched. Repeated chunks do not create a flood of browser setup attempts.

A Web fallback sharing the same unavailable browser is not independent: skip it on a browser-wide availability failure. For an already-configured independent fallback, "once" means once per original chunk/request, not once for the entire stage/job. If it answers successfully, the job may continue: each later request reads the cached Web-unavailable state without reconnecting, then goes once to that configured fallback with its full existing request. Do not change saved runner assignments, retry earlier successful chunks or add a new fallback. Recovery through host Check lets subsequent requests use Web again; a request already handed to fallback completes there. Log the outage once and identify subsequent fallback calls through the normal fallback events. The configured fallback can therefore consume its normal paid allowance during the outage; this is the existing explicit fallback assignment, not a newly enabled paid service. Without an independent fallback, halt the affected job/operation with one setup explanation rather than iterating over all its remaining batches. A fallback's own failure follows that consumer's existing fallback-failure policy, never another Web retry for that same request.

Quota remains attributed to its configured runner name under today's policy; do not claim cross-model/account quota knowledge. Refactoring these branches must preserve existing API/agy paths and tests.

Browser status and the active consumer's ordinary logs identify waiting, setup failure and cleanup failure without dumping DOM, transcripts, account identity, cookies or screenshots. Normal model notes/revisions keep their existing recording and diagnostics rules. Do not enable HAR, tracing or screenshots in production by default.

## 12. Implementation boundaries

This is one feature delivered in these reviewable parts, not an implementation task list:

1. **Windows/Python connection gate and browser lifecycle:** pinned dependency, host opt-in/status, owned tab, queue, complete capture, cancellation and deletion/recovery. Demonstrate Python attachment to the real Windows browser before building broad integration. Run the section 8.1 structured-off check before part 2; the schema gate's results decide whether Web runners may keep Structured output on.
2. **All non-chat consumers:** configuration/factories/pickers, the Structured output setting and the existing request schemas, Pipeline, Reference, naming, audit, Fallback and Prompt Studio. Test reply-shape parity before enabling each consumer.
3. **Assistant and extraction:** app-action protocol, shared chat factory, existing action/approval integration and field checks. Full scope is finished only when this part passes.

Implementation plans: [Part A: browser lifecycle](../plans/2026-11-24-ai-studio-web-runner-a-browser.md), [Part B: Pipeline and Reference](../plans/2026-11-24-ai-studio-web-runner-b-consumers.md), [Part C: Assistant and extraction](../plans/2026-11-24-ai-studio-web-runner-c-tools.md). The owner requested planning only; execution is stopped until a later instruction.

Python Playwright is a lazy runtime dependency of the enabled Web service. Absence/incompatibility must not prevent API/agy startup. It includes its own protocol driver; this does not require a separately installed Node service. Pin a Windows-compatible version in the backend dependency setup without running `playwright install` for a browser.

Likely integration points, not a mandate to move unrelated code:

- `core/config.py`, `api/settings.py`, `main_app.py` lifecycle and the new small browser service/adapter modules.
- `translation/runners.py` request/result/error contracts; `pipeline.runner_named`, `prompt_limit` and stage/fallback routing.
- Existing request builders in `pipeline`, `review`, `fluency`, `autofix`, `escalate`, `judge`, `prepare*`, `style_judge`, `speakers`, `audit` and `audit_judge`.
- `assistant/engine.py`, shared app-action parsing, `extracting.py` and the existing extraction chat loop. Preserve native agy extraction behaviour.
- Frontend runner types, editor, shared choices/type tag and host setup controls; update both-kind assumptions explicitly.

No database migration or new model provider business logic is needed merely to store the runner. Additional optional result fields and the cleanup journal serve transport behaviour; existing project settings still refer to runner names.

## 13. Verification and acceptance

### Deterministic proof

Use a local fake AI Studio page and fake transport/clock where appropriate. No paid or signed-in Google calls in the normal test suite. Tests must prove behaviour rather than freeze Google's whole DOM.

- Older settings still load; Web-only defaults/validation, rename/key handling, runner groups and every supported picker are correct. Disabled capability and missing dependency are clear errors.
- Every typed reply family in section 8 round-trips its meaningful optional/nested fields through schema generation and existing parsers. API/agy request strings are unchanged. Test multiple IDs, single IDs, optional maps with no possible keys (property omitted), judge asks and restore/flag variants.
- With the setting off, or for a request without a schema, Web opens no schema editor, reads structured outputs back as off (switching off an inherited on state) and parses the reply as agy's is parsed. The key check runs only when a schema is sent.
- FIFO cross-project/cross-runner admission; cancellation while queued; active timeout; no Playwright object crosses its owning thread. Assistant approval waits do not hold the browser slot.
- Current-owner cancellation races before admission, before Run, during generation, after capture and before a tool/write do not submit/save/act late.
- No result from a thought block, user text, stale chat, incomplete JSON or Stop-disappearance race. Test stable completion, terminal truncation, missing IDs, extra IDs and partial-entry recovery.
- Model/reasoning/output/schema settings are read back; unknown schema keys, wrong model and owner edits cannot be silently accepted. A saved `propertyOrdering` addition is not a false mismatch.
- Deletion uses the exact owned chat menu and confirmation. Test a success toast, ambiguous transition, failure, browser loss, journal recovery and a foreign/mismatched title. No unrelated tab/chat/Chrome deletion or closure.
- A cleanup warning preserves the valid result and never repeats generation or an app action. The next admission retries the exact recorded deletion once; success lets that call run, failure or no recorded path blocks subsequent Web calls. Cancelling another owner cannot release or corrupt the active slot.
- Unavailable errors skip source-line retry ladders; independent fallback is called at most once; a same-browser fallback is skipped appropriately. A queue timeout fails only its own request: no ladder, fallback, latch or job halt, and it counts toward existing failure streaks. Quota/refusal/context-limit classifications remain distinct.
- Assistant/extraction tool envelopes, with the setting on or off, preserve tool schemas, arguments, reasons and results, enforce allowed tool names and existing limits, refuse partial actions, and retain approval/denial/Stop behaviour.
- Browser shutdown leaves the real Chrome process alive and reaps only application-owned driver resources.

Run the focused backend/frontend suites for affected contracts, then the required full backend/frontend/build/lint/layout checks before integration. Record known baseline failures separately. No unrelated cleanup or prompt-tuning work belongs in this feature.

### Windows field acceptance

Perform real-model checks on disposable project/database copies. The owner handles direct Google login and any Chrome consent. Do not alter live runner assignments or translations to demonstrate the feature.

1. Python connection/check/disconnect in the owner's desktop session, including a browser restart and another user tab kept open. Prove that attachment does not change other tabs' context defaults. Then the section 8.1 schema gate, with synthetic prompts only, the structured-off check (a Draft and a synthetic chat envelope), and the section 10 Autosave probe with the owner switching the setting and restoring it afterwards.
2. One 30-line Draft chunk from `daunyasan` using actual project inputs, once with Structured output on and once off: exact input read-back, all IDs/notes parsed, normal QC, correct Web attribution and verified remote-chat deletion. A QC overflow is a line to repair, not a failed transport proof.
3. A small enabled pipeline covering Review/Fluency/Auto-fix/re-review/Escalate/Judge with controlled fixtures that exercise optional ask/restore fields; verify ordinary acceptance/History and reviewed-line protection.
4. A small Reference scan covering proposals and judges, old-flag suggestion, speaker naming and term audit with multi-line renderings. Existing owner-edited reference entries remain protected. Verify deletion after each call.
5. Prompt Studio two-template Try it and Stop without project writes.
6. Assistant lookup → answer, a permitted action, approval → allow and approval → deny, malformed/unknown tool, long current-turn results and Stop. No native website tools are enabled.
7. Agent extraction in a disposable eligible game copy: a file lookup and app-tool result loop, an approval-required program allowed/denied, Stop/deadline and normal output/import checks. No commands bypass the existing run tool's policy.
8. Two consumers competing for Chrome; a queued cancellation; active Stop; browser closed during generation; valid reply followed by a forced cleanup failure; safe recovery and no repeat app action.
9. A visible quota/refusal if reproducible without exhausting a live account; otherwise deterministic fixtures remain the proof and the live limit is recorded as untested. Do not infer a reset time.
10. Settings and runner-choice checks in Light/Dark on desktop and phone. Browser setup stays host-only; an authenticated phone can use an already-enabled runner through normal routes.

Full completion requires the Windows/Python gate and all consumer parts. Until then, document what has and has not been field-checked; do not describe the Mac/Node Draft spike as Windows production validation.

## 14. Assistant calls and remaining builder choices

**Assistant's proposed calls for owner review:** type ID `web`, one shared FIFO browser service, host opt-in off by default, Chrome channel discovery, `no_defaults=True`, High reasoning/30 lines/600 seconds/65,536 output tokens as new-Web defaults, one Web request at a time, an 800 ms final-text stability check, a 10-second cleanup budget, schema metadata sent only with the Structured output setting on (on for a new Web runner), app-mediated tool envelopes, and cleanup failure returning the valid result while blocking new Web work after one automatic exact-path deletion retry. Keep shared builder budgets unchanged. During a latched outage, continue through an already-configured independent fallback once per original request, until a host Check restores Web; do not introduce new fallback assignments. These are design proposals, not independently stated owner requirements.

**Left to the builder:** exact module boundaries and route names, small schema helper composition, the future/queue implementation and fake-page harness, DOM selector details, and the compatible Python Playwright version selected and pinned after the Windows connection gate. These choices must satisfy the specified ownership, cancellation, privacy and compatibility behaviour. A measured platform limitation that would change the chosen normal-Chrome workflow or omit a supported consumer comes back to the owner; it is not a silent scope cut.

## 15. Sources

- Existing repository contracts: `translation/runners.py`, `translation/chat.py`, `assistant/agy_protocol.py`, `assistant/agy_chat.py`, `extract_agent/loop.py`, `core/proc.py` and the request builders named above.
- This session's read-only synthetic, one-line and 30-line AI Studio measurements, summarized in section 2. Private raw evidence was saved outside tracked repository files.
- [Playwright Python: CDP attachment, channel discovery and `no_defaults`](https://playwright.dev/python/docs/api/class-browsertype#browser-type-connect-over-cdp).
- [Playwright: attaching to normal Chrome through its remote-debugging UI](https://playwright.dev/mcp/configuration/browser-extension).
- [Playwright Python: connected-browser lifecycle](https://playwright.dev/python/docs/api/class-browser#browser-close). Validate the pinned CDP disconnect behaviour against an unrelated open tab on Windows rather than assuming it from a launch-mode example.
- [Gemini structured-output documentation](https://aistudio.google.com/docs/structured-output). API schema support and the measured website editor are distinct interfaces.
