# Neon scene localization pilot: protocol (2026-12-03)

This is an experiment only, on copies, with no product change. It is frozen before any model call. Scripts and records are in `.superpowers/neon-scene/` (git-ignored).

**The owner decided (2026-12-03):** run this as the last readability pilot. If it fails, readability research stops. Gate 2 allows at most one more confirmed material error than control.

## Question

Does one full-scene localization call per 30-line scene on `gemini-4-neon-medium`, with a scene-level meaning check, make whole scenes read better to the owner than today's live pipeline, without adding material meaning errors?
- **Why:**
  - The scene pass (`docs/2026-12-03-scene-pass-results.md`) edited under 2 lines per scene, mostly synonym swaps.
  - The research agent's follow-up 12 diagnosis: the brief let the model return only the lines it changed, which favoured leaving lines alone, and hydrogen was editing its own English.
  - Its rank 1 is a stronger model writing every line of the scene, with our English as a meaning reference only.
- **Simplification:** the research design replaces the 5-line Fluency. This pilot runs on top of today's final output instead (the same control as the scene pass), so our English here is post-Fluency. No new control run is needed.

## Material

- **Control:** the length-budget pilot's control output, today's live pipeline on 28 DRACU-RIOT! windows, 840 lines, all accepted.
  - The database is `length-budget/db/control-final`, sha256 `5544e19b…`.
  - Its meaning audit found 1 natural material error (#3888).
- **Candidate:** that copy, plus the scene stage, plus one check job.
- **Owner familiarity:** windows 3, 4, 7, 11 and 22 were read whole, so they are left out of the read. The owner has seen up to 3 control lines from some other windows.

## The scene stage, per window

1. **Localize:** one call to `gemini-4-neon-medium` (agy, reasoning medium; timeout 600 s in memory, against the live 300 s).
   - **Built by:** the product's `build_fluency_request` over the window's 30 lines: Japanese, current English, 15 lines of context on each side, style guide, characters and glossary.
   - **Templates:** `win/loc-system.txt` and `win/loc-user.txt`.
     - The brief: write natural, actable English for every line as an official localization would, with the draft English as a meaning reference only. Work out who is present, group "we" against solo "I", and each speaker's voice. Make replies react to the line before. Remove calques, padding and repeated stock phrases.
     - It keeps strict meaning, names, honorifics and glossary terms, and the owner's culture, engine-code and ruby rules word for word.
   - **The reply:** every line as `{"action": "rewrite", "text": ...}`.
   - **Retry:** if fewer than 24 of the 30 lines come back, the call is made once more, and the reply with more lines is used. Lines still missing stay as control and are recorded.
   - **Saving:** each line goes through the product's `apply_fluency` (cultural guard, glossary guard, QC strict subset). A changed line becomes `drafted`.
2. **Audit:** one more `gemini-4-neon-medium` call per window.
   - **Templates:** `win/audit-system.txt` and `win/audit-user.txt`, plus control's English for the same lines as a meaning reference.
   - **What it flags:** material errors only — a wrong fact or sense, the wrong actor, target or speaker, flipped polarity, or a point missing or added.
   - **What it must not flag:** wording, idiom, register, tone, length, dropped filler, or connectives. A "we" for a group that is present is correct.
   - **The reply:** `{"action": "flag", "note": ...}` per flagged line, or `{}`.
   - **Effect:** each flagged line goes back to control's English.
3. **An empty `{}` reply** to either call is recorded and counts as no entry.
4. **Resuming:** a window is marked done only after all three steps have committed. Rerunning the harness skips done windows. A window that has a localize record but no done marker stops the run, to be settled by hand.

**Check job:** one pipeline job with the live runners, with Review and Fluency off, and every other non-accepted line locked. It runs QC, Auto-fix and Escalate, then accepts clean lines.
- **Gap, disclosed:** no per-line re-review runs. The research agent's point is that it would undo scene-level choices; the audit replaces it. So Auto-fix and Escalate rewrites here are not re-reviewed either.

**Self-check first, on window 1 only, on a separate copy.** If any of these fails, the pilot stops:
- at least 24 lines answered;
- at least one line changed;
- the audit call ran;
- no Review or Fluency call in the check job;
- no line outside the window changed.

**Where:** a hidden one-off task on the owner's Windows box, under `%TEMP%\tsumugi-neon`, deleted afterwards. The OpenRouter budget is recorded before the run, and the live dracuriot hash is checked before and after.

**Pre-flight, done on the Mac before freezing:** all 56 requests were built from the control copy. The longest is 20,395 characters, against agy's limit of 30,000. All 28 windows have 30 editable lines.

## Gates, in order

1. **Mechanism.** All three must hold, measured on the final lines after the audit and the check job, out of 840:
   - at least 40% of lines differ from control;
   - median edit distance at least 0.25 on the differing lines. Edit distance is word-level Levenshtein on `plain()`-normalised lowercase tokens, divided by the longer token count;
   - at most 84 audit flags (10% of 840).
   - Otherwise stop, with no meaning gate and no read.
2. **Meaning (material only):**
   - **Items:** every differing line, with 5 lines of Japanese-only context on each side (so neither arm's English frames the other), and the two versions as X and Y in a seeded order (seed 20261220).
   - **Sessions:** 100 items each. Two Codex `gpt-6-luna` assessors (reasoning high) take the same sessions, the second in reversed order within each session.
   - **Brief:** the scene-pass brief. List the Japanese line's points, then label each version ok, minor or material. "I", "we" or "you" counts as material only when it gives an action to the wrong person.
   - **Confirmed material:** both assessors say material. When only one does, a third session decides, shown both reasons.
   - **Session rules:** fresh empty folder, `-s read-only`, `--ephemeral`, `--ignore-user-config`. A session that runs a command is void and runs again; an unparseable reply gets one retry. Every packet is hashed into `FROZEN.txt` before the first session.
   - **Pass (the owner's bar for this pilot):** (candidate confirmed material) − (control confirmed material) ≤ 1, over the differing lines.
3. **The owner's read:** the scene-pass rule, unchanged.
   - Windows in draw order, leaving out the 5 read whole and any window with no differing line. Each window's 15-line half with more differing lines is used (the first half on a tie), shown whole as Version A and Version B, with the official name-box speaker labels.
   - **Packet 1:** the first 12 halves, with the candidate on side A in 6 (seed 20261222).
   - **Packet 2:** the remaining halves, then the other halves of packet-1 windows that hold a difference, up to 12 (seed 20261223).
   - **Answer per scene:** `A, B or same | slight or clear | optional reason`.
   - **Rule:** 10 or more of 12 holds, 6 or fewer stops, and 7–9 goes to packet 2. Packets 1 and 2 together need 17 of 24.

## Result use

- **A hold:** propose a product scene stage (neon, a scene audit in place of per-line re-review) for the owner to decide. It is not a product change by itself.
- **A stop at any gate:** readability research stops, and effort goes to play-testing and Triage (the owner's decision above).
