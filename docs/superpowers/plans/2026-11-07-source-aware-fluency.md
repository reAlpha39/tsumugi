# Fluency sees the Japanese Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every Fluency request carries each edited line's masked Japanese source, under a new default Fluency template that existing default-template projects receive on open.

**Architecture:** `build_fluency_request` adds a `"source"` field to each `{{lines}}` item. `prompt.py` gets a new `FLUENCY_SYSTEM` and keeps today's as `FLUENCY_SYSTEM_PRE_SOURCE`; `open_db` upgrades an untouched old default through the existing `_upgrade_defaults`. Nothing else in the pipeline changes.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest (backend only; no frontend change).

**Spec:** `docs/superpowers/specs/2026-11-07-source-aware-fluency-design.md`

## Global Constraints

- The source is the masked view (`ContextLine.source`), the same text Review sends as `"text"`: engine codes as `[[T0]]` tokens, never raw tags.
- Item order in `{{lines}}`: `id`, `source`, `text`, `speaker`, `term_notes`.
- Only the edited lines gain Japanese. History, preview, the characters block (`name_jp`) and the glossary block (`source_term`, notes) stay English only.
- Unconditional: no setting, every runner, edited templates included.
- The new system prompt is the spec's text exactly, followed by `RUBY_RULE`. The user template stays `FLUENCY_USER`. The template name stays "Default fluency".
- An edited active Fluency template is never rewritten.
- Review, its restore rule, the Fluency guard, QC, Auto-fix, Escalate and the Fluency reply format and save path do not change.

## Review Focus

1. A line whose source holds engine tags: the prompt must show `[[T0]]` tokens, never the raw `[link …]` markup. Pinned in Task 1.
2. A line whose source holds a ruby hint `《…》`: the source keeps it and the system prompt carries `RUBY_RULE`, so the model is told never to output it. Pinned in Tasks 1 and 2.
3. A Japanese name or glossary source term that occurs inside a line's source: it appears in `"source"` (expected), but the characters and glossary blocks still must not list `name_jp` or `source_term`. Task 1 scopes those assertions to the blocks, not the whole prompt.
4. A project still on a pre-notes or pre-judge Fluency default: the existing upgrade chain must land on the new default in one open, not on today's. Pinned in Task 2.
5. The judge On and Off renders: `{{term_rule}}` still fills in both, and the new system keeps "Use flexible glossary forms when their notes fit." Pinned in Task 2.

---

### Task 1: Each edited line carries its source

**Files:**
- Modify: `backend/app/translation/fluency.py` (`build_fluency_request`, the `lines_data` loop, about lines 170–183; the docstring's "The stage sees English only" sentence)
- Test: `backend/tests/translation/test_fluency_request.py`

**Interfaces:**
- Consumes: `ContextLine.source` (`app/translation/chunker.py`), the masked view.
- Produces: each item in `{{lines}}` is `{"id": str, "source": str, "text": str, "speaker"?: str, "term_notes"?: list}`.

- [ ] **Step 1: Update the existing English-only test and add new tests**

In the big fixture test (chunk = `[l1, l2]`):
- Flip the two chunk-source assertions: the user prompt now contains `"source": "セイバーは戦う。"` and `"source": "[[T0]]宝具を使う[[T1]]"` (use the masked text the context builder produces for `l2`; read it from `build_context(db, chunk, config).lines[1].source` if the token numbering differs, and assert the raw `[link target=*a]` is absent from `req.user`).
- Keep as whole-prompt assertions: `前の日本語テキスト` (history source), `未翻訳のプレビュー行` and `翻訳済みのプレビュー行` (preview sources) are absent from `req.system` and `req.user`.
- Scope the `name_jp` and `source_term` assertions (`セイバー`, `ヒストリーキャラ`, `名無しのキャラ`, `宝具`, `聖杯`, `戦う`, `Special attack`, `The cup`, `Secret action`) to `req.system` and `req.user.split("Lines to edit:")[0]`, which holds the characters and glossary blocks.
- Remove the `"You see only the English." in req.system` assertion here (Task 2 owns the template text).

New tests:

```python
def test_each_line_item_puts_source_after_id(...):
    items = json.loads(<the {{lines}} JSON taken from req.user>)
    assert list(items[0])[:3] == ["id", "source", "text"]

def test_a_ruby_hint_stays_in_the_source(...):
    # a chunk line whose source_raw holds a ruby reading, e.g. 「莉愛《りあ》だよ」
    assert "《りあ》" in <that item's "source">
```

Take the JSON out of `req.user` the way the existing tests in this file read it; if none do, render with a stub template whose user text is just `{{lines}}` (`template=TemplateText("s", "{{lines}}")`) and `json.loads(req.user)`.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_fluency_request.py -v`
Expected: FAIL on the new `source` assertions.

- [ ] **Step 3: Add `"source": cl.source` to each item in `build_fluency_request`, between `"id"` and `"text"`; change the docstring to say the stage sees each edited line's source and English, and English only for everything else.**

- [ ] **Step 4: Run them and see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_fluency_request.py tests/translation/test_pipeline_fluency.py tests/translation/test_fluency_apply.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/fluency.py backend/tests/translation/test_fluency_request.py
git commit -m "feat: give Fluency each line's Japanese source"
```

### Task 2: The new default Fluency template and its upgrade

**Files:**
- Modify: `backend/app/translation/prompt.py` (around lines 314–357: `FLUENCY_SYSTEM`, a new `FLUENCY_SYSTEM_PRE_SOURCE`)
- Modify: `backend/app/db/session.py` (a new `_upgrade_source_fluency_template`, called in `_open_db` after `_upgrade_judge_templates`)
- Test: `backend/tests/translation/test_fluency_template.py`, and a new test beside the existing upgrade tests in `backend/tests/translation/test_notes_templates.py`

**Interfaces:**
- Consumes: `_upgrade_defaults(maker, old: dict[str, tuple[str, str]])` (`session.py`), `RUBY_RULE`, `FLUENCY_USER`.
- Produces: `prompt.FLUENCY_SYSTEM` (new text), `prompt.FLUENCY_SYSTEM_PRE_SOURCE` (today's `FLUENCY_SYSTEM`, which is `FLUENCY_SYSTEM_PRE_JUDGE`), `DEFAULT_TEMPLATES["fluency"] == ("Default fluency", FLUENCY_SYSTEM, FLUENCY_USER)`.

- [ ] **Step 1: Write the failing tests**

In `test_fluency_template.py`, replace `test_fluency_prompts_content`'s first two assertions:

```python
def test_fluency_prompts_content():
    _, system, user = DEFAULT_TEMPLATES["fluency"]
    assert "Each line comes with its Japanese source." in system
    assert "do not move the English closer to the Japanese wording" in system
    assert "Use flexible glossary forms when their notes fit." in system
    assert system.endswith(RUBY_RULE)
    assert "You see only the English." not in system
    assert "without the original" not in system
    assert user == FLUENCY_USER
    # keep the existing action and [[T0]] assertions
```

Upgrade tests (in `test_notes_templates.py`, same pattern as `test_historical_fluency_and_escalate_defaults_upgrade`):

```python
def test_the_pre_source_fluency_default_upgrades(tmp_path):
    # active row with (prompt.FLUENCY_SYSTEM_PRE_SOURCE, prompt.FLUENCY_USER); reopen
    assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["fluency"][1:]

def test_an_edited_pre_source_fluency_template_stays(tmp_path):
    edited = prompt.FLUENCY_SYSTEM_PRE_SOURCE + " Be brief."
    # active row with (edited, prompt.FLUENCY_USER); reopen
    assert row.system_prompt == edited

def test_the_new_fluency_default_renders_with_and_without_the_judge():
    # render DEFAULT_TEMPLATES["fluency"] user with term_rule_text("fluency", True) and (..., False):
    # both render with no "{{" left and the judge-on text contains "new_form"
```

The existing `test_historical_fluency_and_escalate_defaults_upgrade` (pre-notes fixture) must still pass unchanged: it now lands on the new default, which pins Review Focus 4.

- [ ] **Step 2: Run them and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_fluency_template.py tests/translation/test_notes_templates.py -v`
Expected: FAIL on the new wording and the pre-source upgrade.

- [ ] **Step 3: In `prompt.py`, add `FLUENCY_SYSTEM_PRE_SOURCE = FLUENCY_SYSTEM_PRE_JUDGE` and set `FLUENCY_SYSTEM` to the spec's seven lines joined with `"\n"`, then `"\n" + RUBY_RULE`.** Copy the text verbatim from spec section 2 (the quoted block, without the `>` markers and without the "(then `RUBY_RULE`)" line).

- [ ] **Step 4: In `session.py`, add `_upgrade_source_fluency_template(maker)` calling `_upgrade_defaults(maker, {"fluency": (FLUENCY_SYSTEM_PRE_SOURCE, FLUENCY_USER)})`, and call it in `_open_db` right after `_upgrade_judge_templates(maker)`.** Import the two names from `app.translation.prompt` with the others.

- [ ] **Step 5: Run them and see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_fluency_template.py tests/translation/test_notes_templates.py tests/translation/test_fluency_request.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/translation/prompt.py backend/app/db/session.py backend/tests/translation/test_fluency_template.py backend/tests/translation/test_notes_templates.py
git commit -m "feat: default Fluency template reads the Japanese source"
```

### Task 3: Prompt Studio, a pipeline check, the docs and the full suites

**Files:**
- Test: `backend/tests/translation/test_pipeline_fluency.py` (one new test), the Prompt Studio fluency test file under `backend/tests/` that builds a fluency try (find it with `grep -rln "fluency" backend/tests | grep -i studio`)
- Modify: `docs/known-limits.md` (the M3b Fluency line, about line 66), `AGENTS.md` ("Fluency cannot see a change of meaning" in Known limits; the Translation pipeline paragraph if it says English only)

**Interfaces:**
- Consumes: Task 1's `"source"` item field; Task 2's `FLUENCY_SYSTEM`.

- [ ] **Step 1: Write the failing pipeline and Studio tests**

```python
def test_a_fluency_run_sends_each_lines_source(...):
    # run the pipeline's fluency stage on one drafted line with the fake runner used in this file;
    # capture the ChunkRequest it sent
    assert '"source": "<that line\'s source>"' in sent.user
    # the save path is unchanged: the fake runner's rewrite lands as a fluency Revision as before

def test_a_studio_fluency_try_shows_the_source(...):
    # build a fluency try request the way the existing Studio test does
    assert "<the line's source>" in req.user
```

- [ ] **Step 2: Run them**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_pipeline_fluency.py <studio test file> -v`
Expected: PASS already (Tasks 1 and 2 did the work); if either fails, the gap is in the builder path the run or Studio uses, and the fix goes there.

- [ ] **Step 3: Update the docs**

- `docs/known-limits.md`, the M3b line becomes: "Fluency sees each edited line's Japanese source but not its neighbours' Japanese. In the 2026-11-07 measurement it still got meaning wrong in about one shipped rewrite in seventy, and Review restored 23 of 96 rewrites. Keep Review on whenever Fluency is on. An edited Fluency template is kept as written but its requests carry the source too; one that still says it sees only the English contradicts its request."
- `AGENTS.md`: replace "Fluency cannot see a change of meaning; keep Review on whenever Fluency is on." with "Fluency sees each line's source but can still change meaning; keep Review on whenever Fluency is on." and fix any "English only" wording about Fluency in the Translation pipeline paragraph.

- [ ] **Step 4: Run the full backend suite**

Run: `cd backend && .venv/bin/python -m pytest -n auto`
Expected: only the known failures listed under "Last test counts" in AGENTS.md (the four `...differently_spelled_record` cases and the Siglus tests that need `siglus-ssu`, plus the named flakes). Any other failure that mentions Fluency wording is a test pinning the old prompt: update it to the new default.

- [ ] **Step 5: Commit**

```bash
git add backend/tests docs/known-limits.md AGENTS.md
git commit -m "test: Fluency source in runs and Studio; record the change"
```

## After the branch

Field check on `daunyasan` per spec section "Field check", then merge and update AGENTS.md's status summary and test counts.
