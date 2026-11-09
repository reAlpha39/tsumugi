# Bounded overflow retry Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans inline, then a fresh whole-branch reviewer.

**Goal:** Give an overflow-only Auto-fix rejection one guarded retry.
**Architecture:** Inspect first replies before saving; rebuild a subset request with masked rejection feedback, then use the existing translation and save paths. Keep one decision per line and record both replies.
**Tech Stack:** Existing Python, SQLAlchemy and pytest; no dependencies.
**Spec:** `docs/superpowers/specs/2026-11-09-bounded-overflow-retry-design.md`

## Global Constraints

One logical QC retry per line. Existing QC, restore protection, re-review, Pause and Stop remain. No measured row payloads, settings or UI added.

## Review Focus

- Concurrent owner edits or approvals: preserve their text, skip extra calls.
- Previously restored candidates: do not revive them through a retry.
- Fallback and reduced-context answers: do not repeat them at full context.
- Retry failures or missing IDs: preserve the baseline and report normal failures.
- Mixed chunks: retry only eligible lines, count decisions once and both calls' usage.

### Task 1: Auto-fix retry

**Files:** `backend/app/translation/autofix.py`, `backend/app/translation/pipeline.py`, `backend/tests/translation/test_autofix_overflow_retry.py`.
**Interfaces:** `build_autofix_request(..., feedback: dict | None = None)` and pipeline `_chunk`; no external API change.

- [x] Write tests for successful retry, bounded rejection, masking, mixed chunks, restored candidates, owner edits, Stop, retry failures and re-review.
- [x] Run the new tests and observe failures due to the absent retry.
- [x] Implement eligibility and feedback construction before the single final save.
- [x] Run focused translation tests, then full backend suite; report baseline failures explicitly.
- [x] Commit product change and tests after review.

### Task 2: Windows verification and Review experiment

**Files:** private experiment scripts and a public verification report. Consumes Task 1 code for copy-only Windows replay.

- [x] Check active work; save and verify AGY max_concurrency=1 without disclosing settings secrets.
- [x] Run serial fact-focused Review probes against frozen error and faithful controls; retain raw answers privately and report limits.
- [x] Exercise the retry on a Windows project copy, including real runner feedback and production QC/re-review.
- [x] Fresh branch review; fix reduced-context provenance (real-flow RED→GREEN). Handoff and deployment status recorded after the Windows replay.
