# Draft Quote Escaping Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The default Draft user template ends with one measured sentence that makes models escape double quotes inside the JSON reply, and every untouched old default Draft template takes it on open.

**Architecture:** One new constant in `app/translation/prompt.py` holds the sentence; the old default user text keeps its own name for the upgrade; `open_db` runs one more `_upgrade_defaults` step. No setting, variable, parser or UI change.

**Tech Stack:** Python 3.12+, SQLAlchemy, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-11-24-draft-quote-escaping-design.md`

## Global Constraints

- The sentence is copied verbatim, as measured: `Inside the JSON strings, write every double quote as \" (a spoken line reads "text": "\"Huh?\""). Never leave "text" empty.` (each `\"` is one backslash then one double quote).
- It goes after the Draft user template's reply instruction, separated by exactly one blank line (`"\n\n"`), and nowhere else: the Draft system prompt and every other stage's template stay byte for byte.
- Only an active Draft template whose system and user text are exactly a previous default upgrades; an edited one stays as the owner left it.
- Work on branch `feat/draft-quote-escaping` in its own worktree (other sessions commit to the main checkout). The spec and this plan are untracked files in the main checkout: move both into the worktree, at the same paths, when it is created. Commit messages `<type>: <description>`. Do not push.

## Review Focus

- A live database holds the exact current default text, so the old-default constant must equal today's `DRAFT_USER` byte for byte; a drifted constant would silently skip every project. Pinned by `test_the_pre_quotes_constant_is_todays_draft_default` against a frozen copy (Task 1, Step 1).
- A pre-notes default (an older project never opened since the notes layer) must still end at the newest default, not stop at the pre-quotes text. Pinned by the existing `test_an_old_default_draft_template_is_upgraded`, run in Step 6.
- Opening a database twice must not append the sentence twice. Pinned by the two-open loop in `test_open_db_upgrades_the_pre_quotes_draft_default`.
- Prompt Studio reports a template as default by comparing it with `DEFAULT_TEMPLATES["draft"]`, so an upgraded project reads as default with no frontend change; nothing to add beyond the upgrade test.
- The sentence holds `"` and `\` but no `{{`, so `render` and `check_template` leave it literal. Pinned by `check_template("draft", ...)` in `test_the_draft_default_ends_with_the_quote_rule` and the existing builder tests run in Step 6.

---

### Task 1: Quote rule in the default Draft template

**Files:**
- Modify: `backend/app/translation/prompt.py` (the `DRAFT_USER` definition, about lines 112-116)
- Modify: `backend/app/db/session.py` (the `app.translation.prompt` import block, a new `_upgrade_quote_template`, and its call in the open steps after `_upgrade_certainty_template(maker)`)
- Modify: `backend/tests/translation/historical_notes_templates.json` (new key `draft_pre_quotes`)
- Test: `backend/tests/translation/test_notes_templates.py`
- Modify: `AGENTS.md`, `docs/handoff-detail.md` (status)

**Interfaces:**
- Produces in `app/translation/prompt.py`:
  - `DRAFT_QUOTE_RULE: str`, the sentence from Global Constraints.
  - `DRAFT_USER_PRE_QUOTES: str`, the current `DRAFT_USER` expression, renamed unchanged.
  - `DRAFT_USER: str = DRAFT_USER_PRE_QUOTES + "\n\n" + DRAFT_QUOTE_RULE`. `DEFAULT_TEMPLATES["draft"]` keeps referencing `DRAFT_SYSTEM, DRAFT_USER`.
- Produces in `app/db/session.py`: `_upgrade_quote_template(maker: sessionmaker[Session]) -> None`, calling `_upgrade_defaults(maker, {"draft": (DRAFT_SYSTEM, DRAFT_USER_PRE_QUOTES)})`.

- [ ] **Step 1: Freeze today's default before touching it**

From `backend/`, on the unmodified code, add today's Draft default to the fixture as `draft_pre_quotes`:

```bash
.venv/bin/python - <<'EOF'
import json
from pathlib import Path
from app.translation import prompt
path = Path("tests/translation/historical_notes_templates.json")
data = json.loads(path.read_text(encoding="utf-8"))
data["draft_pre_quotes"] = [prompt.DRAFT_SYSTEM, prompt.DRAFT_USER]
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
EOF
git diff --stat tests/translation/historical_notes_templates.json
```

Expected: `1 file changed`, insertions only (the file round-trips byte for byte with `indent=2` and a trailing newline, so no existing key is reformatted).

- [ ] **Step 2: Write the failing tests** in `tests/translation/test_notes_templates.py`

```python
QUOTE_RULE = r'Inside the JSON strings, write every double quote as \" (a spoken line reads "text": "\"Huh?\""). Never leave "text" empty.'


def test_the_draft_default_ends_with_the_quote_rule():
    _, system, user = DEFAULT_TEMPLATES["draft"]
    assert prompt.DRAFT_QUOTE_RULE == QUOTE_RULE
    assert user == prompt.DRAFT_USER_PRE_QUOTES + "\n\n" + QUOTE_RULE
    assert user.count(QUOTE_RULE) == 1 and QUOTE_RULE not in system
    check_template("draft", system, user)


def test_the_pre_quotes_constant_is_todays_draft_default():
    assert [prompt.DRAFT_SYSTEM, prompt.DRAFT_USER_PRE_QUOTES] == _frozen()["draft_pre_quotes"]


def test_open_db_upgrades_the_pre_quotes_draft_default(tmp_path):
    path = tmp_path / "pre-quotes.sqlite"
    system, user = _frozen()["draft_pre_quotes"]
    row_id = _draft_row(path, system, user)
    open_db.cache_clear()
    for _ in range(2):  # the second open changes nothing
        with open_db(path)() as db:
            row = db.get(PromptTemplate, row_id)
            assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["draft"][1:]
        open_db.cache_clear()


@pytest.mark.parametrize("edit", ["system", "user"])
def test_an_edited_pre_quotes_draft_stays_without_the_quote_rule(tmp_path, edit):
    path = tmp_path / f"edited-{edit}.sqlite"
    system, user = _frozen()["draft_pre_quotes"]
    if edit == "system":
        system += "\nBe brief."
    else:
        user += "\nBe brief."
    row_id = _draft_row(path, system, user)
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == (system, user)
```

`_draft_row(db_path, system, user) -> int` is a new helper beside `_old_draft_template`: it opens the database, adds an active `stage="draft"`, `name="Default draft"` row with that text, commits and returns the row id (`open_db` seeds no Draft row, so the test must add one). Rewrite `_old_draft_template` to call it with `DRAFT_SYSTEM_PRE_NOTES, DRAFT_USER_PRE_NOTES`.

- [ ] **Step 3: Run the new tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/translation/test_notes_templates.py -k "quote" -v`
Expected: FAIL with `AttributeError: module 'app.translation.prompt' has no attribute 'DRAFT_QUOTE_RULE'` (or `DRAFT_USER_PRE_QUOTES`); the edited-template cases may pass already, which is fine.

- [ ] **Step 4: Implement**

In `app/translation/prompt.py`: rename the current `DRAFT_USER = DRAFT_USER_PRE_NOTES.replace(...)` to `DRAFT_USER_PRE_QUOTES` with its expression unchanged, add `DRAFT_QUOTE_RULE` as a raw string holding the sentence, and define `DRAFT_USER` from the two as in Interfaces. A one-line comment above `DRAFT_QUOTE_RULE` says why: models such as hy-mt3 wrap a 「」 line's English in unescaped quotes; measured 2026-11-24 (see the spec).

In `app/db/session.py`: import `DRAFT_SYSTEM` and `DRAFT_USER_PRE_QUOTES`, add `_upgrade_quote_template` with a one-line docstring (the default Draft template before the quote rule takes it; an edited one stays), and call it right after `_upgrade_certainty_template(maker)`.

- [ ] **Step 5: Run the new tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/translation/test_notes_templates.py -v`
Expected: all pass, including `test_an_old_default_draft_template_is_upgraded` (a pre-notes default ends at the newest default, because `_upgrade_notes_templates` writes the current `DEFAULT_TEMPLATES` value).

- [ ] **Step 6: Run the backend suite**

Run: `.venv/bin/python -m pytest -n auto -q`
Expected: everything passes except the known failures listed in `AGENTS.md` (the four `...differently_spelled_record` Siglus cases on macOS, the five Siglus extract-job tests where `siglus-ssu` is missing, and the known flakes, each passing when run alone). Any other failure is this change's to fix.

- [ ] **Step 7: Commit the code**

```bash
git add backend/app/translation/prompt.py backend/app/db/session.py backend/tests/translation/test_notes_templates.py backend/tests/translation/historical_notes_templates.json
git commit -m "feat: draft default asks for escaped quotes in the JSON reply"
```

- [ ] **Step 8: Record the status**

In `AGENTS.md`, add a "Where the plan stands" entry at the top, in the style of its neighbours: Draft quote escaping (2026-11-24, branch `feat/draft-quote-escaping`, not merged or pushed): the default Draft user template ends with the measured quote sentence, untouched old defaults upgrade on open (all 34 Windows projects use the default); the measurement numbers from the spec (hy-mt3: 12 of 12 against 6 of 12 on the six problem lines, 20 of 20 against 19 of 20 on a 20-line call); the Step 6 test counts; the field check from the spec's Checks section; spec and plan paths. In `docs/handoff-detail.md`, add the same detail plus the state the measurement left (`hy-mt3-30b-a3b` has JSON mode and Structured output on; no stage uses it).

```bash
git add AGENTS.md docs/handoff-detail.md docs/superpowers/specs/2026-11-24-draft-quote-escaping-design.md docs/superpowers/plans/2026-11-24-draft-quote-escaping.md
git commit -m "docs: draft quote escaping spec, plan and status"
```
