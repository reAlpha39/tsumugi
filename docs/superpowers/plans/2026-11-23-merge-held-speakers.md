# Merge held speakers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Scan closes or re-keys a stale new-speaker proposal whose speaker tag a character now holds, so Reference shows one proposal per character.

**Architecture:** One pure-ish pass over open character proposals in a new module, called from `run_prepare` before the align pass.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-23-merge-held-speakers-design.md`

## Global Constraints

- Never change a character, an accepted or rejected proposal, or a proposal whose key no character holds. No model call.
- Note suffixes, exact: ` (Merged into <name_jp>: the speaker is that character now)` and ` (Now the speaking style for <name_jp>)`.
- Closed status is `declined`. Re-keyed status is `pending`.
- Tests first. Commit messages `<type>: <description>`. Backend tests from `backend/` with `.venv/bin/python -m pytest` (create the venv per AGENTS.md if missing).

## Review Focus

1. A re-key whose target key already exists as another character proposal of any status must close instead, never raise IntegrityError (test `test_a_target_key_already_proposed_closes_instead`).
2. A flagged stale proposal (name-check flag) is handled like a pending one (test `test_a_flagged_stale_proposal_is_merged`).
3. A second Scan changes nothing more (test `test_a_second_scan_changes_nothing`).
4. A new-speaker proposal whose tag no character holds (`一登` today) is untouched (test `test_an_unheld_new_speaker_is_untouched`).
5. The re-keyed proposal can be accepted and writes the style onto the existing character (test `test_a_rekeyed_proposal_accepts_onto_the_character`).

---

### Task 1: merge_held_speakers

**Files:**
- Create: `backend/app/translation/speaker_merge.py`
- Modify: `backend/app/translation/prepare.py` (`run_prepare`, beside `_align_proposals` at ~line 1162, and a `_merge_held_speakers(env)` logging wrapper beside `_align_proposals` at ~line 418)
- Test: `backend/tests/translation/test_speaker_merge.py`

**Interfaces:**
- Produces: `merge_held_speakers(db: Session) -> list[tuple[Proposal, str, str]]` returning `(proposal, action, name_jp)` with action `"merged"` or `"rekeyed"`.

- [ ] **Step 1: Write the failing tests.** Seed with `add_character` and a character `Proposal` built like `_character_proposal` in `prepare.py` (`payload = {"name": ..., "is_new": True, "style": ..., "held": {"name_en": "", "gender": "", "notes": ""}, "line_count": 679, "sample_line_ids": [...]}`); run through `run_prepare_job` from `tests/prepare_helpers.py` with an empty runner (`PrepareRunner(by_kind())`) and no judge, except the pure cases which may call `merge_held_speakers` on a session directly.
  - `test_a_stale_new_speaker_merges_into_the_existing_proposal`: character `鷺澤 有里栖` (aliases `["有里栖"]`), pending new-speaker `有里栖` (name "Arisu") and pending existing-character proposal `鷺澤 有里栖` (`is_new` false). After: `有里栖` is `declined`, note ends with ` (Merged into 鷺澤 有里栖: the speaker is that character now)`; `鷺澤 有里栖` unchanged.
  - `test_a_stale_new_speaker_becomes_the_character_style_proposal`: same character, only the `有里栖` proposal. After: one proposal with key `鷺澤 有里栖`, status `pending`, `payload["is_new"] is False`, no `"name"` key, `held` equal to the character's fields, `style` and `sample_line_ids` kept, note ends with ` (Now the speaking style for 鷺澤 有里栖)`.
  - `test_a_character_with_a_style_closes_the_stale_proposal`: character has `personality_prompt` set; the stale proposal is `declined`.
  - `test_a_target_key_already_proposed_closes_instead`: a `rejected` proposal with key `鷺澤 有里栖` exists; the stale one is `declined`, no exception, the rejected one unchanged.
  - `test_a_flagged_stale_proposal_is_merged`: the stale one has status `flagged`; it is re-keyed to `pending`.
  - `test_an_unheld_new_speaker_is_untouched`: pending new-speaker `一登`, no character holds it; unchanged.
  - `test_accepted_and_rejected_stale_proposals_are_untouched`.
  - `test_a_second_scan_changes_nothing`: run twice; second run returns `[]`.
  - `test_a_rekeyed_proposal_accepts_onto_the_character`: after the re-key, `accept(db, prop)` from `app/proposals.py` sets the character's `personality_prompt` to the style and creates no new character.
  - `test_the_scan_logs_each_merge`: one `JobEvent` of kind `judged` per change, naming the key and the character.

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/translation/test_speaker_merge.py -q`. Expected: FAIL (module missing).

- [ ] **Step 3: Implement** `merge_held_speakers` per the spec: owners from `character_keys` over all characters; candidates are character proposals with status in `OPEN_STATUSES` and `payload.get("is_new")` and key held; close when the holder has a non-blank `personality_prompt` or any character proposal (other than this one) has key `holder.name_jp`; otherwise re-key with a new payload dict (immutable update). Then `_merge_held_speakers(env)` in `prepare.py` runs it in one session, records one `judged` event per change (`'"<key>": merged into <name_jp>'` or `'"<key>": now the speaking style for <name_jp>'`) and commits; call it in `run_prepare` right before `_align_proposals(env)`.

- [ ] **Step 4: Run** the new file, then `.venv/bin/python -m pytest tests/translation -q -n auto`. Expected: all pass.

- [ ] **Step 5: Docs.** Add a short status paragraph at the top of AGENTS.md "Where the plan stands" (branch `fix/merge-held-speakers`, field check: a Rescan on `dc5t4lm` leaves one character proposal per character; 192, 193 and the other short-key ones are declined or re-keyed, and the name-check flags on `雪那`, `諳子`, `尚純` go away with them), and a paragraph in `docs/handoff-detail.md`. Run the full backend once (`-n auto`; known failures: 4 Siglus `differently_spelled_record`, sometimes `test_retention_keeps_a_running_try_over_finished_ones`).

- [ ] **Step 6: Commit** `git commit -m "fix: a Scan merges a stale new-speaker proposal into the character that now holds its tag"` (tests and docs may be separate commits).
