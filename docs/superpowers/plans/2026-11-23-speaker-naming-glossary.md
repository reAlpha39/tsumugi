# Speaker naming follows the glossary Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Auto speaker naming takes the glossary's English for a glossary-key tag, shows the model the related glossary names, and refuses a guess the name check contradicts.

**Architecture:** Changes inside `name_speakers` and `naming_request` in `backend/app/translation/speakers.py`, reusing `project_readings`, `first_conflict`, `conflict_reason` and `Reading` from `backend/app/translation/name_conflicts.py`; the two callers log the new `Naming.conflicts`.

**Tech Stack:** Python 3.12, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-11-23-speaker-naming-glossary-design.md`

## Global Constraints

- Never change an existing character or glossary entry. Tests first (show RED before GREEN). Commit messages `<type>: <description>`.
- Request block heading, exact: `Glossary (Japanese = English):`; lines `<source_term> = <target_term>`; cap `KNOWN_NAMES`.
- Backend tests from `backend/` with `.venv/bin/python -m pytest` (create the venv per AGENTS.md if missing). Known full-suite failures: 4 Siglus `differently_spelled_record`; timing flakes `test_retention_keeps_a_running_try_over_finished_ones`, `test_a_crash_ends_a_worker_waiting_out_a_pause` pass alone.

## Review Focus

1. Every tag covered by the glossary: no runner call at all (test `test_no_call_when_the_glossary_names_every_tag`).
2. A glossary entry with a blank `target_term` does not name a tag (test `test_a_blank_glossary_english_does_not_name_a_tag`).
3. Mixed batch: glossary tags named, the rest asked; reply numbers map to the asked tags only (test `test_reply_numbers_follow_the_asked_tags_only`).
4. A conflicting guess leaves the tag unnamed and the other guesses still create (test `test_a_conflicting_guess_is_not_created`).
5. `Naming.conflicts` reaches the Pipeline/Name-speakers log (test in the existing pipeline or name-job naming tests).

---

### Task 1: Glossary-aware, checked speaker naming

**Files:**
- Modify: `backend/app/translation/speakers.py` (`Naming`, `naming_request`, `name_speakers`)
- Modify: `backend/app/translation/pipeline.py` (~line 2090, the naming log) and `backend/app/translation/name_job.py` (~line 54)
- Test: `backend/tests/translation/test_speakers.py` (and the existing naming-log tests for the two callers)

**Interfaces:**
- Consumes: `Reading(key, english, proposal_id, is_name)`, `project_readings(db) -> list[Reading]`, `first_conflict(reading, readings) -> Reading | None`, `conflict_reason(other) -> str` from `app/translation/name_conflicts.py`.
- Produces: `Naming.conflicts: dict[str, str] = field(default_factory=dict)`; `naming_request(project, config, known, tags, glossary: Sequence[GlossaryEntry] = ())`.

- [ ] **Step 1: Write the failing tests** in `test_speakers.py`, following the file's existing fakes:
  - `test_a_glossary_key_tag_takes_the_entry_english`: glossary entry `一登` = "Ichito", unnamed tag `一登` with lines; runner would answer "Kazuto". After: character `一登` with `name_en` "Ichito", `auto_named` True, and `一登` not in the runner's request.
  - `test_no_call_when_the_glossary_names_every_tag`: runner raises if called; result `named == {"一登": "Ichito"}`.
  - `test_a_blank_glossary_english_does_not_name_a_tag`: entry `一登` with `target_term` ""; the tag is asked.
  - `test_reply_numbers_follow_the_asked_tags_only`: tags `一登` (glossary) and `創眞` (asked as number 1); runner answers `{1: "Souma"}`; `創眞` gets Souma.
  - `test_the_request_lists_related_glossary_names`: entry `創眞さん` = "Souma-san", tag `創眞`; the request user text contains `Glossary (Japanese = English):` and `創眞さん = Souma-san`; an unrelated entry `魔具` is not listed.
  - `test_a_conflicting_guess_is_not_created`: entry `創眞さん` = "Souma-san", tag `創眞`, runner answers "Soma", and a second tag answered fine. After: no character `創眞`, the other created, `naming.conflicts["創眞"]` starts with `name reading conflicts with 創眞さん = Souma-san`, `skipped` counts it.

- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/translation/test_speakers.py -q`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.** In `name_speakers`: load glossary entries; split `asked` into glossary-named tags (exact `source_term` match, non-blank `target_term`) and the rest; create the glossary ones with `_create`; call the runner only when the rest is non-empty, with `naming_request(..., glossary=related)`; for each guess build `Reading(tag, name, None, True)` and skip with `conflicts[tag] = conflict_reason(other)` when `first_conflict` finds one in `project_readings(db)`. Keep `resolve_speakers` after creating.

- [ ] **Step 4: Log.** Where `pipeline.py` and `name_job.py` record the naming result, add one event per conflict: `Left "<tag>" unnamed: <reason>`. Add or extend one test per caller.

- [ ] **Step 5: Run** the speakers file, the two callers' test files, then `tests/translation -q -n auto`, then the full backend once.

- [ ] **Step 6: Docs and commit.** AGENTS.md status paragraph at the top of "Where the plan stands" (branch `fix/speaker-naming-glossary`; field check: on `dc5t4lm`, if `一登` and `創眞` are still unnamed, a Pipeline run on one file creates `一登` = Ichito with no model guess and leaves `創眞` unnamed with the conflict in the log, or names it Souma), a paragraph in `docs/handoff-detail.md`. Commit `fix: speaker naming takes the glossary's English and refuses a contradicted guess`.
