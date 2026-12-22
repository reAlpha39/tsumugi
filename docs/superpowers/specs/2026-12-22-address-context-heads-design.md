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

In `candidates.py`, `_collect_terms`:

1. While it collects `_ADDRESS` variants, it also records, per variant, the lines where the variant **starts a word**: the variant is at the start of the line, or the character before it is not hiragana (`[ぁ-ゖー]`).
2. After `_unshadowed`, an address variant `v` is dropped when it splits into a head `h` (one or more characters) and a tail `w` such that:
   - the last character of `h` and the first character of `w` are both hiragana;
   - the last character of `h` is not お or ご (おじいちゃん is not じいちゃん with a head お; お/ご forms stay whole, as on 2026-12-17);
   - `w` is itself an address variant;
   - `w` starts a word in at least `max(MIN_LINES, len(lines of v))` lines.

Only the address kind changes. Kanji and katakana candidates, `_KINSHIP_ADDRESS` matches (their prefix is kanji or katakana), `is_name`, `skip`, `settled`, `min_lines_for` and `CAP` are unchanged. Proposals already made for these terms (all declined on `one-night-after`) stay as they are.

The second condition was added after the first measure: without it, お兄さん (anemoi, dc5fl), お父さん, お母さん, お姉ちゃん, お義母さん, お嬢ちゃん and おじいちゃん were dropped against 兄さん, 父さん and the rest.

## Accepted

- **A hiragana name that ends in a frequent term.** On rearo, しのぶくん (6 lines) is dropped against のぶくん (617 lines starting a word). If しのぶ is a character the name filter drops the term anyway; an unknown hiragana name of this shape is lost until it is added by hand or as a character.
- **"Starts a word" counts a kanji before it.** 私はおじさん counts はおじさん as starting a word, so a particle-led tail (はおじさん, 32 such lines on galpapa) can drop a longer one (のはおじさん). It only drops more particle-led terms.
- **A term that never starts a word keeps its heads.** If a project's おじさん always follows a particle, no tail has enough word-start lines and the heads stay candidates, as today.
- **Other hiragana address noise is not covered:** 様 read as "manner" (した様, その様, ている様: about 10 terms each on hpywkd and niizumalc), ていくん (ていく + ん), たくさん ("a lot"), びくんびくん. The runner declines them; a later rule could take them.

## Tests (`tests/translation/test_candidates.py`)

- 5 lines 「おにいさん、待って」 and 5 lines 「でもおにいさん、待って」: おにいさん is a candidate, でもおにいさん and もおにいさん are not.
- 10 lines 「じいちゃん」 and 5 lines 「おじいちゃん」: おじいちゃん stays (no cut after お).
- 10 lines 「兄さん」 and 5 lines 「お兄さん」: お兄さん stays (unchanged お + kanji).
- 20 lines 「みなさん」 and 5 lines 「ゆきなさん」: ゆきなさん stays (its tail きなさん never starts a word).
- 6 lines 「のぶくん」 and 10 lines 「はのぶくん」: はのぶくん stays (its tail starts a word in fewer lines than it has).
- Existing tests unchanged.

## Field check

After deploy, a Rescan of `one-night-after` (Reference and Judge on `codex-gpt-6.2-sol`) proposes no term ending in おにいさん other than おにいさん itself, and its job summary's `candidates` is lower than job 37's 359.
