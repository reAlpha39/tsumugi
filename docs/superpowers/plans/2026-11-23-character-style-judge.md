# Scan names speakers first, and a judge for speaking styles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Scan names unnamed speakers through `name_speakers` before proposing characters, and with a Judge runner it settles speaking-style proposals, flagging a style that names someone the project does not know.

**Architecture:** Part 1 is a call at the start of `run_prepare`. Part 2 is a new module `backend/app/translation/style_judge.py` (prompt, request, `settle_style`, the batch loop) wired after the glossary judge phase, plus an `accept()` option that does not mark the owner's edit.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-23-character-style-judge-design.md`

## Global Constraints

- A judge never accepts an `is_new` proposal and never creates a character. Never overwrite a character's existing style. Judge Off: byte-identical behaviour for the style path (no style-judge call, no new events).
- A judge-accepted style is NOT marked as the owner's edit (`personality_prompt` not added to `user_edited_fields`).
- Unknown-name gate reason, exact: `style names someone the project does not know: <token>`. Honorific suffixes: `-kun`, `-san`, `-chan`, `-sama`, `-senpai`, `-sensei`, `-dono`, `-tan` (case-insensitive).
- Note suffix on accept or edit, exact: ` (Accepted by the judge: <reason>)`. Summary key `style_judge` with the keys of `JUDGE_KEYS`.
- Tests first, RED shown before GREEN in the report. Commit messages `<type>: <description>`. Backend tests from `backend/` with `.venv/bin/python -m pytest`. Known full-suite failures: 4 Siglus `differently_spelled_record`; timing flakes that pass alone (`test_retention_keeps_a_running_try_over_finished_ones`, `test_a_crash_ends_a_worker_waiting_out_a_pause`, `test_studio_try::test_stop`).

## Review Focus

1. A failed naming call does not fail the Scan (Task 1 test `test_a_failed_naming_call_keeps_the_scan_going`).
2. A style proposal whose character got a style meanwhile is skipped, not overwritten (Task 2 test `test_a_character_that_has_a_style_is_not_overwritten`).
3. Judge Off: no style-judge request at all (Task 2 test `test_no_style_judge_without_a_judge_runner`).
4. Old pending style proposals from earlier Scans are judged once, never again once `judged` is set (Task 2 test `test_a_judged_style_is_not_asked_again`).
5. The glossary judge's counts under `judge` are untouched by the style judge (Task 2 test `test_style_judge_counts_apart_from_the_glossary_judge`).

---

### Task 1: The Scan names speakers first

**Files:**
- Modify: `backend/app/translation/prepare.py` (`run_prepare`, before `_plan`)
- Test: `backend/tests/translation/test_prepare_naming.py` (create)

**Interfaces:**
- Consumes: `name_speakers(db, runner, project, config, lines, on_retry) -> Naming | None` (`speakers.py`), `speaker_lines(db, config)` (`name_job.py`), `events.record_naming_reply`, `events.record_naming_conflicts`.

- [ ] **Step 1: Failing tests** (use `run_prepare_job`, `add_speaker_lines`/`seed_speakers` from `tests/prepare_helpers.py`; a Scan runner whose naming answer is keyed by the naming request's system prompt, see `tests/translation/test_speakers.py` for the naming request shape):
  - `test_the_scan_names_an_unnamed_speaker_before_proposing`: tag `創眞` with 30 lines, Scan runner names it "Souma". After: character `創眞` = Souma, `auto_named` True, and no `is_new` character proposal for `創眞`.
  - `test_a_glossary_key_speaker_is_named_from_the_glossary_in_the_scan`: glossary `一登` = Ichito; after the Scan, character `一登` = Ichito and the runner got no naming request for it.
  - `test_a_failed_naming_call_keeps_the_scan_going`: the naming call raises `RunnerError`; the job finishes `done` with a warning event, and the glossary batches still ran.
  - `test_no_naming_call_when_every_speaker_has_a_character`.
- [ ] **Step 2: Run** the file; expected FAIL.
- [ ] **Step 3: Implement** a `_name_speakers_first(env)` called in `run_prepare` after `_claim` and before `_plan`; one session; log as the Name speakers job does; `RunnerError` becomes a `warning` event; respect Stop through the job's process ownership as the batches do.
- [ ] **Step 4: Run** the file, then `tests/translation -q -n auto`.
- [ ] **Step 5: Commit** `feat: the Scan names unnamed speakers before it proposes characters`.

### Task 2: The style judge

**Files:**
- Create: `backend/app/translation/style_judge.py`
- Modify: `backend/app/translation/prepare.py` (call after the glossary judge phase), `backend/app/proposals.py` (`accept(..., mark_owner: bool = True)` passed to `_accept_character`'s existing-character branch)
- Test: `backend/tests/translation/test_style_judge.py` (create)

**Interfaces:**
- Consumes: `judge_header(project, characters, guide)`, `JUDGE_BATCH`, `Settled` (`prepare_judge.py`); `accept`, `flag` (`proposals.py`); `Reply` (`runners.py`).
- Produces: `JUDGE_STYLE_SYSTEM: str`; `style_judge_request(project, characters, guide, props, samples) -> ChunkRequest`; `settle_style(prop, reply, characters, glossary) -> Settled | None`; `UNKNOWN_NAME = "style names someone the project does not know"`.

- [ ] **Step 1: Failing tests** (judge runner as `judge_of` in `test_prepare_judge.py`, asserting `req.system.startswith` the style prompt's first line):
  - `test_the_judge_accepts_a_style`: character `鷺澤 有里栖` with no style, pending style proposal; judge accepts; character's `personality_prompt` set, `"personality_prompt" not in user_edited_fields`, proposal accepted, note ends with ` (Accepted by the judge: fine)`.
  - `test_the_judge_edits_a_style`: verdict edit with `style`; the edited text lands.
  - `test_the_judge_flags_a_style`: verdict flag; proposal `flagged`, note `(Flagged by the judge: …)`.
  - `test_a_style_with_an_unknown_name_is_flagged`: style says "calls him Kazuto-kun", character `一登` = Ichito exists, judge accepts; result flagged, gate `style names someone the project does not know: Kazuto-kun`.
  - `test_a_style_with_known_names_passes`: "Tokisaka-senpai" with character `常坂 一登` (Tokisaka, Ichito) and "Atashi-chan-sama" with glossary `あたしちゃん様` = Atashi-chan-sama; accepted.
  - `test_a_new_speaker_proposal_is_never_judged`.
  - `test_a_character_that_has_a_style_is_not_overwritten`: the character gets a style before the judge runs; proposal stays pending, style unchanged.
  - `test_no_style_judge_without_a_judge_runner`.
  - `test_a_judged_style_is_not_asked_again`: second Scan sends no style request for a flagged one.
  - `test_style_judge_counts_apart_from_the_glossary_judge`: summary has both `judge` and `style_judge`; numbers independent.
- [ ] **Step 2: Run** the file; expected FAIL.
- [ ] **Step 3: Implement** per the spec. The unknown-name gate: find tokens matching `[A-Za-z][\w']*-(kun|san|chan|sama|senpai|sensei|dono|tan)\b` (case-insensitive) in the final style; the base (before the suffix) must equal, case-insensitive, a whole token of a known English (characters' `name_en`, `family_en`, `given_en`, `speaker_en`; glossary `target_term`), or the whole hyphenated token must equal a glossary `target_term`. `accept(..., mark_owner=False)` skips `mark_edited` only; everything else in `_accept_character` stays.
- [ ] **Step 4: Run** the file, `tests/test_proposals.py`, `tests/translation -q -n auto`, then the full backend once.
- [ ] **Step 5: Docs.** AGENTS.md status paragraph at the top of "Where the plan stands" (branch `feat/character-style-judge`; field check on `dc5t4lm` with the Judge set: a Rescan names any still-unnamed tag first, judges the open style proposals, flags any naming "Kazuto-kun" or another unknown name, accepted styles show "Accepted by the judge"); a paragraph in `docs/handoff-detail.md`; a line in `docs/known-limits.md`: the unknown-name gate only checks names with an honorific suffix.
- [ ] **Step 6: Commit** `feat: a judge settles speaking-style proposals and flags a style naming someone unknown`.
