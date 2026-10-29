# B1b: Draft by OpenRouter batch and run cost, frontend — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The runner card gets the Batch checkbox; the Run screen says when Draft is waiting for a batch; the Run card, the Logs run detail and Copy log show the run's cost.

**Architecture:** Reads only what B1a's API returns: `RunnerConfig.batch`, `job.summary.batch` (list of `{id, chunks, status, done, total}`) and `job.stats.cost`, `batch_cost`, `cost_partial`. One formatter, `costText`, is shared by the three places that show cost.

**Tech Stack:** React, TypeScript, Vite, Tailwind, vitest.

**Spec:** `docs/superpowers/specs/2026-10-29-openrouter-batch-draft-design.md` (B1), sections 2 and 7. Mockups: `.superpowers/brainstorm/28424-1793258871/content/` (`batch-mockup.html` 1–3, `run-cost-row.html`, `logs-cost.html`). Needs B1a merged.

## Global Constraints

- UI rules (AGENTS.md): no gradients or shadows, no emoji, no all-caps; IBM Plex Sans; pills for status; both themes.
- Copy, verbatim: checkbox "Batch: about half price, answers in minutes to hours. Draft stage only; other stages make normal calls."; header pill "Waiting for batch"; strip and nav "Draft · waiting for batch, 412 of 980" (no count: "Draft · waiting for batch, in progress"); cost forms `$0.04`, `$2.05 (batch $1.84)`, `$0.03 + agy`, `–`, sub-cent `$0.0042`.
- Every subagent runs on sonnet.

## Review Focus

1. Endpoint edited from OpenRouter to another host with Batch ticked: the box hides and `batch` saves as false (Task 1 test `clears batch when the endpoint leaves OpenRouter`).
2. A run with several batches (413 split): the waiting text sums `done` and `total` over unfinished batches (Task 2 test `sums progress over several batches`).
3. `summary.batch` on an old job is missing or malformed: no waiting text, no crash (Task 2 test `ignores a missing or malformed batch summary`).
4. `cost` of exactly 0 shows `$0.00`, not `–` (Task 3 test `zero cost is shown`).
5. Pruned run with figures lacking cost keys: `–` (Task 3 test `old figures without cost show a dash`).

---

### Task 1: Batch checkbox on the runner card

**Files:**
- Modify: `frontend/src/components/settings/RunnerEditor.tsx`, the runner types in `frontend/src/types.ts`
- Test: `frontend/src/components/settings/RunnerEditor.test.tsx`

- [ ] **Step 1: Failing tests:** `shows the batch box only for an OpenRouter endpoint` (`https://openrouter.ai/api/v1` → box; `http://localhost:8080/v1` and agy → none); `saves batch with the runners` (ticked → PUT body has `batch: true`); `clears batch when the endpoint leaves OpenRouter`; `a ticked box counts as an unsaved edit`.
- [ ] **Step 2:** `cd frontend && npm test -- RunnerEditor` → FAIL.
- [ ] **Step 3:** Add `batch: boolean` to the runner row and config types; host test mirrors the backend (`openrouter.ai` or a subdomain), via `new URL(...)` in a try/catch.
- [ ] **Step 4:** Run → PASS. **Step 5:** Commit `feat: batch box on OpenRouter runner cards`.

### Task 2: Waiting for batch on the Run header, strip and nav card

**Files:**
- Modify: `frontend/src/components/run/stages.ts` (add `batchWait(job): { done: number | null; total: number | null } | null`), `RunHeader.tsx`, `PipelineStrip.tsx`, `frontend/src/components/layout/RunCard.tsx`
- Test: the matching `*.test.tsx` files and `stages.test.ts`

- [ ] **Step 1: Failing tests:** `batchWait` returns null when `summary.batch` is missing, malformed, or every batch is `completed`/terminal, or the current stage is not draft; `sums progress over several batches`; header shows the "Waiting for batch" pill beside "Running, draft stage"; strip's Draft item reads "Draft · waiting for batch, 412 of 980" (and "…, in progress" with `done` null); nav card reads "Running · Draft, waiting for batch, 412 of 980"; `ignores a missing or malformed batch summary`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement (pill uses the ochre tone already used for waiting states). **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: show when Draft is waiting for a batch`.

### Task 3: Cost in the Run card, Logs detail and Copy log

**Files:**
- Modify: `frontend/src/components/logs/format.ts` (add `costText(stats: Pick<JobStats, 'cost' | 'batch_cost' | 'cost_partial'>): string`), `frontend/src/types.ts` (`JobStats.cost: number | null`, `batch_cost: number | null`, `cost_partial: boolean`, all optional for old payloads), `components/run/RunSidebar.tsx` (row `['Cost', costText(stats)]` right after Tokens), `components/logs/RunDetail.tsx` (a line under `tokensText` in the Average reply cell), `components/logs/logText.ts` (`, cost <costText>` after the tokens)
- Test: `format.test.ts`, `RunSidebar` test, `RunDetail.test.tsx`, `logText.test.ts`

- [ ] **Step 1: Failing tests** (`costText`): `0.04 → "$0.04"`; `{cost: 2.05, batch_cost: 1.84} → "$2.05 (batch $1.84)"`; `{cost: 0.03, cost_partial: true} → "$0.03 + agy"`; `{cost: null} → "–"`; `0.0042 → "$0.0042"`; `zero cost is shown` (`0 → "$0.00"`); `old figures without cost show a dash` (keys absent → "–"). Plus one render test each: the Cost row sits right after Tokens; the Logs cell shows the cost line; Copy log's second line ends with `, cost $2.05 (batch $1.84)`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement (below $0.01: `toPrecision(2)` → `$0.0042`; else `toFixed(2)`). **Step 4:** Run `npm test`, `npm run build`, `npm run lint` → PASS.
- [ ] **Step 5:** Commit `feat: run cost on the Run screen and Logs`.

### Task 4: Field check (owner present)

- [ ] Owner copies their OpenRouter runner as `deepseek-batch` with Batch on and the key typed again, puts it in dc5fl's Draft slot.
- [ ] Draft one dc5fl file (`POST /api/projects/dc5fl/pipeline` with `{scope:{file_ids:[N]}}`, or the Run screen) and watch in both themes: header pill, strip and nav text, log events, the completed event's cost, the Cost row and the Logs detail; compare with OpenRouter's activity page.
- [ ] Read that file's chunk edges against chunk middles for drift (spec option 1); note wait and cost.
- [ ] Record the result in the master plan and AGENTS.md; set the Draft slot back if the owner wants.
