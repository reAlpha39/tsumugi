# Scene pass pilot: protocol (2026-12-03)

This is an experiment only, on copies, with no product change. It is frozen before any model call. Scripts and records are in `.superpowers/scene-pass/` (git-ignored).

## Question

Does one scene-level polish call per 30-line scene, run after the live pipeline, make whole scenes read better to the owner, without material meaning errors?
- **Why:** in whole-scene reads, the owner prefers the official English 13 of 15 (`docs/2026-12-03-scene-read-results.md`), for its word choice and idiom, "we" against "I" chosen from the scene, and connectives.
- **What our pipeline lacks:** after Draft, no stage sees the whole scene with editing in mind. Fluency works on 5 lines at a time.
- **The research agent ranked this first** (follow-up 11). In the two example scenes it found repeats across lines and across Fluency calls, "I" where the official text has "we", and replies that don't react to the line before.

## Material

- **Control:** the length-budget pilot's control output: today's live pipeline on 28 DRACU-RIOT! windows, 840 lines, all accepted.
  - It is pipeline job 7 on a copy. The database is `length-budget/db/control-final`, copied with the backup API, sha256 `5544e19b…`.
  - No new control run is needed.
- **Candidate:** that copy, plus the scene pass, plus one check job.
- **Owner familiarity:**
  - The owner read windows 3, 4, 7, 11 and 22 whole (control against official), so they are left out of the read.
  - The owner has seen up to 3 control lines from other windows.

## The scene pass

- **The call:** one per window, to the project's Fluency runner (`gemini-4-hydrogen-medium`).
  - **Built by:** the product's `build_fluency_request` over the window's 30 lines: Japanese, current English, 15 lines of context on each side, glossary, characters and style guide.
  - **Templates:** the scene templates (`win/scene-system.txt`, `win/scene-user.txt`).
  - **What it may edit:** every accepted line of the window. It returns only the lines it rewrites.
- **What the brief asks:** edit only lines that read worse as part of the scene, for four things:
  1. who is acting ("I", "we", "you" or a name, from who is present);
  2. repetition across lines and speakers;
  3. lines that answer each other, with connectives only where the Japanese supports them;
  4. each speaker's register.
- **What it forbids:** adding information, dropping a point, explaining jokes, or changing names, honorifics or glossary terms. "Most lines should stay as they are."
- **Saving:** each rewrite goes through the product's `apply_fluency` (cultural guard, glossary guard, QC strict subset). A rewritten line becomes `drafted`.
- **Check job:** one pipeline job with the live runners, with every other non-accepted line locked, as in the length-budget pilot. It runs re-review against control's English and the Japanese, restoring on any change in meaning, then QC, Auto-fix and Escalate.
- **Self-check first, on window 1 only, on a separate copy:**
  - the reply parses;
  - at least one line is rewritten;
  - re-review shows control's English as the earlier English;
  - no line outside the window changes.
  - If any check fails, the pilot stops.
- **Where:** a hidden one-off task on the owner's Windows box, under `%TEMP%\tsumugi-scene`, deleted afterwards. The OpenRouter budget is recorded before the run, and the live dracuriot hash is checked before and after.

## Gates, in order

1. **Mechanism:**
   - After the check job, at least 60 of the 840 lines differ from control.
   - Re-review restores at most half of the scene pass's rewrites. The research agent warned that re-review may undo "I"-to-"we" edits.
   - Otherwise stop, with no meaning gate and no read.
2. **Meaning (material only, the owner's rule):**
   - **Items:** every differing line, with 5 lines of Japanese and English context on each side, and the two versions as X and Y in a seeded order (seed 20261216).
   - **Assessors:** two Codex `gpt-6-luna` assessors (reasoning high), with the items in opposite orders.
     - **Brief:** first list the Japanese line's points (who, to whom, object, reason, condition, time, place, quantity, quoted content), then label each version ok, minor or material.
     - **"I", "we" or "you"** counts as material only when it gives an action to the wrong person.
   - **Confirmed material:** both assessors say material. When only one does, a third session decides, shown both reasons.
   - **Sessions:** fresh empty folder, `-s read-only`, `--ephemeral`, `--ignore-user-config`. A session that runs a command is void and runs again. An unparseable reply gets one retry.
   - **Pass:** no confirmed material error on the candidate version of a line whose control version has none.
3. **Owner's read (sequential, the owner's rule; half-scene format chosen by the owner on 2026-12-03):**
   - **Scenes:** windows in draw order, leaving out the 5 read whole and any window with no differing line. Each scene is the window's 15-line half with more differing lines (the first half on a tie), shown whole as Version A and Version B.
     - Same speaker labels on both sides (the official name box, as in the scene read) and the same normaliser.
   - **Packet 1:** the first 12 scenes. The candidate is on side A in 6 (seed 20261216, sealed).
   - **Packet 2:**
     - **Scenes:** the remaining eligible windows' halves. If that gives fewer than 12, the other half of packet-1 windows (in draw order, only halves with a differing line) fills it to 12.
     - **Seal:** side A in half of them (seed 20261217).
   - **Answer per scene:** `A, B or same | slight or clear | optional reason`. A "same" is not a candidate win.
   - **Rule:** 10 or more candidate wins of 12 holds, 6 or fewer stops, and 7–9 goes to packet 2. Packets 1 and 2 together need 17 of 24 to hold.

## Result use

A hold means: propose a product scene stage, with a scene-aware check, for the owner to decide. It is not a product change by itself.
