# Stacked pilot, DOINAKA replication: protocol (2026-11-30, frozen before any model call)

**Question:** does the stack that won the owner's dc5fl read (`docs/2026-11-29-stack-pilot-results.md`) also win on a second game, DOINAKA, without more meaning errors than the live setup?

**Why:**
- On dc5fl the owner preferred the stack in 13 of 17 windows.
- It failed the frozen meaning rule with 2 candidate-only errors, but the owner accepted it ("accept it for now"): 3 errors in 164 lines against 4.
- The protocol requires a second game before any product change, and the owner chose DOINAKA.

## Base

- **Source:** a fresh backup of live `doinaka` (sqlite backup API on Windows, then scp, then the temp copy deleted).
  - sha256 `eb8519a1a5fd109e698e62c5920ccba0d293f7b1110841af23e8ca985449ce67`.
  - Windows HEAD `975a0f28`.
- **Contents:** 3,511 lines in 35 scenes; 16 characters; 0 unnamed speaker tags.
- **Guide and templates:** the guide is unchanged since 2026-11-27 (6,759 characters). The Draft, Review and Fluency templates are the defaults, byte-equal to dc5fl's control texts.

## Arms

Both arms are new, because no all-vertex control exists for DOINAKA.

- **Runners, both arms:**
  - Draft, Review, Fluency, Escalate and Judge on `vertex-gemini-3.8-flash`;
  - Auto-fix on `gemini-4-hydrogen-medium`, as in the dc5fl pilot (DOINAKA's live Auto-fix is vertex);
  - Fallback is live (`vertex-deepseek-4.1-flash`).
- **Control:** the live guide and templates.
- **Candidate:** the dc5fl stack, applied to DOINAKA:
  1. **Guide:** the same four edits on DOINAKA's own guide, plus the "What stays exact" bullet and the 16 example pairs. `build_guides.py` asserts that the same edit list reproduces the dc5fl candidate guide from dc5fl's control guide. The result is 9,144 characters, and DOINAKA's own wording ("Casual speech") is kept.
  2. **First Review:** the liberties Review.
  3. **Fluency brief:** the recompose brief.
  4. **Fluency unit:** 5 lines per call, with 15 lines before and 15 after.
- **Procedure,** per arm, on its own copy of the base:
  1. Draft with `include_drafted`, then first Review; check that every line was redrafted and reviewed.
  2. Run the normal pipeline.
- **Run order:** seeded (20261221): control first, then candidate, in one scheduled task the same day.
- **Harness:**
  - `.superpowers/stack-doinaka/win/dn_harness.py`, over unchanged copies of `fx_harness.py` and `dl_harness.py`;
  - work folder `%TEMP%\tsumugi-dn`;
  - any folder under the server workspace is refused, and live doinaka is never written.
- **Budget:** the OpenRouter key had $70 of its $70 weekly limit left before the run. The run stops if less than $15 is left.

## Known interactions and limits

- **The 8 DOINAKA example pairs are this game's own lines.** All 8 were found in the base (#331, 616, 1199, 1300, 1801, 2298, 2895, 2924), and all sit inside the 30 benchmark chunks. The read windows exclude those chunks.
- **The owner knows DOINAKA's official English**, and the candidate's examples point toward it.
- **Narration stays in the present tense** in both arms, although the official text narrates in the past.
- **The direct address rule may meet DOINAKA's 兄さま → Nii-sama rule.** Neither is changed.

## Gates before the read

**Mechanical:**
- no candidate-only export omissions;
- Triage at most control + 3;
- at least 10 of 12 read windows differ.

If a gate fails, the pilot stops without the owner's read.

## Read

- **Windows:** `windows.json`, drawn before any model call by `draw.py` (seed 20261218).
  - **Draw rules:**
    - 12 windows of 10 consecutive lines, one per file;
    - no line in the 30 benchmark chunks;
    - at least 3 lines with a speaker in each window.
  - 32 of 35 files qualified. The run scope is the 12 chosen files, whole: 1,122 lines.
- **Packet:** short, as before: up to 3 differing lines per window, in line order.
- **Answer format:** `<window>: A, B or same | slight or clear | <optional line>`.
- **Seal:** read order and sides with seed 20261219; the candidate is on side A in 6 windows and on side B in 6.

**Read bar (frozen, owner's choice 2026-11-30):**
- The candidate holds up if it wins at least 9 of the 12 windows. Ties are not wins, and "clear" is recorded but not required.
- 9 or more of 12 happens by chance about 7% of the time (one-sided sign test).
- **No further read is allowed.**

## Meaning gate (runs after the read, whatever the read's result)

- **Procedure:** as in the dc5fl pilot (Amendments 2 and 3), over every line of the 12 read windows.
  - **Codex `gpt-6-luna` at reasoning effort high,** launched by Claude in empty folders outside the repo. Each folder holds only that session's brief and packet: read-only sandbox, user config ignored, ephemeral, packet on standard input.
  - **A:** 2 assessors × 2 files of 6 windows.
  - **B:** single-version checks, never two versions of one line in a session; one re-ask with the whole window plus 20 lines before.
  - **C:** one arm-blind adjudication.
  - **X/Y seal:** seed 20261220, with the candidate as X in 6 windows.
  - **Briefs:** the dc5fl pilot's, with the chunk count set to 6. Hedges are not errors.
- **Confirmed error:** a joint A pair, an A allegation that B found independently, or the adjudicator's "yes".
- **Counting:**
  - an error in both versions that the adjudicator calls "equal" counts once in each arm;
  - one it calls "worse" in the candidate counts as one extra candidate error;
  - an item still unresolved after the re-ask counts as an error in the arm it is in.
- **Pass (frozen, owner's rule 2026-11-30, "no worse overall"):** the candidate's count is no higher than the control's.
- **Outside-agent runs:** description only.

## Decision (frozen)

**The stack is confirmed for a product change only if:**
1. the gates pass;
2. the candidate wins at least 9 of 12;
3. it passes the meaning gate.

**Then:**
- **If it is confirmed:** split the stack to find which parts carry the effect, then plan the product change.
- **If it is not:** the dc5fl result did not replicate, and there is no product change.

**Key:** the owner is not told which side was the candidate, window by window, until the meaning gate is done.

## Recorded, descriptive

As in the dc5fl pilot:
- words per line after each stage;
- Review changes, Fluency rewrites, re-review restores, and Auto-fix and Escalate outcomes;
- hedge-marked lines;
- tokens and wall time.
