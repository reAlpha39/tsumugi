# M3b2 Fluency Stage (strip, Settings, Run screen, field check) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (owner rule, 2026-10-23).

**Goal:** The Run strip, header and nav card name Fluency, Settings gets a Fluency runner row and the standalone-honorific switch, the Run screen gets "Also polish lines already accepted", and the whole feature is field-checked on D.C.5.

**Architecture:** `run_strip.py` gains one stage item; the frontend is mostly generic over `job.stages`, so it needs a type, a label entry and two controls. M3b1 (backend and API) must be merged first.

**Tech Stack:** Python, FastAPI, pytest; React, TypeScript, Vite, Tailwind, vitest.

**Spec:** `docs/superpowers/specs/2026-10-27-fluency-stage-design.md` (section 6 and 7). Plan before it: `2026-10-27-m3b1-fluency-stage-backend.md`.

## Global Constraints

- UI: IBM Plex Sans, no gradients, shadows, emoji, robot or sparkle icons, no all-caps labels; reuse the markup of the Review row and the existing Run checkbox.
- Stage word is "Fluency" everywhere (strip, header "Running, fluency stage", nav card, Activity log chip, History).
- Settings: the row choice saves at once; the honorific checkbox saves at once, is on by default and is disabled while the Fluency row is Off or a save is pending.
- Run checkboxes: "Also review lines already accepted" stays; "Also polish lines already accepted" is new; each shows only when its runner is set and is cleared once a run is live. `fluency_again` stays API only.
- A stopped or failed run keeps its stopped stage unticked and unhighlighted (M3a2 rule); a stage that selected 0 lines is left out.
- Tests first; commit messages `<type>: <description>`; never commit `tools/VNTextPatch/names.xml`.
- Backend: `cd backend && .venv/bin/python -m pytest <path> -v`. Frontend: `cd frontend && npm test -- <file>`, then `npm run lint` and `npm run build`. Known flake: `NeedsYou.test.tsx` "a group that empties falls back to All, and stays there".

## Review Focus

1. While fluency runs, Draft must not stay highlighted (the `_PIPELINE_ORDER` and `later_included` pair must both gain fluency) (Task 1).
2. A job from before M3b (no `fluency` key, no `options["fluency"]`) shows no Fluency item (Task 1).
3. A 409 `no fluency runner` reads as a sentence, not the raw detail (Task 2).
4. The honorific switch cannot be toggled while the row is Off, and a failed save shows its error and leaves the box as it was (Task 3).
5. A started run sends both accepted-line options, and a box ticked for one runner is cleared when that runner is removed (Task 4).

## File Structure

- Modify `backend/app/run_strip.py`; frontend `types.ts`, `components/run/stages.ts`, `components/run/RunHeader.tsx`, `components/run/useRunStream.ts`, `components/settings/PipelineStages.tsx`, `pages/settings/PipelinePage.tsx`, `pages/RunPage.tsx`, `services/api.ts`, `test/factories.ts`.
- Tests: `backend/tests/test_run_strip.py`; frontend `*.test.tsx` beside each component.

---

### Task 1: The strip data

**Files:** Modify `backend/app/run_strip.py` (`_PIPELINE_ORDER` l.8, inclusion l.42-44, `later_included` l.49-51, items l.80-140); Test `backend/tests/test_run_strip.py` (sample at l.34-64)

**Interfaces:**
- Produces: `_PIPELINE_ORDER = ["draft", "review", "fluency", "autofix", "rereview"]`; a strip item `{"key": "fluency", "label": "Fluency", "state", "done", "total"}` between Review and QC, `done` from `stage_counts.get("fluency", 0)`, `total` from `summary["fluency"]["selected"]` or `None`; `include_fluency = bool(options.get("fluency") or "fluency" in summary) and not _selected_nothing(summary, "fluency")`; `later_included = (include_review, include_fluency, include_autofix, include_rereview)`.

- [ ] **Step 1: Failing tests:** a run with `options={"review": True, "fluency": True}` lists Draft, Review, Fluency, QC, Auto-fix in that order; a project with no fluency runner lists no Fluency item; `summary["fluency"] == {"selected": 0}` leaves it out; with `summary["stage"] == "fluency"` the Fluency item is `current`, Draft and Review are `done` and Draft is not highlighted; a draft-less run (`summary["draft"] == {"selected": 0}`) with fluency current highlights Fluency; the item is `done` only when the job is `done` or `done_with_errors`, and a `cancelled` job keeps Fluency unticked and unhighlighted; an old job (no `fluency` key, no option) is unchanged; `done` counts distinct lines with a fluency `AiResponse` in the job.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** by copying the Review item block and condition.
- [ ] **Step 4: Run `tests/test_run_strip.py` and `tests/api/test_jobs_api.py`, expect PASS.**
- [ ] **Step 5: Commit** `feat: show the fluency stage in the run strip data`

### Task 2: Fluency in the strip, log and header text

**Files:** Modify `frontend/src/types.ts:244-250` (`JobStage.key`), `frontend/src/components/run/stages.ts` (`STAGES`), `frontend/src/components/run/RunHeader.tsx:12-16` (`MESSAGES`); Test `components/run/stages.test.ts`, `PipelineStrip.test.tsx`, `RunHeader.test.tsx`, `components/layout/RunCard.test.tsx`, `components/layout/useRunStatus.test.ts`, `components/lines/historyModel.test.ts`

**Interfaces:**
- Produces: `'fluency'` in the `JobStage.key` union; `STAGES.fluency = { label: 'Fluency', text: 'text-indigo', bar: 'border-indigo' }`; `MESSAGES['no fluency runner'] = 'Choose a fluency runner in Settings, or turn Fluency off.'`.

- [ ] **Step 1: Failing tests:** `stageOf('fluency')` returns label `Fluency` in indigo; the strip renders "Fluency 3 of 10" and a ticked Fluency when done; the header reads "Running, fluency stage"; a 409 `no fluency runner` shows the sentence; the nav card reads "Running · Fluency, 30 of 86 lines"; a History entry with stage `fluency` is labelled Fluency.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** The strip, nav card and History are generic over `stages` and `stageOf`; only the type, the entry and the message change.
- [ ] **Step 4: Run the files above, expect PASS; then `npm run lint` and `npm run build`.**
- [ ] **Step 5: Commit** `feat: name the fluency stage in the run strip, log and header`

### Task 3: The Fluency row and the honorific switch in Settings

**Files:** Modify `frontend/src/types.ts` (`ProjectOut` l.23-49, `ProjectPatch` l.58-64), `frontend/src/test/factories.ts`, `components/settings/PipelineStages.tsx` (state l.74, `choose` l.76-88, Review row l.129-142), `pages/settings/PipelinePage.tsx` (l.25-31 and help l.51); Test `components/settings/PipelineStages.test.tsx`, `pages/SettingsPage.test.tsx` (help text ~l.626-631)

**Interfaces:**
- Produces: `ProjectOut.fluency_guard_standalone_honorifics: boolean` and the same optional field on `ProjectPatch`; `PipelineStages` gains a prop `standaloneHonorifics: boolean`; a Fluency row (label `Fluency runner`, default option `Off (skip fluency)`, description "Polishes the English alone, without the Japanese. Works best with Review on, since nothing else checks a rewrite against the source") and a checkbox "Protect standalone honorifics (Senpai, Sensei)".

- [ ] **Step 1: Failing tests:** choosing a Fluency runner calls `updateProject(slug, { stage_runners: { ...current, fluency: name } })`; "Off" saves `''`; the checkbox shows the saved value, is checked by default, calls `updateProject(slug, { fluency_guard_standalone_honorifics: false })` when unticked, is disabled while the Fluency row is Off and while a save is pending; a failed save shows the error and the box keeps its saved value; every select, including `Fluency runner`, is disabled while a save is pending (extend the `labels` list in that test); the help text on `PipelinePage` mentions that with a Fluency runner set a line is accepted only after polish (update the asserted string in `SettingsPage.test.tsx`).
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** by copying the Review row and the checkbox markup at `RunHeader.tsx:107-118`; `PipelinePage` passes `data.project.fluency_guard_standalone_honorifics`.
- [ ] **Step 4: Run the two test files, then `npm test`, `npm run lint`, `npm run build`.**
- [ ] **Step 5: Commit** `feat: add the Fluency row and the standalone-honorific switch to Settings`

### Task 4: "Also polish lines already accepted"

**Files:** Modify `components/run/RunHeader.tsx` (props l.60-66, state l.71-74, render l.105-122), `components/run/useRunStream.ts` (l.31, l.87), `services/api.ts:136-140` (`runPipeline`), `pages/RunPage.tsx` (`reviewReady` ~l.47, `<RunHeader>` l.71-77); Test `components/run/RunHeader.test.tsx` (l.173-211), `pages/RunPage.test.tsx` (l.403-460)

**Interfaces:**
- Produces: `RunHeader` prop `fluencyReady: boolean`; `onStart(options: { review_accepted: boolean; fluency_accepted: boolean })`; `runPipeline(slug, scope, options: { review_accepted?: boolean; fluency_accepted?: boolean })`; `RunPage` derives `fluencyReady` from `project.stage_runners?.fluency` the way it derives `reviewReady`.

- [ ] **Step 1: Failing tests:** the new box shows only when `fluencyReady`; it starts unticked; Run pipeline sends `{ review_accepted, fluency_accepted }` with each true only when its runner is ready and its box ticked; the box is cleared once a run is live and when `fluencyReady` turns false; the existing review-box tests now expect both keys (update every `onStart` and `run` expectation, for example `{ review_accepted: true, fluency_accepted: false }`); `RunPage` sends the new options to `runPipeline`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** beside the review checkbox, same markup.
- [ ] **Step 4: Run both files, then `npm test`, `npm run lint`, `npm run build`, `npm run e2e`.**
- [ ] **Step 5: Commit** `feat: add the polish-accepted-lines checkbox to the Run screen`

### Task 5: Field check on D.C.5 and the docs (the owner and Claude, not agy)

**Files:** Modify `docs/superpowers/plans/2026-10-23-master-plan.md` (M3b entry, l.128-133, status like M3a's at l.126; order l.192), `AGENTS.md` ("Where the plan stands": add an M3b bullet after the M3a ones, set the Next and Then lines, refresh test counts and the stage-name limits), `docs/superpowers/specs/2026-10-27-fluency-stage-design.md` (status line)

This task is run by the owner and Claude through the Chrome DevTools MCP (see AGENTS.md "Field-check access"); the Run screen has no scope control, so a bounded run goes through `POST /api/projects/dc5/pipeline`. Ask the owner for the token URL each session; never store it.

- [ ] **Step 1: Restart and set up.** After the pull, the owner restarts the server. Set the Fluency row to a runner (the owner's choice; `agy-gemini-low` is the untried-for-this-stage option) and confirm the honorific box is on. Confirm the project still has its review runner.
- [ ] **Step 2: Bounded run.** On two or three files (not file 9) run the pipeline with `fluency_accepted` and, for the first run, `review_accepted` off. Check in both themes: header "Running, fluency stage", strip Draft left out, then Fluency, QC, Auto-fix and Re-review as they apply; nav card; a `rewrote` Decisions row with note and diff; History shows a Fluency entry with the old text kept; no line outside the scope changed.
- [ ] **Step 3: The two numbers.** From the job's events (the `rewrote` and `flagged` events carry `line_ids`; the second pass is the stage-`review` events after the last fluency event): the rewrite rate (fluency `rewrote` over `summary["fluency"]["selected"]`) and the drift rate (of the lines fluency rewrote, the share the re-review then rewrote or flagged). Report both. A high drift rate means the owner tightens the prompt before any run over the 3,552 accepted lines.
- [ ] **Step 4: Edge checks.** Untick the honorific box and read the next request's behaviour in a unit-level probe (the setting reaches the guard); a Stop during the stage; a guard trip or model flag on an `accepted` line leaves it `accepted` with an `AiResponse` note in History; a guard trip on a `drafted` line lands in Needs you under `Flag` with the masked proposal. Record what was not exercised.
- [ ] **Step 5: Docs and commit.** Update the three files above with the results, `Next: M3c Escalate`, and the test counts (`cd backend && .venv/bin/python -m pytest`, `cd frontend && npm test`). Commit `docs: record the M3b field check on D.C.5 and set M3b done`.

---

## Self-review (done at writing time)

- Spec coverage for section 6 and 7: strip and header (T1, T2), Activity log entry (T2), `Fluency failed` chip (backend only, M3b1 Task 9; `reasonTone` already treats unknown labels as crimson), run checkboxes (T4), History label (T2, generic), Settings row and switch (T3), the two field-check numbers and the guard checks (T5).
- Names: `fluencyReady`, `fluency_accepted`, `standaloneHonorifics`, `fluency_guard_standalone_honorifics`, `include_fluency` match M3b1.
