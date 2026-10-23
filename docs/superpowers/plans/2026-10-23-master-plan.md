# Master Plan: from the agy Draft to the Full Agent Pipeline

**Date:** 2026-10-23
**Spec:** `docs/superpowers/specs/2026-10-21-game-translator-design.md` (the "v1 spec"), section 10, which holds the scope of each part below.
**Purpose:** order, dependencies and status of the parts that finish the v1 spec. Each part gets its own short spec and its own plan when its turn comes. This file is updated when a part finishes or the order changes.

## How each part runs

1. A short spec in `docs/superpowers/specs/` that extends the v1 spec (only what the part decides or changes).
2. A plan in `docs/superpowers/plans/`, run with subagent-driven development.
3. A field check on D.C.5 when the part changes what a run does or what a screen shows.
4. Merge, then set its status here.

**Size rule:** a part that needs more than about 8 tasks is split before its plan is written.

## Done

| Part | What | Where |
| :--- | :--- | :--- |
| M0 | The spike's questions, answered by the first D.C.5 field check (2026-10-22). | `2026-10-22-protected-kirikiri-z-design.md` |
| M1 | Vertical slice: import, draft, two QC rules, auto-acceptance, Run, Needs you, All lines, Patch (merged 2026-10-22). | `plans/2026-10-21-m1-vertical-slice.md` |
| PK | Protected Kirikiri Z: dump by playing, `.scn` import and export, override install. D.C.5 plays in English (2026-10-23). The "Let an agent extract" trial is the one item left. | `specs/2026-10-22-protected-kirikiri-z-design.md` |
| M4a | The `agy` runner for the draft stage, field-checked on D.C.5 (2026-10-23). | `specs/2026-10-23-agy-runner-design.md` |

## The parts

Each part lists what it adds, what it needs first, and the observable result that means it is done.

### M2a Characters and glossary (next)

- **Adds:** the `Character` and `GlossaryEntry` tables (v1 spec section 3), their API, the Glossary and Characters editors under Settings, `{{characters}}` and `{{glossary}}` filled per chunk (5.4), speakers resolved to characters through aliases, and export writing `name_en` as the speaker (4.2).
- **Needs:** M1.
- **Done when:** a character added in Settings with an English name appears in the next chunk's rendered prompt and as the speaker in the export.

### M2b VNDB import (moved here from M3)

- **Adds:** the Kana API client, search by title or `v<id>`, `vndb_id` stored on the project, characters imported (`name_jp`, `name_en`, aliases, gender, notes) with `user_edited_fields` so a re-sync never overwrites an edit. Responses are schema-checked and shown as text (section 8).
- **Needs:** M2a.
- **Done when:** searching D.C.5 imports its characters, most speaker tags in the project resolve to one, and the rest are listed so you can add aliases.

### G1 Gate: the first full D.C.5 draft (not a part)

After M2b: discard the 121 test lines, write a short style guide, run the draft over all of D.C.5 on the real agy, and read a sample from three scenes. The result decides whether the next part is audit (M2c), quality (M3a) or cost (M2h). Do H1 first if Stop or the missing prompt length gets in the way.

### M2c History and diff

- **Adds:** the per-line History timeline in the inspector (stage, author, time, action, note, diff) from `Revision` and `AiResponse`.
- **Needs:** M1.
- **Done when:** any accepted line shows who wrote it, which stage changed it, and why.

### M2d Spot-check

- **Adds:** the Spot-check screen: 50 random accepted lines with the textbox preview and history, "Looks good" (approves) and "Send back" (back to `drafted` with a flag).
- **Needs:** M2c.
- **Done when:** you can audit a sample of what a run accepted, which the v1 spec lists as a requirement for auto-acceptance.

### M2e Prepare and Setup

- **Adds:** the `prepare` job (candidates found by code, proposals by an LLM, VNDB data used when present), the `Proposal` table and the Setup screen (Glossary, Characters, Style guide) with Accept, Edit, Reject and Accept all. VNDB gives names but no speaking style, so this is where speaking styles come from.
- **Needs:** M2a, and M2b for the best result.
- **Done when:** one click after import produces proposals you can accept, and accepted ones reach the draft prompt.

### M2f QC rules

- **Adds:** `RESIDUAL_JAPANESE`, `JP_PUNCTUATION` (with the one-click ASCII fix), `BOX_OVERFLOW`, `GLOSSARY_CONSISTENCY` and `qc_ignored`.
- **Needs:** M1, and M2a for `GLOSSARY_CONSISTENCY`.
- **Done when:** each rule has a passing and a failing test, and its issues show in Needs you and All lines.

### M2g Auto-fix

- **Adds:** the `autofix` stage inside Run pipeline, `Alt+Q` on one line, the stage's runner in Settings, one attempt per line per job.
- **Needs:** M2f.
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

### M2h Translation memory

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

## Order

M2a, M2b, G1, M2c, M2d, M2e, M2f, M2g, M3a, M3b, M3c, M4b, M2h, M3d. H1 any time, and before G1 if it gets in the way.

**Dependencies:** M2a leads to M2b, M2e, M2f (glossary rule) and M3b. M2c leads to M2d. M2f leads to M2g. M3a leads to M3b and M3c. M3c leads to M4b.

## Assistant's calls (check these)

- The split itself: 14 parts, each sized for one spec and one plan.
- VNDB import moved from M3 to M2b, because the owner wants VNDB for character names and the draft needs them first.
- History and Spot-check (M2c, M2d) come before the extra LLM stages, because the v1 spec says auto-accepted lines must be auditable and the draft already auto-accepts.
- Translation memory and Prompt Studio last: they save cost and help tuning, and nothing else depends on them. If G1 shows the draft prompt needs tuning, pull M3d forward.
- H1 as its own part rather than folded into M4b.
