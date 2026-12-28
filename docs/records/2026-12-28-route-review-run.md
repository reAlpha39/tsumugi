# Route review: the real run (2026-12-28)

**Owner: do the blind read of `.superpowers/error-prevention-1227/owner-read-unseen.md` before reading this record.**

The real run the design asks for (`docs/superpowers/specs/2026-12-28-route-review-design.md`). It checks that the app does what the test scripts did. It does not judge the translation.

## Verdict

**All four bars hold.**

| | This run | Bar | Test runs `N1`, `N2` |
|---|---|---|---|
| Calls that failed | 0 (the one the Stop killed aside) | 0 | 0, 0 |
| Sol credits | 10.0 | at most 20.0 | 8.7, 9.3 |
| Lines the session read and left unaccepted, without #5876 | 2 | at most 5 | 0, 5 |
| Lines lost or read twice | 0 | 0 | |

## Setup

- Branch `feat/route-review` at what is now `533f08e7`, on this Mac, codex-cli 0.179.0.
- A copy of `dc5t4lm` with Hiyori's 7 scripts from the last test, 1,561 lines. The 25 lines cut by hand in that test were cut here too, which leaves 1,536 without a translation.
- Luna for Draft, Fluency and Auto-fix; Sol at medium for Review, Escalate and Judge. Content guard on.
- The app's own API: `PATCH` for the switch and one route named Hiyori, `POST /pipeline`, Stop, Continue.

## What happened

| Stage | Time | Lines |
|---|---|---|
| Draft | 14:07 to 14:31 | 1,536 |
| Fluency | 14:31 to 15:24 | 1,536 |
| Auto-fix | 15:24 to 15:28 | 15 |
| Route review | 15:28 to 15:34 | 1,536 |

- **Session:** 16 messages and one closing message were answered. `codex exec resume` worked on every message after the first of each session, and nearly all of the earlier conversation came from the cache.
- **Stop and Continue:** Stop came with message 6 out and 531 lines read. The call ended at once. Continue opened a new session that held the story so far (17,685 tokens by our estimate) and began with the script of the killed message. The other 1,005 lines were read once each.
- **The Stop cost about 1.8 credits:** 0.9 for the second start and about 0.9 because the first message after it read nothing from the cache. What the killed message used is not known, since Codex reported nothing for it; it is counted as 0.
- **Result:** 122 lines rewritten, 1,558 of 1,561 accepted. Review, Re-review and Escalate made no call of their own.
- **All credits:** 21.2, of which 11.1 are Luna.

## The three lines left

All three wait on the glossary check, the same cause as in the last test.

- #5876: 分家, the known entry.
- #6728 and #7022: the check wants "Tokisaka" where the English says "you", as the style guide asks.

## To know when reading this

- **Three Draft replies on Luna were broken JSON** (a comma too many) and were asked again. The app logs this as "failed". The control run of the last test had one such reply and was recorded as without failure; the same count is used here. Draft was not changed in this branch.
- **The content guard kept no line out of the session,** because the lines that trip it were cut by hand first. The path for kept-out lines (a gap in the message, then a first Review in the Re-review step or Escalate) is covered by tests with a fake Codex, not by this run.
- One route only, and none marked "Read first".
- The closing total in the log says 120 rewritten. It counts each line's first answer, and two lines were first kept and then rewritten in the closing message.

Not checked here: Windows, the pages, two routes in one run.
