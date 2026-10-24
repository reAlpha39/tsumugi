# Master Plan: from the agy Draft to the Full Agent Pipeline

**Date:** 2026-10-23
**Spec:** `docs/superpowers/specs/2026-10-21-game-translator-design.md` (the "v1 spec"), section 10, which holds the scope of each part below.
**Purpose:** order, dependencies and status of the parts that finish the v1 spec. Each part gets its own short spec and its own plan when its turn comes. This file is updated when a part finishes or the order changes.

## How each part runs

1. A short spec in `docs/superpowers/specs/` that extends the v1 spec (only what the part decides or changes).
2. A plan in `docs/superpowers/plans/`, run with subagent-driven development.
3. A field check on D.C.5 when the part changes what a run does or what a screen shows.
4. Merge, then set its status here.

**Size rule:** a part that needs more than about 8 tasks is split before its plan is written. M2a is the exception the owner chose: its plan runs it in two phases with a checkpoint between them.

## Done

| Part | What | Where |
| :--- | :--- | :--- |
| M0 | The spike's questions, answered by the first D.C.5 field check (2026-10-22). | `2026-10-22-protected-kirikiri-z-design.md` |
| M1 | Vertical slice: import, draft, two QC rules, auto-acceptance, Run, Needs you, All lines, Patch (merged 2026-10-22). | `plans/2026-10-21-m1-vertical-slice.md` |
| PK | Protected Kirikiri Z: dump by playing, `.scn` import and export, override install. D.C.5 plays in English (2026-10-23). The "Let an agent extract" trial is the one item left. | `specs/2026-10-22-protected-kirikiri-z-design.md` |
| M4a | The `agy` runner for the draft stage, field-checked on D.C.5 (2026-10-23). | `specs/2026-10-23-agy-runner-design.md` |
| M2a | Characters, glossary and VNDB import, with the follow-ups the D.C.5 field check asked for: a separate speaker name, the English name as Family and Given parts, and automatic naming of speakers with no character when a draft run starts. Field-checked on D.C.5 (2026-10-23): VNDB `v36687` imported, English speaker names show in the game's name box, voices and the backlog still work. | `specs/2026-10-23-characters-glossary-design.md`, `plans/2026-10-23-characters-glossary.md`, `plans/2026-10-23-speaker-name.md`, `plans/2026-10-23-name-parts.md`, `plans/2026-10-23-name-speakers.md` |

## The parts

Each part lists what it adds, what it needs first, and the observable result that means it is done.

### M2a Characters, glossary and VNDB import (done 2026-10-23)

- **Adds:**
  - the `Character` and `GlossaryEntry` tables (v1 spec section 3), their API, and the Glossary and Characters editors under Settings;
  - characters added by hand, from the list of speakers without a character, or automatically from VNDB (search by title or `v<id>`, import, update without losing the owner's edits);
  - `{{characters}}` and `{{glossary}}` filled per chunk (5.4), speakers resolved to characters through their keys, and export writing `name_en` as the speaker (4.2).
- **Needs:** M1.
- **Spec:** `specs/2026-10-23-characters-glossary-design.md`. Phase A is the data, editors, prompt and export; phase B is VNDB.
- **Done when:** a character added by hand with an English name appears in the next chunk's rendered prompt and as the speaker in the export; searching D.C.5 on VNDB (`v36687`, 18 characters) imports its characters, most of D.C.5's speaker tags resolve to one, the rest are listed, and an update keeps what you typed.

### G1 Gate: the first full D.C.5 draft (not a part)

After M2a (done): the 121 first test lines are already discarded; two later test scenes (`dc5_pro19601020a6` and `dc5_pro19601021a1`, 138 lines) were drafted without a style guide, so discard or re-draft them once it exists (the 24 hand-reviewed lines in `dc5_pro19601020a1` stay). Write a short style guide (family-first names, honorifics, tone: the draft once wrote `Haruto Mukoujima` against `Mukoujima Haruto`), run the draft over all of D.C.5 on the real agy, and read a sample from three scenes. The result decides whether the next part is audit (M2b), quality (M3a) or cost (M2g). Do H1 first if Stop or the missing prompt length gets in the way.

### M2b History and diff

- **Adds:** the per-line History timeline in the inspector (stage, author, time, action, note, diff) from `Revision` and `AiResponse`, and the character card in the inspector.
- **Needs:** M1; the card needs M2a.
- **Done when:** any accepted line shows who wrote it, which stage changed it, and why.

### M2c Spot-check

- **Adds:** the Spot-check screen: 50 random accepted lines with the textbox preview and history, "Looks good" (approves) and "Send back" (back to `drafted` with a flag).
- **Needs:** M2b.
- **Done when:** you can audit a sample of what a run accepted, which the v1 spec lists as a requirement for auto-acceptance.

### M2d Prepare and Setup

- **Adds:** the `prepare` job (candidates found by code, proposals by an LLM, VNDB data used when present), the `Proposal` table and the Setup screen (Glossary, Characters, Style guide) with Accept, Edit, Reject and Accept all. VNDB gives names but no speaking style, so this is where speaking styles come from.
- **Needs:** M2a.
- **Done when:** one click after import produces proposals you can accept, and accepted ones reach the draft prompt.

### M2e QC rules

- **Adds:** `RESIDUAL_JAPANESE`, `JP_PUNCTUATION` (with the one-click ASCII fix), `BOX_OVERFLOW`, `GLOSSARY_CONSISTENCY` and `qc_ignored`.
- **Needs:** M1, and M2a for `GLOSSARY_CONSISTENCY`.
- **Done when:** each rule has a passing and a failing test, and its issues show in Needs you and All lines.

### M2f Auto-fix

- **Adds:** the `autofix` stage inside Run pipeline, `Alt+Q` on one line, the stage's runner in Settings, one attempt per line per job.
- **Needs:** M2e.
- **Done when:** a run repairs QC errors and warnings and the Activity log shows what it repaired.

### M3a Review stage

- **Adds:** the `review` stage (keep, rewrite or flag, each with a note), its prompt and reply parser, its runner in Settings, its place in Run pipeline, and flags in the UI (flag icon, note icon, reason chips).
- **Needs:** M1; better after M2a.
- **Done when:** a rewrite shows in Decisions with its note and diff, and a flag lands in Needs you with its note.

### M3b Fluency stage

- **Adds:** the English-only `fluency` stage and the cultural guard (placeholders, glossary terms, honorifics).
- **Needs:** M3a and M2a.
- **Done when:** a rewrite that drops a placeholder, a glossary term or an honorific becomes a flag that carries the proposed text.

### M3c Escalate stage

- **Adds:** the `escalate` stage with the wide context (150 lines before, 50 after). "Keep" clears the flags with a note. API runners only.
- **Needs:** M3a.
- **Done when:** lines still flagged after review and QC are re-read with the wide context, and only what is left lands in Needs you.

### M4b Agent runner for the other stages, with script search

- **Adds:** the `agy` runner for review, fluency and escalate, and for escalate a read-only search of the project's scripts.
- **Needs:** M3c.
- **Open risk:** the agy field check showed an agent that reads a file from its folder can stall on a permission wait and return nothing. Start with a spike: find a way for agy to search the scripts without stalling and without write access.
- **Done when:** an escalate chunk on agy can search the scripts, and no agy process survives a Stop, a timeout or a server exit.

### M2g Translation memory

- **Adds:** exact-match prefill (source of 6 or more characters, from approved lines), revision stage `tm`, sent to the runner as context only.
- **Needs:** M1.
- **Done when:** a line whose source equals an approved line's source arrives prefilled as `drafted`.

### M3d Prompt Studio

- **Adds:** per-stage template editing, the rendered prompt for any line, and a dry run on any runner that never writes the line.
- **Needs:** M1; most useful after M2a.
- **Done when:** you can edit the draft template, see the exact prompt for a chosen line, and try it without changing anything.

### H1 agy hardening (any time)

- **Adds:** the prompt length of each chunk in the Run log; a Stop that also ends the in-flight agy chunk, or a new run refused while one is still finishing; the retranslate button showing the server's 409 text; a process that fails to die staying tracked for the exit handler.
- **Needs:** M4a.
- **Done when:** each of the four is fixed with a test.

### R1 API key in the runner form (any time, before M3a)

Today a key is a second step: save the runners, then type the key into a separate write-only field under the saved runner, and the row only says "Key set". M3a, M3b and M3c are the first stages that need an API runner, so this is worth doing before them.

- **Adds:**
  - an API key field in the row where a runner of type `api` is added, so adding a runner and its key is one form and one Save. The backend stores the runner first and then its key, still bound to the saved `base_url`. If the key cannot be stored, the runner is saved without a key and the row says so;
  - the key is optional. A blank field saves the runner with no key and is not an error, for endpoints that need none (a local server, say). The runner then sends no `Authorization` header, as it does today. A key can be added later from the same row;
  - once a key is stored, the field is read-only and shows only a fixed mask of dots, never any part of the key, with Replace and Clear next to it. Replace empties the field for a new key. The key is never returned by the API and never held in the page after the click (today's rules in `core/secrets.py` and `RunnerEditor.tsx` stay);
  - an `agy` runner shows no key field, as now.
- **Needs:** nothing (the keyring storage, `has_key` and the two key routes exist).
- **Done when:** a new API runner saves with a key and saves without one; the saved row shows the read-only dots only when a key exists; Replace and Clear work; a changed endpoint or kind still deletes the stored key and shows the empty field; no response or log line carries the key. Each of these has a test.
- **Decided:** the mask is fixed dots with no part of the key shown (the owner's call, 2026-10-24).

## Later, after the last part

- **A "Name these speakers" button in Settings.** One button above "Speakers without a character" that runs the same naming step as a draft run (spec 2.9) over every unplaced tag in the live lines, with the draft runner, and refreshes both lists. Any session may use it; the call is synchronous with a busy state, as the VNDB import is; a runner error shows its reason and creates nothing. About two tasks: a route with tests, and the button with the refresh. Asked for by the owner on 2026-10-23, put off until every part above is done.

## Order

(M2a is done.) G1, M2b, M2c, M2d, M2e, M2f, M3a, M3b, M3c, M4b, M2g, M3d. H1 any time, and before G1 if it gets in the way. R1 any time, and before M3a (the first stage that needs an API runner).

**Dependencies:** M2a leads to M2d, M2e (glossary rule), M3b and the character card in M2b. M2b leads to M2c. M2e leads to M2f. M3a leads to M3b and M3c. M3c leads to M4b.

## Assistant's calls (check these)

- The split itself: 13 parts, each sized for one spec and one plan.
- The VNDB import was its own part (M2b) in the first cut. On 2026-10-23 the owner merged it into M2a, so characters can be added automatically and by hand together. The parts after it moved down one letter.
- History and Spot-check (M2b, M2c) come before the extra LLM stages, because the v1 spec says auto-accepted lines must be auditable and the draft already auto-accepts.
- Translation memory and Prompt Studio last: they save cost and help tuning, and nothing else depends on them. If G1 shows the draft prompt needs tuning, pull M3d forward.
- H1 as its own part rather than folded into M4b.
