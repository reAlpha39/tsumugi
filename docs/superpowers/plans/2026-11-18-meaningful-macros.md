# Meaningful First-Person Macros Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Translate niizumalc's verified first-person macro into grammatical English without weakening runtime-variable protection or changing original source/history.

**Architecture:** Extend shared masking with explicit semantic slots, preserving existing tag indices. Bind the first semantic kind only to opted-in Hibiki dialogue/narration, and reuse that line policy in prompts, saves, QC and export. Add policy checks around outstanding writes and built artifacts; reuse existing project locks and settings rechecks.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy/SQLite; React/TypeScript/Vitest; existing pytest and Hibiki reader/exporter. No new dependency or database migration.

**Spec:** [Approved meaningful-macros design](../specs/2026-11-18-meaningful-macros-design.md), approved by the owner on 2026-11-18. Design originally committed as `7da40a8f`.

## Global Constraints

- “Source scripts, `source_raw`, source hashes, ordinals and historical revisions remain unchanged.”
- “The first implementation supports only the `first_person` meaning, enabled only for **Hibiki dialogue and narration**.”
- “Do not renumber the remaining required placeholders.”
- “Empty configuration leaves existing prompts byte-identical.”
- “Human-reviewed/approved translations remain protected from agent overwrites.”
- “Tests and field checks enable it only on copies; changing the live project is a later explicit deployment action.”
- No re-review tuning, referent/timing intervention, wrapping redesign, global macro inference, live activation or push. Item 1 remains open until implementation and copied-game acceptance pass.
- Follow AGENTS.md's native Sol subagent implementation/review workflow. Use an isolated workspace at execution time; preserve the current unrelated dirty files. Do not deploy intermediate task commits.

## Review Focus

1. A literal, parameterized or command-shaped lookalike must not acquire first-person meaning; pin exact matching and normalization collisions in Tasks 1/4.
2. An old editor placeholder must never become the neighboring player name; pin stable indices and legacy round trips in Tasks 1/2.
3. A settings/game change during a standalone or assistant runner call must prevent its stale write; pin both start/update orderings in Tasks 3/4.
4. One forged SELF option must not abort valid siblings or change the glossary through Judge; pin mixed replies and pre-Judge exclusion in Task 3.
5. A previously built archive must not install after the macro policy changes; pin missing/mismatched sidecars and Build/Install races in Task 5.

## File structure and execution order

Keep three small new modules with separate responsibilities: `app/semantic_macros.py` for pure mapping/annotation primitives; `app/translation/semantic_policy.py` for captured policy and stale-write checks; `app/build_policy.py` for the build sidecar. Extend `kirikiri/tags.py` rather than creating another masker. Do not split/refactor the pipeline while adding call-site plumbing.

Tasks 1–5 are sequential, independently tested development slices; none is deployable alone. Task 6 proves integration and closes code review. Task 7 is the separate real-runner/runtime acceptance gate on copies, not a fourth-item quality intervention.

### Task 1: Semantic configuration, token identity and reversible views

**Files:** Create `backend/app/semantic_macros.py`, `backend/tests/engines/test_semantic_macros.py`. Modify `backend/app/engines/kirikiri/{ks_parser,tags}.py` and `frontend/src/components/settings/parser/parserKeys.ts`. Extend `backend/tests/engines/test_tags.py` and `test_parser_keys_schema.py`.

**Interfaces:**
- `ParserConfig.semantic_macros: dict[str, str]` defaults to `{}`; `to_dict()` omits an empty mapping.
- Pure `valid_mapping(value: object) -> bool`, `self_marker(index: int) -> str` in `semantic_macros.py`; marker spelling is `⟪SELF{index}:first-person⟫`.
- `Masked.semantic: tuple[int, ...] = ()` records semantic indices; `tags[n]` still contains every original kept/semantic tag in the old order.
- In `tags.py`: `effective_config(config: ParserConfig, *, engine: str, line_type: str) -> ParserConfig`; `mask_for_line(line: Line, config: ParserConfig, *, engine: str) -> Masked`; `macro_problems(source_raw: str, translation: str, config: ParserConfig, *, engine: str, line_type: str) -> tuple[str, ...]`; `semantic_collisions(raw: str, config: ParserConfig) -> tuple[str, ...]`. Type-only imports avoid config/tokenizer cycles.
- Existing raw `mask`, `keep_tags`, `mask_translation`, `unmask` consume the effective config and retain their existing public behavior with an empty mapping. The facade disables semantics for non-Hibiki or non-dialogue/narration lines without mutating the input config.

- [ ] **1. Write failing token/config tests.** Add exact assertions for stable mixed-tag identity:

```python
config = ParserConfig.from_dict({'semantic_macros': {'一人称': 'first_person'}})
m = mask('[一人称]は[名前]と[苗字][unknown value=1]', config)
assert m.tags == ('[一人称]', '[名前]', '[苗字]', '[unknown value=1]')
assert m.semantic == (0,)
assert m.view == '⟪SELF0:first-person⟫は[[T1]]と[[T2]][[T3]]'
assert unmask('I greet [[T1]] [[T2]][[T3]]', m) == 'I greet [名前] [苗字][unknown value=1]'
assert unmask(mask_translation("[一人称]'s room", m), m) == "[一人称]'s room"
```

Also assert repeated semantic slots; empty/default round trips; invalid values/kinds/keys; conflicts with tag classes/structural tags; protected 名前/苗字 mappings rejected; parameterized and whitespace variants kept; escaped literals unchanged; `@一人称` normalization reported as a collision; source marker-prefix collisions fail clearly. Unknown SELF annotations remain inert, not restored as code. `macro_problems` flags known unresolved tags and reserved annotations only in eligible lines; raw escaped tag literals are not macros.
- [ ] **2. Prove RED.** From `backend`: `.venv/bin/python -m pytest tests/engines/test_semantic_macros.py tests/engines/test_parser_keys_schema.py -q`; expect failures for missing behavior, not fixture/import setup errors.
- [ ] **3. Implement the interfaces.** Reuse parsed tokens and `_inline`; require exact parameterless inline spelling. Keep original indices, represent SELF separately, and restore it only to its own raw tag on a no-op save. Fail reserved source-marker collisions with a descriptive parse error. Keep config validation primitives independent of ORM/engine imports. Register `semantic_macros` as an object control in `parserKeys.ts` in this task, because the existing schema-parity test checks backend and frontend together; activation and UI round-trip behavior are completed in Task 4.
- [ ] **4. Prove GREEN.** Run the preceding command plus `tests/engines/test_tags.py`; expect all focused checks passing and existing empty-policy tests unchanged.
- [ ] **5. Commit and task-review.** Commit only Task 1 files as `feat: represent explicit first-person macro semantics`; fix material review findings before Task 2.

### Task 2: Line-aware QC, legacy/editor views and export eligibility

**Files:** Modify `backend/app/qc/{rules,recheck}.py`, `backend/app/api/lines.py`, `backend/app/needs_reasons.py`, `backend/app/patching.py`. Add `backend/tests/test_semantic_macro_qc.py`; extend `backend/tests/{test_qc_recheck,test_patching}.py` and `backend/tests/api/{test_lines_api,test_line_preview}.py`. Reuse the existing server-supplied QC label in the frontend.

**Interfaces:** Task 1's line facade and `macro_problems`. Extend `QcEnv` with `engine: str = 'kirikiri'`; `qc_env(db)` supplies the project engine. Add keyword `line_type: str = 'narration'` to `run_qc`; `apply_qc` and recheck callers pass the row's actual type. Define `UNRESOLVED_MACRO = 'UNRESOLVED_MACRO'`, severity `error`, label `Untranslated game macro`. `_masked`/`_views` in the lines API receive engine context. `collect_exports` performs the same pure structural precheck before including a row.

- [ ] **1. Write failing save/QC/export tests.** For subject/object/possessive/plural source examples, assert grammatical deterministic replies are QC-clean while names/unknown tags remain required. Assert raw narrator tags and unknown SELF annotations produce `UNRESOLVED_MACRO` even when that rule appears in `qc_ignored`. A repeated/name/unknown-code drop or duplication still fails preservation. An accepted legacy row becomes drafted after `recheck_lines`; reviewed/approved text and ownership remain intact but QC is error. A no-op line edit/History view preserves raw source and all stored revisions, and does not renumber names. An invalid row with deliberately stale `qc_status='clean'` cannot export; a good sibling exports, with the excluded row left Japanese. Choice/non-Hibiki lines retain prior behavior.
- [ ] **2. Prove RED.** `.venv/bin/python -m pytest tests/test_semantic_macro_qc.py tests/api/test_lines_api.py tests/test_patching.py -q`; confirm the new assertions fail under the old path.
- [ ] **3. Integrate the effective line config.** Use it for required-tag counting and for every QC source/glossary view. Keep the semantic structural check mandatory, without making unrelated existing rules non-ignorable. Route Scripts/editor/History/preview conversions through `mask_for_line`. Extend existing labels/reasons, not a new Triage flow. Keep export filtering pure: no QC/status/history writes during Build.
- [ ] **4. Prove GREEN and unchanged source.** Run Task 2 files and `tests/test_qc.py`; assert original staged bytes, source hashes and ordinals before/after in export and editor cases. Preview remains an approximation, not runtime proof.
- [ ] **5. Commit and task-review.** `feat: enforce line-aware semantic macro QC`.

### Task 3: Every prompt/save path and outstanding-reply protection

**Files:** Create `backend/app/translation/semantic_policy.py`, `backend/tests/translation/test_semantic_macro_flow.py`. Modify `backend/app/translation/{chunker,pipeline,review,fluency,autofix,escalate,escalate_apply,earlier,judge,studio}.py`, `backend/app/api/lines.py` and `backend/app/translation/studio_try.py`. Extend existing translation/assistant route tests where they already exercise standalone callers.

**Interfaces:**
- Add pure `with_semantic_rules(system: str, config: ParserConfig) -> str` in `app/semantic_macros.py`; append one fixed explanatory block only when the mapping is nonempty, after selected custom/default template rendering.
- `PolicyStamp(engine: str, line_type: str, mapping: tuple[tuple[str, str], ...])`, frozen; `capture_policy(project: Project, line: Line) -> PolicyStamp`; `policy_matches(db: Session, line_id: int, expected: PolicyStamp) -> bool` in `translation/semantic_policy.py`. Compare fresh column reads, not cached ORM values; a missing row fails the check.
- Add keyword `engine: str = 'kirikiri'` to `context_line`/`build_context`; semantic-enabled builders explicitly pass `project.engine`. Direct masks for Auto-fix, earlier text and feedback use Task 1's facade. Thread captured stamps from before runner invocation to the pipeline save boundary and both standalone runner endpoints; no runner serialization/protocol changes.

- [ ] **1. Write failing request/save tests.** Parameterize Draft, Review, Fluency, Auto-fix, Escalate and Judge with an eligible source and mixed tags: source/legacy/history/preview/earlier/rejected candidates show SELF, names remain `[[Tn]]`, and the system instruction distinguishes them. Custom templates receive the suffix; empty-policy request bytes match the current defaults/custom templates. Exercise actual saves with deterministic I/me/my/we/us/our replies. A restored raw earlier macro gets current QC and cannot accept/export; old History stays byte-identical. Include reduced-context/retry requests.
- [ ] **2. Write failure-isolation/staleness tests.** An unknown SELF result on one line follows that stage's normal QC-error/refusal behavior while its valid sibling proceeds. A Judge ask with any structurally invalid baseline/option is excluded before model invocation/glossary writes, while a valid ask proceeds. During pipeline, Scripts Re-translate and Scripts Auto-fix calls, change mapping/engine/line type before return: assert zero translation/revision/glossary writes from the stale reply. Parameterize assistant callers of those endpoints. Standalone returns HTTP 409 with `settings changed while translating; try again`; jobs record the skipped-result reason and continue safely. Keep existing owner-edit and Stop guards in the same tests.
- [ ] **3. Prove RED.** `.venv/bin/python -m pytest tests/translation/test_semantic_macro_flow.py -q`; confirm behavioral failures. Use fake runner callbacks/events for concurrency, not sleeps.
- [ ] **4. Integrate requests and saves.** Preserve existing API defaults when semantics are empty. Capture policy even when initially empty, because it may become nonempty while the runner works. Validate policy before Judge writes and again under the existing write lock before stage/manual save. Treat the whole stale result as unusable, not as an opportunity to reinterpret its tokens. Do not relax Fluency's glossary/honorific protection or change re-review actions.
- [ ] **5. Prove GREEN.** Run the new flow tests, `tests/translation/test_fluency_guard.py`, the existing stage apply/request tests and affected assistant/API tests. Confirm no extra runner calls for the structural precheck.
- [ ] **6. Commit and task-review.** `feat: carry macro semantics through translation stages`.

### Task 4: Safe settings activation, import checks and existing parser controls

**Files:** Modify `backend/app/api/{projects,jobs,prompts}.py`, `backend/app/translation/studio_try.py` as needed for existing start/update locking. Frontend files: `frontend/src/components/settings/parser/parserForm.ts`, `blockControls.tsx`, `ParserSection.tsx` in that same directory; reuse Task 1's `parserKeys.ts` registration. Extend `backend/tests/api/test_projects_api.py`; add `backend/tests/api/test_semantic_macro_activation.py`. Frontend tests in the same parser directory: `parserForm.test.ts`, `ParserBlocks.test.tsx`, `ParserSection.test.tsx`.

**Interfaces:** Reuse `semantic_collisions`, effective line config and the existing `_project_lock`, `_refuse_if_job_active`, `has_active_try`, `recheck_lines`. Keep the existing project PATCH schema: `parser_config` carries `semantic_macros`. Task 1's object control is labeled `Meaningful macros`, default `{}`; help explains verified meanings, required variables and that saving rechecks QC. Use JSON editing, not a new discovery wizard.

- [ ] **1. Write failing activation tests.** Enable on a Hibiki project: mapping and recheck commit together, unresolved accepted text demotes with a reason, and source/history digests match. Reject non-Hibiki activation and game switches/import engine detection away from Hibiki while a nonempty mapping remains, without silently clearing settings. Reject activation when an eligible untranslated or translated source contains a normalized command collision, with file/line/token details and no partial writes. Under an active mapping, reject newly staged colliding import data before `_apply`/commit/`promote_source`, cleaning `source.new` and preserving the previous source/database.
- [ ] **2. Test races and frontend round trips.** Active queued/running/paused/stopping jobs and active Prompt Studio tries reject mapping changes. Barrier-controlled start-versus-update tests prove that a job/try cannot slip between the check and commit. Unrelated settings changes preserve existing behavior. JSON→blocks→JSON, editing another block, removing/readding the mapping and server validation errors all preserve/identify the correct key; no re-import warning is shown solely for this mapping.
- [ ] **3. Prove RED.** Backend: `.venv/bin/python -m pytest tests/api/test_semantic_macro_activation.py -q`. Frontend: `npx vitest run src/components/settings/parser/parserForm.test.ts src/components/settings/parser/ParserBlocks.test.tsx src/components/settings/parser/ParserSection.test.tsx`.
- [ ] **4. Implement guarded activation.** Lock only the semantic-policy-changing operation with the existing project lock, then activity/collision checks, update and recheck in one transaction. Validate adapter engine and eligible staged messages inside the existing import rollback boundary before publication. Coordinate job/try registration with the same lock; do not hold a global lock across model calls. Use Task 3 stamps for standalone calls. Add only the object control/key/help needed by the existing parser UI.
- [ ] **5. Prove GREEN.** Run both commands plus `tests/api/test_projects_api.py`, `tests/test_qc_recheck.py`, `tests/engines/test_parser_keys_schema.py`; run frontend `npm run build`.
- [ ] **6. Commit and task-review.** `feat: configure verified first-person macros per project`.

### Task 5: Build-policy identity and safe Install/Overview

**Files:** Create `backend/app/build_policy.py`, `backend/tests/test_build_policy.py`. Modify `backend/app/{patching,overview}.py` and, only if needed for a specific rebuild response, `backend/app/api/patch.py`. Extend `backend/tests/{test_patching,test_overview}.py`.

**Interfaces:** `write_build_policy(build_dir: Path, *, engine: str, mapping: dict[str, str], built_at: datetime) -> None`; `build_policy_matches(build_dir: Path, *, engine: str, mapping: dict[str, str], built_at: datetime | None) -> bool`. Sidecar `build/semantic-policy.json`: schema `1`, engine, canonical semantic mapping and an ISO UTC `built_at` equal to `Project.patch_built_at`. Write atomically after successful packing and before marking the build current; remove obsolete sidecar at new-build start. No new model column or adapter interface.

- [ ] **1. Write failing build/installation tests.** A successful semantic build records the snapshot and timestamp. A nonempty current policy with missing, malformed, mismatched-engine/mapping/timestamp sidecar is stale; Install returns a clear `build the patch again: macro policy changed` error before touching game files, and Overview reports stale. Disabling the mapping invalidates a recorded nonempty-policy artifact. A legacy no-sidecar build is usable with an empty current mapping only. A failed/newly interrupted semantic build cannot reuse the prior sidecar to install. Test both a single-file artifact and a loose-file build directory.
- [ ] **2. Write race tests and prove RED.** While Build captures/finishes, attempt a mapping change, and interleave Install with activation: existing project locking must serialize them or the fresh policy check must reject the old snapshot. Original/installed hashes and backup state stay unchanged on refusal. Run `.venv/bin/python -m pytest tests/test_build_policy.py tests/test_patching.py tests/test_overview.py -q` and confirm new cases fail first.
- [ ] **3. Implement the record and checks.** Keep the sidecar at build root, outside exported scripts. Write no success record for a refused pack. Reuse the project lock already held by patch routes; compare current project state before Install and before publishing freshness. Do not auto-uninstall or delete a previous installed patch on settings change. Preserve existing revision-based freshness alongside the policy check.
- [ ] **4. Prove GREEN.** Rerun the command, verifying the fake adapter was never called on stale Install. Exercise Hibiki's existing artifact/install checks too: `.venv/bin/python -m pytest tests/engines/hibiki/test_adapter.py -q`.
- [ ] **5. Commit and task-review.** `feat: require rebuilt patches after macro policy changes`.

### Task 6: Integrated software proof and whole-branch review

**Files:** Add `backend/tests/translation/test_semantic_macro_export.py`; extend existing fixtures only as needed. Create `docs/records/2026-11-18-meaningful-macros-verification.md` and update item 1 in `docs/records/2026-11-18-translation-quality-followups.md`/AGENTS.md with actual status. Do not stage unrelated preexisting documentation edits.

**Interfaces:** All preceding production paths; use fake runners and a temporary Hibiki source/database/game tree. This task creates no alternate semantic implementation or monkeypatch of source masking.

- [ ] **1. Add and run the integrated regression.** Drive subject/object/possessive/plural plus name/unknown controls through production Draft→Review→Fluency→QC→Auto-fix→re-review→Escalate selection/save paths as applicable; seed a real earlier revision for restoration. Build through `collect_exports` and `HibikiAdapter`, read back the packed result and compare every edited body/control plus unchanged source/hash/ordinal/history baselines. Assert retained SELF/raw macros cannot accept or export, a stale artifact cannot install, and correct English is word-wrapped at spaces by the existing export path. Demonstrate RED for any newly discovered missing connection before fixing it.
- [ ] **2. Run relevant proof once.** From `backend`: `.venv/bin/python -m pytest tests/engines/test_tags.py tests/engines/test_semantic_macros.py tests/engines/test_parser_keys_schema.py tests/translation tests/api/test_semantic_macro_activation.py tests/api/test_lines_api.py tests/api/test_line_preview.py tests/api/test_projects_api.py tests/test_semantic_macro_qc.py tests/test_qc.py tests/test_qc_recheck.py tests/test_build_policy.py tests/test_patching.py tests/test_overview.py tests/engines/hibiki -q`.
- [ ] **3. Run integration suites.** From `backend`: `.venv/bin/python -m pytest -n auto`; from `frontend`: `npm test`, `npm run build`, `npm run lint`. If the object control changes layout, also run `npx playwright test e2e/layout.spec.ts`. Read current `docs/known-limits.md`; reproduce any alleged baseline failure on an unchanged isolated baseline before classifying it. Rerun only failures or checks affected by fixes.
- [ ] **4. Request a fresh native Sol whole-branch review.** Review semantic/code identity, stale writes/artifacts, source/history protection and the copied-game boundary. Fix and re-review material findings. Record commands, counts, revision, limitations and source/data digests; do not claim a field check from fake runners or read-back alone.
- [ ] **5. Commit focused tests/evidence.** `test: verify semantic macros across saves and export`. Mark software verification complete only if the actual results support it; leave runtime/product readiness open for Task 7. No push or deployment.

### Task 7: Matched real-runner and copied-game acceptance

**Files:** Private protocol/manifest/replies under `.superpowers/niizumalc-macro-acceptance/`; public results `docs/records/2026-11-18-meaningful-macros-acceptance.md`. Final status updates to item 1, AGENTS.md and the master-plan part only after the outcome is known.

**Interfaces:** Frozen Task 6 revision and its production paths. Use independent database and game copies; read the original probe's `runtime-owner-observation.json` and layout-repair record for prior evidence. Required layout patch SHA-256: `727faa0aac7fc6eb5a108b5273af7f9a66b861c842a9ae30ec1b90c33585692e`.

- [ ] **1. Freeze the protocol before calls.** Same complete 299-line `00共通_010401_00.ks`, Reference, runner assignments, chunk sizes/stage settings and source digests for baseline/candidate; only the candidate enables `{"一人称":"first_person"}`. Retain all 28 narrator occurrences and the known plural/name controls. Keep community English out of generation. Record changed setup since the old pilot rather than treating its cached outputs as a matched baseline. Predeclare the design's zero-unresolved, required-variable, grammatical-case and no-new-material-loss gates; distinguish model fidelity assessment from mechanical checks.
- [ ] **2. Run both full pipelines on disposable snapshots.** Existing configured runners only, serial calls/concurrency 1, no overlapping live project job. Do not change live runner assignments, templates, settings or data; use an isolated test checkout/config/workspace on Windows if production code needs to run there. Do not record keys/access tokens. Keep stage calls, failures/fallbacks, flags, restores, QC, usage and runtime. A partial run or timeout is not a successful comparison.
- [ ] **3. Assess anonymous outputs against Japanese.** Use independent fresh native Sol assessors, hide condition/model identities and vary presentation order. Give sufficient source context; score first-person grammar, fidelity and voice separately. Reconcile material disagreements against source before unblinding. Keep the one-scene/AI-only limit explicit; no broader quality claim or unrelated prompt tuning.
- [ ] **4. Build and inspect the copied game.** Use the production build path and sidecar with the layout patch present. Verify correct I/me/my and contextual plural examples, both first-person settings where accessible, selected given name and surname, word boundaries/fit and original branch/control flow. Ask the owner for exact executable path checks if no desktop capture is available; record user reports as user reports. Do not count an unobserved/blocked check as passed or alter the original game/save files.
- [ ] **5. Record the decision.** Keep item 1 unchecked if gates fail or runtime checks remain outstanding. If accepted, record exact scope, implementation/evidence revisions, independent review, remaining whole-game limits and deployment status; update the handoff. Live activation, merge, push and deployment follow the owner's existing workflow/authorization and are not implied by test success.

## Self-review and handoff

The plan covers each approved design section: exact semantic token/config identity (Task 1), line-bound views and mandatory QC/history/export behavior (Task 2), all prompt/save/Judge/stale-reply paths (Task 3), activation/import/engine/UI and activity races (Task 4), built-artifact freshness (Task 5), integrated tests/review (Task 6), and real-runner/runtime acceptance (Task 7). The five Review Focus conditions each have explicit tests in their owning tasks. Helper names and policy fields above are the shared contracts; do not rename one side without updating its consumers.

Execution method is already specified by AGENTS.md: isolated task implementers and fresh native Sol reviewers, followed by a whole-branch review. This plan awaits owner review before execution. No product implementation or live activation occurred during planning.
