# Route review on DeepSeek and on agy: what was measured

2026-12-28, 21:00 to 21:30, on copies only. The question: can Route review run on an API runner and on agy, and does
DeepSeek find in a route what Sol finds there?

## DeepSeek V4.1 Flash through OpenRouter (reasoning high)

The same text as in the unseen-files test of the same day (project `one-night-after`, `tukiko_a_06` to `tukiko_a_ep`,
1,760 lines, as they stood before Sol's session), read by the app's own Route review stage. 35 of these lines were
labelled wrong then: 18 clear mistakes and 17 probable ones. The labels were given blind. Of the ten texts DeepSeek
wrote, three were known from that test; Claude read the other seven, and not blind.

| | DeepSeek, one run | Sol, first of two runs |
|---|---|---|
| Lines changed, by their letters | 10 | 145 (157 with punctuation) |
| Clear mistakes repaired, of 18 | 4 | 18 |
| Probable ones repaired, of 17 | 1 | 16 |
| Made worse | none clearly; #28895 ("repeated a year for college" for a year lost before it) is slightly wrong now, and #29201 reads worse | 1 |
| Cost | about $0.32 at Google's list price | 17.0 Sol credits |

- **It finds about one mistake in seven.** Most messages came back with nothing to change. All five repairs were about who
  a sentence speaks of, or a remark read wrongly. It fits the test of 2026-12-25, where it caught 10 of 65 real errors
  in Re-review.
- **Nothing broke:** 26 calls, none failed, no line lost, 16 minutes. The session read 2.66 million tokens, 2.35 million of
  them from the cache; the cache was missed once in the middle, which cost 120,000 tokens. It wrote 131,000.
- OpenRouter reported a cost of 0 for every call, so the price above is worked out from its price list.
- The Sol and DeepSeek runs did not start alike: Sol's session was the test script's, DeepSeek's the app's.

**Meaning for use:** with DeepSeek as the Review runner, Route review keeps nearly everything Luna wrote. This run was the
stage alone, so its lines stayed drafted. In a whole run the lines a route keeps are accepted when QC finds nothing, and
skip Review, Re-review and Escalate; a test runs that with an API and an agy runner. The log then shows many lines kept,
as it does for a good route, so nothing on the screen tells the two apart.

## agy (`gemini-4-hydrogen-medium`)

Only the connection was checked, on the Windows box, with invented text and one real message.

- One `agy acp` process answered several messages in one session, and the later ones read the earlier text from the cache
  (27,649 of 31,797 tokens). A tool was asked for and refused, and no file was written.
- **It cuts a long prompt.** The first real message, 245,000 bytes, arrived without its end; one answer said
  "truncated 53730 bytes". Splitting the text into blocks of one prompt did not help; two prompts in one session arrived
  whole. After the change a start of 230,000 bytes arrived whole, with both words hidden in it.
- When agy refuses a part, or answers it with nothing, the message fails there. Seen only in tests with a stand-in.
- **Quota:** all of this took 18 points of the week's limit for about 200,000 new tokens. The run over a whole route was
  stopped for that reason after one message, so **nothing is known about how well agy finds mistakes in a route.**
