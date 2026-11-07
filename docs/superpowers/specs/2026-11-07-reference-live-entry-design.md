# Reference shows the live entry

2026-11-07. Asked for by the owner after `daunyasan`: the Reference page still showed `主くん → Owner-kun` and `叔母さん → Aunt` after both entries had been changed in Settings > Glossary, and read as if they were current. Mockup approved the same day: `specs/assets/2026-11-07-reference-live-entry-mockup.html`. Changes the Reference (Setup) screen of M2d; no pipeline change.

## Why

Accept copies a proposal into the glossary (or the style guide) once; the proposal row then never changes. The owner edits the live copy in Settings, and Reference keeps showing the frozen suggestion with an "Accepted" pill. Character proposals already show the held name, gender and notes read live (`_proposals_out`, `payload.held`); glossary and style guide proposals do not.

## What changes

### 1. The proposals route says whether an accepted proposal still matches

- `GET /proposals` adds `live` to the payload of every **accepted** glossary proposal:
  - `state`: `"same"` when the entry is as Accept left it, `"edited"` when the owner changed it since (or it was renamed), `"missing"` when no entry holds the term or an overlapping one.
  - `entry` (absent when missing): `id`, `source_term`, `target_term`, `category`, `notes`, `kind`, and `forms`: the entry's listed and pending forms, each `text`, `when_note`, `status`, `origin`.
- "Edited" uses exactly the rule Rollback uses (2026-11-07 fix): the English, kind, category or note differ from what Accept wrote, or the entry has a listed form. The entry is found by the proposal's term; with none, an entry whose term contains or sits inside it counts as the renamed entry and is `"edited"`. A settled proposal (Accept found the entry already there) compares the same way.
- The rule lives once, in `app/proposals.py`, shared by Rollback and the route: `_edited_since_accept` and `_overlapping_entry` become public as `glossary_edited_since_accept(db, entry, payload) -> bool` and `overlapping_glossary_entry(db, key) -> GlossaryEntry | None`.
- An accepted style guide proposal gets `live: {"state": "same" | "edited"}`, `"edited"` when the project's guide differs from the proposal's `text` (the rule `_rollback_style_guide` uses).
- Nothing is stored; `live` is computed on each request.

### 2. The queue marks an edited proposal

- An accepted glossary proposal whose `live.state` is `"edited"` shows the pill "Edited in Glossary" (ochre) instead of "Accepted", and its second line reads `Now <source_term> → <target_term and its listed forms, comma-separated> · proposed <payload.english>`, with the proposed English struck through. "Missing" shows the pill "Removed from Glossary" (neutral) and keeps the proposed English.
- A fourth filter chip, "Edited since", lists the accepted proposals whose `live.state` is `"edited"` (glossary and style guide). Its count is computed in the page from the loaded items.
- Proposals with `live.state` `"same"` look as they do today.

### 3. The detail shows both

- For an edited glossary proposal, the fields area becomes two panels side by side (stacked below the `xl` breakpoint): **"Proposed by the Scan"** (the frozen payload, read-only, changed fields struck through) and **"In the glossary now"** (the live entry, changed fields marked, its forms listed with their when-notes and "added by you" for `origin` `owner`). The header pill reads "Edited in Glossary since accepted".
- Below the panels, a link "Open in Glossary" goes to `/p/<slug>/settings/glossary`.
- **Roll back** is disabled on an edited proposal, with the line "Edited in Glossary since it was accepted. Change it there." beside it. Rollback would refuse it anyway; this says so before the click.
- A missing entry: the detail says "No longer in the glossary." and Roll back stays enabled (it only reopens the proposal).
- An edited style guide proposal: a note above its text, "The style guide was edited since this was accepted.", a link "Open Style guide" to `/p/<slug>/settings/style-guide`, and Roll back disabled the same way.

### 4. Unchanged

Accept, Reject, Restore, Rollback's own refusal, character proposals, the Forms and Flagged tabs, and every pipeline stage. The "View lines using it" button and the "8 lines use it" count in the mockup are left out: Scripts has no search by term to link to.

## Tests

- Backend (`tests/api/test_setup_api.py`): `live.state` same, edited (English, note, category, listed form), renamed, missing; settled; a style guide proposal same and edited; pending proposals carry no `live`. `tests/test_proposals_rollback.py` still passes after the rename.
- Frontend (vitest): list pill and subtitle for same, edited and missing; the "Edited since" chip count and filter; the two panels and the struck and marked fields; Roll back disabled with its line on an edited proposal and enabled on a missing one; the style guide note.
- e2e: a layout test in `e2e/layout.spec.ts`, in the style of the existing "Reference Forms and Glossary forms wrap…" test (route-mocked proposals), opens an edited glossary proposal with long Japanese and notes and checks the two panels do not overflow at 896 and 1440 px in both themes.

## Field check

On `daunyasan`: Reference > Glossary shows `主くん` and `叔母さん` as "Edited in Glossary" with the live entries (`飼い主くん → owner`; `Aunt`, `Auntie`), "Edited since" lists them, Roll back is disabled on both, an untouched accepted entry still reads "Accepted"; the Style guide tab shows its edited note (the guide changed today); Light and Dark at 896 and 1440 px.
