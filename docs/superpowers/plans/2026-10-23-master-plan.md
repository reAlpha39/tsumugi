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
| H1 | agy hardening: failure ladder (H1a) and Stop kills in-flight call (H1b). Field-checked on D.C.5 (2026-10-25). | `plans/2026-10-24-agy-hardening-h1a.md`, `plans/2026-10-25-agy-hardening-h1b.md` |
| M2b | History and diff: per-line history in inspector and Needs you, character card. Field-checked on D.C.5 (2026-10-25). | `specs/2026-10-25-history-and-diff-design.md`, `plans/2026-10-25-history-and-diff.md` |
| U1 | UI redesign (Paper Soft): tokens, dark theme, nav rail, Run and All lines, Settings sections, Needs you filters & editor, git-style History, Logs backend & Logs page. Field-checked on D.C.5 in both themes (2026-10-25). | `specs/2026-10-25-ui-redesign-design.md`, `plans/2026-10-25-ui-redesign-u1*.md` |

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

### G1 Gate: the first full D.C.5 draft (not a part; done 2026-10-24)

**Run.** A style guide (family-first names, honorifics kept, tone, ASCII punctuation, no manual line breaks) was set on `dc5`. Job 6 drafted all 30 files with `include_drafted`, so the 138 earlier test lines were re-drafted under it and the 24 hand-reviewed lines in `dc5_pro19601020a1` were left alone. It ran 84 minutes on `agy-gemini` at 2 parallel workers (698K tokens in, 859K out) and accepted 3,359 lines. 7 of its 132 chunks failed. Job 7 re-ran what was untranslated and did 90 more lines. Four chunks (107 lines) failed again in both jobs; retranslating them one line at a time did 106 of the 107. The one left, line #3399 (`dc5_pro19601021b`), failed alone with `Invalid reply`. Cause (reproduced on a local `agy`): Google's prompt filter. agy answers in about 3 s, 0 tokens, `status: SUCCESS`, with the text "The prompt could not be submitted. The prompt contains sensitive words that violate Google's Generative AI Prohibited Use policy". The runner reads that as an unparseable reply. It depends on context, not on the line: the line alone passes, its 26-line chunk passes with no history, and the block appears only when the prompt holds two or more character lines (any two) together with the 10 history lines, down to #3390 (a mild flirting joke). Dropping that history line, or using 8 lines of history, passes. Chunk #1538 failed the same way in the log (9 s, 0 tokens), but a rebuilt prompt for it was not blocked, so it is not reproduced. Other agy models (`low`, `high`) are blocked too. The two chunks that stalled to the timeout are a different failure, cause unknown. Mitigation applied 2026-10-24: a context note at the top of the style guide (the game is a fiction, a Japanese high-school visual novel, light-hearted banter, translate faithfully). With it the blocked chunk passed on a local agy and #3399 translated on the server; it is one test and the filter is opaque, so H1 still needs the retry-with-less-context item.

**Result.** All 3,580 lines translated: 3,556 accepted, 24 reviewed, none left for the owner. QC is clean on all of them. A sweep of every translation found no residual Japanese, no non-ASCII punctuation, no given-name-first name and no "Mr" or "Miss". Honorifics are kept (`-chan` 126, `-nee` 115, `-san` 92, `-kun` 65, `-sama` 38, `-senpai` 23, `-sensei` 15). Three scenes read well: natural dialogue, voices distinct, names family-first.

**What it found.**
- **Terms drift.** `秤事` appears as `Hyouji` 11 times and `Hakarigoto` 11 times. `あたしちゃん様` is left as `Atashi-chan-sama` 22 times: consistent but stiff. Both are glossary problems (M2d proposes entries, M2e checks them), not review problems.
- **Narration tense differs from scene to scene.** The style guide forbids switching inside a scene and says nothing across scenes. Decide one default when the guide is next edited.
- **40 lines are longer than 138 characters**, so they may overflow a three-line box (M2e `BOX_OVERFLOW`).
- **Failures were mostly the runner, not the lines.** 3 `status 'ERROR'` chunks passed on a re-run. 2 chunks stalled to the 600 s timeout in both jobs, and the lines in them translated alone in 17 to 106 s. Latency of successful replies: median 54 s, p99 166 s, max 214 s. `timeout_s` for `agy-gemini` was set to 300 on 2026-10-24.

**Decision.** Audit comes next. 3,556 lines were accepted with nobody looking, and the v1 spec says auto-accepted lines must be auditable (M2b, then M2c). Cost is not a problem on agy (the whole game in about 90 minutes), so M2g stays last. The draft quality is good enough that the Review stage (M3a) can wait; the visible defects are glossary ones. Do H1 first, with the three items added to it below, because failures cost about 25 minutes of waiting and a manual rescue.

### M2b History and diff (done, field-checked 2026-10-25)

- **Adds:** the per-line History timeline in the inspector (stage, author, time, action, note, diff) from `Revision` and `AiResponse`, and the character card in the inspector.
- **Needs:** M1; the card needs M2a.
- **Done when:** any accepted line shows who wrote it, which stage changed it, and why.
- **Built:** `GET /lines/{id}/history`; a 340px `LineInspector` pane on All lines (the Line column hides while it is open and a window under about 1320px scrolls the grid sideways); the same History list in Needs you, in place of the notes. The pane holds a frozen copy of the active line, so it survives a filter change. Spec: `specs/2026-10-25-history-and-diff-design.md`, plan: `plans/2026-10-25-history-and-diff.md`.
- **Field check (D.C.5, 2026-10-25):** every one of the 3,580 lines has history, newest first, and its newest text matches the grid. Checked in a browser: a G1-accepted line, a re-drafted line with a word diff, a hand-reviewed line, a narration line (no card), Alt+Up and Alt+Down, a filter change that drops the active line, close and re-open, and a 1100px window. Not exercised: an orphaned line (D.C.5 has none) and the Needs you History section (Needs you is empty); both are covered by tests only.
- **Left over:** a `cleared` entry shows only struck-through text, with no "Cleared" label.
- **Fixed after the check (2026-10-25):** the textbox preview in the 340px pane re-wrapped the game's 46-character rows, so a word could sit alone on a row and the caption disagreed with the rows. `MessageWindow` now keeps the rows as the game wrapped them and scrolls the box sideways when the container is narrower (checked on the live pane).

### U1 UI redesign (Paper Soft) (done, field-checked 2026-10-25)

The owner put this ahead of M2c on 2026-10-25. Spec: `specs/2026-10-25-ui-redesign-design.md`, visual reference: `specs/2026-10-25-ui-redesign-mock.html`. Seven plans in `plans/` (`2026-10-25-ui-redesign-u1*.md`), run in order:

- **U1a Tokens, theme and shell (done 2026-10-25):** rounded controls and cards, the dark set, the Light and Dark switch, the new nav rail with the run card, `Card`, `Pill` and `ScrollRegion`. Plan: `plans/2026-10-25-ui-redesign-u1a-tokens-theme-shell.md`.
- **U1b Run and All lines (done 2026-10-25):** the "Live log" heading, separate scrolls, Files with "x of y", pills with Approve, the 360px inspector, the longest-row caption. Built: Live log, separate scrolls (log and Files each scroll, This run fixed), Files "x of y" and "n of N done", the State pill, the 360px inspector, the longest-row caption, `MessageWindow size`, the sideways-scroll threshold of about 1372px, and the e2e checks. Plan: `plans/2026-10-25-ui-redesign-u1b-run-and-all-lines.md`.
- **U1c Settings (done, field-checked 2026-10-25):** grouped sub-navigation with one section per page, Characters as list and editor, runner cards, the unsaved-edits prompt. Built: eight routed sections, the data router and the unsaved-edits prompt, Characters list and editor, runner cards. Field-checked on D.C.5 2026-10-25. Plan: `plans/2026-10-25-ui-redesign-u1c-settings.md`.
- **U1d1 Needs you (done, field-checked 2026-10-25):** reason filter chips with counts (backend), the queue card, the detail card with the pinned Approve bar and separate scrolls, Ctrl+Enter and Alt+R. Built: reason chips and counts with the backend, `FilterChips`, the card layout with separate scrolls, the editor and Approve and next, Ctrl+Enter and Alt+R. Field-checked on D.C.5 2026-10-25: live endpoints and empty state verified; live queue is empty with 3,556 lines accepted so active queue triage was not exercised on real game data. Plan: `plans/2026-10-25-ui-redesign-u1d1-needs-you.md`.
- **U1d2 History, git style (done, field-checked 2026-10-25):** git-style History (history entries get an `id`), in the inspector and in Needs you. Built: graph and Current tag, row diff with word highlights, open and closed with kept choices, the entry `id`. Field-checked on D.C.5 2026-10-25: inspector pane verified in Light and Dark themes (commit dot, Current pill, row diff block with + gutter, author, note, open/collapse toggle); multiple revisions, clears, and Needs you History were not exercised on real data because D.C.5 lines currently have single-entry draft revisions and an empty Needs you queue. Plan: `plans/2026-10-25-ui-redesign-u1d2-history-git-style.md`.
- **U1e1 Logs backend (done, field-checked 2026-10-25):** a retention rule that keeps every run's decision and failure events, `chunk_index` on chunk events, the run figures saved to the job summary, `GET /jobs`. Built: the retention rule, `chunk_index` on every chunk event, `figures` and `trimmed` in `Job.summary`, `runner` on `job_out`, `GET /jobs`. Field-checked on D.C.5 2026-10-25: live endpoints verified via Chrome DevTools MCP (13 pipeline runs listed, Job 6 first full draft with 7 failed chunks and null figures fallback, Job 14 with runner metadata and live token figures, parameter validation and pagination). Plan: `plans/2026-10-25-ui-redesign-u1e1-logs-backend.md`.
- **U1e2 Logs page (done 2026-10-25):** the Logs page, its route and the nav item. Built: the Logs page (`/p/:slug/logs`), its route, the nav item with `Clock` icon, status filter chips with counts, the Failures view linking retries to chunk errors, historical run fallback ("Details of this run are no longer kept"), Refresh, Copy log (with LAN HTTP fallback), independent scroll regions. Field-checked on D.C.5 2026-10-25 via Chrome DevTools MCP. Plan: `plans/2026-10-25-ui-redesign-u1e2-logs-page.md`.

U1 as a whole is done and field-checked on D.C.5 in both themes.

- **Needs:** M2b.
- **Done when:** the spec's section 7 holds on D.C.5 in both themes. The owner checks after U1a (both themes) and after U1e2 (everything).

### M2c Spot-check (done, field-checked 2026-10-26)

- **Adds:** the Spot-check screen: 50 random accepted lines with the textbox preview and history, "Looks good" (approves) and "Send back" (back to `drafted` with a flag).
- **Needs:** M2b.
- **Done when:** you can audit a sample of what a run accepted, which the v1 spec lists as a requirement for auto-acceptance.
- **Built:** sample and verdict persistence (`SpotCheckSample`, `SpotCheckItem`), `spot_check.py` rules and `/api/projects/{slug}/spot-check` API, `Sent back` reason group in Needs you, `SpotCheckPage` with filter chips (`To check`, `Looks good`, `Sent back`), keyboard shortcuts (`G`, `S`, `J`, `K`), `Next sample` button and finished banner, and NavRail navigation item. Spec: `specs/2026-10-26-spot-check-design.md`, plan: `plans/2026-10-26-m2c-spot-check.md`.
- **Field check (D.C.5, 2026-10-26, dark and light):** the nav item and the empty state (opening draws nothing), a draw of 50 that survives a reload, G and S with J and K, a reason on Send back, the History entry (`spot-check`, author `human`, `approved` or `sent_back`) and a flag carrying the reason, the tally and the three chips, the sent-back line in Needs you under its `Sent back` chip with its reason in "Why it's here", Next sample (a new sample that holds none of the judged lines), and a 404 "line is not in the sample" for a verdict on a line outside the sample. Three lines were judged after reading their context: #30 and #460 approved, #1478 sent back for `秤事` rendered Hyouji. Not exercised: a verdict change in both directions (it needs a verdict the owner does not mean), the finished banner (needs all 50 judged), a line dropping out of its sample, a Send back with no reason, an empty pool. Tests cover those.
- **Left over:** the `Sent back` pill is crimson on Spot-check and ochre in Needs you; a Spot-check `Sent back` entry in History shows the hollow green dot, which reads as positive.

### M2d Prepare and Setup (split in two 2026-10-26; M2d1 and M2d2 done and field-checked)

- **Adds:** the `prepare` job (candidates found by code, proposals by an LLM, VNDB data used when present), the `Proposal` table and the Setup screen (Glossary, Characters, Style guide) with Accept, Edit, Reject and Accept all. VNDB gives names but no speaking style, so this is where speaking styles come from.
- **Needs:** M2a.
- **Done when:** one click after import produces proposals you can accept, and accepted ones reach the draft prompt.
- **Spec:** `specs/2026-10-26-prepare-and-setup-design.md`. The glossary prompt was spiked on D.C.5 (a throwaway script, local agy): 266 candidates, both `秤事` and `あたしちゃん様` found in the top 30, 22 of 180 answered proposed and the rest declined as ordinary words, one batch of 20 returned empty and recovered when halved. Section 1.4 of the spec has the numbers.
- **M2d1, glossary end to end (done, field-checked 2026-10-26):** the job, glossary candidates, `Reply.extra`, prepare's batch ladder, the `Proposal` table, Accept, Reject, Restore and Accept all for glossary rows, code evidence, the Setup screen with the Glossary tab and its nav item. Done when one click on D.C.5 proposes entries that include `秤事` and `あたしちゃん様`, accepting `秤事` writes a glossary entry, and re-translating line #1478 puts it in the draft prompt.
- **M2d1 field check (D.C.5, 2026-10-26, dark and light):** two full runs (267 then 213 candidates, 200 asked each, 20 batches), a Stop at batch 6 that ended `cancelled` within 3 s and kept the finished batches, a re-run that skipped the 54 decided terms and deleted only pending rows, edit-then-accept, Accept and Reject by key, Restore, Reject remaining, Accept all with a conflicting entry ("1 accepted, 1 skipped"), a refused Accept with its message, and a re-translation of line #1478 that used the accepted `Hakarigoto`. It found and led to fixes for: batches running one at a time (15 to 40 minutes; now concurrent), the agent's note contradicting an edited English (now dropped), a keypress that once acted on a row other than the one shown (not reproduced; actions now carry the shown row's id), editable fields on settled rows (now read-only), and list order (now most frequent first). The concurrent batches were verified on D.C.5 afterwards (all four batches of a 38-candidate re-run in flight at once, 4 min 25 s against 9 min 27 s sequential; then "Ask declined terms again" ran 20 batches in 5 min 55 s, about 3.3 times faster than one at a time, no failures, and brought back 7 of the 10 lost proposals), and that run showed a re-run re-asking pending proposals lost ten of them as declined, so a re-run now keeps pending rows and "Ask declined terms again" is explicit. Not field-checked: a failed or blocked batch. Plan: `plans/2026-10-26-m2d1-prepare-glossary.md`.
- **M2d2, Characters and Style guide (done, field-checked 2026-10-26):** the speaking style and style guide requests, their Accept rules, the two other tabs and the Run screen note. Plan: `plans/2026-10-26-m2d2-prepare-characters-style-guide.md`. Built by agy from the plan, then reviewed by two sonnet reviewers (backend, frontend) and fixed by two sonnet agents; agy's "Departures: None" was wrong (per-kind functions inlined, the test helper's `setup` called on every run). Calls beyond the spec: 5 speakers per batch and at most 40 per run, a speaking style of at most 300 characters (the draft prompt cuts there; a longer reply is dropped, not cut), a style guide asked on every run unless one is pending (never remembered as declined; a text equal to the current guide or a rejected one stores nothing), a proposed guide of at most 8,000 characters (a longer current guide is not asked), Accept all = glossary and characters.
- **M2d2 field check (D.C.5, 2026-10-26, dark and light):** one Run prepare again = 9 batches (5 glossary of 45 undecided terms, 3 speaker, 1 style guide), 0 failures or retries, 146k tokens in and 36k out, 43 s average per call; 2 new glossary proposals, 11 speaker styles (all under 300 characters, grounded in the samples; `？？？` declined), no style guide change (asked twice; the real guide already covers tense and speaking styles). Accepted 可子 with one edit through the UI (`personality_prompt` set, `user_edited_fields == ["personality_prompt"]`, only the Characters badge moved, selection advanced); a second run asked only the style batch (the re-run rule holds); a blanked guide gave a full-draft proposal that showed side by side and was refused with "the style guide changed since this was proposed" once the real guide was back (restored exactly, checksum-verified), then Reject, Restore, Reject; a Stop on a style batch ended `cancelled` in 3 s with nothing written; the Run note read "Setup not reviewed yet: 46 proposals waiting" with its link. Not exercised: Accept all on real data, a successful style guide Accept, "Ask declined terms again" for speakers, a label with no character (none on D.C.5), Stop keeping finished batches in a mixed run, the note at zero, and `Speaks like:` in a real prompt (events hold counts only; unit-tested). Follow-ups: pick samples that are not near-empty lines (changes every prompt, re-check on D.C.5), maybe fold "nothing to add" for the style guide into a cheaper check.

### M2e QC rules

- **Adds:** `RESIDUAL_JAPANESE`, `JP_PUNCTUATION` (with the one-click ASCII fix), `BOX_OVERFLOW`, `GLOSSARY_CONSISTENCY` and `qc_ignored`.
- **Needs:** M1, and M2a for `GLOSSARY_CONSISTENCY`.
- **Done when:** each rule has a passing and a failing test, and its issues show in Needs you and All lines.
- **Status:** done, field-checked on D.C.5 2026-10-27, both themes. Spec `specs/2026-10-26-qc-rules-design.md`, plan `plans/2026-10-26-m2e-qc-rules.md`. Built by agy from the plan (Tasks 1 to 7), then reviewed by two sonnet reviewers (backend, frontend) and fixed by two sonnet agents. agy's departures list was incomplete: the reviewers found more (all harmless) and real bugs it had not named. Fixed after review: Fix punctuation wrote a bare `[` for `［`, a glossary save skipped lines whose source holds ruby text, Fix and Dismiss restored an old status and could leave an `accepted` line with an issue, a glossary Dismiss without its key hid the whole rule, Fix and Dismiss read the glossary before taking the line lock, the Re-check QC button stayed disabled after a run ended, the rail badge stayed stale after a Dismiss in All lines, shortcuts fired during a QC action, and the Re-check result text was wrong ("none sent back", "1 lines"). Seven weak tests were made real. Calls beyond the spec: `by_reason` counts reason groups, `［` maps to `[[`, Fix and Dismiss leave the status to `apply_qc`, the Needs you page re-reads the project every 5 seconds while a run is active.
- **M2e field check (D.C.5, 2026-10-27):** the server ran the new build (`last_qc_recheck` present, preview route live). The preview read 3,580 lines and would send back 94: 60 Too long for box, 39 Glossary, 5 lines on both; no Japanese left and no non-ASCII punctuation (as the G1 sweep said). Box: 58 lines wrap to 4 rows and 2 to 5 at 46 x 3 (G1 guessed about 40 from the 138-character rule). Glossary, by term: `秤事` 25 of 37 lines lack `Hakarigoto` (the draft says Hyouji, Hyoji, Hakari-goto or Weighing), `兄さん` 10 of 48 say "my brother", `桐子` 4 of 21 say "Kiriko-nee" while the entry says `Touko`. The preview wrote nothing and Cancel changed nothing. Send back 94 lines through the UI: accepted 3,553 to 3,459, Needs you 1 to 95, the note "QC sent 94 lines back, just now, after Re-check QC: Too long for box 60, Glossary 39" (still there after a reload), the four reason chips with counts, Dismiss in the Needs you detail and the QC section of the All lines inspector, in both themes; the 10-sample preview scrolls inside its card and the panes below stay usable at 1280 x 720. The automatic triggers: a box-size change 46 to 50 re-checked all lines in 329 ms (overflow 60 to 23, no status change, no new record because no line moved) and back to 46 left every line as it was; a throwaway glossary entry on a term found only in already sent-back lines gave that one line a Glossary issue, changed no status, and its delete restored every line (the entry was deleted, the glossary holds its 3 entries). Not exercised on real data: Fix punctuation (D.C.5 has no full-width punctuation), Dismiss, a glossary save or Accept that sends an accepted line back, a parser-settings save, a re-import, the 409 during a run (tests cover all of them). Follow-ups for the owner: the 94 lines sit in Needs you until fixed, dismissed or approved (M2f is meant to repair them); `桐子 → Touko` against "Kiriko-nee" and ten "my brother" lines are the owner's call.

### M2f Auto-fix

- **Adds:** the `autofix` stage inside Run pipeline, `Alt+Q` on one line, the stage's runner in Settings, one attempt per line per job.
- **Needs:** M2e.
- **Done when:** a run repairs QC errors and warnings and the Activity log shows what it repaired.
- **Status:** done, field-checked on D.C.5 2026-10-27 (dark and light for the Run screen), merged and pushed to `main` as `8698d63`. Spec `specs/2026-10-27-auto-fix-design.md`, plan `plans/2026-10-27-m2f-auto-fix.md`. Built by agy from the plan (Tasks 1 to 7), then reviewed by two sonnet reviewers (backend, frontend), fixed by two sonnet agents, and re-reviewed by two more; agy's departures list was wrong again (it named three existing tests that do not exist). Fixed after review: a race that could seed two active `autofix` templates (the seed is now one atomic insert, read-only when a template exists), a blocked-prompt ladder that resent the identical prompt, `Alt+Q` repeats and double calls, a spurious `kept` row for a line that became clean mid-run, duplicate tag messages counted once, and the info events carrying the wrong stage. Calls beyond the spec: the strict-subset guard compares issue multisets (a tag issue by its message), the route answers `{line, outcome, note}`, chunk numbers continue across the stage, counters count distinct lines, an autofix halt still accepts, the All lines grid gets `Alt+Q` only (no button).
- **M2f field check (D.C.5, 2026-10-27):** three trial lines through `POST /lines/{id}/autofix` (#109 overflow, #1060 glossary, #1300 both) came back fixed and clean (`drafted` until a run accepts them). Run #23 selected 91 lines, repaired 89 (all clean), kept 1 (#2131, still over the box) and failed 1 (#2839, agy returned an empty response): about 35 minutes, 10 retries, 285k tokens in and 481k out, 151 s average reply, `gemini-3.8-flash-medium`. Two chunks stalled on empty agy responses and one hit "blocked by con..." for #3362, #3366 and #3377; the split ladder rescued all but #2839. Acceptance took 92 lines (89 and the 3 trial lines). Run #24 asked only the two leftovers, repaired both (#2131 shortened by rewording; #2839 as "Prez" and "*Pant*"), accepted both, in 4 min 12 s. Needs you went from 95 to 1 (#1478). The 12 biggest cuts shorten a line by 15 to 25 percent and keep names, honorifics and the glossary; two drift a little (#3366 lost "trying to", #1325 lost "you two"), and #2839 invented a nickname, which QC cannot see. The Run screen showed the Auto-fix label, the strike and green diffs, the note, the Files list with the lines the draft did not select, and the counters (90 processed), in both themes; Settings showed the Auto-fix row with "Same as draft". Not exercised: `Alt+Q` and the Needs you button on a real line, Pause or Stop during the stage, a `kept` note in History in the UI, the Logs page for a run with the stage. Follow-ups: the Run header says "Running, draft stage" and the strip says "Draft n of m" while the stage is Auto-fix (cosmetic); the retry label for ladder step 1 says "4 lines of history" though autofix sends 1; try `agy-gemini-low` for the stage (output tokens were heavy).

### M3a Review stage

- **Adds:** the `review` stage (keep, rewrite or flag, each with a note), its prompt and reply parser, its runner in Settings, its place in Run pipeline, and flags in the UI (flag icon, note icon, reason chips).
- **Needs:** M1; better after M2a.
- **Carries over from M2f (owner: fold it into M3a, 2026-10-27):** the Run header and the pipeline strip name the current stage for every stage. Today they say "Running, draft stage" and "Draft n of m" while Auto-fix runs, because `Job.stage` stays `draft` (`summary["autofix"]` marks the stage). Design the strip once for draft, review, fluency, QC, auto-fix and escalate rather than patching one stage in.
- **Done when:** a rewrite shows in Decisions with its note and diff, and a flag lands in Needs you with its note.
- **Status:** split in two. Spec `specs/2026-10-27-review-stage-design.md`. **M3a1 (backend and the Settings Review row) is done and merged** (plan `plans/2026-10-27-m3a1-review-stage-backend.md`, 9 tasks, built by agy, reviewed and fixed by sonnet; not yet field-checked on D.C.5, because the field check reads the whole feature). A project with no review runner behaves as before. **M3a2 is done, merged and field-checked on D.C.5 (2026-10-27)** (plan `plans/2026-10-27-m3a2-review-stage-run-screen.md`, Tasks 1 to 7 built by agy, reviewed and fixed by sonnet): the strip, header and nav card name every stage (`summary["stage"]`, `job_out["stages"]`, `run_strip.py`), a review or auto-fix note shows once, "Edited" labels status `reviewed`, a Run checkbox sends `review_accepted`, the inspector lists flags (the grid already had flag and note icons). **M3a is done.** Field check (Task 8, by API because the Run screen has no scope control): job 26 on file 29 with `review_accepted` kept 84, rewrote 2 (#3366, #3378), flagged 0 in 4 minutes (75.7k tokens in, 25.4k out); review caught #3366 (the rewrite then broke `Too long for box`, auto-fix kept it, it sits in Needs you); #2839 was kept in the earlier run and #1325 (file 9) was not run. Strip, header, nav card, checkbox, Edited label, Flags block and single notes all read right in both themes. Not exercised on real data: a Review flag, `Review failed`, the second review pass, Stop during review, ticking the checkbox. Next part: M3b Fluency. Calls beyond the v1 spec: review is an accuracy audit only (fluency stays M3b); no fallback to the draft runner; order draft, review, auto-fix, a second review pass over the lines auto-fix repaired, acceptance; a run with a review runner never accepts an unreviewed line; a line whose review keeps failing shows in Needs you as `Review failed` and is retried by the next run; a Re-translate clears review flags and keeps Spot-check ones; API options `review_accepted` and `review_again`.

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

### H1 agy hardening (done, field-checked 2026-10-25)

Split into H1a and H1b:
- **H1a (done, field-checked 2026-10-25):** failure ladder (retry then split a failed chunk, blocked prompts retried with less context, missing-id logged as retry, run-wide streak limits, prompt length in log, long failure detail shown in Verbose log).
- **H1b (done, field-checked 2026-10-25):** Stop kills the in-flight call, process tracking for exit handler, re-translate 409 test.

- **Adds:** the prompt length of each chunk in the Run log; a Stop that also ends the in-flight agy chunk, or a new run refused while one is still finishing; the retranslate button showing the server's 409 text; a process that fails to die staying tracked for the exit handler.
- **Added after G1 (2026-10-24):**
  - a chunk that fails is retried once, then split into smaller pieces and finally single lines, before its lines are given up on (G1: 106 of 107 lines that failed as chunks went through alone). Today a `RunnerError` fails the whole chunk on the first call, with no retry;
  - agy's "The prompt could not be submitted" answer recognised as a blocked prompt, not an invalid reply: logged with its text, never retried unchanged, and retried with less context (fewer history lines, then no characters block, then the line alone) before the lines are given up on. The raw text of any other unparseable reply, and agy's full text on a `status 'ERROR'`, kept (cut to a sensible size) in the failed event. Today the log cuts it to 300 characters or drops it;
  - the missing-id retry shown in the log as a `retry` event, so the run's retry count is not 0 when one happened.
- **Needs:** M4a.
- **Done when:** each of the seven is fixed with a test.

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

(M2a, G1, H1, M2b, U1 M2c, M2d1, M2d2, M2e and M2f are done and field-checked.) M3a, M3b, M3c, M4b, M2g, M3d. R1 any time, and before M3a (the first stage that needs an API runner). H1 moved ahead of M2b after G1.

**Dependencies:** M2a leads to M2d, M2e (glossary rule), M3b and the character card in M2b. M2b leads to M2c. M2e leads to M2f. M3a leads to M3b and M3c. M3c leads to M4b.

## Assistant's calls (check these)

- The split itself: 13 parts, each sized for one spec and one plan.
- The VNDB import was its own part (M2b) in the first cut. On 2026-10-23 the owner merged it into M2a, so characters can be added automatically and by hand together. The parts after it moved down one letter.
- History and Spot-check (M2b, M2c) come before the extra LLM stages, because the v1 spec says auto-accepted lines must be auditable and the draft already auto-accepts.
- Translation memory and Prompt Studio last: they save cost and help tuning, and nothing else depends on them. If G1 shows the draft prompt needs tuning, pull M3d forward.
- H1 as its own part rather than folded into M4b.
- After G1 (2026-10-24): H1 first, then M2b and M2c. H1 goes first because the full run lost about 25 minutes to stalled and failed chunks and needed a manual rescue, and the same code runs every later stage. M2d moves up in value because the drift found in G1 (`秤事`, `あたしちゃん様`) is a glossary problem. The owner may reorder.
