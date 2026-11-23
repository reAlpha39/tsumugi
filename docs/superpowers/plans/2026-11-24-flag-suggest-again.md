# Suggestions for Older Flags Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Scan asks the judge once about each flagged glossary proposal that has no suggestion, only to add `judged.suggest`.

**Architecture:** A new pass in `prepare.py`'s judge phase, after the glossary judge, reusing `_judge_all`/`_judge_batch` (the batch now takes the status it reads) with its own settle function; `_settle_batch` marks the flags it writes `suggest_asked`.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-24-flag-suggest-again-design.md`

## Global Constraints

- Advice only: the pass never changes a proposal's status, its own payload fields (`english`, `kind`, `category`, `entry_note`), its note, or the existing `judged` keys other than adding `suggest` and `suggest_asked`. No gate runs, no `accept`, no `flag`.
- Selected: `kind == "glossary"`, `status == "flagged"`, `judged` has neither `suggest` nor `suggest_asked` (a flag with no `judged` at all is selected too).
- Suggestion = `_edits(payload, extra)` fields for any verdict except `accept`, an empty `entry_note` dropped, an unusable English giving no suggestion. A usable answer always writes `suggest_asked: true`; a missing/unusable answer or a failed call writes nothing.
- `_settle_batch` writes `suggest_asked: true` on every flag it writes.
- Counts under `job.summary["flag_suggest"]` with keys exactly `asked`, `suggested`, `failed`; summary line `Judge suggestions for flags: N asked, M suggested, K failed`; per suggestion `Judge suggests for flagged "<key>": <parts>`.
- Runs only with a Judge runner set; same fallback and failure handling as the glossary judge.
- Commit messages `<type>: <description>`. Never use `git stash`.

## Review Focus

- The owner accepts or rejects the proposal between the read and the write: the pass skips it (re-check status `flagged` at write time).
- A flagged proposal whose `judged` was written by the name check (no `verdict` from the judge): asked, and its `judged` keys kept.
- A Stop during the pass: nothing of the interrupted call is written.
- The same Scan's glossary judge flags a proposal: not asked again in that Scan.
- An `edit` reply on a held character name: the suggestion is stored as given (no held-name rule, no gate).

---

### Task 1: Ask the judge for a suggestion on older flags

**Files:**
- Modify: `backend/app/translation/prepare.py` (`_judge_batch`, `_judge_all`, `_add_judge_tally` or a sibling, `_settle_batch`, the judge phase that calls `_judge_proposals`)
- Modify (only if needed for a helper): `backend/app/translation/prepare_judge.py`
- Test: `backend/tests/translation/test_prepare_judge.py`

**Interfaces:**
- Consumes: `settle`/`_edits` and `_suggestion_tail` from the 2026-11-23 change; `judge_scan_request` via `_scan_judge_parts`.
- Produces: `payload["judged"]["suggest_asked"] = True`; `job.summary["flag_suggest"]`.

- [ ] **Step 1: Write the failing tests** with the file's helpers (`run`, `scan`, `judge_of`, `translated_rows`, `proposals`, `term`, `rescan`). Seed an old flag by running a Scan whose judge flags with no fields, then removing `suggest_asked` from its `judged` in the DB (simulating a flag from before), then `rescan` with a second judge:
  - `test_an_old_flag_gets_a_suggestion_on_the_next_scan`: second judge replies `{"verdict": "flag", "english": "Mr. Boyfriend", "kind": "flexible"}`; assert status still `flagged`, `payload["english"]` unchanged, note unchanged, `judged["reason"]` unchanged, `judged["suggest"] == {"english": "Mr. Boyfriend", "kind": "flexible"}`, `judged["suggest_asked"] is True`, `job.summary["flag_suggest"] == {"asked": 1, "suggested": 1, "failed": 0}`, and a log line `Judge suggests for flagged "<key>": "Mr. Boyfriend", flexible`.
  - `test_an_edit_reply_gives_a_suggestion_without_accepting`: second judge replies `edit` with an English found in no sample; still flagged, suggestion stored, no `GlossaryEntry`.
  - `test_an_accept_reply_marks_the_flag_asked_without_a_suggestion`: `suggest_asked` set, no `suggest`, `suggested == 0`.
  - `test_a_failed_suggestion_call_leaves_the_flag_to_ask_again`: the second judge raises `RunnerError` (no fallback); payload unchanged; `failed == 1`; a third Scan with a working judge asks it.
  - `test_a_flag_already_asked_is_not_asked_again`: after one suggestion pass, another `rescan` sends the judge no request for it.
  - `test_a_flag_the_judge_writes_is_not_asked_in_the_same_scan`: a first Scan whose judge flags with no fields: `judged["suggest_asked"] is True` and the judge got exactly one request.
  - `test_no_judge_asks_nothing_about_flags`: `rescan` with `judge=None` leaves the old flag's payload unchanged.
  - Update `test_the_judge_flags_a_proposal` (and any other test asserting an exact flag `judged` dict) to include `"suggest_asked": True`.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_judge.py -q`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement.**
  - `_judge_batch` and `_judge_all` take `status: str = "pending"` and read proposals with that status.
  - The counts for `flag_suggest` use keys `asked`, `suggested`, `failed`: generalise `_add_judge_tally`, `_judge_failed` and `_judge_all`'s zeroing to take the key set (default `JUDGE_KEYS`), keeping every existing caller's output unchanged.
  - `_settle_suggest_batch(db, env, judge, ids, res) -> Counter[str]`: per id, skip a row no longer `flagged`; read the reply (missing/unusable verdict or a non-dict extra counts `failed`); suggestion per the Global Constraints; write `judged = {**old_judged, "suggest_asked": True, **({"suggest": s} if s else {})}`; log the per-suggestion line.
  - `_suggest_for_flags(env, judge)`: select ids per the Global Constraints and call `_judge_all(..., status="flagged", settle_with=_settle_suggest_batch, key="flag_suggest", ...)`. Call it right after `_judge_proposals` where that phase runs.
  - `_settle_batch`: add `"suggest_asked": True` to `judged` for a flag.

- [ ] **Step 4: Run the tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_judge.py tests/translation/test_audit_judge.py tests/translation/test_style_judge.py -q`, then `cd backend && .venv/bin/python -m pytest -n auto -q`.
Expected: all PASS except the known failures (nine Siglus cases, and the timing flakes named in AGENTS.md, which pass alone).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare.py backend/app/translation/prepare_judge.py backend/tests/translation/test_prepare_judge.py
git commit -m "feat: the Scan asks the judge once for a suggestion on a flagged proposal that has none"
```
