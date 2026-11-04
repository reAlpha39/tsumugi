# Live Log Errors Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox syntax.

**Goal:** Make pipeline failures and their available reply traces accessible from the live log.

**Architecture:** Carry bounded, scrubbed response diagnostics with each runner result through the missing-line retry path into the corresponding persistent failure event. Render those events in an Errors view and reuse their details in run history.

**Tech Stack:** Python, SQLAlchemy, FastAPI, React, TypeScript.

**Spec:** `docs/superpowers/specs/2026-11-04-live-log-errors-design.md`

## Global Constraints

Keep credentials and access tokens out of logs; preserve existing pipeline decisions and Paper Soft styling. Existing events without diagnostics must remain readable.

## Review Focus

- Concurrent chunks must never exchange response traces.
- Partial replies and recursively split retries must associate each line with its own attempts.
- Non-invalid failures and old runs must display without a trace.
- Responses containing secrets must be scrubbed before persistence.
- Pruning bulky events must retain the failure trace.

### Task 1: Capture failure diagnostics

**Files:** Modify `backend/app/translation/runners.py`, `backend/app/translation/agy_runner.py`, `backend/app/translation/pipeline.py`; inspect batch runner and existing scrubber; test in `backend/tests/translation/`.

- [ ] Write failing tests for API, agy and batch results with invalid or partial replies, verifying scrubbed bounded response text, empty responses, and unchanged parsed replies.
- [ ] Run those focused tests and confirm they fail for missing diagnostics.
- [ ] Extend `RunnerResult` with optional diagnostic response text; capture it at each response parsing boundary, with a fixed size bound and the existing secret scrubbing mechanism. Do not store raw credentials.
- [ ] Write failing pipeline tests covering first response and retry, partial responses, recursive splits, concurrent chunks, and unavailable responses. Assert each failed line receives only its own attempt trace.
- [ ] Pass diagnostics explicitly through the retry call tree and attach them to `failed` event data; retain the existing error and line IDs. Preserve the trace when bulky events are pruned.
- [ ] Run the focused runner and pipeline tests and confirm they pass.

### Task 2: Show errors and traces

**Files:** Modify `frontend/src/components/run/ActivityLog.tsx`, `EventRow.tsx`, `EventList.tsx`, relevant view state callers, and `frontend/src/components/logs/RunDetail.tsx`; test in their existing test files.

- [ ] Write failing tests for the Errors tab, count, stage filter, live additions, empty state, line links, expandable trace, and old or unrelated failures without trace data.
- [ ] Run the focused component tests and confirm they fail.
- [ ] Add the Errors view and render `failed` events with expandable diagnostic details; reuse the rendering in run history. Show unavailable details honestly and preserve Decisions and Verbose behavior.
- [ ] Run the focused component tests and frontend build; confirm they pass.

### Task 3: Finish

**Files:** `docs/known-limits.md`, `docs/handoff-detail.md`, master plan and `AGENTS.md` as applicable.

- [ ] Review the complete diff against the spec, including secret handling, pruning, and concurrent retries; address findings.
- [ ] Run relevant backend and frontend checks, document material limits and field-check status, and report results. Do not push without the owner's approval.
