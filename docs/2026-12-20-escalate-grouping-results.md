# Escalate grouping pilot: results (2026-12-20)

Protocol: `docs/2026-12-20-escalate-grouping-protocol.md` (frozen by the owner, Amendment 1 before any model call). Records in `.superpowers/escalate-grouping/records/` (git-ignored).

**Verdict: passes every bar.** Grouping up to 5 Escalate lines per call (same file, at most 40 lines apart) agreed with today's one-line calls on 36 of 40 decisions, against 40 of 40 for a replicate of today's calls, so it sits exactly on the 10-point bar. The meaning gate found no material error in the grouped arm that today's calls did not also make, so grouping made no more meaning errors. One error appeared only in today's calls, but the replicate pair shows one such difference between two runs of the same setup, so that is within noise. Input tokens per line fell 78%.

## Setup

- **Material:** 40 lines from live `one-night-after` job 31, put back as Escalate saw them, in 9 groups; 23 carry a real doubt (an agent flag, or a QC issue other than the glossary warning).
- **Arms, in order, each on a fresh copy:** esc1 (today, 40 calls), esc5 (grouped, 9 calls), esc1b (today again, 40 calls).
- **Runner:** `codex-gpt-6.2-sol`, medium, CLI default, run from the owner's Mac. All 89 calls were answered by Sol, with no fallback, no unreadable reply and no Judge call.
- **Windows:** no project ran a job during the arms. The server's Codex path is `codex-acc2.cmd`, which suggests a second account, but that is not confirmed: the login check could not run over SSH ("untrusted mount point"). No new login happened on the Mac.

## Gates

| | esc1 | esc5 | esc1b |
|---|---|---|---|
| Every line answered by Sol | yes | yes | yes |
| Unreadable replies | 0 | 0 | 0 |
| Answers outside the group | 0 | 0 | 0 |
| Largest prompt (budget 28,500 characters) | 28,492 | 28,487 | 28,495 |
| Calls match the drawn groups | | yes | |

## Agreement (same action on a line)

| | Same action |
|---|---|
| esc1b against esc1 (noise floor) | 40 of 40 |
| esc5 against esc1 | 36 of 40 |

The four lines where the grouped arm decided differently:
- **#12031** 「応援してますー！」: esc1 kept "We're rooting for you!" (one speaker speaking for a group); esc5 rewrote it to "Rooting for you~!". The meaning gate confirmed esc1's version as a material error.
- **#12014** そう言って、二人と握手をする。: esc1 kept "Tsuki-nee shakes hands with both of them."; esc5 rewrote it to "With that, she shakes hands with both of them." (it brings back そう言って and does not add a name). Both are faithful to the gate.
- **#8300 and #8341:** esc5 proposed a rewrite and the apply step held it as a flag because QC would refuse it on a glossary rule. On #8300 the proposal would leave the Onii-san warning; on #8341 it proposes "my sister" for 姉貴, which the glossary flags. The text is unchanged.

## Where the lines end up

| | esc1 | esc5 | esc1b |
|---|---|---|---|
| Lines left for Triage (a flag or an open QC issue) | 18 | 19 | 18 |
| of which flagged | 1 | 3 | 1 |
| of which with an open QC issue | 17 | 17 | 17 |

Grouping adds one Triage line here. #8341 and #8300 each gain a flag. #8300 already had an open glossary warning, so only #8341 is new.

## Meaning gate

Two Codex `gpt-6-luna` high assessors and one adjudicator read each line whose English differs, blind as X and Y, with the scene from 60 lines before to 15 after. That was 12 lines for esc5 against esc1, and 10 for esc1b against esc1.

| Pair | Confirmed only in the first arm | Confirmed only in the second | Confirmed in both |
|---|---|---|---|
| esc1 against esc5 | 1 (#12031) | 0 | #8260 |
| esc1 against esc1b | 0 | 1 (#7105) | #8260 |

- **#8260:** both versions in both pairs read 根っこにあった部分 as a negative ("her guilt about…", "deep-rooted hang-ups"). The error predates Escalate, and Escalate keeps it whatever the arm.
- **The adjudicator is noisy.** #7102 and #7105 are both esc1b's "We just extended her stay" with the same allegation. It confirmed #7105 and refused #7102.

## Cost

| | Calls | Input tokens | Per line | Output tokens | Codex five-hour limit used |
|---|---|---|---|---|---|
| esc1 | 40 | 778,879 | 19,472 | 4,332 | 12% |
| esc5 | 9 | 172,854 | 4,321 | 4,531 | 4% |
| esc1b | 40 | 778,933 | 19,473 | 4,190 | 11% |

Input tokens per line fell 77.8% (the bar was 40%). The five-hour limit is read in whole percents on the Mac's Codex account, so those figures are rough.

## Decision rule (protocol)

1. **Gates pass:** yes.
2. **Agreement:** esc5 against esc1 is 90%; the noise floor is 100% minus 10 points, also 90%. Passes, exactly at the bar.
3. **Material errors only in esc5 (0) are no more than errors only in esc1 (1):** passes.
4. **Input tokens per line at least 40% lower (77.8%):** passes.

The esc1b-against-esc1 pair has no pass condition of its own. It is the reference for bar 2 and shows how noisy the meaning gate is.

## Limits

- **Small sample:** 40 lines, one game, 9 groups. The agreement bar passes with no margin: one more different decision would have failed it.
- **Less earlier context:** grouped calls keep less of the scene before the first line, a median of 50 lines against 101, because the lines between the targets share the budget. No error in this sample traced to it.
- **No owner read.**
- **h-scene files were left out**, as were job 31 lines DeepSeek answered.

## If adopted

A product change would make Escalate group lines the way this harness did: chunks by file up to 5 lines with a 40-line span, one view with a span block and marked targets, the per-line box in each item, and the edited templates in `records/esc5-system.txt` and `records/esc5-user.txt`. The save path already applies answers per line. It needs its own spec and tests; nothing in the product has changed.
