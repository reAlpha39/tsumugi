# Derived Forms in Glossary QC Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The glossary QC rule accepts regular English derived forms of an entry's words ("hijacked" for "hijack", "presidential" for "president"), so correct lines stop being sent back.

**Architecture:** One change in `app/glossary_matching.py`: the per-word regex `_word_pattern` that `target_mentioned` builds gains suffix alternatives for words of 4 or more letters. `target_mentioned` has one caller, the QC glossary rule in `app/qc/rules.py`, so nothing else changes. Task 2 measures the effect on copies of two real projects before merge.

**Tech Stack:** Python 3.12+, `re`, pytest.

**Spec:** `docs/superpowers/specs/2026-11-14-term-audit-design.md`, "Part 1: derived forms in glossary QC".

## Global Constraints

- `MIN_DERIVED_LETTERS` = 4. Words shorter than 4 letters keep today's rule (`MIN_PLURAL_LETTERS` = 3 plural rule; shorter words exact).
- Suffix list, exactly: `ed`, `d` (after a final `e`), `ing`, `er`, `ers`, `al`, `ial`, `able`, `ible`, `ly`.
- A final silent `e` may drop before a suffix that starts with a vowel (`reverse` → `reversing`, `reversible`).
- A final single consonant after a single vowel may double before `ed`, `ing`, `er` (`stop` → `stopped`).
- Today's plural forms stay accepted. Match stays case-insensitive and whole-word: no letter may follow the suffix.
- Leave `candidates._word_pattern`, `candidates.form_evidence` and the Judge's edit gate (`prepare_judge.py`) as they are.
- Commit messages `<type>: <description>`. Stage files by name (other sessions share the checkout); work in a worktree.

## Review Focus

- A suffix must not let a different word through: "head" must not match "headache", "Mikagami" must not match "Mikagamisaurus", "president" must not match "presidentialism". Pinned in Task 1's negative rows.
- A 3-letter word must not gain suffixes: "use" must not match "used", "art" must not match "artist". Pinned in Task 1.
- A multi-word target applies the rule per word: "student council president" matches "student council presidential election". Pinned in Task 1.
- Regex metacharacters in a target ("Mr. Tanaka", "Nii-san") keep matching as today. Covered by the existing rows, which must still pass.
- Consonant doubling must not apply after two vowels or to `w`, `x`, `y` ("look" → "lookked" is not a form; "show" → "showwed" is not). Pinned in Task 1.

---

### Task 1: derived forms in `target_mentioned`

**Files:**
- Modify: `backend/app/glossary_matching.py` (`_word_pattern`, new constant `MIN_DERIVED_LETTERS`, the `target_mentioned` docstring)
- Test: `backend/tests/test_glossary_matching.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `target_mentioned(text: str, target: str) -> bool` (signature unchanged); `MIN_DERIVED_LETTERS: int = 4` in `app.glossary_matching`.

- [ ] **Step 1: Update the one existing row the spec changes**

In `test_target_mentioned_accepts_a_regular_plural`, the row `("Tooling up.", "tool", False)` asserts the old behaviour; `ing` on a 4-letter word is now a form. Change it to `("Tooling up.", "tool", True)` and add `("A toolbox.", "tool", False)` in its place as the negative. Every other existing row stays as it is.

- [ ] **Step 2: Write the failing tests**

```python
@pytest.mark.parametrize("text,target,expected", [
    ("They hijacked the bus.", "hijack", True),
    ("A hijacking.", "hijack", True),
    ("The hijacker ran.", "hijack", True),
    ("The hijackers ran.", "hijack", True),
    ("The presidential race.", "president", True),
    ("The student council presidential election.", "student council president", True),
    ("A reversible coat.", "reverse", True),
    ("Reversing now.", "reverse", True),
    ("He reversed it.", "reverse", True),
    ("A readable sign.", "read", True),
    ("Quickly done.", "quick", True),
    ("He stopped.", "stop", True),
    ("Stopping here.", "stop", True),
    ("HIJACKED!", "hijack", True),
    ("A headache.", "head", False),
    ("Mikagamisaurus roars.", "Mikagami", False),
    ("Presidentialism.", "president", False),
    ("He used it.", "use", False),
    ("An artist.", "art", False),
    ("He lookked.", "look", False),
    ("Showwed.", "show", False),
    ("Hijackedly.", "hijack", False),
])
def test_target_mentioned_accepts_a_derived_form(text, target, expected):
    assert target_mentioned(text, target) is expected


def test_qc_clears_the_glossary_warning_for_a_derived_form():
    env = QcEnv(glossary=(GlossaryTerm("乗っ取り", "hijack"),))
    issues = run_qc("乗っ取りだ", "They hijacked it.", SAMPLE_CONFIG, [], env)
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in issues)
```

- [ ] **Step 3: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_matching.py -v`
Expected: the new positive rows and the changed "Tooling up." row FAIL; the negative rows and all other existing rows PASS.

- [ ] **Step 4: Implement the suffixes in `_word_pattern(word: str) -> str`**

Keep the plural alternatives exactly as today and, for `len(word) >= MIN_DERIVED_LETTERS`, add alternatives as a non-capturing group (the word is already case-folded by the caller):
- `word` + one of the suffix list;
- when `word` ends in `e`: `word[:-1]` + a vowel-initial suffix (`ing`, `er`, `ers`, `al`, `ial`, `able`, `ible`), and `word` + `d`;
- when the last three letters are consonant, single vowel, consonant (vowels `aeiou`) and the last letter is not `w`, `x` or `y`: `word` + last letter + `ed`, `ing` or `er`.
Shorter words return today's pattern. Update `target_mentioned`'s docstring to say each word allows a regular plural or a derived form.

- [ ] **Step 5: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_matching.py tests/test_qc.py -v`
Expected: all PASS.

- [ ] **Step 6: Run the backend suite**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: only the known failures listed in AGENTS.md (the four `...differently_spelled_record` cases, and on a machine without `siglus-ssu` the five Siglus extract-job tests).

- [ ] **Step 7: Commit**

```bash
git add backend/app/glossary_matching.py backend/tests/test_glossary_matching.py
git commit -m "feat: accept derived English forms in glossary QC"
```

### Task 2: measured check on copies (controller runs it, no model call)

**Files:**
- Create: `docs/records/2026-11-14-derived-forms-check.md` (results; line ids, terms and the matched English word only, no other game text)
- One-off script in the session scratchpad, not the repository, behind `if __name__ == "__main__":`

**Interfaces:**
- Consumes: `app.qc.recheck.translated_lines`, `app.qc.rules.run_qc`, `qc_env`, `parser_config`, `GLOSSARY_CONSISTENCY`, `app.glossary_matching._word_pattern`.

- [ ] **Step 1: Take copies.** Over SSH, back up live `dc5` and `dc5fl` `project.db` with SQLite's backup API to a temporary folder (no active job), record each live file's SHA-256, copy the backups to the scratchpad, delete the temporary folder, and confirm the live hashes are unchanged.

- [ ] **Step 2: Run old against new.** For each copy, for every translated line, compute glossary issues with the branch's `_word_pattern` and again with the old one (patch `app.glossary_matching._word_pattern` with a copy of `main`'s). Record: lines the old matcher would send back (accepted, with a glossary issue), the same for the new, and every (line, term) pair the new matcher clears, with the English word that matched.

- [ ] **Step 3: Read every cleared pair.** It passes only if each cleared line really renders the term (the matched word is a derived form of the entry's English with the entry's meaning). Any cleared pair that does not is a defect: fix it in Task 1 and repeat Step 2.

- [ ] **Step 4: Write the results and update the docs.** `docs/records/2026-11-14-derived-forms-check.md`: counts per project (old, new, cleared), the verdict, and each cleared pair (line id, term, matched word, judgement). Add a line to the Part 1 status in `AGENTS.md` and to the glossary QC section of `docs/known-limits.md` (what is still not matched: arbitrary compounds, other senses).

- [ ] **Step 5: Commit**

Another session may hold uncommitted edits in `AGENTS.md` on `main`: commit only this part's lines (build the blob from `HEAD`'s file with `git hash-object -w` and `git update-index --cacheinfo`, and apply the same edit to the working copy).

```bash
git add docs/records/2026-11-14-derived-forms-check.md AGENTS.md docs/known-limits.md
git commit -m "docs: measure derived forms in glossary QC on dc5 and dc5fl copies"
```
