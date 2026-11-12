# Overflow and Glossary QC, Part A: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop glossary QC from reporting a regular English plural of a term as a violation, and give every Auto-fix "fixed" answer a note even when the model leaves it empty.

**Architecture:** Two deterministic changes, no change to what any model is told. `target_mentioned` in `app/glossary_matching.py` lets each word of a target form take a regular plural ending; it is used only by the QC glossary rule. `apply_fix` in `app/translation/autofix.py` builds a note from the lengths and the cleared QC labels when the reply's note is empty.

**Tech Stack:** Python 3.12+, `re`, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-12-overflow-and-glossary-qc-design.md` (decisions 1 and 2, Part A).

## Global Constraints

- No new setting, table, stage, template change or model call (spec anti-goals).
- A model note, when present and not blank, is saved unchanged.
- Fallback provenance stays: every saved note still goes through `with_answered(note, reply)`.
- Tests first (RED, GREEN), small diffs, commit messages `<type>: <description>`.
- Work in a git worktree (other sessions commit in the main checkout). Stage files by name.
- Do not edit `AGENTS.md`; it is updated at merge.

## Review Focus

1. Targets with hyphens, apostrophes or capitals (`Nii-san`, `Sou-kun`, `Kiriko-nee`, `Manager`) must still match exactly as today.
2. `y` becomes `ies` only after a consonant: `day` matches `days`, never needs `daies`; `family` matches `families`.
3. A target with non-ASCII letters (`Kōhai`) must still match itself; the plural suffix applies to whole Unicode letter runs, not to fragments around `ō`.
4. A whitespace-only model note counts as empty and gets the built note.
5. The built note on a Fallback answer still ends with the "(Answered by …)" sentence.

---

### Task 1: Plural-tolerant target matching

**Files:**
- Modify: `backend/app/glossary_matching.py:24-25` (and the module docstring, which wrongly says the module is shared with prompts as a whole: only `source_mentioned` is)
- Test: `backend/tests/test_glossary_matching.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `target_mentioned(text: str, target: str) -> bool`, same signature; callers (`app/qc/rules.py:164`) unchanged.

- [ ] **Step 1: Write the failing tests**

```python
from app.glossary_matching import target_mentioned

@pytest.mark.parametrize("text,target,expected", [
    ("Repairing magical tools again.", "magical tool", True),
    ("The heads of the family met.", "head of the family", True),
    ("Two boxes.", "box", True),
    ("Old families.", "family", True),
    ("Long days.", "day", True),
    ("The Classes begin.", "class", True),
    ("The tool's edge.", "tool", True),          # possessive, as today
    ("Nii-san!", "Nii-san", True),               # hyphenated, as today
    ("Kōhai, wait.", "Kōhai", True),             # non-ASCII letters
    ("Kōhais, wait.", "Kōhai", True),
    ("Tooling up.", "tool", False),              # not a plural
    ("A catastrophe.", "cat", False),
    ("Daies.", "day", False),                    # y→ies only after a consonant
    ("No term here.", "magical tool", False),
    ("Anything.", "", False),
])
def test_target_mentioned_accepts_a_regular_plural(text, target, expected):
    assert target_mentioned(text, target) is expected


def test_qc_clears_the_glossary_warning_for_a_plural_and_keeps_it_for_a_wrong_term():
    env = QcEnv(glossary=(GlossaryTerm("魔具", "magical tool"),))
    plural = run_qc("魔具だ", "Magical tools.", SAMPLE_CONFIG, [], env)
    wrong = run_qc("魔具だ", "Magic items.", SAMPLE_CONFIG, [], env)
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in plural)
    assert any(i.rule == GLOSSARY_CONSISTENCY for i in wrong)


def test_a_flexible_entrys_forms_take_the_plural_rule_too():
    term = GlossaryTerm("店長さん", "Manager", forms=("shop manager",))
    issues = run_qc("店長さん", "The shop managers.", SAMPLE_CONFIG, [], QcEnv(glossary=(term,)))
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in issues)
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_matching.py -v`
Expected: the plural cases (`magical tools`, `heads of the family`, `boxes`, `families`, `days`, `Classes`, `Kōhais`) and the two QC tests FAIL; the rest PASS.

- [ ] **Step 3: Implement `target_mentioned(text: str, target: str) -> bool`**

Build the pattern from `target.casefold()`: split into runs of Unicode letters (`[^\W\d_]+`) and everything else. Each letter run `w` becomes `re.escape(w)` followed by `(?:s|es)?`, except a run ending in `y` after a consonant, which becomes `re.escape(w[:-1]) + "(?:y|ies)"`. Non-letter runs are escaped as they are. Keep the outer `(?<!\w)…(?!\w)` and search `text.casefold()`. An empty target returns `False`. Every letter run gets the suffix, not only the last (the head noun is often not last: "heads of the family"); this is the spec's call.

- [ ] **Step 4: Run the matcher and QC tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_matching.py tests/test_qc.py tests/test_qc_recheck.py tests/test_glossary_forms.py -v`
Expected: all PASS, including the existing `test_english_glossary_requires_a_whole_term`.

- [ ] **Step 5: Commit**

```bash
git add backend/app/glossary_matching.py backend/tests/test_glossary_matching.py
git commit -m "fix: accept regular English plurals of glossary targets in QC"
```

### Task 2: Built note for an empty Auto-fix note

**Files:**
- Modify: `backend/app/translation/autofix.py` (`apply_fix`, the "fixed" branch around lines 219-255; one small module-level helper)
- Test: `backend/tests/translation/test_autofix.py`

**Interfaces:**
- Consumes: `visible_len(s: str) -> int` from `app.wrap`; `FixOutcome.cleared: list[str]` (QC labels such as `"Too long for box"`, `"Punctuation"`); `with_answered(note, reply)` from `app.translation.runners`.
- Produces: `fix_note(before: str, after: str, cleared: list[str]) -> str` in `autofix.py`. `apply_fix` saves `with_answered(reply.note if reply.note and reply.note.strip() else fix_note(before, text, cleared), reply)` on the `AiResponse` and in `FixOutcome.note`.

Note text (spec's call, exact): `Cleared {labels}: {b} to {a} characters.` where `labels` is `", ".join(cleared)` and `b`, `a` are `visible_len(before)`, `visible_len(after)`. If `cleared` is empty (strict progress on duplicate issues): `Fewer QC issues: {b} to {a} characters.`

- [ ] **Step 1: Write the failing tests**

Use the `ctx_with_lines` fixture and the setup of `test_a_partial_fix_is_saved_and_the_line_stays_flagged` (box 10 x 2, line 6 drafted with an overflowing text, `apply_qc` first).

```python
def test_fix_note_names_what_was_cleared_and_the_lengths():
    assert fix_note("a" * 144, "a" * 125, ["Too long for box"]) == "Cleared Too long for box: 144 to 125 characters."
    assert fix_note("x", "y", []) == "Fewer QC issues: 1 to 1 characters."

@pytest.mark.parametrize("note", [None, "", "   "])
def test_an_empty_fix_note_is_replaced_by_the_built_note(ctx_with_lines, note): ...
    # Reply(text=<fitting text>, note=note) → outcome.action == "fixed";
    # the saved AiResponse.note == outcome.note == fix_note(<old text>, <new text>, ["Too long for box"])

def test_a_model_note_is_kept_unchanged(ctx_with_lines): ...
    # Reply(note="Trimmed the aside.") → AiResponse.note == "Trimmed the aside."

def test_the_built_note_keeps_the_answered_sentence(ctx_with_lines): ...
    # Reply(note=None, answered_with="(Answered by fb: primary failed.)")
    # → AiResponse.note == fix_note(...) + " (Answered by fb: primary failed.)"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_autofix.py -k "fix_note or empty_fix_note or model_note or answered_sentence" -v`
Expected: FAIL (`fix_note` not defined; saved note is `None` or blank).

- [ ] **Step 3: Implement `fix_note` and use it in `apply_fix`'s fixed branch**

Compute the note once and pass the same value to the `AiResponse` and the `FixOutcome`. The "flagged" branch is unchanged.

- [ ] **Step 4: Run the Auto-fix tests**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_autofix.py tests/translation/test_autofix_stage.py tests/translation/test_autofix_overflow_retry.py tests/translation/test_rejected_autofix.py tests/translation/test_pipeline_autofix.py -v`
Expected: all PASS. If an existing test asserted a `None` note on a fixed answer, it now sees the built note; update that assertion only, and say so in the commit body.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/autofix.py backend/tests/translation/test_autofix.py
git commit -m "fix: record a built note when Auto-fix leaves its note empty"
```

### Task 3: Known limits and full verification

**Files:**
- Modify: `docs/known-limits.md` (the QC section)

- [ ] **Step 1: Add two limits**

One line each: glossary QC accepts regular plurals (`s`, `es`, consonant `y` to `ies`) on any word of a target but not irregular plurals (`child`/`children`), and a plural target is not matched by a singular text; a name inside a term ("head of the Tokisaka family" for 当主) is not matched, so such phrases need their own entry (the source compound, e.g. 常坂家の当主).

- [ ] **Step 2: Run the whole backend suite**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: only the known failures listed in `AGENTS.md` ("Last test counts": the nine Siglus failures where `siglus-ssu` is missing, the `...differently_spelled_record` cases on macOS, rare known flakes that pass alone). Rerun any other failure alone before blaming the change.

- [ ] **Step 3: Commit**

```bash
git add docs/known-limits.md
git commit -m "docs: record the limits of plural-tolerant glossary QC"
```

## After merge (owner's Windows box, not part of the tasks)

Deploy and restart, then run Re-check QC on `dc5fl` (`POST /api/projects/dc5fl/qc/recheck`): the 魔具 and plural 当主 warnings go; the "head of the Tokisaka family" and 兄さん/"you" warnings stay. Owner glossary edits from the spec (当主 compounds, 世話役 flexible) and the dedicated Auto-fix runner (`chunk_size` 5) are separate and need no deploy. On the next run, Auto-fix History shows a note on every fixed line. Then update `AGENTS.md` and the master plan.
