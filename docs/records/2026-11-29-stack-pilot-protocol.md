# Stacked pilot: protocol (2026-11-29, frozen before any candidate model call)

**Question:** with every earlier change that did not read worse stacked together, does dc5fl's English read clearly better to the owner than the live setup? And does it do so with no new material meaning error?

**Why:**
- Each change alone moved the owner's read by less than a 12-window read can show.
- The owner asked to stack them: "apply all the one we dismiss from before", then "add the recompose brief and the official example pairs to the stacked, also for the official add example from doinaka … like a few shot example like what words better for what".

## Arms

- **Control:** reused, the control arm of the Draft liberties pilot.
  - `db/control.db`, sha256 `b4df1034…`.
  - Run 2026-11-28: live guide and templates; every model stage on `vertex-gemini-3.8-flash`, except Auto-fix on `gemini-4-hydrogen-medium`; Fluency at 30 lines per call with default context.
  - Text outside the earlier read windows has never been shown to the owner.
- **Candidate:** the same base (`1cd1728a…`), runners and procedure, with these changes stacked:
  1. **Guide:** the Draft liberties candidate guide (`docs/2026-11-28-draft-liberties-protocol.md`), with three additions:
     - the direct address rule from the DRACU-RIOT! examples follow-up: write "you" when a name or title stands in for "you";
     - the 8 owner-approved DRACU-RIOT! example pairs (Japanese and official English);
     - 8 owner-approved DOINAKA word-choice pairs: Japanese, the official English to write, and Tsumugi's literal line to avoid.
     - The DOINAKA pairs are dialogue only, so no past-tense narration example enters the guide.
     - Every pair was checked to keep the meaning, and none was flagged by either DOINAKA meaning assessor.
  2. **First Review:** the Draft liberties candidate Review prompt: fact-level errors only, no certainty rule.
  3. **Fluency brief:** the recompose brief (`docs/2026-11-27-fluency-recompose-protocol.md`).
  4. **Fluency unit:** 5 lines per call, with 15 lines before and 15 after (`docs/2026-11-28-fluency-unit-protocol.md`).
  - Narration stays in the present tense in both arms.
  - The guide is 8,283 characters. The pipeline sends the project guide uncut; the 8,000-character cap applies only to a Scan's guide proposals.
- **Procedure:** as in the Draft liberties pilot, on a fresh copy of the base:
  1. Check the OpenRouter key's headroom (at least $15 left).
  2. Draft with `include_drafted`, then first Review; check that all 922 lines were redrafted and reviewed.
  3. Run the normal pipeline.
  4. Record every call with its reported tokens.
  - Harness: `.superpowers/stack-pilot/win/st_harness.py`, work folder `%TEMP%\tsumugi-fx7`.
  - Live dc5fl and the owner's settings are never written.

## Gates before the read

**Mechanical,** as before:
- no candidate-only export omissions;
- Triage at most control + 3;
- at least 10 of 12 read windows differ.

**No mechanism gate.** Words per line, hedges and edit counts are recorded as description only.

If a gate fails, the pilot stops without the owner's read.

## Read and decision

- **Read windows:** fresh lines the owner has never read (`read-windows.json`, `draw_read.py`, drawn before any model call).
  - One per earlier window's file: the 10 lines right after the earlier window if at least 10 follow, otherwise the 10 right before, otherwise every line after it.
  - This gives 11 windows of 10 lines and one of 4.
- **Packet:** short, like the owner's last read. Per window, up to 3 lines in line order whose A and B differ.
- **Answer format:** `<window>: A, B or same | slight or clear | <optional line>`.
- **Seals:** read order and sides with seed 20261214 (6 windows with the candidate on side A, 6 on side B); X/Y with seed 20261215.

**Meaning gate** (only after a read that passes):
- **Procedure:** as in `docs/2026-11-27-fluency-recompose-protocol.md`, on every line of the 12 read windows.
- **Material:** the DOINAKA definition, except that a dropped or changed hedge does not count (owner, 2026-11-29: "hedge doesn't count").

**Decision (frozen).** The candidate advances only if all of these hold:
1. all gates pass;
2. the owner's read: it wins at least 10 of 12 windows, ties are not wins, and at least 6 of those wins are clear;
3. it passes the meaning gate.

**If it advances:**
- Replicate on a second game before any product change.
- Then split the stack to find which parts carry the effect.

## Recorded, descriptive

- words per line after each stage;
- Review changes; Fluency rewrites; re-review restores; Auto-fix and Escalate outcomes;
- hedge-marked lines kept, using the liberties word list;
- tokens and wall time.

## Limits

- One game, one run per arm, 3 lines per window in the owner's read.
- The control ran a day earlier.
- The owner chose the stack, so the owner knows what the candidate aims at. The arms stay blind.
- If the stack wins, the read cannot say which part carried it.

## Amendment 1 (2026-11-30, after the first read, before the second packet)

**What happened:** the first read gave the candidate 9 wins to 3, with 4 clear, just under the bar. The owner asked for a second read: "just give me 5 more".

**The second read:**
- **Windows:** 5 more fresh windows from the same two runs (`read2-windows.json`, drawn by `draw_read2.py` before the packet was built). For each earlier window's file in order, it takes the first 10 consecutive lines no read has shown, and stops at 5.
- **Packet:** the same short form: up to 3 differing lines per window.
- **Seal:** read order and sides with seed 20261216; the candidate is on side A in 3 windows and on side B in 2.
- **The owner has not been told** which side was the candidate in the first read.

**Decision for the second read (frozen before the packet):**
- The stack's preference counts as real if it wins at least 13 of the 17 windows across both reads, which means at least 4 of the 5 new ones. Ties are not wins.
- 13 of 17 or more happens by chance about 5% of the time (two-sided sign test).
- If it counts, the meaning gate runs next. If it passes, the stack is replicated on a second game before any product change.

## Amendment 2 (2026-11-30, after the second read, before any meaning-gate file)

**What happened:** the second read gave the candidate 4 of 5 windows, 13 of 17 across both reads, which meets the Amendment 1 bar. Of the 13 wins, 5 were clear. The meaning gate runs next.

**Scope:** every line of all 17 read windows (the 12 of the first read and the 5 of the second, 164 lines), not only the 12 the original text names. This only makes the gate stricter, and no meaning data existed when it was set.

**Seals:**
- The first read's X/Y seal (seed 20261215) stays as it is for its 12 windows.
- A new X/Y seal for the 5 second-read windows, seed 20261217, drawn independently of the read seal: the candidate is X in 2 or 3 of them, as the seed falls.

**Files:** 2 files, the first with 9 windows and the second with 8, in read order (first read 1 to 12, then second read 1 to 5). Each of the two assessors does both files, so A is 4 sessions. The brief says 9 or 8 chunks to match.

**Hedges (owner, 2026-11-29: "hedge doesn't count"):** in all three briefs (assessor, single-version, adjudicator), "certainty or hedge changed" moves from the material classes to "Not errors". The briefs are otherwise the recompose pilot's, unchanged.

**Launch:** as in the recompose protocol, every session is a fresh Codex session the owner launches, from folders under `.superpowers/stack-pilot/codex/`.

**Key:** the owner is not shown which side was the candidate, window by window, until after the replication read on a second game, unless the owner asks for it.

## Amendment 3 (2026-11-30, before any meaning-gate output)

**Who launches:** the owner asked Claude to run the Codex sessions ("do it here, also give me the prompt, i will also run this on outside agent"). Claude launches part A, the single-version check (B) and the adjudication (C), not the owner.

**How each session runs:**
- A fresh, empty folder outside the repo, holding only that session's brief (`PROMPT.md`) and packet. No seal, map or project file is reachable from it.
- Command: `codex exec -C <folder> --skip-git-repo-check --ephemeral -s read-only --ignore-user-config -m gpt-6-astra -c model_reasoning_effort="high" --json -o <out>`.
- The brief is the prompt, and the packet arrives on standard input.
- After each run, the event log is checked for any command that touched a path outside its folder. A session that did is void and runs again.
- Each raw reply is saved under `.superpowers/stack-pilot/answers/` and its hash logged before anything is parsed or grouped.

**The owner's outside-agent run:**
- It uses the same briefs and packets.
- Any allegation from it that arrives before the adjudication file (C) is built joins the single-version check (B) as a single-assessor allegation. This can only make the gate stricter.
- Results that arrive later are recorded as description only.

The pass rule is unchanged.

**Model note (2026-11-30, before any output):** all 4 first launches failed before a turn: "The 'gpt-6-astra' model is not supported when using Codex with a ChatGPT account." No reply was produced. Every session (A, B and C) runs on `gpt-6-luna` instead, the newest model the account lists, at reasoning effort high. The command is otherwise unchanged.

## Owner decision (2026-11-30, after the meaning gate's results)

The meaning gate failed under the frozen rule: 2 confirmed errors only the candidate has. The owner was shown the two lines and the totals: candidate 3 errors in 164 lines (2 of its own and 1 shared); control 4 (3 of its own and 1 shared), plus 1 unresolved item. The owner then accepted the candidate on meaning: "accept it for now".

- **This changes the rule after the data.** The frozen rule was no candidate-only error. The owner accepted "no worse overall" in its place.
- **The candidate advances on that basis.** As the protocol says, it is replicated on a second game before any product change.
- **The replication's meaning rule must be frozen before its run.**
