# X3b: Let an agent extract on an API runner (panel) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Get the raw scripts panel lets the owner pick the extract runner and the Approval/Yolo mode, and answer an approval card while an API agent waits.

**Architecture:** Everything sits in the agent `ExtractJob` block of `GetScriptsPanel.tsx`. A small `ExtractAgentControls` component holds the runner select and the mode switch. A small `ApprovalCard` component renders the pending card. Both read `GET /extract`, which the panel already calls and which X3a extends. While a job runs, the panel re-reads `GET /extract` on the same poll that follows the log, so a card shows within a poll.

**Tech Stack:** React, TypeScript, Tailwind, Lucide, Vitest, Testing Library.

**Spec:** `docs/superpowers/specs/2026-10-31-api-agent-extract-design.md`. **Depends on:** X3a merged into the branch (routes `PUT /extract/runner`, `PUT /extract/mode`, `POST /extract/approval`, and `GET /extract` returning `runner`, `mode`, `approval`).

## Global Constraints

- UI rules (AGENTS.md):
  - no gradients, no shadows, no emoji, robot or sparkle icons, no all-caps labels;
  - IBM Plex Sans; monospace only for the SHA-256 and the program path in the card;
  - Paper Soft cards (10px radius, 1px rule, no shadow), 6px controls;
  - Light and Dark themes through the existing tokens.
- The compact layout sweep (`frontend/e2e/layout.spec.ts`) stays green at 896, 1024, 1280 and 1440 px.
- The mode switch and Allow/Deny show disabled with the existing host-only note on a LAN device without host actions (`HostActionsContext`), like Launch.
- No select value means agy, shown as "agy (default)".

## Review Focus

1. **A card that arrives while the page is open on another tab or device.** Expected: it shows within one poll, and only one Allow or Deny lands. A second answer gets the 409 and shows "Already answered." Pinned in Task 2.
2. **A saved runner removed from Settings since.** Expected: the select shows "<name> (missing)" with the crimson mark that PipelineStages uses, and starting shows the 409 text. Pinned in Task 1.
3. **Stop pressed while a card waits.** Expected: the card disappears and the job ends cancelled, with no Allow possible after. Pinned in Task 2.
4. **The 896 px compact width with a long program path and a 64-character hash.** Expected: the card wraps the path and the hash with no sideways page scroll. Pinned in Task 2 through the layout sweep.
5. **Changing the runner while an extract runs.** Expected: the select and the mode switch are disabled, as the Run checkbox is once a run is live. Pinned in Task 1.

---

### Task 1: Runner select and mode switch

**Files:**
- Modify: `frontend/src/services/api.ts`.
  - `getExtract`'s type gains `runner: string | null`, `mode: 'approval' | 'yolo'` and `approval: ExtractApproval | null`.
  - New `putExtractRunner(slug, runner: string | null)`.
  - New `putExtractMode(slug, mode)`.
  - Type `ExtractApproval = { id: number; program: string; sha256: string; url: string | null; args: string[]; reason: string; state: 'pending' }`.
- Create: `frontend/src/components/projects/ExtractAgentControls.tsx`
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx`. It renders the controls inside the agent block, above the button, and loads runners with `getSettings()`.
- Test: `frontend/src/components/projects/ExtractAgentControls.test.tsx`

**Interfaces:**
- Produces: `ExtractAgentControls({ slug, runners, runner, mode, disabled, onChanged }: { slug: string; runners: RunnerView[]; runner: string | null; mode: 'approval' | 'yolo'; disabled: boolean; onChanged: (next: { runner: string | null; mode: 'approval' | 'yolo' }) => void })`.

- [ ] **Step 1: Write the failing tests**
  - `lists agy (default) first, then agy runners, then API runners, by name`
  - `choosing a runner calls putExtractRunner and reports it`
  - `choosing agy (default) sends null`
  - `a saved runner missing from Settings shows "(missing)"`
  - `the mode switch hides for an agy runner and shows Approval and Yolo for an API runner`
  - `mode switch is disabled with the host-only note on a LAN device without host actions`
  - `everything is disabled while an extract runs`
  - `a failed save shows its detail and keeps the old value`

- [ ] **Step 2: Run, expect FAIL**: `cd frontend && npx vitest run src/components/projects/ExtractAgentControls.test.tsx`
- [ ] **Step 3: Implement.** Use a native `select` and the existing segmented control style used by the assistant's Approval/Yolo switch.
- [ ] **Step 4: Run, expect PASS**, plus `npx vitest run src/components/projects/GetScriptsPanel.test.tsx`
- [ ] **Step 5: Commit** `feat: runner and mode for Let an agent extract`

### Task 2: Approval card

**Files:**
- Modify: `frontend/src/services/api.ts`. New `answerExtractApproval(slug, body: { job_id: number; approval_id: number; allow: boolean })`.
- Create: `frontend/src/components/projects/ApprovalCard.tsx`
- Modify: `frontend/src/components/projects/GetScriptsPanel.tsx`. While the agent job runs, the existing poll also calls `getExtract`, and the card shows above the live log when `approval` is set.
- Modify: `frontend/e2e/layout.spec.ts` (or `e2e/layoutSweep.ts`). The sweep covers the panel with a pending card from the e2e fake.
- Test: `frontend/src/components/projects/ApprovalCard.test.tsx`, `GetScriptsPanel.test.tsx`

**Interfaces:**
- Consumes: Task 1's `ExtractApproval`.
- Produces: `ApprovalCard({ slug, jobId, approval, onAnswered }: { slug: string; jobId: number; approval: ExtractApproval; onAnswered: () => void })`.

The card copy:
- Title: "The agent wants to run a downloaded program".
- Rows: Program, From (the URL, or "Made in downloads"), SHA-256, Arguments, Why.
- Buttons: Allow and Deny.
- Note under them: "Allow lets it run this file for the rest of this run, whatever its arguments."

- [ ] **Step 1: Write the failing tests**
  - `shows program, source, hash, arguments and why`
  - `shows Made in downloads when there is no URL`
  - `Allow and Deny post the answer once and disable both while out`
  - `a 409 shows Already answered`
  - `buttons are disabled with the host-only note on a LAN device without host actions`
  - in `GetScriptsPanel.test.tsx`: `a pending approval from getExtract shows the card while the agent runs, and it goes when the next poll has none`

- [ ] **Step 2: Run, expect FAIL**: `cd frontend && npx vitest run src/components/projects/ApprovalCard.test.tsx src/components/projects/GetScriptsPanel.test.tsx`
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run everything, expect PASS**

Run: `cd frontend && npm test && npm run build && npm run lint && npm run e2e`
Expected: all pass. Lint shows only the three intentional warnings it shows today.

- [ ] **Step 5: Commit** `feat: approval card for the API extract agent`

### Task 3: Hand-off docs

**Files:**
- Modify: `AGENTS.md` (X3 under Done once field-checked, or "built, field check outstanding"), `docs/superpowers/plans/2026-10-23-master-plan.md` (X3 row).

- [ ] **Step 1: Update both.** Cover:
  - the runner select;
  - the API tool set and its limits;
  - Approval/Yolo;
  - the best-effort argument check as a known limit;
  - the test counts.
- [ ] **Step 2: Commit** `docs: X3 in the hand-off`
