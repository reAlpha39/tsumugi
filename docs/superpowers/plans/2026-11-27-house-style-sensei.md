# House style: the 先生 example Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the base style guide's misleading 先生 example with one that translates by who the person is and falls back to "Sensei", keeping the shipped guide inside its save limit.

**Architecture:** One sentence in the shipped base guide changes; no code or template change. A named test pins the shipped guide to `BASE_GUIDE_CUT`, so a later edit that would make it unsaveable through Settings fails with a clear name. The existing test `test_base_style_guide_null_or_default_text_restores_the_default` already PUTs the shipped text, but would fail with an unhelpful KeyError.

**Tech Stack:** Python 3.12, FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-11-27-house-style-sensei-design.md`

## Global Constraints

- Old sentence, replaced exactly once: `Used as a plain noun about someone ("she's my 先輩", "the 先生 said"), translate naturally ("my senior", "the teacher").`
- New sentence, verbatim: `As a plain noun ("the 先生 said"), say who they are ("my senior", "the teacher", "the doctor"); if unclear, "Sensei".`
- Shipped guide length after the change: 6,497 characters (stripped), `BASE_GUIDE_CUT` = 6500 unchanged.
- Nothing else in the guide changes; no project guide, custom base guide or Windows data is touched.
- Work in a worktree branch `fix/base-guide-sensei` (the checkout is shared with other sessions). Commit only when the owner asks.

## Review Focus

- A future edit pushes the shipped guide over 6,500 characters: the named length test fails (Task 1).
- The old sentence is not present exactly once (someone already edited it): the replacement step must stop, not edit a neighbour.
- Direct address ("Sensei", "Name-sensei") must stay as the earlier sentences in the same bullet say; the edit touches only the plain-noun sentence.

---

### Task 1: The 先生 sentence and the length test

**Files:**
- Modify: `backend/app/translation/base_style_guide.md:23` (last sentence of the "Used alone as a form of address" bullet)
- Test: `backend/tests/api/test_settings_api.py` (beside `test_base_style_guide_empty_or_too_long_is_422`)

**Interfaces:**
- Consumes: `BASE_STYLE_GUIDE`, `BASE_GUIDE_CUT` from `app.translation.prepare_style`.
- Produces: nothing new.

- [ ] **Step 1: Create the worktree**

Run: `git worktree add -b fix/base-guide-sensei ../game-translator-sensei main`
Expected: a new worktree at `../game-translator-sensei` on `fix/base-guide-sensei`.

- [ ] **Step 2: Write the length test**

```python
def test_the_shipped_base_style_guide_fits_its_save_limit(client):
    from app.translation.prepare_style import BASE_GUIDE_CUT, BASE_STYLE_GUIDE

    assert len(BASE_STYLE_GUIDE) <= BASE_GUIDE_CUT
    assert client.put("/api/settings/base-style-guide", json={"text": BASE_STYLE_GUIDE}).status_code == 200
```

- [ ] **Step 3: Run it**

Run (from the worktree's `backend/`): `../../game-translator/backend/.venv/bin/python -m pytest tests/api/test_settings_api.py -k base_style_guide -q`
Expected: PASS (6,498 today). This test guards; it is not red first, because the current guide already fits.

- [ ] **Step 4: Replace the sentence**

Replace the old sentence with the new one (Global Constraints), exactly once; stop if the old sentence is not found exactly once.

- [ ] **Step 5: Run the tests**

Run: `../../game-translator/backend/.venv/bin/python -m pytest tests/api/test_settings_api.py tests/api/test_setup_api.py tests/translation -q -n auto`
Expected: all pass; the shipped guide is 6,497 characters.

- [ ] **Step 6: Commit (only when the owner asks)**

```bash
git add backend/app/translation/base_style_guide.md backend/tests/api/test_settings_api.py
git commit -m "fix: the base guide translates 先生 by who the person is"
```

### After the Windows box is reachable (not code)

- Paired Draft check from the spec ("Check", item 2) on a scratch copy, old guide against new.
- One empty-guide Scan on a scratch project to confirm the sentence survives (spec "Check", item 3).
