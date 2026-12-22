# Pipeline quality and token use: research (2026-12-22)

**Status, 2026-12-22, branch `feat/verify-and-packing`.** Built: Verify in every Review, by batch too (item 1); quota wait up to 360 minutes (3); Auto-fix packing (4, first half); cached input tokens for Codex and API runners (5; agy reports none). Screened: the material-only rule passes on Sol, see `docs/2026-12-22-material-restore-results.md` (2). Not done: the 314 DeepSeek rewrites (3), re-review neighbours and packing (4, second half) and the repair of the 7,721 restored lines (6).

Packing measured on past Auto-fix jobs of `one-night-after`, at 30 lines per call: 489 calls become 161, and lines in calls the content guard would hold fall from 2,076 to 896 of 4,681. Fix quality at 30 lines per call against today's 6 to 10 was not tested.

Read-only research. No model call, no product change. Main data: a copy of `one-night-after` from 2026-12-21 07:30 (37,159 lines; Draft and Fluency on Luna, Review, Verify and Escalate on Sol, all Codex). It predates grouped Escalate, the Auto-fix skip and the address-"you" rule.

Reply events survive only from job 26 on (`prune_old_runs`), so Draft, Fluency and the main Review have no recorded token totals. Figures marked "est." are rendered from the real request builders (4 ASCII characters or 1 other character per token).

## Findings, ranked

### 1. Verify is skipped when a run is stopped and started again (bug, quality)

- Verify (the re-review check) runs only when `repairs_only` is set, that is, in the re-review of the same job (`pipeline.py` `_start`, `_check_rereview`).
- If a run stops after Fluency, `needs_review_filter` hands those lines to the next run's first Review. That stage may restore, but it has no check. The batch Review path has none either.
- `docs/known-limits.md` ("Re-review check") says such lines are "re-reviewed and checked on the next run". They are not checked.

| Measure | Lines |
|---|---|
| Fluency rewrites | 17,824 |
| Restored by Review | 7,924 (44%) |
| Restores Verify confirmed | 24 |
| Restores Verify never saw | 7,900 |
| Lines whose live text is a Review restore | 7,721 |

- Where Verify did run (157 lines, job 25), it kept Fluency's line on 131 (83%). Those lines come from one job, so 83% is not a rate for the whole game.
- A seeded sample of 40 unchecked restores outside the h-scenes, labelled by Claude with Verify's material-only rule: about 3 clearly material (#23691, #8394, #7293), about 4 doubtful, about 33 not material. One reading, not an assessment. Typical reasons: "'a sample' drops that it was free", "drops the second hesitant sound".

### 2. Review's restore rule contradicts the owner's rule (quality and tokens)

- The Review prompt says to restore when the current English "lost, changed or added anything the earlier English said, even if it reads better", and names a dropped hedge. The owner chose material-only on 2026-12-04, and only Verify's prompt says so.
- On dc5fl, Gemini Review restored about 6-8% of Fluency rewrites. Sol restored 44%. Sol appears to follow the sentence literally; the two games also differ in Draft and Fluency runner.
- So nearly half of Fluency's rewrites were paid for and then undone.
- The re-review track was frozen. The reasons to reopen it are the changed owner rule and the new runner. Earlier variants were scored partly on hedge losses, which no longer count.

### 3. A long quota wait sends Escalate to DeepSeek (quality, small code change)

- The project waits at most 240 minutes, which is also the most the API accepts (`api/projects.py`, `le=240`). Codex's window is five hours, so a hit early in the window goes to the Fallback runner. Job 31: "resets in 4 h 44 min, past the 240 min limit".
- DeepSeek then rewrote 318 of 765 Escalate lines (42%); Sol rewrote 67 of 377 (18%) in the same job. The lines differ, so this shows different behaviour, not an error rate.
- Nothing re-checks Escalate. 314 of those rewrites are live.

### 4. Scattered lines are sent in nearly empty calls (tokens, and context)

- Chunks never cross a file, so lines spread over many files make many small calls. Each Codex Auto-fix call costs about 11,150 tokens before its first line, then about 230 per line.

| Stage (jobs 26-34) | Calls | Lines | Input tokens | If packed at 30 lines (est.) |
|---|---|---|---|---|
| Auto-fix | 502 | 3,618 | 6.43M | about 2.2M |
| Review calls under 27 lines | 294 | 1,295 | 4.13M | about 0.7M |

- Auto-fix lines already carry their own two lines before, so packing across files loses no context.
- Review sends history only before the chunk's first line and a preview only after its last. In a re-review the lines between are missing: chunks cover about twice as many scene lines as they send. Give each scattered line its own neighbours first, then pack. Untested effect on quality.
- agy's 30,000-character prompt limit caps the packing there.

### 5. Codex runs with its own system prompt (tokens, the owner's choice)

- The 11,150 fixed tokens fit about 3.3k of our prompt plus the 7.9k measured for CLI default. Custom agent measured about 4.4k, so about 3.5k less per call: roughly 20-30% of input on most calls.
- The effect on Codex quota is unmeasured, and the switch carries the provider-terms question already noted on it.

### 6. Cached tokens are not recorded (measurement)

- Runners store only input and output totals. A manual check found Codex Fluency calls about 55-63% cached, so input totals overstate cost.
- Gemini 4 and 3.8 Flash need at least 4,096 input tokens for implicit caching. The fixed start of our prompts is about 3.2k (est.), so API Gemini calls may get no cache hits. Measure before changing anything.
- Prompt order is already right: fixed text and style guide first.

## Where the input goes (est., one full pass)

| Stage | Calls | Prompt per call | Style guide share |
|---|---|---|---|
| Draft | 1,296 | 4.9k | 55% |
| Review | 1,296 | 5.8k | 46% |
| Fluency | 3,771 | 4.4k | 61% |
| Re-review of Fluency rewrites | 656 | 5.8k | 46% |

Codex adds its own overhead to every call. Sol costs about 14-21 times Luna per call in Codex quota (2026-12-18 measurement), so Sol calls matter most: Review, re-review, Verify, Escalate, Reference and Audit.

## Plan

1. **Pass Verify into every Review stage** that can restore a Fluency rewrite, batch path included or explicitly excluded. Correct the known limit. Test: stop after Fluency, start again, a restore reaches Verify.
2. **Screen a material-only restore rule on Sol**, before the next large run. Use the plants and keep set in `.superpowers/rereview-cascade-2/`, with bars frozen first. Without it, fix 1 is expensive: about 7,900 one-line Sol calls on a game like this. Grouped Verify calls (as in grouped Escalate) are the second lever.
3. **Raise the quota wait limit above 300 minutes** (API bound and the Settings field), set it on Codex projects, and sample the 314 live DeepSeek rewrites for meaning.
4. **Pack Auto-fix across files.** Then give re-review lines their own neighbours and pack those.
5. **Record cached input tokens** in reply events.
6. **Optional repair of `one-night-after`:** run Verify over the 7,721 restored lines, after step 2 settles the cost.

## Checked, not worth doing

- **Translation memory:** repeated source text is 1.3-2.6% of characters in three games.
- **Skipping lines with no letters** ("…………"): about 1.7% of lines, and they cost little inside a 30-line call.
- **More Escalate, Audit or glossary-warning savings:** already shipped 2026-12-20 and 2026-12-21. Grouped Escalate measured 9,151 input tokens per line against 19,472.
- **More readability pilots:** closed by the owner; every variant read about even.
- **Luna as Reviewer or Verify:** it repaired 0 of 8 known errors as Reviewer.

## Sources

- Gemini caching: https://ai.google.dev/gemini-api/docs/interactions/caching.md.txt
- OpenAI caching: https://developers.openai.com/api/docs/guides/prompt-caching.md
- OpenRouter caching: https://openrouter.ai/docs/features/prompt-caching.md
