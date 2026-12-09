# Person names, part 2a: family name from a full name — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Reference run (or Rescan) that finds a full name such as 常坂一登 in the text proposes giving 一登 the Family name Tokisaka. Accepting it from the Characters tab renames the character to `常坂 一登` and moves the 常坂一登 glossary row from the Glossary tab to that character.

**Architecture:** This adds one new proposal kind, `family_name`, kept apart from `character`. The `character` kind is read by the style judge, `accept_all`, `speaker_merge`, `name_conflicts`, rollback and the tag rows, and each of those assumes the key is a speaker tag. Detection is a step in `run_prepare` that makes no model call. It counts substrings over the plain text of each line, because `find_candidates` drops any term containing a name key and the kanji tokenizer joins 常坂一登君 into one run. Accept is one server function: it writes the character, its alias, any open proposals keyed to it, and the full-name rows in one transaction. The Characters tab lists the proposal under Waiting, with its own detail view.

**Tech Stack:** FastAPI + SQLAlchemy + SQLite (backend), React + vitest + Playwright (frontend).

**Spec:** `docs/superpowers/specs/2026-12-07-person-names-on-characters-design.md`, the "Family name from a full name" bullet under part 2 and the part 2 field check. The rest of part 2 (`person` in the scan and judge prompts, the narrower `find_candidates` filter) is a later plan.

## Global Constraints

- A term equal to a known family name (a `person` row or another character's family part, with English), followed by a given-name-only character's key, and found in at least `MIN_LINES` lines (`candidates.MIN_LINES` = 5), becomes a proposal for that character.
- Accept sets Family English, rewrites `name_jp` to the two-part form with one ASCII space (`一登` becomes `常坂 一登`), and keeps the old `name_jp` as an alias.
- Accept is never applied over an owner's name edit. Accept refuses when `name_jp` or `family_en` is in `user_edited_fields`, or when `family_en` is already set. A `given_en` edit (the owner renamed Ichito to Kazuto) does not block it.
- The owner settles these on the Characters tab. They are not in `accept_all`, and neither judge sees them. "Reject remaining" stays page-wide (part 1 ruling), so it rejects them too.
- A rejected proposal is not raised again by a later Rescan. Restore brings it back.
- VNDB import and the assistant never write these.
- Prompts are unchanged.
- UI copy: no explainer lines (owner rule). Use labels, data and actions only.
- Row id on the Characters tab: `n<proposal id>`.

## Review Focus

1. **A full name followed by an honorific (常坂一登君, 常坂一登くん):** the line counts once for 常坂一登. The proposal key stays `常坂一登`. Test in Task 1.
2. **A group speaker that holds the given key (`一登・二乃・愛乃亜`) or a key under 2 characters:** neither is a given-name-only character, so neither is proposed. Test in Task 1.
3. **The same given key after two families (常坂一登 in 30 lines, 白河一登 in 6):** one proposal, for the family with the most lines. Test in Task 1.
4. **The character changed between Rescan and Accept** (renamed, deleted, or family set by hand): Accept answers 409 and writes nothing. Test in Task 2.
5. **An open style proposal keyed `一登` when Accept runs:** it is re-keyed to `常坂 一登` and can still be accepted. Test in Task 2.

---

### Task 1: Detection in the Reference run

**Files:**
- Create: `backend/app/translation/family_detect.py`
- Modify: `backend/app/translation/prepare.py` (`run_prepare`: call after `_flag_name_conflicts(env)`; log one event per proposal)
- Test: `backend/tests/translation/test_family_detect.py`, and one case in `backend/tests/translation/test_prepare_job.py`

**Interfaces:**
- Produces: `FAMILY_KIND = "family_name"` (in `family_detect.py`, imported by Tasks 2 and 3).
- Produces: `propose_family_names(db: Session, lines: Sequence[Line], config: ParserConfig, job_id: int) -> list[Proposal]`. It adds the rows to the session and returns them.
- Proposal shape: `kind=FAMILY_KIND`, `key=<family_jp + given key>`, `status="pending"`, payload `{"character_id": int, "name_jp": str, "family_jp": str, "family_en": str, "line_count": int, "sample_line_ids": list[int]}`. `sample_line_ids` holds the first `candidates.SAMPLES` line ids, in line order. `note`: `'"常坂一登" appears in 22 lines.'`

Rules:
- Given-name-only character: `name_jp` has no `NAME_PART_SPLIT` match, `family_en` is empty, it is not `person_names.is_group`, its `name_jp` is at least `MIN_NAME_PART` characters, and `name_jp`/`family_en` are not in `user_edited_fields`. Its key is `name_jp` only, not its aliases.
- Known family names, with English: the first part of every two-part character's `name_jp`, with its `family_en` when that is non-empty. Then every `person` glossary row with non-empty English whose term no character holds by `person_names.owners` (unowned surnames). When the two sources disagree for one family, the character's `family_en` wins.
- Lines: skip `ORPHANED` and `line_type == "choice"`, and read `candidates.plain_text` with `ParseError` skipped, the same as `_collect_terms`.
- Skip: any key that `_decided_keys(db, FAMILY_KIND, include_declined=True)` returns. Also skip a character that already has an open `FAMILY_KIND` proposal.

- [ ] **Step 1: Write the failing tests** in `test_family_detect.py`, on an in-memory DB built the way the other `tests/translation` prepare tests build one:
  - `test_full_name_in_five_lines_proposes_the_family`: characters `常坂 二乃` (family_en Tokisaka) and `一登`; 5 lines with 常坂一登. Expect one proposal, key `常坂一登`, `payload["family_en"] == "Tokisaka"`, `payload["line_count"] == 5`.
  - `test_four_lines_propose_nothing`.
  - `test_honorific_after_the_full_name_counts_the_line_once`: lines 「常坂一登君」 ×3 and 「常坂一登」 ×2 give `line_count == 5` and key `常坂一登`.
  - `test_group_speaker_and_one_character_key_are_skipped`: characters `一登・二乃・愛乃亜` and `登`, with matching full names, give no proposal.
  - `test_two_families_keep_the_one_with_most_lines`.
  - `test_unowned_person_row_is_a_family`: no two-part character; person row 鷺澤 → Sagisawa, unowned. 5 lines of 鷺澤有里咲 with character `有里咲` give a proposal with `family_en == "Sagisawa"`.
  - `test_rejected_key_is_not_proposed_again` and `test_owner_edited_family_is_skipped`.
- [ ] **Step 2: Run them.** `cd backend && .venv/bin/python -m pytest tests/translation/test_family_detect.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `propose_family_names` in `family_detect.py`, then call it from `run_prepare` inside the existing `if not hit_failed_limit and not _is_stopped(env):` block, after `_flag_name_conflicts(env)`. Use the env's session/lines/config the way `_merge_held_speakers` does. Log one `JobEvent` per proposal: `Proposed family name 常坂 (Tokisaka) for 一登: 22 lines.`
- [ ] **Step 4: Add `test_rescan_proposes_family_name`** to `test_prepare_job.py`: a prepare job with the fake runner proposes it and logs the line. Run both files. Expected: PASS.
- [ ] **Step 5: Commit** `feat: Reference run proposes a family name found in a full name`

### Task 2: Accept, reject and counts

**Files:**
- Create: `backend/app/family_names.py`
- Modify: `backend/app/proposals.py` (`accept` dispatch; `rollback` raises `ProposalConflict("a family name is undone on the character")` for this kind; `accept_all` default kinds unchanged), `backend/app/api/setup.py` (`Kind` gains `"family_name"`; `ProposalEditIn` gains `family_en: str | None = None`), `backend/app/reference_counts.py` (`characters` and `reject_all` count open `family_name`)
- Test: `backend/tests/test_family_names.py`, plus cases in `backend/tests/test_reference_counts.py` and `backend/tests/api/test_setup_api.py`

**Interfaces:**
- Consumes: `FAMILY_KIND` and the payload shape from Task 1.
- Produces: `accept_family_name(db: Session, proposal: Proposal, edits: Mapping[str, Any] | None) -> dict[str, Any]`, called by `proposals.accept`. It returns `{"family_en": str, "name_jp": str, "entry_ids": list[int]}`, which is merged into the payload. `edits` may carry `family_en` (trimmed; an empty value raises `ProposalInvalid("family name must not be empty")`).

Accept, in order, in the caller's transaction:
1. Load `Character` by `payload["character_id"]`. Raise `ProposalConflict` when it is missing, its `name_jp != payload["name_jp"]`, its `family_en` is set, or `name_jp`/`family_en` is in `user_edited_fields`. Messages: `'"一登" is no longer a character'`, `'"一登" changed since the proposal'`, `'"一登" already has a family name'`.
2. `new = f"{family_jp} {name_jp}"`. Call `check_keys(db, [new], exclude_id=c.id)`; a `KeyConflict` becomes `ProposalConflict`.
3. `c.name_jp = new`. Append the old `name_jp` to `aliases` if it is missing. Call `apply_english_name(c, family_en=...)`. Do not call `mark_edited`, so a later VNDB import still matches.
4. Re-key every open `character` proposal whose key is the old `name_jp` to `new`.
5. Every `GlossaryEntry` whose `source_term` is the joined full name (`family_jp + name_jp`), alone or with an honorific per `person_names.strip_honorifics`, and that `person_names.owners_of` now resolves to exactly `c`: set `category = "person"` and `character_id = c.id`. English and notes are unchanged.
6. Call `resolve_speakers(db)`.

- [ ] **Step 1: Write the failing tests** in `test_family_names.py`:
  - `test_accept_renames_keeps_alias_and_sets_family`: `name_jp == "常坂 一登"`, `"一登" in aliases`, `family_en == "Tokisaka"`, `name_en == "Tokisaka Ichito"`, `user_edited_fields` unchanged.
  - `test_accept_moves_full_name_rows`: rows 常坂一登 (`other`) and 常坂一登君 (`other`) become `person` with `character_id`. Row 常坂 is untouched.
  - `test_lines_with_old_tag_still_resolve`: a line with speaker tag 一登 keeps `character_id == c.id` after accept.
  - `test_accept_rekeys_open_style_proposal`, then `proposals.accept` on that style proposal succeeds.
  - `test_given_name_edit_does_not_block`: `user_edited_fields == ["given_en"]` and given_en Kazuto give `name_en == "Tokisaka Kazuto"`.
  - Conflicts (409 class, nothing written): `test_character_gone`, `test_name_changed`, `test_family_already_set`, `test_family_edited_by_owner`.
  - `test_edit_overrides_family_en` and `test_empty_family_edit_is_invalid`.
  - `test_reject_then_restore` goes through `proposals.reject`/`restore`. `test_rollback_refused`. `test_accept_all_leaves_family_names_pending`.
  - In the counts test: one open `family_name` adds 1 to `characters` and `reject_all`, not to `accept_all`.
  - In the setup API test: `GET /api/projects/{slug}/setup/proposals?kind=family_name` lists it, and `POST .../accept` with `{"edits": {"family_en": "Tokisaka"}}` returns 200.
- [ ] **Step 2: Run them.** `cd backend && .venv/bin/python -m pytest tests/test_family_names.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `family_names.py` and the wiring above.
- [ ] **Step 4: Run** the new file, `tests/test_proposals*.py`, `tests/api/test_setup_api.py` and `tests/test_reference_counts.py`. Expected: PASS. Then the full backend suite with `-n auto`. Expected: only the known Siglus failures and `test_xp3_brute_is_bundled_with_its_license_and_provenance`.
- [ ] **Step 5: Commit** `feat: accepting a family name renames the character and moves its full-name rows`

### Task 3: Characters tab

**Files:**
- Create: `frontend/src/components/reference/FamilyNameDetail.tsx`, `FamilyNameDetail.test.tsx`
- Modify: `frontend/src/types.ts` (`FamilyNameProposal`), `frontend/src/services/api.ts` (`getProposals` kind union), `components/reference/characterRows.ts` (row `{ kind: 'familyName'; id: \`n${id}\`; proposal }` in Waiting when open, in Rejected when rejected; `labelOf`/search terms: key and family_en), `components/reference/CharactersTab.tsx` (fetch `getProposals(slug, 'family_name')` beside the others; render the detail; accept/reject/restore through the tab's `act`), `frontend/e2e/seed.py` + `e2e/layout.spec.ts` (one open family proposal in the Characters sweep)
- Test: `FamilyNameDetail.test.tsx`, `characterRows.test.ts`, `CharactersTab.test.tsx`

**Interfaces:**
- Consumes: the payload from Task 1 and the accept body `{ edits: { family_en } }` from Task 2.

Detail content:
- Heading: the key (`常坂一登`, `lang="ja"`).
- Facts: `22 lines`, Character `一登 (Ichito)` linking to `?tab=characters&item=c<id>`, and Japanese name after `常坂 一登`.
- One field, Family name, prefilled with `family_en`.
- Accept and Reject. A rejected proposal shows Restore only.
- A server 409 shows its detail text in the detail's error slot.

- [ ] **Step 1: Write the failing tests:**
  - `FamilyNameDetail` renders the facts and sends the edited family name on Accept.
  - Reject calls `onReject`; a rejected proposal shows only Restore.
  - `characterRows` puts an open one in Waiting as `n<id>` and a rejected one in Rejected.
  - `CharactersTab` with `?item=n7` shows the detail, and after Accept the tab re-reads and selects `c<character id>`.
- [ ] **Step 2: Run them.** `cd frontend && npx vitest run src/components/reference`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** vitest on `src/components/reference`, then `npm run build`, `npm run lint` (the three existing warnings only) and `npx playwright test e2e/layout.spec.ts` (the known narrow-log failure only). Expected: PASS.
- [ ] **Step 5: Commit** `feat: family name proposals on the Characters tab`

### Task 4: Docs

**Files:** `docs/known-limits.md` (section "Person names on Characters (part 1)": add a part 2a paragraph) and `AGENTS.md` (status entry).

- [ ] **Step 1:** known-limits gets four points:
  - only `name_jp` keys count, not aliases;
  - a given key under 2 characters is never proposed;
  - Roll back is refused (edit the character instead);
  - the rest of part 2 is still open.

  AGENTS.md: part 1 merged (`7b1bcbad`) and field-checked 2026-12-09, the Belongs to layout fix (`b4fc65d5`), and part 2a built, with tests and the field check below.
- [ ] **Step 2: Commit** `docs: family name from a full name (part 2a)`

## Field check (after deploy, on the `dc5t4lm-pn` copy, API and browser)

- A Rescan proposes 常坂 → Tokisaka for 一登 (about 22 lines). The log has the line.
- Accept, from the Characters tab:
  - the character reads `常坂 一登` with alias 一登;
  - its 2,279 lines still resolve to it;
  - 常坂一登 is gone from the Glossary tab and shows under its Names.
- A second Rescan proposes nothing new for it. A Reject on another copy stays rejected after a Rescan.
- Run Name speakers on the copy before and after Accept, and compare refusals. A family name makes `is_description` false for 一登 (spec part 2 check).
- Layout: Light and Dark at 896 and 1440 px, and a phone.
