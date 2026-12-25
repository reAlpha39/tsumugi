# Escalate grouping: protocol (2026-12-20, frozen by the owner)

**Question:** can Escalate answer up to 5 nearby lines of one file in one call, sharing one wide view of the scene, without more meaning errors than one line per call? A grouped call would send far fewer input tokens and use less Codex quota.

**Background:**
- Escalate sends one line per call (`escalate.ESCALATE_CHUNK_SIZE = 1`). The view is up to 150 lines before and 50 after (`ESCALATE_BEFORE`, `ESCALATE_AFTER`), trimmed to `ESCALATE_PROMPT_BUDGET`.
- On `one-night-after` the view is most of the cost. Job 34: 288 Escalate calls on `codex-gpt-6.2-sol`, 5.44M input tokens, 30k output tokens (about 19k in per call). Job 31: 1,142 lines.
- Grouping job 31's lines by file (up to 5 per call, first to last line within 40 lines) gives about 425 calls instead of 1,142 (about 360 with 60 lines, 540 with 20).
- Escalate is the last stage. Nothing re-checks its answer, so a worse answer ships. The meaning check on Escalate rewrites (`feat/escalate-meaning-check`) was never merged.
- The Auto-fix skip (`aaf31fbe`, 2026-12-20) removes the glossary loop that fed job 34's Escalate, and job 31's backlog of old flags is cleared. Normal runs will send fewer lines to Escalate than these two jobs, so the saving is smaller than the job 31 figure.

**Owner's choices (frozen 2026-12-20, before any model call):**
- [x] the arms, sample and runner below, sized to about 100 Sol calls in all;
- [x] the second control run (it calibrates how often one-line Escalate disagrees with itself; without it, agreement figures cannot be read);
- [x] the decision bar below;
- [ ] whether the owner reads the differing rewrites (optional, not a gate; not chosen).

## Arms

- **Control `esc1`:** today's Escalate: one line per call, today's templates and window.
- **Control replicate `esc1b`:** `esc1` run again on the same lines, to measure run-to-run disagreement.
- **Candidate `esc5`:** lines grouped in the harness:
  - only lines of one file, in file order, as Escalate selects them;
  - at most 5 lines per call, with the first and last line at most 40 lines apart (otherwise a new group starts);
  - one view per group: up to 150 lines before the first line and 50 after the last, trimmed to `ESCALATE_PROMPT_BUDGET` from the far ends as today;
  - each target line keeps its own Japanese, English, flag notes, QC issues and restore block, marked as a line to answer;
  - the template's "one line" wording changes to "each line marked to answer" (the candidate template, frozen in `prompts/esc5-system.txt` and `prompts/esc5-user.txt` before any call); the reply is already a JSON object keyed by line id;
  - answers are saved one line at a time through today's `escalate_apply`.
- **Shared:**
  - the Windows checkout at the commit named in the run record (local `main` at `aaf31fbe` or later);
  - Escalate on `codex-gpt-6.2-sol` (the live slot), reasoning medium, Custom agent on;
  - Judge on `codex-gpt-6.2-sol` as live;
  - **no fallback:** a quota hit waits for the reset (`quota_action` wait); a call answered by any other runner voids that line in both arms;
  - all three arms start from the same frozen copy.

## Material

- **Source:** the lines job 31 sent to Escalate on `one-night-after`.
- **Rebuilt state:** each line is put back on the copy as Escalate saw it in job 31:
  - its text from the last revision before its job 31 Escalate response;
  - its flags from the agent flag responses (Review, Fluency, Auto-fix) it held then;
  - status `drafted`, and QC re-run on that text;
  - context lines stay as they are today, the same in every arm.
- **Sample:** 40 lines, all in groups of 2 or more under the candidate's rule (same file, at most 5, first to last within 40 lines). A line that would be alone in its group gets the same single-line call in every arm and tells us nothing, so none is drawn. Groups are drawn whole in a seeded order (`SEAL-sample-do-not-share.json`, seed 20261220) until 40 lines are reached; a group that would pass 40 is skipped for the next that fits.
- **Excluded:**
  - h-scene files (`*_h0*`, `*_ore_h*`, `room_click_h_*`), because the meaning gate sends whole scenes to Codex assessors and that use is not approved;
  - lines whose job 31 answer came from the DeepSeek fallback (765 of 1,142), whose state then may differ from what Sol would have seen. If too few lines are left, the owner decides whether to include them.
- **Expected size:** 40 calls for each control run and about 15 for the candidate (job 31's groups held 2.7 lines on average), so about 95 Sol calls in all. The meaning gate's Codex assessors run on `gpt-6-luna`, not Sol, and are not in this count.

## Harness (built and dry-run before any model call)

- Copy live `one-night-after` with the SQLite backup API through a read-only connection (never `open_db` on the live database while the server runs). The harness then opens only the copy, with `GT_CONFIG_DIR` pointed at a temp folder.
- Run as a hidden one-off scheduled task on the Windows box, which holds the Codex login. No other Codex job runs during an arm, so the quota readings belong to that arm.
- Record the live database's hash before and after; it must not change.
- **Dry run with a fake runner:** the candidate builds the expected groups (count and line ids written to `groups.json`); every target line gets exactly one answer; no prompt is over budget; every arm selects the same 40 lines.

## Order

`esc1`, then `esc5`, then `esc1b`, each from a fresh copy of the frozen state. Read the Codex usage (`GET /api/settings/codex-usage` or `codex_usage`) before and after each arm.

## Gates

- Every sampled line gets a Sol answer in all three arms; at most 1 unreadable reply per arm, else the run stops.
- The candidate never answers a line outside its group, and never leaves a target line without an answer.
- No candidate call over `ESCALATE_PROMPT_BUDGET`.

## Measures

1. **Decision agreement:** per line, keep, rewrite or flag.
   - `esc5` against `esc1`, and `esc1b` against `esc1`.
   - A rewrite counts as agreeing with another rewrite when the final English is the same; otherwise it is listed for the meaning gate.
2. **Meaning gate:** every line whose final English differs between `esc5` and `esc1`.
   - Two Codex assessors (`gpt-6-luna`, high) plus an adjudicator, as in the 2026-11-27 pilot briefs (`prompts/`), with "material" defined as there.
   - Each item shows the whole scene with its Japanese, so referent questions can be settled.
   - X/Y sides from `SEAL-xy-do-not-share.json` (seed 20261221).
   - The same gate runs on the lines where `esc1b` differs from `esc1`, as the noise floor.
3. **Cost:** calls, input and output tokens per line, wall time, Codex 5-hour and weekly percent per arm.
4. **Recorded, descriptive:** flags per arm, rewrites per arm, Escalate notes that name another target line of the group (a sign the lines bled into each other), judge asks.

## Decision (owner, frozen before any model call)

Build grouped Escalate in the product only if all of these hold:

1. the gates pass;
2. `esc5` agrees with `esc1` on at least as many lines as `esc1b` agrees with `esc1`, minus 10 points;
3. the meaning gate finds no more `esc5`-only material errors than `esc1`-only ones;
4. input tokens per line are at least 40% lower in `esc5` than in `esc1`.

If it passes, a short spec follows: group by file and span in Escalate's chunking, the template wording, a runner setting or constant for the group size, and how a blocked or quota-hit group falls back (one line per call). If it fails, Escalate stays at one line per call and the results go in `docs/2026-12-20-escalate-grouping-results.md`.

**Failures:** no regeneration. One restart only, for an infrastructure interruption (a Codex login drop, a machine restart).

## Limits

- One game, 40 lines, one run per arm (two for control). Escalate runs disagree with themselves; `esc1b` measures how much, but only once. At this size one line is 2.5 points of agreement, so the 10-point margin is 4 lines, and the meaning gate can only catch a large difference.
- Only lines that group are drawn, so the saving measured is the saving per grouped line; the saving over a whole run also depends on how many lines group at all (job 31: 1,142 lines in about 425 groups).
- The rebuilt state is an approximation: context lines carry today's English, and flags are rebuilt from responses, not the exact flag entries.
- h-scene files are left out, so the result does not cover them, although live Escalate runs on them.
- Lines that DeepSeek answered in job 31 are left out, so the sample leans to lines from before the quota ran out (earlier files in job 31's order).
- Sol's quota is expensive: 1% of the 5-hour window is a handful of Sol calls. About 95 calls may still pass one 5-hour window; the quota wait handles it but stretches the run.

## Amendment 1 (owner, 2026-12-20, after the fake-runner dry run, before any model call)

- **Sample rule:** the first draw gave 28 of 40 lines that were there only for the glossary warning (mostly "you" lines Escalate kept in job 31), so the sample tested mostly easy keeps. The owner asked for at least half to carry a real doubt. A line is **hard** when it has an agent flag or a QC issue other than `GLOSSARY_CONSISTENCY`. Pass 1 takes groups with the most hard lines first (the seeded order breaks ties) until 20 hard lines; pass 2 fills to 40 lines with any group in the seeded order. Drawn: 40 lines, 23 hard, in 9 groups.
- **Expected size:** 40 + 40 + 9 = 89 Sol calls.
- **Where it runs:** on the owner's Mac with its own Codex login (codex-cli 0.178.0), not the Windows box, at the owner's request. The frozen copy is a read-only backup of live `one-night-after` taken the same day; the Mac config holds only the `codex-gpt-6.2-sol` runner, copied from the Windows settings.
- **Custom agent:** off (CLI default), matching the Windows settings (`cli_custom_agent.codex` is false). The protocol's "Custom agent on" was wrong.
- **Seen in the dry run, recorded for the results:** both arms' prompts reach the 28,500-character budget, so a grouped call keeps less of the earlier scene: median 102 lines before the target one line per call, 59 grouped (at least 40); 50 lines after in both. Prompt characters per line: about 28.4k against 9.2k.
- **Prompt check (during esc5, before any result was read):** one esc5 call and the esc1 call for the same line differ only where expected: the two system sentences, the span block, the per-line box, "Lines to decide", "each line id", the restore block covering the whole group, and less of the earlier scene. The Judge is on in both (the pipeline binds `judge_on=True` around whatever builder runs), so the glossary block, its ids and the term rule match.
- **Agreement measure (fixed before reading any result):** "decision agreement" is the same action (keep, rewrite or flag) on a line. Two rewrites are not compared word for word; whether they differ in meaning is the meaning gate's job. The 10-point bar compares esc5-vs-esc1 against esc1b-vs-esc1 on this measure.
