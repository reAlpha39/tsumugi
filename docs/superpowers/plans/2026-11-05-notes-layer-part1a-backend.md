# Notes layer, part 1a: backend core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Glossary entries can be fixed or flexible with several forms; Draft leaves term notes; Fluency and Escalate may use a new form when Draft's note on that line backs it, which becomes a pending form; QC and the Fluency guard accept any listed or pending form.

**Architecture:** Two new tables (`glossary_form`, `term_note`) and a `kind` column on `glossary_entry`, behind one module `app/glossary_forms.py` that every stage calls. The main form stays `GlossaryEntry.target_term` and its when-note is `GlossaryEntry.notes`, so every existing reader keeps working. Default prompt templates for Draft, Fluency and Escalate gain the new reply keys, upgraded in `open_db` only when a project's template is still the old default.

**Tech Stack:** Python 3.12+, SQLAlchemy, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-11-05-reference-pipeline-loop-design.md` (Part 1 = the notes layer, Judge Off). Part 1b (API and screens) is `docs/superpowers/plans/2026-11-05-notes-layer-part1b-api-ui.md`; part 2 (the judge) is not planned yet.

## Global Constraints

- Work on branch `feat/glossary-notes-layer` in a git worktree: other sessions commit in the main checkout.
- Every subagent runs on sonnet (owner's rule).
- Tests first: each new rule or branch gets a passing and a failing test.
- A runner never overwrites a line a person reviewed or approved (`_writable` stays the gate).
- New columns need a `server_default` (`_add_missing_columns` refuses a NOT NULL column without one); new tables are created by `create_all`.
- Existing glossary entries start `fixed`: an upgraded project behaves exactly as before until an entry is made flexible.
- At most 4 forms per entry, the main form included, listed and pending together (`FORM_CAP = 4`).
- A new form is admitted only on a flexible entry, only when a term note from Draft exists for that entry on that line, and only under the cap. A fixed entry never gains a form in part 1.
- A line is never held for a pending form: it is accepted at the end of the run like any clean line.
- Honorifics inside a form that the rewrite swapped for another form of the same flexible entry are not counted as dropped; every other honorific rule stands (owner's ruling).
- A template the owner edited is never changed by an upgrade.
- Backend test command, from `backend/`: `.venv/bin/python -m pytest -n auto`.

## Review Focus

1. An existing database opened by this build: entries read as `fixed`, nothing in QC, prompts or the guard changes for them, and an owner-edited Draft, Fluency or Escalate template is left byte for byte. (Tests in Tasks 1 and 5.)
2. A rewrite that swaps "Atashi-chan-sama" for "the great me" but also drops "Kiriko-san" elsewhere in the line is still refused. (Test in Task 3.)
3. Two chunks admitting forms to the same entry: the second sees the first and the cap holds, and the same form in another case ("The great me") is not added twice. (Tests in Task 6.)
4. A runner reply with malformed `term_notes` or `new_form` (a string, an unknown entry id, a non-numeric key, an empty form) is ignored or refused with a reason, never a crash. (Tests in Tasks 5 and 6.)
5. Deleting or rolling back a glossary entry leaves no form or note rows behind. (Test in Task 1; the routes call it in part 1b.)

---

### Task 1: Data model and the `glossary_forms` module

**Files:**
- Modify: `backend/app/db/models.py` (`GlossaryEntry`, new `GlossaryForm`, new `TermNote`)
- Create: `backend/app/glossary_forms.py`
- Test: `backend/tests/test_glossary_forms.py`

**Interfaces:**
- Produces:
  - `GlossaryEntry.kind: str` (`"fixed"` | `"flexible"`, `server_default="fixed"`).
  - `GlossaryForm` table `glossary_form`: `id`, `entry_id` (FK `glossary_entry.id`, indexed), `text: str`, `when_note: str` (`server_default=""`), `status: str` (`"listed"` | `"pending"`), `origin: str` (`"owner"` | `"fluency"` | `"escalate"`), `line_id: int | None` (FK `line.id`), `reason: str` (`server_default=""`), `draft_note: str` (`server_default=""`), `created_at`.
  - `TermNote` table `term_note`: `id`, `entry_id` (FK, indexed), `line_id` (FK, indexed), `note: str`, `created_at`; `UniqueConstraint("entry_id", "line_id")`.
  - In `app/glossary_forms.py`: `KIND_FIXED = "fixed"`, `KIND_FLEXIBLE = "flexible"`, `KINDS = (KIND_FIXED, KIND_FLEXIBLE)`, `FORM_CAP = 4`, `NOTE_CUT = 300`;
    `forms_of(db: Session, entry: GlossaryEntry) -> tuple[str, ...]` (main form first, then listed and pending forms in id order; `(target_term,)` for a fixed entry);
    `form_count(db: Session, entry: GlossaryEntry) -> int` (main + listed + pending);
    `delete_entry_children(db: Session, entry_id: int) -> None`;
    `write_term_notes(db: Session, line_id: int, notes: Mapping[int, str]) -> None` (replaces every note of that line; skips entry ids that do not exist and empty notes; cuts to `NOTE_CUT`);
    `drop_term_notes(db: Session, line_ids: Iterable[int]) -> None`;
    `note_for(db: Session, entry_id: int, line_id: int) -> str | None`;
    `notes_for_lines(db: Session, line_ids: Iterable[int]) -> dict[int, list[tuple[int, str]]]` (line id to `(entry_id, note)` pairs).

- [ ] **Step 1: Write the failing tests** in `tests/test_glossary_forms.py`, using the `db` fixture and `ctx_with_lines`:
  - `test_a_new_entry_is_fixed` — `GlossaryEntry(source_term="秤事", target_term="Hakarigoto")` saved has `kind == "fixed"`.
  - `test_an_old_database_reads_entries_as_fixed` — follow the drop-column pattern of `tests/test_projects_store.py:138-208`: drop `kind` from `glossary_entry`, insert a row, `open_db` again, assert the row's `kind == "fixed"`; and `glossary_form` and `term_note` exist.
  - `test_forms_of_a_fixed_entry_is_its_target` — `== ("Hakarigoto",)` even when a `GlossaryForm` row exists for it.
  - `test_forms_of_a_flexible_entry_lists_main_then_forms` — main `"Atashi-chan-sama"`, listed `"the great me"`, pending `"yours truly"` → `("Atashi-chan-sama", "the great me", "yours truly")`; `form_count == 3`.
  - `test_write_term_notes_replaces_the_lines_notes` — write `{e1: "a boast"}` then `{e2: "stiff"}` for the same line → only `(e2, "stiff")` remains.
  - `test_write_term_notes_skips_unknown_entries_and_empty_notes_and_cuts` — `{999: "x", e1: "", e2: "a" * 400}` → one note for `e2`, 300 characters.
  - `test_drop_term_notes_removes_only_those_lines`.
  - `test_delete_entry_children_removes_forms_and_notes`.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_forms.py -v`
Expected: FAIL (`ImportError: app.glossary_forms` / no attribute `kind`).

- [ ] **Step 3: Add the columns, the two models and the module** with the interfaces above. `kind` uses `default=KIND_FIXED, server_default=KIND_FIXED`; follow `Project.installed_files` for the `server_default` pattern.

- [ ] **Step 4: Run the tests and the existing glossary and proposal tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_glossary_forms.py tests/api/test_glossary_api.py tests/test_proposals.py tests/test_proposals_rollback.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/models.py backend/app/glossary_forms.py backend/tests/test_glossary_forms.py
git commit -m "feat: add glossary entry kinds, forms and term notes"
```

### Task 2: QC accepts any form of a flexible entry

**Files:**
- Modify: `backend/app/qc/rules.py` (`GlossaryTerm`, `run_qc` glossary section, `qc_env`)
- Test: `backend/tests/test_qc.py`

**Interfaces:**
- Consumes: `forms_of`, `KIND_FLEXIBLE` (Task 1).
- Produces: `GlossaryTerm(source: str, target: str, forms: tuple[str, ...] = ())` where `forms` holds the flexible entry's other forms (empty for a fixed entry); `with_form(env: QcEnv, source: str, form: str) -> QcEnv` (a copy whose term for `source` gains `form`), used by Task 6.

- [ ] **Step 1: Write the failing tests** in `tests/test_qc.py`:
  - `test_a_flexible_term_is_satisfied_by_any_form` — env with `GlossaryTerm("あたしちゃん様", "Atashi-chan-sama", ("the great me",))`, source containing `あたしちゃん様`, translation `"That's why the great me got dragged into this."` → no `GLOSSARY_CONSISTENCY` issue.
  - `test_a_flexible_term_matches_forms_without_case` — translation with `"The great me"` → no issue.
  - `test_a_flexible_term_with_no_form_names_every_form` — translation without either → one issue, message `"Glossary: あたしちゃん様 should be one of Atashi-chan-sama, the great me"`, `key == "あたしちゃん様"`.
  - `test_a_fixed_term_message_is_unchanged` — `"Glossary: 秤事 should be Hakarigoto"`.
  - `test_qc_env_fills_forms_only_for_flexible_entries`.
  - `test_with_form_adds_a_form_without_changing_the_env`.

- [ ] **Step 2: Run them to verify they fail** — `cd backend && .venv/bin/python -m pytest tests/test_qc.py -k "flexible or fixed_term_message or with_form or qc_env_fills" -v` — Expected: FAIL.

- [ ] **Step 3: Implement.** A term is present when `term.target` or any of `term.forms` occurs (casefolded) in the visible text. `qc_env` reads `forms_of(db, entry)[1:]` for flexible entries.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/test_qc.py tests/test_qc_recheck.py tests/translation/test_autofix.py -v` — Expected: PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat: let QC accept any form of a flexible glossary entry"`

### Task 3: The Fluency guard knows form groups

**Files:**
- Modify: `backend/app/translation/fluency_guard.py` (`check_rewrite`)
- Modify: `backend/app/glossary_forms.py` (add `guard_terms`)
- Modify: `backend/app/translation/pipeline.py` (`_save_fluency`), `backend/app/translation/fluency.py` (`apply_fluency` signature)
- Test: `backend/tests/translation/test_fluency_guard.py`, `backend/tests/translation/test_fluency_apply.py`

**Interfaces:**
- Consumes: `forms_of`, `KIND_FLEXIBLE` (Task 1).
- Produces:
  - `check_rewrite(draft: str, rewrite: str, glossary_targets: Iterable[str], *, standalone_honorifics: bool, form_groups: Sequence[tuple[str, ...]] = ()) -> GuardResult`. `glossary_targets` now holds fixed entries' targets only.
  - `guard_terms(db: Session) -> tuple[list[str], list[tuple[str, ...]]]` in `glossary_forms.py`: (fixed targets, flexible entries' `forms_of`).
  - `apply_fluency(..., glossary_targets: Sequence[str], form_groups: Sequence[tuple[str, ...]] = (), standalone_honorifics: bool) -> FluencyOutcome | None`.

- [ ] **Step 1: Write the failing tests** in `test_fluency_guard.py`, with `group = ("Atashi-chan-sama", "the great me")`:
  - `test_a_swap_between_forms_of_one_entry_passes` — draft `"That's why Atashi-chan-sama got asked."`, rewrite `"That's why the great me got dragged into this."`, `form_groups=[group]` → `ok`.
  - `test_dropping_every_form_of_a_group_is_refused` — rewrite `"That's why I got dragged into this."` → `dropped == ["glossary term Atashi-chan-sama"]`.
  - `test_an_honorific_outside_the_swapped_form_is_still_protected` — draft `"Atashi-chan-sama told Kiriko-san."`, rewrite `"The great me told Kiriko."` → not ok, the drop names `Kiriko-san`.
  - `test_without_groups_the_swap_is_refused_as_today` — same swap, `form_groups=()`, `glossary_targets=["Atashi-chan-sama"]` → not ok.
  - `test_a_group_absent_from_the_draft_asks_nothing`.
  - In `test_fluency_apply.py`: `test_apply_fluency_passes_form_groups_to_the_guard` — a rewrite swapping forms with `form_groups=[group]` is saved as `rewrote`.

- [ ] **Step 2: Run them to verify they fail** — `cd backend && .venv/bin/python -m pytest tests/translation/test_fluency_guard.py tests/translation/test_fluency_apply.py -v` — Expected: FAIL.

- [ ] **Step 3: Implement.** For each group with a form in the draft (word-bounded, as targets are matched today): the rewrite must hold some form of the group, else `"glossary term <first form found in the draft>"`. The honorific pairs and standalone words that `_extract_honorifics` finds inside a draft form the rewrite no longer holds, for a group the rewrite satisfies with another form, are removed from the draft's required sets before the honorific checks. `_save_fluency` gets both lists from `guard_terms(db)`.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/translation -k "fluency" -v` — Expected: PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat: let the fluency guard accept a swap between forms of one entry"`

### Task 4: Prompts show forms, when-notes and term notes

**Files:**
- Modify: `backend/app/translation/names.py` (`_glossary_line`, `glossary_block`)
- Modify: `backend/app/translation/fluency.py` (`_fluency_glossary_block`, `build_fluency_request` line JSON)
- Modify: `backend/app/translation/escalate.py` (`build_escalate_request` line JSON)
- Test: `backend/tests/translation/test_names.py`, `test_fluency_request.py`, `test_escalate_request.py`

**Interfaces:**
- Consumes: `forms_of`, `notes_for_lines`, `KIND_FLEXIBLE` (Task 1); `GlossaryForm.status`, `when_note`.
- Produces: rendered text only (Tasks 5 and 6 tell the runners how to answer to it).

- [ ] **Step 1: Write the failing tests:**
  - `test_names.py::test_a_fixed_entry_line_is_unchanged` — `"秤事 → Hakarigoto (setting term)"`.
  - `test_names.py::test_a_flexible_entry_lists_its_forms_with_when_notes_and_id` — entry id 12, notes `"she names herself proudly"`, listed `"the great me"` when `"boasting"`, pending `"yours truly"` → exactly
    `あたしちゃん様 → Atashi-chan-sama (when: she names herself proudly) | the great me (when: boasting) | yours truly (pending) [entry 12, flexible]`.
  - `test_fluency_request.py::test_a_flexible_entry_shows_its_forms_and_id_in_english_only` — block line `- Atashi-chan-sama | the great me (entry 12, flexible)`; the existing no-source-leak assertions still hold.
  - `test_fluency_request.py::test_a_line_with_term_notes_carries_them` — line JSON has `"term_notes": [{"entry": 12, "note": "a boast here"}]`; a line without notes has no `term_notes` key.
  - `test_escalate_request.py::test_escalate_line_carries_term_notes` — same shape.

- [ ] **Step 2: Run them to verify they fail** — `cd backend && .venv/bin/python -m pytest tests/translation/test_names.py tests/translation/test_fluency_request.py tests/translation/test_escalate_request.py -v` — Expected: FAIL.

- [ ] **Step 3: Implement.** `_glossary_line(entry, forms)` takes the entry's `GlossaryForm` rows; the main form's when-note is `entry.notes`. The Fluency block matches a flexible entry when any of its forms occurs in the chunk's English.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/translation -v` — Expected: PASS (escalate prompt budget tests included).

- [ ] **Step 5: Commit** — `git commit -m "feat: show glossary forms and term notes in stage prompts"`

### Task 5: Draft leaves term notes

**Files:**
- Modify: `backend/app/glossary_forms.py` (add `parse_term_notes`)
- Modify: `backend/app/translation/pipeline.py` (`save_translation`)
- Modify: `backend/app/importer.py` (after the orphans loop)
- Modify: `backend/app/translation/prompt.py` (draft default; keep the old text as `DRAFT_SYSTEM_PRE_NOTES` / `DRAFT_USER_PRE_NOTES`)
- Modify: `backend/app/db/session.py` (new `_upgrade_notes_templates(maker)` called from `_open_db` after `_seed_template(maker, "escalate")`)
- Test: `backend/tests/test_glossary_forms.py`, `backend/tests/translation/test_pipeline.py`, `backend/tests/test_importer.py`, new `backend/tests/translation/test_notes_templates.py`

**Interfaces:**
- Consumes: `write_term_notes`, `drop_term_notes` (Task 1).
- Produces: `parse_term_notes(extra: Mapping) -> dict[int, str]` (reads `extra["term_notes"]`, an object of entry id to note; non-numeric keys and non-string notes dropped; anything else gives `{}`); `_upgrade_notes_templates(maker)`, which Task 6 extends for Fluency and Escalate.

- [ ] **Step 1: Write the failing tests:**
  - `test_parse_term_notes_reads_entry_ids` — `{"term_notes": {"12": "a boast"}}` → `{12: "a boast"}`.
  - `test_parse_term_notes_ignores_bad_shapes` — `{"term_notes": "x"}`, `{"term_notes": {"abc": "x", "3": 4}}`, `{}` → `{}`.
  - `test_pipeline.py::test_a_draft_reply_with_term_notes_stores_them` — `Reply(text=..., note=None, extra={"term_notes": {str(entry.id): "a boast"}})` saved through `save_translation` → `note_for(db, entry.id, line.id) == "a boast"`.
  - `test_pipeline.py::test_a_redraft_replaces_the_lines_notes` — a second save without notes leaves none.
  - `test_importer.py::test_an_orphaned_line_loses_its_term_notes`.
  - `test_notes_templates.py::test_the_draft_default_asks_for_term_notes` — `"term_notes"` in `DEFAULT_TEMPLATES["draft"]` user text and `check_template` passes.
  - `test_notes_templates.py::test_an_old_default_draft_template_is_upgraded` — a project whose active draft row equals `DRAFT_SYSTEM_PRE_NOTES` / `DRAFT_USER_PRE_NOTES` reads the new default after `open_db`.
  - `test_notes_templates.py::test_an_edited_draft_template_is_left_alone` — one changed character, unchanged after `open_db`.

- [ ] **Step 2: Run them to verify they fail** — `cd backend && .venv/bin/python -m pytest tests/test_glossary_forms.py tests/translation/test_pipeline.py tests/test_importer.py tests/translation/test_notes_templates.py -v` — Expected: FAIL.

- [ ] **Step 3: Implement.** `save_translation` calls `write_term_notes(db, line.id, parse_term_notes(reply.extra))` after the revision. The importer calls `drop_term_notes(db, [l.id for l in orphans])`. The draft default tells the runner that a flexible entry lists several forms, each with when it fits, and to use the listed form whose when-note fits the line (never a form that is not listed). Its reply instruction adds an optional `"term_notes": {"<entry id>": "<one short sentence>"}`, written only for a flexible entry whose listed forms read stiff or wrong in that line, or for a fixed entry that looks like it needs more than one English. The upgrader follows `_update_review_template`: replace only when system and user both equal the old constants.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/translation tests/test_importer.py tests/test_glossary_forms.py -v` — Expected: PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat: let draft leave term notes for the glossary"`

### Task 6: Fluency and Escalate may bring a new form

**Files:**
- Modify: `backend/app/glossary_forms.py` (add `NewForm`, `parse_new_form`, `check_new_form`, `add_pending_form`)
- Modify: `backend/app/translation/fluency.py` (`apply_fluency`), `backend/app/translation/escalate_apply.py` (`apply_escalate`)
- Modify: `backend/app/translation/prompt.py` (Fluency and Escalate defaults; old text kept as `FLUENCY_SYSTEM_PRE_NOTES`, `FLUENCY_USER_PRE_NOTES`, `ESCALATE_SYSTEM_PRE_NOTES`, `ESCALATE_USER_PRE_NOTES`)
- Modify: `backend/app/db/session.py` (`_upgrade_notes_templates` also covers fluency and escalate)
- Test: `backend/tests/test_glossary_forms.py`, `backend/tests/translation/test_fluency_apply.py`, `test_escalate_apply.py`, `test_notes_templates.py`

**Interfaces:**
- Consumes: Tasks 1–5; `with_form` (Task 2); `check_rewrite(..., form_groups=...)` (Task 3).
- Produces:
  - `@dataclass(frozen=True) NewForm(entry_id: int, form: str, reason: str)`.
  - `parse_new_form(extra: Mapping) -> NewForm | None` (reads `extra["new_form"]` = `{"entry": int, "form": str, "reason": str}`; None when absent or malformed).
  - `check_new_form(db: Session, line: Line, new: NewForm, text: str) -> str | None` — a refusal reason, checked in this order, with these exact reasons: `"entry {id} does not exist"`; `"entry {id} is fixed"`; `"the form is empty"`; `"the form is not in the rewrite"`; `"no reason given"`; `"no Draft note on this line backs it"`; `"entry {id} already has {FORM_CAP} forms"`. A form already on the entry (casefolded) returns None and needs no write.
  - `add_pending_form(db: Session, line: Line, new: NewForm, origin: str) -> GlossaryForm | None` (None when the form is already there; copies the Draft note into `draft_note`).

- [ ] **Step 1: Write the failing tests:**
  - `test_glossary_forms.py`: one test per refusal reason above, plus `test_a_backed_form_under_the_cap_is_accepted`, `test_the_same_form_in_another_case_is_not_added_twice`, `test_the_cap_counts_pending_forms` (main + 2 listed + 1 pending = 4 → refused), and `test_parse_new_form_ignores_bad_shapes` (`"x"`, `{"entry": "a"}`, missing `form`).
  - `test_fluency_apply.py::test_a_backed_new_form_is_saved_and_pending` — flexible entry with main `"Atashi-chan-sama"`, Draft note on the line, reply `extra={"action": "rewrite", "new_form": {"entry": id, "form": "the great me", "reason": "a boast"}}`, text using "the great me" → outcome `rewrote`, a `GlossaryForm(status="pending", origin="fluency", line_id=line.id, draft_note=<the note>)`, line QC clean.
  - `test_fluency_apply.py::test_an_unbacked_new_form_flags_the_line` — no Draft note → drafted line flagged with a note containing `"New form refused: no Draft note on this line backs it"`, translation unchanged, no form row.
  - `test_fluency_apply.py::test_a_second_chunk_sees_the_first_chunks_form` — two lines, both backed, the second proposing the same form in another case → one form row.
  - `test_escalate_apply.py::test_escalate_admits_a_backed_new_form` and `test_escalate_apply.py::test_escalate_refuses_an_unbacked_new_form` — the latter flagged `"Not applied: new form refused: ..."`.
  - `test_notes_templates.py`: the Fluency and Escalate defaults mention `"new_form"` and `"term_notes"`; old defaults upgraded; edited ones left alone.

- [ ] **Step 2: Run them to verify they fail** — `cd backend && .venv/bin/python -m pytest tests/test_glossary_forms.py tests/translation/test_fluency_apply.py tests/translation/test_escalate_apply.py tests/translation/test_notes_templates.py -v` — Expected: FAIL.

- [ ] **Step 3: Implement.** In `apply_fluency`, on a rewrite with a parsed `NewForm`: run `check_new_form` first and treat a refusal like a guard failure (drafted line flagged with `"New form refused: <reason>; proposed: <text>"`, accepted line kept); otherwise add the form to its group for `check_rewrite` and to the env (`with_form`) for the candidate QC check, and only after both pass call `add_pending_form` before writing the revision. `apply_escalate` does the same around its QC test, with origin `"escalate"`. The chunk's save already holds SQLite's write lock (`_save` increments `chunks_done` first), so the cap check and the insert cannot interleave with another chunk; no extra lock. The Fluency and Escalate defaults describe flexible entries, Draft's `term_notes` on a line, and the optional `"new_form": {"entry": <id>, "form": "<the English used>", "reason": "<one sentence>"}`, allowed only on a flexible entry and only where a term note on that line backs it.

- [ ] **Step 4: Run the whole backend suite** — `cd backend && .venv/bin/python -m pytest -n auto` — Expected: PASS apart from the known Windows-path and flaky failures listed in AGENTS.md.

- [ ] **Step 5: Commit** — `git commit -m "feat: let fluency and escalate add a pending glossary form backed by draft's note"`

### Task 7: The Scan proposes a kind

**Files:**
- Modify: `backend/app/translation/prepare.py` (`SYSTEM`, `GlossaryReply`, `parse_glossary_reply`, `_glossary_proposal`)
- Modify: `backend/app/proposals.py` (`_merged_fields`, `_accept_glossary`, `_rollback_glossary`)
- Test: `backend/tests/translation/test_prepare_requests.py`, `test_prepare_job.py`, `backend/tests/test_proposals.py`, `test_proposals_rollback.py`

**Interfaces:**
- Consumes: `KINDS`, `KIND_FIXED`, `delete_entry_children` (Task 1).
- Produces: `GlossaryReply.kind: str`; proposal payload key `"kind"`; accepting writes `GlossaryEntry.kind`; an edit may carry `"kind"`.

- [ ] **Step 1: Write the failing tests:**
  - `test_the_glossary_system_prompt_asks_for_a_kind` — `SYSTEM` contains `"kind"`, `"fixed"`, `"flexible"`.
  - `test_parse_reads_the_kind_and_defaults_to_fixed` — extra `{"kind": "flexible"}` → `"flexible"`; missing or `"other"` → `"fixed"`.
  - `test_a_term_that_is_a_character_name_is_fixed` — candidate term equal to a character's `name_jp` (and one equal to an alias) with a reply saying flexible → payload `kind == "fixed"`.
  - `test_accepting_writes_the_kind` and `test_an_edit_can_change_the_kind` (an invalid kind in an edit raises `ProposalInvalid`).
  - `test_rolling_back_a_glossary_proposal_removes_its_forms_and_notes`.

- [ ] **Step 2: Run them to verify they fail** — `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_requests.py tests/translation/test_prepare_job.py tests/test_proposals.py tests/test_proposals_rollback.py -v` — Expected: FAIL.

- [ ] **Step 3: Implement.** `SYSTEM` gains `"kind": "fixed" for a term that names one thing (person, place, organisation, item, setting term), "flexible" for a way of speaking (a self-reference, a form of address, a title used as a nickname, a catchphrase); "fixed" when unsure`, and the example reply carries a kind. `_glossary_proposal` forces `"fixed"` when `cand.term` equals a character's `name_jp` or one of its `aliases` (the run's characters are on `_Env.characters`). `_rollback_glossary` calls `delete_entry_children` before deleting the entry.

- [ ] **Step 4: Run** `cd backend && .venv/bin/python -m pytest tests/translation -k prepare tests/test_proposals.py tests/test_proposals_rollback.py -v` — Expected: PASS.

- [ ] **Step 5: Commit** — `git commit -m "feat: let the scan propose a fixed or flexible glossary kind"`
