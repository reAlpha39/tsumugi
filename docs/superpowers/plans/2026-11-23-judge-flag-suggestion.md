# Judge Suggestion on a Flag Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Scan judge that flags a glossary proposal may suggest the fields it would use; Reference > Flagged shows the suggestion with an Accept suggestion button.

**Architecture:** `settle()` in `prepare_judge.py` reads a suggestion from a flag reply with the same `_edits` parser an edit uses (now also reading `category`) and returns it on `Settled.suggested`; the Scan's `_settle_batch` stores it as `payload.judged.suggest` and names it in the log. `FlaggedItems.tsx` renders it and accepts with it as the edit.

**Tech Stack:** Python 3.12 (FastAPI, SQLAlchemy), pytest; React + TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-11-23-judge-flag-suggestion-design.md`

## Global Constraints

- The suggestion is advice only: never applied automatically, never passed through the gates (`NAME_MISMATCH`, `UNBACKED_EDIT`, reading conflicts).
- Suggestion fields: `english`, `kind`, `category`, `entry_note`; only fields that differ from the proposal; `category` must be one of `CATEGORIES` (`location`, `item`, `concept`, `other`) else ignored; `kind` one of `KINDS`.
- An unusable suggested English drops the whole suggestion; the flag stays.
- A gate-turned edit's fields are the suggestion; `judged.english` keeps being written as now.
- `payload.judged.suggest` is written only when non-empty.
- Scope: the Scan's glossary judge only. `audit_job.py` and the style judge do not store or show suggestions.
- UI rules: no gradients, shadows, emoji or all-caps labels; existing `primaryButton`/`secondaryButton`, `WRAP`, `dl` row style.
- Commit messages `<type>: <description>`. Never use `git stash`.

## Review Focus

- A flag reply with `"kind": "flexible"` and no `english`: the suggestion is `{kind: "flexible"}` and the row shows "Flexible" alone.
- A flag reply whose suggestion equals the proposal on every field: no `suggest` key, no row, no button.
- A flagged proposal from before this change with only `judged.english`: the row shows that English, Accept suggestion sends `{english}`.
- An edit that only changes `category`: the log line says the category changed, not "rewrote the note".
- A held character name (key a character holds) whose judge suggests `kind: flexible`: stored as suggested (advice only); the owner's accept goes through `accept()` as any owner edit.

---

### Task 1: Backend: the judge's suggestion on a flag

**Files:**
- Modify: `backend/app/translation/prepare_judge.py` (`JUDGE_SCAN_SYSTEM`, `Settled`, `_edits`, `settle`)
- Modify: `backend/app/translation/prepare.py` (`_settle_batch` ~line 998, `_scan_flag_line`, `_scan_verdict_line`)
- Test: `backend/tests/translation/test_prepare_judge.py`

**Interfaces:**
- Produces: `Settled.suggested: Mapping[str, str] = field(default_factory=dict)` (or `{}` via a frozen-safe default); `payload["judged"]["suggest"]: dict[str, str]` with keys among `english`, `kind`, `category`, `entry_note`.

- [ ] **Step 1: Write the failing tests** in `test_prepare_judge.py`, using the existing `run`, `scan`, `judge_of`, `translated_rows`, `proposals`, `term` helpers:
  - `test_a_flag_carries_the_judges_suggestion`: judge `{"text": "drop the honorific", "verdict": "flag", "english": "Mr. Boyfriend", "kind": "flexible", "category": "other"}` on a proposal scanned as `("Hyouji", "fixed")` (category `concept`); assert status `flagged`, `judged["suggest"] == {"english": "Mr. Boyfriend", "kind": "flexible", "category": "other"}`, `payload["english"] == "Hyouji"` and no `GlossaryEntry` exists.
  - `test_a_suggestion_with_unusable_english_is_dropped_but_the_flag_stays`: flag with `"english": ""` and `"kind": "flexible"`; assert flagged and `"suggest" not in judged`.
  - `test_a_suggestion_with_an_unknown_category_ignores_it`: flag with `"category": "person"`, `"kind": "flexible"`; assert `judged["suggest"] == {"kind": "flexible"}`.
  - `test_a_suggestion_equal_to_the_proposal_is_not_stored`: flag with `"english": "Hyouji", "kind": "fixed", "category": "concept"`; assert `"suggest" not in judged`.
  - `test_a_gate_turned_edit_becomes_the_suggestion`: as `test_an_edited_english_found_in_no_sample_is_flagged` but the edit also has `"kind": "flexible"`; assert `judged["suggest"] == {"english": "Hakarigoto", "kind": "flexible"}` and `judged["english"] == "Hakarigoto"`.
  - `test_an_edit_may_change_the_category`: edit `{"verdict": "edit", "category": "item"}` with a backed proposal; assert accepted and the `GlossaryEntry.category == "item"`.
  - `test_the_flag_log_line_names_the_suggestion`: the job's `judged` event message for a flag with English and kind suggested ends with `(suggests "Mr. Boyfriend", flexible)`.
  - `test_the_edit_log_line_names_a_category_change`: an edit changing only `category` to `item` logs a line containing `category item` and not `rewrote the note`.
  - Existing `test_the_judge_flags_a_proposal` must still pass unchanged (no `suggest` key when the flag carries no fields).
  - Add one assertion that `JUDGE_SCAN_SYSTEM` mentions `"category"` and says a flag may suggest fields.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_judge.py -q`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement.**
  - `_edits`: also read `category` when it is in `CATEGORIES` (import from `app.proposals`) and differs from `payload.get("category")`.
  - `JUDGE_SCAN_SYSTEM`: `"category"` joins the edit fields (`"location"`, `"item"`, `"concept"` or `"other"`); a `"flag"` may give the same fields as a suggestion for the owner (what you would pick), only those you would change, or none. Keep the "Never invent a rendering the samples do not support" sentence scoped to `edit`. Add a flag-with-suggestion item to the example reply.
  - `settle`: on `flag`, `suggested = _edits(payload, extra) or {}` (None, from an unusable English, gives `{}`); return `Settled("flag", reason, {}, suggested=suggested)`. Every gate-turned flag returns `suggested=edits` (the edits computed so far, with the held-name kind rule already applied).
  - `_settle_batch`: add `**({"suggest": dict(settled.suggested)} if settled.suggested else {})` to `judged`.
  - `_scan_flag_line`: append ` (suggests <parts>)` when `settled.suggested`, parts in order `"<english>"` quoted, kind, `category <c>`, `note` (for an entry_note), comma-joined.
  - `_scan_verdict_line`: a category change reads `set category <c>`; keep the existing wording for english/kind/note.

- [ ] **Step 4: Run the tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_judge.py tests/translation/test_audit_judge.py tests/translation/test_style_judge.py -q`
Expected: all PASS. Then `cd backend && .venv/bin/python -m pytest -n auto -q` and report the counts (known failures: the four `...differently_spelled_record` Siglus cases and timing flakes listed in AGENTS.md).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare_judge.py backend/app/translation/prepare.py backend/tests/translation/test_prepare_judge.py
git commit -m "feat: the Scan judge may suggest the fields it would use when it flags a glossary proposal"
```

### Task 2: Reference > Flagged shows the suggestion

**Files:**
- Modify: `frontend/src/types.ts` (`GlossaryPayload.judged`)
- Modify: `frontend/src/components/setup/FlaggedItems.tsx`
- Test: `frontend/src/components/setup/FlaggedItems.test.tsx`

**Interfaces:**
- Consumes: `payload.judged.suggest?: { english?: string; kind?: GlossaryKind; category?: GlossaryCategory; entry_note?: string }` from Task 1; older data may have only `judged.english`.
- Produces: `judgeSuggestion(item: GlossaryProposal): ProposalEdit | null` (exported from `FlaggedItems.tsx` or kept local): `judged.suggest` if non-empty, else `{english: judged.english}` when `judged.english` is set and differs from `payload.english`, else null.

- [ ] **Step 1: Write the failing tests** in `FlaggedItems.test.tsx` with its existing fixtures:
  - a flagged proposal with `judged.suggest = {english: 'Mr. Boyfriend', kind: 'flexible', category: 'other'}` shows a row labelled "The judge suggests" with text `Mr. Boyfriend · Flexible · other`, and an "Accept suggestion" button; clicking it calls `acceptProposal(slug, id, {english: 'Mr. Boyfriend', kind: 'flexible', category: 'other'})`.
  - `judged.suggest = {kind: 'flexible'}` shows `Flexible` alone.
  - a gate flag with only `judged.english = 'Hakarigoto'` (older data) shows the gate reason, the suggestion row `Hakarigoto`, and Accept suggestion sends `{english: 'Hakarigoto'}`; the old "The judge proposed" row is gone (replaced by the suggestion row).
  - a flag with no suggestion shows no suggestion row and no Accept suggestion button; Accept, Edit, Reject still render.
  - an `entry_note` suggestion shows as `Note: <text>` in the row.

- [ ] **Step 2: Run them to see them fail**

Run: `cd frontend && npx vitest run src/components/setup/FlaggedItems.test.tsx`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** Add `suggest?` to the `judged` type. In `JudgedReasons`, after the gate row (when any) and before the judge's reason, render the row "The judge suggests" with the parts joined by ` · ` (English as is, kind capitalised `Fixed`/`Flexible`, category as is, `Note: <entry_note>`). In the button group, before Accept, a `BusyButton` "Accept suggestion" (`secondaryButton`, `disabled={busy}`) that calls `accept(item.id, suggestion)`; render it only when `judgeSuggestion(item)` is non-null.

- [ ] **Step 4: Run the tests and checks**

Run: `cd frontend && npx vitest run src/components/setup/ && npm run build && npm run lint`
Expected: tests PASS, build passes, lint shows only the three existing warnings.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/types.ts frontend/src/components/setup/FlaggedItems.tsx frontend/src/components/setup/FlaggedItems.test.tsx
git commit -m "feat: Reference shows the judge's suggestion on a flagged proposal with Accept suggestion"
```
