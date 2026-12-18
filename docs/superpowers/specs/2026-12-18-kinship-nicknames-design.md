# Kinship addresses and shortened-name nicknames

Date: 2026-12-18. Found on `one-night-after`: 月ねえ (Tsuki-nee, for 久保寺 月子) is in 1,854 lines, but the glossary has no row for it, no proposal ever named it, and the Characters tab does not show it under 月子. Research on Japanese address forms is in `/Users/spica/Downloads/research-output.md` (owner's research agent, 2026-12-18; not in the repo). Phase 1 takes two of its rules: multi-mora kinship suffixes (its Tier 1) and the bare ねえ forms with a kanji or katakana stem (its Tier 3, item 7), the second ungated because the measure below found one false hit in all projects. Reviewed by opus (findings folded in).

## What happens today

1. **The scan never finds kana kinship suffixes.** `candidates._ADDRESS` takes a prefix and one or more of `HONORIFICS` (様, ちゃん, さん, くん, 君, 先輩, 先生). ねえ and the ねえ/にい + ちゃん/さん/さま forms are not there, so 月ねえ is no address candidate. On its own, 月 is one kanji, below `_KANJI`'s two. A kanji-written kinship form (雪姉) is already found, as a two-kanji run.
2. **A shortened name has no owner.** `person_names.owners()` matches a term, with honorifics stripped, against a character's name parts, joined name and aliases only. 月 is none of 月子's keys, so 月ねえ would belong to no one even as a glossary row. The same holds today for 創君 on `dc5`, `dc5fl` and `dc5fl-test`: an accepted `other` entry (Sou-kun, from 玖星 創眞) that never shows on the Characters tab.
3. `person_names.MATCH_HONORIFICS` adds 姉, 兄, 殿 and 嬢 but no kana kinship form, so `strip_honorifics("月ねえ")` leaves it whole.

## Measured (read-only, every live project, 2026-12-18)

A shortened kanji name (a strict kanji prefix of a set character's kanji name part) followed by a suffix, 5 or more lines:

| Project | Form | From | Lines | Glossary |
|---|---|---|---|---|
| one-night-after | 月ねえ | 月子 | 1,854 | none |
| dc5, dc5v2 | 雪姉 | 雪那 | 883 | an alias of 雪那 already, so covered |
| dc5, dc5fl, dc5fl-test | 創君 | 創眞 | 329, 175, 175 | `other` entry, no owner |
| dc5t4lm | 可さん | 可子 | 21 | none |

The kinship pattern of section 1, exactly as written there, 5 or more lines in any project: 月ねえ 1,854 (one-night-after), 雪ねえ 166 and 尋ねえ 29 (toriko, which has no characters yet), 塁ねーちゃん 6, 六花ねーちゃん 5 and 麦にーちゃん 5 (anemoi), and one false hit, 仕方ねぇ 11 (toriko: 仕方ねえ, "can't be helped", the ねえ of ない). Other noun + ねえ (関係ねえ, 意味ねえ) and sentence-final ねえ (大変ねえ, バカねえ) occur, each under 5 lines in every project. Bare にい (without ちゃん/さん/さま) is left out: it gave only false hits (中にいる, 別にいい 12 lines and 本当にいい 5 on one-night-after, 一緒にい, 奥にぃ) and no real one.

## Changes

### 1. The scan finds kana kinship addresses

In `candidates.py`:

- New tuple `KINSHIP = ("ねえちゃん", "ねぇちゃん", "ねーちゃん", "ねえさん", "ねぇさん", "ねーさん", "ねえさま", "ねぇさま", "にいちゃん", "にぃちゃん", "にーちゃん", "にいさん", "にぃさん", "にーさん", "にいさま", "にぃさま", "ねえ", "ねぇ", "ねー")`, longest first. No bare にい, にぃ or にー.
- New `_KINSHIP_ADDRESS = re.compile(rf"([ァ-ヴー]{{2,6}}|[一-鿿々]{{1,4}})({alternation of KINSHIP})")`. A kanji or katakana prefix only, never hiragana: a hiragana prefix would take 知らねえ, じゃねえ, できねえ; kana nicknames such as つきねえ are phase 2. No lookahead: 月ねえ is followed by に, か, だ, な and ら in about 200 lines, and the に + verb case is gone with bare にい (家にいさせて and 部屋にいちゃ do not match にいさん or にいちゃん).
- In `_collect_terms`, the address kind also takes every `_KINSHIP_ADDRESS` match, whole (no `_address_variants` tails). The kind stays `address`, so `_unshadowed`, `is_name`, `skip`, `settled`, `min_lines_for` and the cap apply as today. 月ねえちゃん lines give 月ねえちゃん here and ねえちゃん from `_ADDRESS` (prefix ねえ, honorific ちゃん), as `_ADDRESS` gives today; `_unshadowed` drops ねえちゃん only when it holds the same lines.

Accepted:

- **Noun + ねえ.** 仕方ねぇ (11 lines, toriko) reaches the scan runner, which should decline it as an ordinary phrase (`english` null). Gating bare ねえ on a known character stem would drop it, and also toriko's 雪ねえ (166 lines), whose character does not exist until speakers are named. If more such hits show up, the gate is the fix.
- **The greedy prefix takes the word before.** `[一-鿿々]{1,4}` matches 流石月ねえ, 一度月ねえ, 多分月ねえ as their own terms: about 13 of the 1,854 one-night-after lines, each under 5 lines, so dropped by `MIN_LINES`. 月ねえ keeps its other lines. Cutting tails would also give 子ねえ from 月子ねえ.
- A hiragana-written name with a kinship suffix is not found (phase 2).

### 2. A shortened given name finds its owner

In `person_names.py`:

- `MATCH_HONORIFICS` gains `KINSHIP` (imported from `candidates`), so `strip_honorifics("月ねえ")` is `("月", "ねえ")` and `strip_honorifics("月子ねえちゃん")` is `("月子", "ねえちゃん")`.
- New `nickname_owners(term, characters) -> list[Character]`: the term has at least one stripped suffix, its stem is all kanji, and exactly one character has a given name (`name_part(c, part) == "given"`: the given part of a two-part name, or the whole name of a one-part character) that is all kanji, starts with the stem and is longer than it. Family parts and aliases do not count. Group speakers (`is_group`) and descriptions (`name_conflicts.is_description`: auto-named from a one-word tag, no family name, no owner edit) are skipped. Returns that one character, else `[]`: no owner when two characters share the stem (月子 and 月美 both give 月); the owner picks with Belongs to.
  - Why given names only: with any name part, a one-kanji stem plus an ordinary honorific maps everyday words onto characters (神様 to 神崎, 姉さん to 姉崎, 主君 to an auto-named 主人公, 王様 to 王子, 母さん to 母親). With the rule above, every measured case still passes: 月子, 創眞, 可子 and 雪那 are given names.
  - Cost: a project whose characters are all auto-named one-word tags (`月子` as speaker, never set in parts) gets no owner until the owner sets the name in parts or edits it. The row still shows, under people without a character.
- `owners()` is unchanged. A full name with a suffix (月子ねえ) is found there, as 月子さん is today.
- New `all_owners(term, characters)`: `owners(term) or nickname_owners(term)`. It replaces `owners` in two places: `owners_of` (unlinked rows) and `prepare._glossary_proposal`'s `category`.
- `tag_person_rows` is unchanged: it runs only when a database first gains `glossary_entry.character_id` (`session.py:72-78`), which every live project already has.
- `name_kind` stays on `owners()`: a shortened-name row is a `nickname`, so the Characters tab lists it under Nicknames and `rename_updates` never rewrites it (Tsuki-nee cannot be rebuilt from a new given name).
- `name_term_filter` stays on `owners()`: a shortened-name term is not dropped as "covered by a name". This is the point of the change: 月子さん's English comes from the name, 月ねえ's does not.

Not changed: `family_detect` (reads bare terms only), `family_names` (compares the stem to the full name), `expected_english` and `name_part` (no part for a nickname, so no Mismatch pill), the frontend (`personRows.ts` reads `owner_ids` and `name_kind`).

### Effects on existing projects

- An existing `person` row with no `character_id` whose term is a shortened given name plus a suffix gains an owner through `owners_of`. None was found in the live projects.
- 創君 on `dc5`, `dc5fl` and `dc5fl-test` stays `other` until moved by hand: `PATCH /api/projects/<slug>/glossary/<id>` with `{"category": "person"}` (entry 5 on `dc5`, 3 on `dc5fl`), done only with the owner's OK at the field check. Then `owners_of` finds 玖星 創眞, and the row moves from the Glossary tab to 創眞's Nicknames. Its English and kind are unchanged, and prompts are byte-identical for `other` and `person` rows (part 1 of person names).
- An existing row of a full given name plus a kana kinship suffix (月子ねえちゃん) moves from `nickname` to `address`, because `owners()` now strips the suffix; `rename_updates` then offers to rewrite its English on a rename, as for 月子さん. `name_term_filter` already dropped such terms (a key inside the term), so the scan is unchanged for them.
- An existing alias ending in a kana kinship suffix (an owner-added つきねえ) now reads as an address, not a name, because `strip_honorifics` strips the suffix; the Characters tab lists it under Address. No rename change (its stem is not a name part).
- The next Reference run on `one-night-after` proposes 月ねえ as `person` (the runner writes the English; the judge may settle it). Accepted, it shows under 月子's Nicknames.
- The term audit and the Context line's frequent-terms list read `find_candidates`, so both see 月ねえ too; it will head the Context line's list on `one-night-after`.
- A project with a character whose full name is a kinship stem (塁 in anemoi) gets no new proposal: `owners()` finds 塁ねーちゃん, and `name_term_filter` drops it, as for 塁さん today.

## Not in phase 1

- Bare にい, にぃ, にー (only false hits measured).
- Kana nicknames from a name's reading (つっきー, なっちゃん, つきねえ), which need the reading (from `given_en` romaji or VNDB).
- Other kanji readings and name readings (恵子 to めぐちゃん), surname blends (キムタク), shortened family names (久ねえ), playful suffixes (っち, りん, たん, ぽん), dialect suffixes (はん, どん), にいに and ねえね. The research rates the playful and dialect ones high false-positive risk, and the measure found none.
- Kanji kinship forms (雪姉): the kanji kind already finds them; `nickname_owners` gives the owner (雪 from 雪那) when they are not already an alias.

## Tests

`tests/translation/test_candidates.py`:

- five 「月ねえ、待って」 lines give 月ねえ (kind address); five 「月ねえに聞く」 lines too;
- five 「月ねえちゃん」 lines give 月ねえちゃん; ねえちゃん is dropped by `_unshadowed` when it holds the same lines;
- five 「ツキねえ」 lines give ツキねえ (katakana prefix);
- five 「知らねえよ」 lines give no 知らねえ (hiragana prefix);
- five lines each of 「家の中にいる」, 「別にいい」, 「中にいっぱい」, 「海にいく」 give no にい term; five 「兄ちゃん、中にいた」 give no 中にい;
- five 「麦にーちゃん」 lines give 麦にーちゃん;
- five 「関係ねえよ」 lines give 関係ねえ (pins the accepted noun + ねえ case);
- an `is_name` that covers 月ねえ drops it.

`tests/test_person_names.py`:

- `strip_honorifics` splits 月ねえ, 月ねえちゃん, 雪姉ちゃん, 麦にーちゃん;
- `nickname_owners("月ねえ", [久保寺 月子])` is [月子]; with a second character 月美 added, `[]`; `owners("月ねえ", ...)` stays `[]`;
- `nickname_owners` is `[]` for 月 (no suffix), つきねえ (kana stem), 月子ねえ (not shorter than the given name; `owners` finds it), and 久ねえ (family part);
- no owner for 神様 with 神崎 真 (family part), 主君 with an auto-named 主人公 (description), 母さん with an auto-named 母親 (description);
- with 深山 ナナ and 久保寺 月子 in the cast, the group speaker ナナ・月子 owns nothing, so 月ねえ still has one owner; a one-part name that is not all kanji (月子の母) owns nothing;
- `owners_of` finds 月子 for an unlinked `person` row 月ねえ;
- `name_kind` of a 月ねえ row is `nickname`; `name_term_filter` keeps 月ねえ and drops 月子ねえ;
- `rename_updates` leaves a 月ねえ row alone when 月子 is renamed.

`tests/translation/test_prepare_job.py`: a 月ねえ candidate's proposal carries `category` `person`.

## Field check

- Rescan `one-night-after` (Reference on its usual runner): 月ねえ is proposed as `person`; Characters lists it under 久保寺 月子's Nicknames; no にい term is proposed.
- The noun + ねえ choice (owner, 2026-12-18: no gate on bare ねえ): a Reference run on `toriko` (it has no characters or glossary yet, so this is its first full run; on a copy if the owner prefers). The runner must decline 仕方ねぇ (`english` null) or the judge flag it. If it is proposed as a term, gate bare ねえ forms on a known stem (the fix named under section 1, "Accepted").
- With the owner's OK, set 創君 to `person` on `dc5` through the API: it moves to 玖星 創眞's Nicknames and leaves the Glossary tab.
- Characters tab in Light and Dark at 896 and 1440 px.
