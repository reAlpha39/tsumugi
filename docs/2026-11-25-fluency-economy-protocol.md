# Fluency for economy, with a matching re-review exception: protocol

Date: 2026-11-25. **Frozen before any model call**, once the harness had passed dry runs on the Windows box:
- Part 1: all 60 safety items render, and the exception adds 256 characters.
- Part 2: all 900 sampled lines roll back to their pre-Fluency English. Chunk 1's Fluency prompt carries the economy paragraph in arm B (14,546 characters) and not in arm A (14,043).

The chunks are the benchmark's own (`sets.json` sha256 `ed8badec…`). Asked for by the owner the same day ("go for it"). The owner chose `vertex-gemini-3.8-flash` for every call, for speed.

**How it runs.** Both parts call `vertex-gemini-3.8-flash`: Gemini 3.8 Flash through OpenRouter, reasoning medium, dracuriot's own Review and Fluency runner. Its key exists only in the Windows Credential Manager. So the harness (session scratchpad `econ/`, copied to `%TEMP%\tsumugi-econ` on the Windows box) runs as a hidden one-off scheduled task in the owner's desktop session. It saves results after every call and resumes from where it stopped. Afterwards the task and folder are removed.

**Inputs.** Read-only snapshots of niizumalc, dc5fl, dc5 and dracuriot, taken with SQLite's backup API on 2026-11-25. All writes go to per-arm copies of those snapshots, never to live data.

**Part 2's harness calls the pipeline's own code:**
- Rollback deletes each line's live Fluency, Auto-fix and Escalate revisions and answers, plus anything later, then sets the line to its last draft or review text.
- It then calls `build_fluency_request`, then `apply_fluency` (which includes the guard), then `earlier_text`, which selects the lines Fluency changed, then `build_review_request`, then `apply_review`.
- The Judge is off in both arms, so no term questions are asked. The live project has a Judge runner, so this differs from live in the same way for both arms.

Follows `docs/2026-11-25-dracuriot-official-benchmark-results.md`. There, the owner's blind read preferred the official DRACU-RIOT! English 4 to 1, because it reads more economically. Tsumugi's English was more faithful (0 jointly confirmed meaning errors against 25), but it keeps Japanese sentence shape and words English does not need:
- list clauses kept as fragments starting with "That…";
- a repeated "first";
- a listener's name kept where the Japanese uses it in place of "you" (六連君の知識を確認させてくれる？ as "…what you already know first, Mutsura-kun?").

## Question

With two text changes, does Tsumugi's English read more economically to the judges that match the owner, without losing meaning, while re-review still catches every known real loss?
- **Fluency:** told to make those three economy edits.
- **Re-review:** told that those edits say the same thing.

## Candidate changes (two texts, nothing else)

**1. The Fluency system prompt.** One paragraph goes on its own line directly after "Make each line read like natural spoken or narrated English: … register." (`fluency-economy.txt`, sha256 `595c8a9d…`):

> Make the English economical: say each thing once, in English sentence shapes. Three edits serve this and remove no information. Where the Japanese uses the listener's name or title in place of "you", write "you" and drop the name and its honorific; keep a name that calls out to someone or carries feeling. Turn a list of Japanese clauses into full English sentences, never fragments starting with "That". Drop a word that only repeats what the line already says, such as a second "first" or "already".

The paragraph is the only exception to the template's existing "Keep honorifics … exactly as written" and "add or remove information" sentences. Those stay word for word.

**2. The re-review rule.** One sentence is appended after "Keep when the current English says the same thing as the earlier English, however it is worded." in the Review system prompt (`rereview-exception.txt`, sha256 `6cf95123…`):

> These economy edits also say the same thing, so keep when one of them is the only change: a listener's name or title that stood in for "you" became "you"; a fragment became a full sentence; a word that only repeated what the line already says was dropped.

Before any call, check that each anchor sentence appears exactly once in the copy's live template. If either doesn't, stop. Checked on 2026-11-25: each appears once in the active templates of dracuriot, niizumalc and dc5fl.

**3. The Fluency guard: this one is code, not text, and only in the experiment.**
- **The problem:** the app's guard (`fluency_guard.check_rewrite`) rejects any Fluency rewrite that drops a name with its honorific, such as "Mutsura-kun". So it would block the name-as-"you" edit outright.
- **What arm B does:** it skips only the guard's honorific check. The placeholder and glossary checks still apply.
- **What arm A does:** it uses the full guard, as live does.
- **What is recorded:** how many of B's kept rewrites the full guard would have rejected.
- **If the experiment passes:** the spec has to design a guard rule that allows exactly this drop. This is the same guard and re-review pair that blocked the 2026-11-10/11 daunyasan address work.

## Run log

**2026-11-25, Part 1, first run (stopped by the provider):**
- Repeat 1 finished: 119 of 120 calls answered and 1 failed.
  - Real losses caught: current 9/10, candidate 9/10. The candidate missed niizumalc #501 (an added hedge kept); the current rule missed dc5fl #15158 (an added "much" kept).
  - Faithful rewrites kept: current 36/44, candidate 35/44.
- Repeat 2 mostly failed: 98 of 120 calls returned `HTTP 403 … Spend cap breached for project`, the Google Cloud spend cap behind `vertex-gemini-3.8-flash`.
- **Gate 1 is not decided.** The run is incomplete and has not failed. Repeat 2 resumes, failed rows only, once the cap allows.

**2026-11-25, Part 1 resumed after the owner raised the cap:**
- The 99 calls that got no answer were rerun on the same runner; the first run's raw rows are kept as `results1-first-run.json`. All 240 outcomes answered, 0 errors.
- **Gate 1: pass.** Real losses caught: current 18/20, candidate 18/20. Faithful rewrites kept: current 75/88, candidate 72/88.
- The candidate's two misses are both niizumalc #501, a hedge Fluency added ("Maybe I could…"), kept in both repeats. Recorded as a pattern to watch: the exception is about dropped words, yet it let an added hedge through.

**2026-11-26, Part 2 ran; stopped before Gates 2 and 3 by the owner's decision:**
- No call failed. Arm B made the economy edit on one line in 900, so the target patterns did not move.
- On that one line, #2479, re-review restored the name despite the exception.
- Both arms' final English differs only by run-to-run noise, so the gates would have judged noise.
- See `docs/2026-11-25-fluency-economy-results.md`.

## Part 1: safety of the re-review exception (gated first)

- **Items:** the frozen 2026-11-24 re-review set (`safety-items.json`, sha256 `e43d20d4…`, from `docs/2026-11-24-rereview-exception-protocol.md`):
  - 10 must_restore items: real losses against the earlier English, such as dropped だろう, と思う, ほぼ or みたい, an added "much", and a changed instruction;
  - 44 should_keep items;
  - 6 dc5 #15658 rewrites, recorded but not gated.
- **Arms:** the current re-review rule against the same rule plus the exception, in the same run, 2 repeats.
  - Each request is a single-line Review render with the line's draft set to the item's rewrite, `earlier` set to the line's English in today's snapshot, and `changed_by` "fluency". The certainty sentence is left out, as re-review leaves it out.
  - Renders come from the app's own `build_studio_request` on the snapshots.
  - Every call goes to `vertex-gemini-3.8-flash`, not the agy runners the items used on 2026-11-24. The fresh current arm in the same run is the control.
  - 240 calls, up to 4 at a time. A failed call is retried once.
- **Gate 1:** the candidate restores or flags at least as many must_restore outcomes as the current arm, and at least 18 of 20.
  - should_keep kept per arm is recorded.
  - Every candidate keep of a must_restore item is reported by name.
- **On a Gate 1 fail:** record and stop. Part 2 does not run.

## Part 2: economy on the DRACU-RIOT! benchmark chunks

**Start state.** The benchmark's 30 frozen chunks (`docs/2026-11-25-dracuriot-official-benchmark-protocol.md`, `sets.json` sha256 `ed8badec…`).
- Each line starts from its English as it stood before the live Fluency stage, on a scratch copy of the post-pipeline `dracuriot` snapshot.
- That English is the text of the line's last `draft` or `review` revision, so both arms receive what live Fluency received.

**Arms.** Both run from that same start state. A fresh run of the live templates is the control, rather than the live output, so that run-to-run noise falls on both arms alike.
- **A:** the live Fluency template, then the live re-review.
- **B:** the candidate Fluency template, then re-review with the exception.

**Requests.** Built by the app's own builders, as a pipeline run builds them:
- Fluency gets one live-shaped request per 30-line chunk.
- Each Fluency reply goes through the app's own Fluency guard: the full guard in arm A, the guard without its honorific check in arm B (see change 3).
- Re-review gets one request per chunk, holding every line Fluency changed, with `earlier` and `changed_by`.
- The final English is the line after re-review (kept, restored or flagged).
- Runner: `vertex-gemini-3.8-flash` for both stages and both arms, as live. The two arms run in parallel on separate copies, and each runs its chunks in order.

**Calls.** 60 Fluency calls, plus up to 60 re-review calls. A call that errors, times out or is blocked is retried once. If it fails again, the chunk is dropped from both arms and recorded.

**Recorded, not gated:**
- lines Fluency rewrote, re-review kept and re-review restored, per arm;
- mean words per line in the final English, per arm.

### Gate 2: meaning (source visible)

- **Assessors:** two blind Claude Opus assessors, who were consistent on meaning. The brief and classes are the benchmark's Gate 1, with the adaptation sentence.
- **Packets:** both arms' final English, normalized as in the benchmark.
- **Counting:** an error counts when both assessors name the same line in the same version.
- **Pass:** B's counted errors are at most A's + 2, and B's counted certainty or referent errors are at most A's.

### Gate 3: readability (source hidden), judged by Codex and the owner

Claude Opus judges are not used here: they did not match the owner on English quality (`docs/2026-11-25-dracuriot-official-benchmark-results.md`).
- **Codex:** the owner runs the same prompt and file format as the benchmark's blind read, on A against B for all 30 chunks, with fresh labels and order.
- **The owner:** reads blind chunks 1–5 of that file.
- **Pass needs both:**
  - Codex's mean chunk score is at least +0.25 toward B, and B's wins minus losses are at least 15% of the 30 chunks;
  - the owner picks B in at least 3 of 5 chunks.

Also recorded, as a second file the owner may give Codex: B against the official English, with the same prompt. This shows whether the gap the owner saw has narrowed. It is descriptive only.

## Outcome

- **Pass (Gates 1, 2 and 3):** next comes a spec for the default Fluency and Review templates, with the `open_db` upgrade of untouched defaults, then a field check in a real run.
- **Any fail:** record and stop.

## Limits

- One game, the trial portion only.
- The Judge is off in Part 2.
- Part 1 uses the Vertex runner rather than each item's original agy runner.
- The safety set has only 10 must_restore items, so rare kinds of loss can't be seen.
- Codex and five chunks of the owner's reading are the readability judges.
- The economy edits are three named patterns, not a general "be concise" rule. Other kinds of heaviness are out of scope.
