# Address candidates led by the word before

Date: 2026-12-22. Found on `one-night-after`: Reference job 37 (2026-12-21) sent 14 terms such as いおにいさん, かおにいさん, でもおにいさん and っておにいさん to the scan runner, which declined all of them. Earlier runs did the same (もおにいさん, とおにいさん, はおにいさん, 2026-12-17). Each one takes one of the 200 places a run asks about (`CAP`), and once the runner declines one, the next one below the cap takes the free place on the next run.

## What happens today

`candidates._ADDRESS` takes up to 5 hiragana, then one or more honorifics. A hiragana address that sits right after another hiragana word takes the end of that word too: in でもおにいさん the prefix is でもおにい. `_address_variants` then keeps every tail of the prefix of 2 or more characters (でもおにいさん, もおにいさん, おにいさん, にいさん), and `_unshadowed` drops a tail only when a longer variant holds exactly the same lines. A frequent term (おにいさん, 738 lines) is preceded by many different words, so each one-word head holds its own set of lines; each that reaches `MIN_LINES` (5) becomes a candidate.

## Measured (read-only, every live project, 2026-12-22)

Hiragana address candidates of 5 or more lines whose head is the end of the word before, under the rule in "Change" below:

| Project | Dropped | Examples (lines; the tail and the lines where it starts a word) |
|---|---|---|
| rearohx3-2 | 71 | はなずなさん 30, はのぶくん 24, ておにーちゃん 15 (なずなさん 541, のぶくん 786, おにーちゃん 522) |
| galpapa | 46 | はおじさん 84, もおじさん 60, におじさん 51, でもおじさん 26 (おじさん 1,496) |
| rearo | 35 | はのぶくん 15, よのぶくん 15, はなずなさん 10 (のぶくん 617, なずなさん 100) |
| one-night-after | 18 | もおにいさん 12, とおにいさん 9, でもおにいさん 5 (おにいさん 608) |
| anemoi | 15 | がたくさん 30, のおとーさん 14, のおじいさん 7 |
| dc5 | 12 | のあたしちゃん様 11, このあたしちゃん様 8, がたくさん 25 |
| others | 24 | dc5fl 5, niizumalc 5, toriko 5, dc5t4lm 4, jktm 3, tengoku-no-vinea 2 |

221 in all, against 457 hiragana address candidates kept. Every dropped term read by hand is a particle, a verb or adjective ending, or a short word (この, それで, じゃあ) in front of a term the project also has on its own. Copies (`*-orig`, `*-pn`, `*-2b`, `*-test`, `dc5v2`) were left out.

## Change

"Hiragana" below means `[ぁ-ゖー]` (small kana, っ and ー included), the class `_ADDRESS` already uses.

In `candidates.py`, `_collect_terms` applies the rule itself, before it returns, so every caller of `find_candidates` gets it:

1. While it collects `_ADDRESS` variants, it also keeps, per variant, the set of line ids where the variant **starts a word**: the variant is at the start of the line, or the character before it is not hiragana. A line counts once per variant, even if it holds the variant both at a word start and inside a run. A variant cut from the middle of a match is always preceded by hiragana, so only the whole match (the longest prefix, i = 0) can start a word.
2. After `_unshadowed`, an address term `v` is dropped when it splits into a head `h` (one or more characters) and a tail `w` such that:
   - the first character of `v` is a true hiragana letter (`[ぁ-ゖ]`, ー excluded: a katakana stem such as リー ends in ー, and リーにいさん is no cut term), and the last character of `h` and the first character of `w` are both hiragana;
   - the last character of `h` is not お or ご;
   - `w` is in the address terms left by `_unshadowed` (a `_KINSHIP_ADDRESS` match never qualifies: it starts with kanji or katakana);
   - `w` starts a word in at least `max(MIN_LINES, len(lines of v))` lines.

   Every decision is taken against the set `_unshadowed` returned, once; a term dropped by the rule still serves as `w` for a longer one (のはおじさん against はおじさん).

Only the address kind changes. Kanji and katakana candidates, `is_name`, `skip`, `settled`, `min_lines_for` and `CAP` are unchanged. Proposals already made for these terms (all declined on `one-night-after`) stay as they are.

Callers that see the change:

- `prepare.py` (the Reference run): the intended one.
- `context_evidence.py` (the Context line's facts): its top terms lose the same noise.
- `audit.py` `audit_candidates` (the term audit): it passes translated lines only, so word starts are counted over those, and on a half-translated project the rule drops less. Its cap is `None`, so it gains no places, only fewer noise terms.
- `family_detect` only mirrors `_collect_terms`'s line skips; no change.

The measure above is this exact rule (tails looked up in the address terms after `_unshadowed`, one pass). A first version without the first two conditions also dropped お兄さん, お父さん, お母さん, お姉ちゃん, お義母さん and お嬢ちゃん (the first condition keeps them: their tail starts with kanji) and おじいちゃん (the second keeps it: its head is お).

## Accepted

- **Overlapping hiragana names.** On rearo, しのぶくん (6 lines) is dropped against のぶくん (617 lines starting a word); かのんちゃん against のんちゃん, まゆみさん against ゆみさん or ゆりかさん against りかさん would go the same way when the shorter name is the more frequent. When the longer name is a character the name filter drops the term anyway; otherwise it is lost until added by hand or as a character. None of the 221 measured drops is such a name.
- **A hiragana name with a hiragana kinship form, and kinship compounds.** ゆきおにいちゃん (h ゆき) and ひいおじいさん (h ひい) are dropped when おにいちゃん or おじいさん starts a word more often. Hiragana kinship nicknames are already outside the scan's aim (see "Kinship addresses and shortened names"). みおにいさん is kept only because its head ends in お. None of these is in the measured drops.
- **"Starts a word" counts a kanji before it.** 私はおじさん counts はおじさん as starting a word, so a particle-led tail (はおじさん, 32 such lines on galpapa) can drop a longer one (のはおじさん). It only drops more particle-led terms.
- **A term that never starts a word keeps its heads.** If a project's おじさん always follows a particle, no tail has enough word-start lines and the heads stay candidates, as today.
- **Other hiragana address noise is not covered:** 様 read as "manner" (した様, その様, ている様: about 10 terms each on hpywkd and niizumalc), ていくん (ていく + ん), たくさん ("a lot"), びくんびくん. The runner declines them; a later rule could take them.

## Tests (`tests/translation/test_candidates.py`)

- 10 lines 「おにいさん、待って」, 3 lines 「でもおにいさん、待って」 and 3 lines 「ってもおにいさん、待って」: おにいさん is a candidate; もおにいさん (6 lines, not shadowed because its lines come from two heads) is not.
- 10 lines 「おにいさん」 and 5 lines 「はおにいさん」: はおにいさん is not a candidate (boundary: 10 word starts against max(5, 5)).
- 10 lines 「じいちゃん」 and 5 lines 「おじいちゃん」: おじいちゃん stays (no cut after お).
- 10 lines 「兄さん」 and 5 lines 「お兄さん」: お兄さん stays (a kanji tail is never cut).
- 10 lines 「おじさん」 and 5 lines 「あーおじさん」: あーおじさん is not a candidate (ー is hiragana for the rule).
- 6 lines 「のぶくん」 and 10 lines 「はのぶくん」: はのぶくん stays (its tail starts a word in fewer lines than it has).
- Existing tests unchanged.

## Field check

After deploy, a Rescan of `one-night-after` (Reference and Judge on `codex-gpt-6.2-sol`): none of the 18 terms in the table (もおにいさん, とおにいさん, ... でおにいさん) is a candidate, and the job summary's `candidates` is lower than job 37's 359.
