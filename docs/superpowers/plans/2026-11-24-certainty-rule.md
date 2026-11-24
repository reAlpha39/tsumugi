# Certainty Rule in First Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Review's default prompt gets a `{{certainty_rule}}` variable that renders the measured certainty sentence only into requests with no earlier English.

**Architecture:** A new review-only template variable, filled in `build_review_request` from the request's line data; the default `REVIEW_SYSTEM` holds it; `open_db` upgrades the untouched old default.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-24-certainty-rule-design.md`

## Global Constraints

- The sentence text is the spec's, verbatim (including the Japanese markers and the curly-free ASCII quotes around "clearly" and "definitely"); it renders as one leading space plus the sentence.
- Placement: `…or a glossary or style guide violation.{{certainty_rule}} Flag what you cannot settle alone…` in `REVIEW_SYSTEM`; nothing else in the template changes.
- Renders only when no line in the request has `earlier`; otherwise the empty string. A request with earlier English must equal today's system text byte for byte.
- Upgrade only an active review template whose system prompt equals the pre-change default exactly (keep it as `REVIEW_SYSTEM_PRE_CERTAINTY`) and whose user prompt is the current `REVIEW_USER`; edited templates stay.
- `{{certainty_rule}}` is allowed for the review stage only.
- Commit messages `<type>: <description>`. Never use `git stash`.

## Review Focus

- A project whose Review template the owner edited: unchanged after `open_db`, and its requests render as before (no variable, no sentence).
- A chunk where only some lines have earlier English: no sentence (today's text).
- A project with semantic rules (`with_semantic_rules`, niizumalc's first-person macros): the sentence lands in the same place and the rules are still appended.
- Prompt Studio's render of a Review request (`/prompts` render route) works with the new variable and shows the chip.
- An older default that upgrades in several steps on one `open_db` (for example a pre-judge default): it ends at the new default.

---

### Task 1: The certainty rule variable

**Files:**
- Modify: `backend/app/translation/prompt.py` (`VARIABLES`, `_VARIABLE_ORDER`, `STAGE_VARIABLES`, `REVIEW_SYSTEM`, new `REVIEW_SYSTEM_PRE_CERTAINTY`, `CERTAINTY_RULE`, `certainty_rule_text`)
- Modify: `backend/app/translation/review.py` (`build_review_request` values)
- Modify: `backend/app/db/session.py` (a new upgrade step, run after the existing review upgrades)
- Test: the existing prompt/review/session test files that cover `term_rule` and template upgrades (find them with `grep -rln "term_rule\|_upgrade_restore_note_template\|REVIEW_USER_PRE_RESTORE_NOTE" backend/tests`)

**Interfaces:**
- Produces: `CERTAINTY_RULE: str` (the sentence), `certainty_rule_text(lines: Sequence[Mapping]) -> str` (`" " + CERTAINTY_RULE` when no line has `"earlier"`, else `""`), `REVIEW_SYSTEM_PRE_CERTAINTY: str`.

- [ ] **Step 1: Write the failing tests**
  - `test_first_review_renders_the_certainty_rule`: a chunk of drafted lines with no history; the request's system contains `CERTAINTY_RULE` once, after `For a line without earlier English:` and before `For a line with earlier English`; and equals `REVIEW_SYSTEM_PRE_CERTAINTY` with `" " + CERTAINTY_RULE` inserted right after `or a glossary or style guide violation.`, rendered and passed through the same `with_semantic_rules` call.
  - `test_a_review_with_earlier_english_renders_todays_prompt`: every line has an earlier revision; the system equals the render of `REVIEW_SYSTEM_PRE_CERTAINTY` (byte-identical to today).
  - `test_a_mixed_chunk_renders_no_certainty_rule`: one line with earlier English, one without; no `CERTAINTY_RULE`.
  - `test_certainty_rule_is_review_only`: `check_template("review", REVIEW_SYSTEM, REVIEW_USER)` passes; `check_template("draft", "x {{certainty_rule}}", "{{lines}}")` raises `TemplateError`.
  - `test_open_db_upgrades_the_old_review_default`: an active review template holding `REVIEW_SYSTEM_PRE_CERTAINTY` + `REVIEW_USER` becomes `REVIEW_SYSTEM` after `open_db`; an edited system prompt stays; a second `open_db` changes nothing.
  - `test_review_chip_lists_certainty_rule`: `CHIP_VARIABLES["review"]` contains `"certainty_rule"`, and draft's does not.

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest <the test files> -q`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement** per the Interfaces and Global Constraints. Put `"certainty_rule": certainty_rule_text(lines_data)` in `build_review_request`'s values after the `earlier` loop. Every other stage's request builder must still render (a template without the variable renders unchanged). Check that any test pinning the exact default Review system text, or the seeding of a new project's templates, follows the new default.

- [ ] **Step 4: Run the tests**

Run the focused files, then `cd backend && .venv/bin/python -m pytest -n auto -q`.
Expected: all PASS except the known failures (nine Siglus cases; timing flakes named in AGENTS.md pass alone).

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prompt.py backend/app/translation/review.py backend/app/db/session.py backend/tests
git commit -m "feat: first Review asks to keep the speaker's degree of certainty; re-review prompts unchanged"
```
