# Flow check pilot: results (2026-11-30)

Protocol: `docs/2026-11-30-flow-check-protocol.md`, frozen at 2026-11-30T11:20:26Z before any model call. Hashes, raw replies and scores are in `.superpowers/flow-check/` (git-ignored). No product code, template, project or live database was changed.

## Result: both arms fail the frozen rule

The material was 2 DOINAKA files, each in two versions, holding 5 known errors.

The runner was `deepseek-4-1-1017`, and each request was sent 3 times. The repeats turned out to be cached copies (see Deviations), so this is in effect one run.

| Arm | Known errors caught | False flags | Failed calls | Calls (incl. repeats) | Cost (USD) |
|---|---|---|---|---|---|
| A, whole file | 0 of 5 | 0 | 6 of 12 (every call on the 181-line file) | 12 | 0.005 |
| B, 30-line chunk with 15 lines each side | 1 of 5 (candidate #91) | 0 | 0 of 54 | 54 | 0.058 |

- **The one catch was right for the right reason.** B flagged candidate #91 with a correct note: "not just take the day off" keeps the holiday reading that 休日という意味じゃなくて rules out.
- **Misses:**
  - B kept candidate #84 and #87 ("day off" for お休み), although #91, which rules that reading out, was in the same call. It also kept control #91, which has the same error as candidate #91, and #3103, the wrong-person narration.
  - A kept all 41 lines of file 2 in both versions, #91 included.
- **The check is too timid.** It kept 443 of 444 lines in B and 82 of 82 in A's file-2 calls. No false flags, but almost no catches.

## Deviations

1. **The repeats were not independent.** Every second and third call returned the first call's reply byte for byte (40 of 40 comparable pairs), with 0 output tokens and about 0.1 to 0.7 s latency. That points to a cached reply, probably on the OpenRouter side; it was not investigated further.
   - So the three runs are one run copied.
   - The rule still fails: no run catches #3103, and none catches 2 sense errors.
2. **The whole-file arm could not check the 181-line file.** All six A calls on file 33 failed with `gave up after 5 attempts: network`, twice each. The likeliest cause is `timeout_s` 300 with reasoning on high, since a 30-line chunk already took 30 to 57 s and 4 to 7k output tokens.
   - By the protocol, those lines count as keep.
   - On this runner, a whole-file check of a normal-length file does not finish.

## What this says

- A flag-only checker on DeepSeek with this prompt barely flags at all; it caught 1 of 5 known meaning errors. This matches Part E (8 of 20) and the re-review variants: a checker told to keep when unsure keeps.
- Whole file against chunk is not settled. Whole file failed on length before it could be compared, and the 41-line file gave A nothing either.
- A less timid prompt would be tuned to these same known errors, which the prompt author already knew. Any retry needs fresh files with fresh known errors.

No further run is scheduled. The owner decides whether to try a different runner or prompt.

## Amendment 1 run: Gemini (`vertex-gemini-3.8-flash`), same files and prompt

All 66 calls answered. None failed, and the request tag made every call distinct: every reply took 2 to 61 s of real generation.

The whole-file calls on the 181-line file took 25 to 61 s each, so the 600 s timeout was not needed. Cost was not reported.

| Arm | Known errors caught | Other flags | False flags |
|---|---|---|---|
| A, whole file | 0 of 5 in every run | candidate #75 in 1 of 3 runs | 0 |
| B, chunk | 0 of 5 in every run | candidate #75 in 2 of 3 runs | 0 |

- **Both arms fail the frozen rule:** no run catches #3103 or any sense error.
- **Candidate #75, labelled a real but minor error** (blind to arm; the owner may overrule):
  - The Japanese is 一日寝て過ごして, which here means spending the day in bed.
  - Lines 72 to 74 have her stay in bed while her brother talks with her, so "spends the whole day sleeping" does not fit.
  - Control's #75 has the same English and was never flagged.
- **Gemini kept 443 to 444 of 444 lines in every run.** Like DeepSeek, it flags almost nothing.
- **Not scored:** line #76 in both versions has the same "not just a day off" pattern as #91, the one DeepSeek caught. It was outside the meaning gate's sampled windows, and neither runner flagged it.

## Overall

Two runners have now been tried in both arms. Between them they caught 1 of 5 known errors and raised 0 false flags.

A flag-only check with this prompt is too cautious on both families to help. Raising its catch rate would mean a bolder prompt, measured on fresh files with fresh known errors, and its false flags counted again.

## Amendment 3 run: the question test on agy `gemini-3.8-flash-medium`

Amendment 2's first attempt on `vertex-gemini-3.8-flash` sent nothing: every call got HTTP 403 "Spend cap breached" from the Vertex provider. Any project stage on that runner fails the same way until the cap is raised.

On agy all 81 calls succeeded, with no split prompt and no failure. Over 3 runs the model wrote 918 questions; every one was answered, and 8 answers differed from the key.

| Run | Known errors caught | False flags |
|---|---|---|
| r1 | 0 of 5 | 4 |
| r2 | 0 of 5 | 4 |
| r3 | 0 of 5 | 0 |

**Result: fail.** No run caught any of the 5 known errors.

**All 8 mismatches were false flags.** In each one, the reader answered "Not stated" for a correct idiomatic or kept-honorific line: 以心伝心 as "on the same wavelength", 『阿姉ちゃん』 kept as "Ane-chan", and 話が一段落した as "with that settled".

**Why it missed:** the questions on the known lines asked about the gist, and the erroneous English still gives the keyed answer.
- **#84 and #87:** "What does Brother declare?" has the key "a time to rest". A reader of "It's a day off" picked that too.
- **#91:** the key itself ("not merely a calendar holiday") matches the error's own "not just take the day off".
- **#3103:** the question was "why is he surprised", not "who hadn't said it", so the wrong referent was never asked about.

## Overall (all three methods)

| Method and runner | Known errors caught | False flags per run |
|---|---|---|
| Flag-only check, DeepSeek | 1 of 5 | 0 |
| Flag-only check, Gemini | 0 of 5 | 0 |
| Question test, agy Gemini | 0 of 5 | 0 to 4 |

These five errors sit below what any of the three automatic checks noticed. Two are word-sense nuances that an English reader takes as the right meaning, and one is a referent that the generated questions never asked about.

Where the five came from:
- **Four were made by the shipped stack.** Candidate #84 and #87 came from the recompose Fluency, and candidate #91 and #3103 from the stack's Draft.
- **Control's #91 came from the control's own redraft.**
- **The earlier live translation had all five lines right.**

Preventing them at the source is the remaining lever. No further checker run is scheduled.
