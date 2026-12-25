# Glossary Quality Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement task-by-task. Steps use checkbox syntax.

**Goal:** Preserve glossary context and prevent glossary-driven mistranslations and repeated rejected repairs.
**Architecture:** Reuse glossary formatting, share occurrence matching, extend existing models/API/editor, and attach rejection evidence to Review revisions.
**Tech Stack:** Existing Python/SQLAlchemy/FastAPI and React/TypeScript; no new dependencies.
**Spec:** `docs/superpowers/specs/2026-11-09-glossary-quality-design.md`

## Global Constraints

- Keep pipeline order, Review restore policy, automatic acceptance and cultural guards.
- No additional runner calls or dependencies; never modify real project translations or credentials.
- Old databases gain empty exclusions and nullable rejection evidence.
- Subagents use Sonnet by default. For this part's review only, the owner later requested review here, authorizing a fresh Codex reviewer after both Sonnet logins failed.

## Review Focus

- An excluded occurrence beside a genuine occurrence must still enforce the term.
- Longer and overlapping source phrases must suppress only covered spans.
- Apostrophes and punctuation must not break valid English terms.
- Source-term edits must not leave invalid stored exclusions.
- Human changes and fresh drafts must invalidate prior repair rejection evidence.

### Task 1: Preserve Fluency glossary context

**Files:** `backend/app/translation/fluency.py`, `backend/app/translation/names.py`, `backend/tests/translation/test_fluency_request.py`.
**Interfaces:** Retain `build_fluency_request`; reuse `_glossary_line` for relevant entries, including listed/pending forms only.

- [x] Add a failing rendered-request test for source term, main note, alternative when-note and pending status; prove unrelated entries remain absent.
- [x] Replace English-only rendering with the existing formatter; retain English matching and judge IDs.
- [x] Update tests that deliberately expected stripped metadata; run `pytest tests/translation/test_fluency_request.py -q` from backend.

### Task 2: Consistent glossary occurrence matching and exclusions

**Files:** new `backend/app/glossary_matching.py`; existing models, glossary API, QC rules, names/fluency; `frontend/src/types.ts`, `frontend/src/components/settings/GlossaryEditor.tsx`; corresponding tests.
**Interfaces:** `source_mentioned(text, source, exclusions=(), longer_terms=()) -> bool`; `target_mentioned(text, target) -> bool`; `GlossaryEntry.source_exclusions` JSON list default `[]`; API same field, optional on input.

- [x] Add RED tests for Purin/printouts, separate genuine mentions, overlapping/nested phrases, cat/catastrophe, punctuation and possessives; API roundtrip/null/invalid exclusions/source edits/rechecks and migration defaults; editor save, clear and dirty state.
- [x] Implement shared occurrence checks; source exclusions apply consistently in prompts and QC. English term boundaries use Unicode word characters and case folding.
- [x] Add model field with server default `[]`, validated API list, and row textarea. Normalize legacy frontend responses to an empty list.
- [x] Run matching/QC/glossary API/names/Fluency tests and glossary editor tests; typecheck frontend.

### Task 3: Prevent exact rejected Auto-fix repetitions

**Files:** models, `backend/app/translation/review.py`, `backend/app/translation/autofix.py`, review/autofix and migration tests.
**Interfaces:** `Revision.rejected_autofix: dict | None`; snapshot `{source: str, candidate: str}` only when restoring changes involving Auto-fix.

- [x] Add RED integration tests using actual Auto-fix then Review restore then retry: same candidate kept with QC open and explanatory note; different candidate allowed; source/baseline changes and human/fresh-draft boundaries reset; Fluency-only restoration does not block Auto-fix.
- [x] Capture evidence on restore; check it before applying strict-progress candidate. Do not change other guards.
- [x] Run review, Auto-fix and pipeline regression tests.

### Task 4: Verify and hand off

- [x] Run backend suite, frontend suite/build/lint and relevant layout checks; distinguish known failures.
- [x] Review the full diff independently; the owner-selected fresh Codex reviewer found a rollback-protection gap, which was fixed and re-reviewed clean.
- [x] Update master plan, handoff and AGENTS with exact build/test status and Windows field-check steps. No push; leave changes reviewable locally.

Execution: local implementation, then independent Codex review at the owner's explicit request after Sonnet authentication failed. Evidence: `docs/records/2026-11-09-glossary-quality-verification.md`. Subsequently merged to `main` `e35e63c` after the owner authorized merge and push; deployment evidence is in the verification document.

Windows field checks subsequently passed on isolated copies over `realpha39@rec39` (code `ea7eb36`, 195 focused tests and both browser themes/widths). Independent Codex review was subsequently completed here at the owner's request. Its rollback-protection finding was fixed and re-reviewed clean; 80 post-fix Windows API/rollback tests passed. Live checkout, projects and server were unchanged.
