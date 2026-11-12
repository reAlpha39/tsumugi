# Overflow and Glossary QC, Part C: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The BOX_OVERFLOW message states the line's visible length and about how much of it is over the box, so Auto-fix (and Escalate, the bounded retry and Triage) see two numbers instead of only a row count; ship only if a measured check shows Auto-fix gets cheaper without losing meaning.

**Architecture:** One change in `app/qc/rules.py`: the message gains `: {length} characters, about {over} too many`, computed from the `wrap_lines` result the rule already has. Every consumer reads the message, so no other code changes. `issue_ids` compares rule and key only, so progress logic is unaffected.

**Tech Stack:** Python 3.12+, pytest; the measured check runs on the owner's Windows box against copies, through a one-off scheduled task in the logged-in session (the method the owner approved for Part B).

**Spec:** `docs/superpowers/specs/2026-11-12-overflow-and-glossary-qc-design.md` (decision 4, Part C, "Measured checks" C; owner ruling 1: Auto-fix stays on `agy-gemini-medium`, no low-runner arm).

## Global Constraints

- Message format, exact: `Wraps to {rows} lines, the box holds {lines_per_box}: {length} characters, about {over} too many`, where `length = visible_len(translation)` and `over = visible_len(" ".join(rows[lines_per_box:]))` over the `wrap_lines(translation, chars_per_line)` rows.
- No fixed target constant (spec review change: 58 of job 34's 99 clean repairs were longer than any safe fixed target).
- No row-by-row payload, no template change, no new request field, no new setting.
- Strict-progress guard, bounded retry and re-review unchanged.
- Tests first, `<type>: <description>` commits, worktree, stage by name, do not edit `AGENTS.md`.
- Merge only after Task 2's check passes.

## Review Focus

1. A text that overflows by two rows: `over` counts both extra rows plus the space joining them.
2. An over-wide word that sits alone on its own row (no spaces): counted by its visible length.
3. A text holding zero-width tags (`[r]`, `[tag]`): `length` and `over` count visible characters only.
4. Old stored messages (`Wraps to 4 lines, the box holds 3`) on lines not yet re-checked still label as "Too long for box" and still compare equal by rule and key.
5. Frontend tests that hard-code the old message keep passing (they use fixtures, not the backend rule).

---

### Task 1: Length and overage in the overflow message

**Files:**
- Modify: `backend/app/qc/rules.py:143-152`
- Test: `backend/tests/test_qc.py`

**Interfaces:**
- Produces: the message format in Global Constraints. No signature changes.

- [ ] **Step 1: Write the failing tests**

```python
def test_box_overflow():  # existing test, updated expectation
    env = QcEnv(chars_per_line=10, lines_per_box=2)
    assert run_qc("「あ」", "aaaa bbbb cccc dddd eeee", SAMPLE_CONFIG, [], env=env) == [
        Issue("BOX_OVERFLOW", "Wraps to 3 lines, the box holds 2: 24 characters, about 4 too many", "warning")
    ]

def test_box_overflow_counts_two_extra_rows_and_the_space_between():
    env = QcEnv(chars_per_line=10, lines_per_box=1)
    # rows "aaaa bbbb", "cccc dddd", "eeee" → over = len("cccc dddd eeee") == 14
    issue, = run_qc("「あ」", "aaaa bbbb cccc dddd eeee", SAMPLE_CONFIG, [], env=env)
    assert issue.message == "Wraps to 3 lines, the box holds 1: 24 characters, about 14 too many"

def test_box_overflow_counts_an_over_wide_word_on_its_own_row():
    env = QcEnv(chars_per_line=5, lines_per_box=1)
    issue, = run_qc("「あ」", "ab abcdefghij", SAMPLE_CONFIG, [], env=env)
    assert issue.message == "Wraps to 2 lines, the box holds 1: 13 characters, about 10 too many"

def test_box_overflow_counts_visible_characters_only():
    # a zero-width tag inside the text does not count toward length or overage;
    # build the text with a tag form SAMPLE_CONFIG keeps (see other tag tests in this file)
    ...

@pytest.mark.parametrize("width,rows", [(44, 3), (46, 3)])
def test_box_overflow_message_for_the_real_boxes(width, rows):
    text = " ".join(["word"] * 40)  # 199 visible characters
    issue, = run_qc("「あ」", text, SAMPLE_CONFIG, [], env=QcEnv(chars_per_line=width, lines_per_box=rows))
    assert issue.message.startswith(f"Wraps to ") and ", the box holds 3: 199 characters, about " in issue.message
```

Also: `qc_label({"rule": "BOX_OVERFLOW", "message": "Wraps to 4 lines, the box holds 3"})` still returns `"Too long for box"` (old stored message), and `issue_ids` of an old-format and a new-format issue for the same rule and key are equal.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc.py -k box_overflow -v`
Expected: the updated and new message tests FAIL (message has no length).

- [ ] **Step 3: Implement the message in `run_qc`'s BOX_OVERFLOW branch**

- [ ] **Step 4: Run covering tests, then the full suite once**

Run: `cd backend && .venv/bin/python -m pytest tests/test_qc.py tests/test_qc_recheck.py tests/translation/test_autofix.py tests/translation/test_autofix_overflow_retry.py tests/translation/test_escalate_request.py tests/api/test_lines_api.py -q`, then `cd backend && .venv/bin/python -m pytest -n auto -q`; and `cd frontend && npx vitest run src/components/needs` (the frontend is untouched; this confirms its fixtures still pass).
Expected: all PASS except the known failures in `AGENTS.md`. Update an existing test only where it asserts the full old message produced by `run_qc`; tests with hand-built old-format dicts stay as they are.

- [ ] **Step 5: Commit**

```bash
git add backend/app/qc/rules.py backend/tests/test_qc.py
git commit -m "feat: state length and overage in the box overflow message"
```

### Task 2: Measured check C on copies (controller-run, gates the merge)

Run by the controller over SSH to the owner's Windows box, with the agy calls in a one-off scheduled task in the logged-in session (task and temp folder deleted after). No live writes: work on SQLite backups of `dc5fl`; record the live `project.db` SHA-256 and job list before and after. Check that no pipeline job is running before starting (all agy runners have concurrency 1).

**Files:**
- Create: `docs/2026-11-12-overflow-message-protocol.md` (before any call), `docs/2026-11-12-overflow-message-results.md`, `docs/2026-11-12-overflow-message-manifest.json` (IDs, SHA-256s, tokens, latency; no raw text). Raw replies and assessor packets stay in the session scratchpad.

- [ ] **Step 1: Freeze the sample and write the protocol.** Sample: job 35's 17 Auto-fix input lines plus 23 lines drawn with a fixed seed from job 34's other Auto-fix inputs (lines with an Auto-fix answer in job 34, excluding job 35's lines). For each, the input is the translation the line held when Auto-fix saw it (the revision before its job's Auto-fix revision, or the current text when Auto-fix kept it). On a backup, set each line to that text, status `drafted`, and re-run QC with the branch code. Group the 40 lines into eight fixed 5-line chunks in a fixed order. Arms: `current` (each line's BOX_OVERFLOW message rewritten to the old `Wraps to N lines, the box holds M` form before building the request) and `numbers` (the branch message). Both arms' requests are built with `build_autofix_request` from the same backup; check the arms differ only in those messages before sending. Runner `agy-gemini-medium`, two repeats per arm per chunk, serial, alternating arms: 32 calls. The decision rule below goes in the protocol before any call.

- [ ] **Step 2: Run.** For each reply line: unmask, apply `with_dialogue_quotes`, run QC against the line's stored issues; record whether `is_progress` holds (Auto-fix would save it) and whether QC is clean. Record per call: output tokens, latency, failure. Nothing is applied to any database.

- [ ] **Step 3: Assess blind.** Deduplicate candidates per line, shuffle, label uniquely per line (labels must not repeat across items). Two fresh assessors in isolated contexts get, per line: the Japanese source, the two lines before it (source and English), and the anonymous candidates. Per candidate: meaning loss against the source (none / minor / material) and naturalness 1 to 5.

- [ ] **Step 4: Decide.** Proceed only if all hold: the `numbers` arm's median output tokens per call is at least 25% below `current`'s; its median latency per call is not higher; its QC-clean rate is not lower; its count of jointly material losses (both assessors) is not higher. Otherwise drop decision 4: the branch stays unmerged. Write the results doc and manifest either way and commit them on the branch:

```bash
git add docs/2026-11-12-overflow-message-protocol.md docs/2026-11-12-overflow-message-results.md docs/2026-11-12-overflow-message-manifest.json
git commit -m "docs: record the overflow message check"
```

- [ ] **Step 5: Clean up** the scheduled task, temp folder and backups on the box; confirm the live database hash and job list are unchanged.

## After merge (if Task 2 passes)

Deploy with Parts A and B, then Re-check QC on each project so stored overflow messages gain the numbers. Update `AGENTS.md` and the master plan.
