# Spot-check (M2c)

**Design Specification**
**Date:** 2026-10-26
**Status:** Built, field-checked on D.C.5 2026-10-26
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`: the Spot-check screen in section 7, the sample size in section 10). Everything not mentioned here stays as the v1 spec says. The part's place in the plan is M2c in `docs/superpowers/plans/2026-10-23-master-plan.md`. It reuses the Needs you list, filter chips, context grid, message window and History built in the UI redesign (U1) and M2b.

---

## 1. Intent

A draft run auto-accepts every line whose QC is clean and that has no flag. On D.C.5 that was 3,556 lines nobody looked at. M2b made each of them auditable one at a time. M2c lets the owner audit a sample of them in one sitting, and gives the owner a way to say "this one is wrong" that puts the line back where it will be dealt with. The owner's job in the agent-centric flow includes "spot-check a sample of accepted lines"; this part is that job.

### 1.1 Goals

1. The owner can take a random sample of 50 accepted lines and judge each one with one keypress: Looks good or Send back.
2. Every verdict is recorded in the line's history, so the audit itself is auditable.
3. A sent-back line cannot disappear: it lands in Needs you with the owner's reason attached.
4. The owner sees a running tally (to check, looks good, sent back) so a sitting has a visible end.

### 1.2 Non-goals

- A quality score, a pass threshold, or any verdict on the run as a whole. The tally is a count and nothing else.
- Weighting or stratifying the sample by speaker, file or scene. Plain random.
- Auto-fix, or any agent acting on the owner's reason. The reason is stored and shown; nothing reads it yet (M2f and M3c may).
- Re-translating from the Spot-check screen. A sent-back line is re-translated, edited or approved in Needs you, which already does that.
- Editing a translation on the Spot-check screen. It is read-only except for the two verdicts and the reason.

### 1.3 Anti-goals

- Per-line approval becoming the main path. Spot-check is a sample, not a queue the owner must clear; leaving a sample half done is fine.
- A screen that looks like a second, different Needs you. It must be the same components with different actions.

## 2. What it does

### 2.1 The sample

- The sample is 50 lines chosen at random from lines whose status is `accepted` (orphaned lines are never `accepted`). If fewer than 50 exist, the sample is all of them.
- A line the owner has judged stops being `accepted` (Looks good makes it `approved`, Send back makes it `drafted`), so it cannot be drawn again. No separate "already checked" marker is needed for that.
- The sample persists. Reloading the page, restarting the server, or opening the screen on another device shows the same sample with the same verdicts. It stays until every line in it has a verdict or the owner asks for a new one ("Next sample"). The owner may ask for a new sample at any time; lines left unjudged in the old one go back into the pool.
- Opening the screen never draws a sample. With no sample, it shows a "Start a sample" button, and the draw is an explicit action. When every line in the sample has a verdict, the screen shows a finished state with the tally and a "Next sample" button. This gives a sitting a visible end.
- The tally covers the current sample only and starts again at zero with a new one. Verdicts of earlier samples stay in the lines' history but are not counted anywhere.
- If something other than a verdict changes a line in the sample (a run re-drafted it, the owner edited, approved or re-translated it in All lines or Needs you, including a line the owner sent back and then resolved in Needs you), the line drops out of the sample. It is no longer to check or judged, and the tally stops counting it.
- With no accepted lines, the screen says there is nothing to spot-check yet.

### 2.2 Verdicts

Both verdicts write a history entry: stage `spot-check`, author the owner, action approved or sent back, the reason as the note. The entry has no revision (it is a response-only entry; M2b's history already supports those). This also means a Looks good shows up in History, which M2b's non-goals noted `approve` never did.

- **Looks good**: the line becomes `approved`, like the existing Approve. The runner-never-overwrites-reviewed rule therefore protects it from later runs unless the owner asks for overwrite.
- **Send back**: the line becomes `drafted` and gets a flag whose note is the owner's reason, or a fixed note if none was given. A `drafted` line with a flag is, by the existing rules, a Needs you line, and `accept_clean` will not accept it again, so it stays there until the owner approves, edits or discards it. Needs you gets a new reason group, "Sent back", so these lines can be filtered and counted on their own. A sent-back line counts under "Sent back" and under All, and not under "Flag". Nothing in the backend writes `Line.flags` today and `_reasons` labels every flag "Flag", so the flag carries a marker that `_reasons` reads to give it the "Sent back" label; the label also needs its entries in `needs_reasons.py` and in the frontend's `reasons.ts` tone map. The line keeps its translation (it is not discarded) and still exports as `drafted` meanwhile.
- A verdict can be changed while the line is still in the sample. Looks good on a sent-back line approves it and clears the flag; Send back on a line judged good makes it `drafted` with the flag again. The latest verdict wins, every change writes its own history entry, and the tally counts each line once, by its latest verdict. The Looks good and Sent back chips list judged lines, and G and S work on them. This closes the one hole in the sampling: a wrong Looks good would otherwise leave a bad line `approved`, out of every queue and safe from runs.
- The reason is optional. It is one line of text.
- After a verdict the screen moves to the next line still to check.

### 2.3 The screen

Layout A from the mockup session, 2026-10-26: the Needs you arrangement.

- Left: the queue of the 50 lines in file and ordinal order, each with a status dot (none, good, sent back), the line number and the start of the translation. Filter chips on top: To check, Looks good, Sent back, each with a count. Default filter is To check.
- Right: the selected line's detail: header with line id and speaker, context lines around it, the message window preview, the line's History (latest first, the same component as in Needs you), the optional reason field, and the two buttons.
- Keys: G Looks good, S Send back, J and K move through the queue. Letters do nothing while typing in the reason field (the same guard Needs you uses for J and K).
- A "Spot-check" item in the navigation rail, between Needs you and All lines. It shows no count.
- Light and dark theme, with the Paper Soft rules (flat cards, 10px radius, no shadow, no all-caps labels, IBM Plex Sans, monospace only in the message window and revision ids).

## 3. Constraints

- A runner must never overwrite a line a human reviewed or approved. Looks good makes a line `approved`, so this holds by the existing rule. Send back deliberately lets the line leave `accepted`; it does not make it overwrite-safe or overwrite-eligible beyond what `drafted` already is.
- Tests first. Each new branch gets a passing and a failing test: sample size under and over 50, a line leaving `accepted` mid-sample, a verdict on a line that already changed state (409), a verdict changed in both directions and its effect on flags, history and tally, an empty pool, a finished sample, and the Needs you counts including the new group.
- The Needs you reason groups come from the labels in `needs_reasons.reason_group`; a new "Sent back" label needs a line there or it counts only under All.
- A verdict endpoint accepts a line only while it is in the current sample and in the state its last verdict left it in: `accepted` before any verdict, `approved` after Looks good, `drafted` with the sent-back flag after Send back. Any other line is refused with 409, the same way `approve` refuses an orphan.
- The access token and API keys are never stored. No new subprocess.

## 4. Left to the builder

- Where the sample lives (a table, a column, or a small settings row) and the endpoint shapes, as long as 2.1 holds. The per-line verdict must be rewritable, because verdicts can change; a sample table that records it also keeps the tally stable.
- Whether the backend or the frontend does the random draw.
- How the screen reuses `NeedsList`, `NeedsDetail`, `FilterChips`, `ContextGrid`, `LineHistory` and `MessageWindow`: extract shared parts or compose them, whichever leaves the Needs you tests green and the diff small.
- Keyboard focus handling after a verdict.

## 5. Calls I made that the owner has not seen (check these)

1. Send back lands in Needs you under a new "Sent back" group. I first described it as "the next draft run re-translates it". That was wrong: `select_lines` only picks `untranslated` lines unless `include_drafted` is set, and `include_drafted` also re-translates every accepted line. Using the existing flag rule needs no run and no change to the runner.
2. The reason is optional and one line.
3. Keys G, S, J, K.
4. Plain random sampling, no stratification.
5. No count on the navigation item.
6. A sample persists until finished or replaced, rather than being drawn fresh on every visit.
7. A sample is drawn only by an explicit "Start a sample" or "Next sample", never by opening the page.
8. The tally is per sample.
9. A sent-back line counts only under "Sent back" in Needs you, not also under "Flag".

## 6. Done when

On D.C.5, the owner opens Spot-check, judges a sample of accepted lines, and sees: Looks good lines in All lines as `approved` with a spot-check entry in History; Send back lines in Needs you under "Sent back" with the reason shown; the tally matching; and a reload showing the same sample. Backend and frontend suites pass, and the Needs you tests are unchanged in what they assert.
