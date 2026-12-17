# Glossary candidates cut from a longer word

Date: 2026-12-17. Found on `one-night-after` (Rescan job 11, Reference on `codex-gpt-6.2-sol`): two of the three flagged glossary proposals were candidates the finder cut from a longer word. Reviewed by sonnet, then opus twice (all three reviews folded in; the third ran the changes on a scratch copy against the backend suite: 6,985 passed, only the known failures).

## What happened

- **姉ちゃん (#686).** The address pattern in `app/translation/candidates.py` takes a kanji prefix as `[一-鿿々]{1,4}` before an honorific, so the お of お姉ちゃん is left outside and every お姉ちゃん line counts as 姉ちゃん. Four of the five samples held お姉ちゃん, one bare 姉ちゃん (#25581). The runner wrote Onee-chan for the key 姉ちゃん; the judge wanted Nee-chan; both are right for one form only. The base style guide already tells the two apart (`兄さん is Nii-san, お姉ちゃん is Onee-chan`).
- **責任取 (#1044).** `_KANJI` (`[一-鿿々]{2,}`) cuts 責任取る at its okurigana, giving 責任取 in 8 lines. The finder cannot tell this from a real term cut the same way (魔法使 from 魔法使い), so the runner decides, and the scan prompt invites it: "Propose an entry only when a fixed rendering matters: ... recurring phrase, ...". The runner called it "the recurring promise" and proposed "I'll take responsibility", an everyday phrase that would make glossary QC warn on every line Fluency words differently.

## Changes

### 1. The address pattern keeps a お or ご prefix

In `candidates.py`, three edits:

1. **`_ADDRESS`'s kanji alternative becomes `[おご]?[一-鿿々]{1,4}`.** The hiragana and katakana alternatives are unchanged (おにいちゃん, ごしゅじん様 are read as before). お sits outside the `{1,4}`, so a prefix is up to 5 characters. お姉ちゃん, お兄ちゃん, お母さん, お嬢様, お客様, ご主人様, お前さん are found whole, also after a particle or word (とお姉ちゃん, ねえお姉ちゃん). `_address_variants` keeps its rule: a two-character prefix (お姉) stays whole; a longer one (ご主人) also gives its tails (主人様).
2. **`_unshadowed` compares line ids, not counts:** a tail is dropped when a longer variant ending with it holds exactly the same lines (`lines_by_variant.get(tail) == ids`; each line adds a term once, in line order, so list equality is set equality). Before this change a tail was always built from the same matches as the longer form, so equal counts meant equal lines; now bare 姉ちゃん counts only its own lines, and 5 お姉ちゃん plus 5 different 姉ちゃん lines would otherwise drop 姉ちゃん. Every old case keeps its result except a longer address whose tail occurs equally often on other lines (長兄さん and 兄さん), which now keeps both, as it should have.
3. **The kanji kind skips a run that is the body of a お/ご address.** `_KANJI` also matches 主人様 inside ご主人様 and 嬢様 inside お嬢様 (様, 君, 先輩 and 先生 are kanji), and `find_candidates` unions the kinds, so the bare form would be proposed beside the prefixed one. In `_collect_terms`, a kanji run is left out of the kanji kind when `start > 0 and text[start - 1] in "おご" and _ADDRESS.fullmatch(text[start - 1 : end])`. 5 ご主人様 lines give ご主人様 only; 5 お嬢様 lines give お嬢様 only; a run longer than the address keeps its kanji term (お姉様方 gives お姉様 and 姉様方, お嬢様学校 gives お嬢様 and 嬢様学校); ご飯, お茶 and a bare ご主人 are unchanged. No kanji term found today is lost: the skip fires only when the address kind supplies the お/ご form.
4. **A お/ご form of a known name stays out.** `name_term_filter` strips honorifics but not a leading お/ご, and its fallback ignores one-character keys (`MIN_MENTION_KEY` 2), so with a character keyed 姉, 母 or 雪 the new pattern would propose お姉ちゃん, お母さん or お雪さん (measured: old `[]`, new all three). `find_candidates` therefore also drops an address term whose first character is お or ご, whose second is a kanji, and whose rest passes `is_name(term[1:])`. Speaker tags such as 姉, 母, 兄 and 父 are common, so this matters on many projects.

Effects:

- Bare 姉ちゃん is its own candidate, counted on its own lines, proposed only if it reaches `MIN_LINES` (5). A stem of two or more kanji still counts its prefixed lines in its tail (5 ご主人様 plus 5 主人様 gives 主人様 with 10, ご主人様 with 5); harmless.
- **Split counts.** A word in 4 お-lines and 4 bare lines used to be one candidate of 8; now it is two of 4 and neither is proposed. Accepted: a form of address under 5 lines of its own is rarely worth an entry, and Draft still follows the base guide's sibling rule. The term audit loses such terms the same way.
- **A hiragana word ending in お or ご before a kanji name is misread**: あお田さん gives お田さん (before: 田さん). Accepted as rare: a lookbehind would also break とお姉ちゃん and 私はお姉ちゃん. Edit 4 drops it when 田 is a known name.
- Both entries can live together: glossary QC, the Fluency guard and the prompts' glossary list read `source_mentioned` with every other entry as `longer_terms` (`qc/rules.py:179`, `fluency.py:133`, `names.py:110`, `glossary_forms.py:178`), so with both entries an お姉ちゃん line matches only the お姉ちゃん entry. With only a 姉ちゃん entry nothing changes: it still matches お姉ちゃん lines by substring, so existing projects see no QC or Triage churn.
- The term audit's samples (`audit_terms`) still match a candidate by substring, so a bare 姉ちゃん audit term is shown お姉ちゃん lines too. Accepted: it matches how QC reads a lone 姉ちゃん entry.
- The Context line's frequent-terms list (`context_evidence.py`, which also calls `find_candidates`) shows お姉ちゃん and 姉ちゃん as separate terms with their own counts.
- Other readers of the address kind are unaffected: family-name and identity detection, `prepare_evidence` (its own regexes), character proposals and speaker naming read `plain_text` or the `Candidate` type only. `name_term_filter` is unchanged; edit 4 covers what it misses.

### 2. A project that settled the bare form is not asked for the prefixed one

`find_candidates` gains `settled: AbstractSet[str] = frozenset()`. It drops an address candidate whose first character is お or ご, whose second character is a kanji, and whose rest (`term[1:]`) is in `settled`.

One helper, `settled_keys(db, entries)` in `prepare.py`, gives the set: the glossary's source terms, and the keys of glossary and term-audit proposals that are pending, flagged, accepted or declined. Only the owner's rejection of the bare form lets the prefixed form be asked; the owner may have refused it because it mixed the two forms. Both the Reference run (`_plan`, read after `include_declined` deletes declined glossary rows, `prepare.py:964-966`, so a run asking for declined terms again asks for both forms) and the term audit (`audit_candidates`, beside `audit_skip_keys` and `is_covered`) pass it. Counting declined keys matters: the new pattern also finds ご苦労様, ご馳走様, ご愁傷様 and お陰様, whose bare keys (苦労様, ...) the runner or the audit's "not a term" (`declined`, `audit.py:392`) has most likely already refused; without it every existing project would be asked them once.

On `one-night-after`, where 姉ちゃん is a flagged proposal, neither the next Rescan nor the next Audit terms run proposes お姉ちゃん; the owner settles 姉ちゃん with its forms. The only new proposals on an existing project are お/ご forms whose bare form was never a candidate, or was rejected by the owner.

### 3. The scan prompt narrows "recurring phrase" and names the cut verb

In `prepare.py` `SYSTEM`:

- "recurring phrase" becomes "a catchphrase or coined phrase a character owns".
- After "Never propose ordinary words, ordinary loanwords, or sound effects." add: "An everyday phrase needs no entry even when it recurs, and neither does a fragment cut off one (責任取 from 責任取る); a coined or setting-specific word cut before its okurigana is still a term (魔法使 from 魔法使い)."

The judge prompt, the term audit prompts and every pipeline prompt are unchanged. `SYSTEM` is a code constant, not a `PromptTemplate` row, so no stored template is upgraded.

## Not changed

- No new judge verdict. A judge that could decline would catch these without the owner, but it could also decline real terms; today such a proposal reaches the owner as a flag at worst.
- The kanji pattern is unchanged: dropping runs that end before hiragana would also drop 魔法使い-type terms.
- No existing proposal or entry is touched. The three flagged proposals on `one-night-after` are the owner's to settle by hand.

## Tests

`tests/translation/test_candidates.py`:

- five 「お姉ちゃん」 lines give お姉ちゃん and no 姉ちゃん;
- five 「お姉ちゃん」 and five 「姉ちゃん」 lines give both, each with five lines; the same for お姉様 and 姉様;
- four 「お姉ちゃん」 and four 「姉ちゃん」 lines give no candidate;
- five 「ご主人様」 lines give ご主人様 only; five 「お嬢様」 lines give お嬢様 only;
- 「とお姉ちゃん」 and 「ねえお姉ちゃん」 give お姉ちゃん;
- 「あお田さん」 gives お田さん (pins the accepted misread);
- 「おにいちゃん」 is found as before;
- `_unshadowed` keeps a tail with the same count on different lines and drops one on the same lines;
- with a character keyed 雪, five 「お雪さん」 lines give no candidate; with a character keyed 姉, five 「お姉ちゃん」 lines give none;
- お姉ちゃん is dropped when 姉ちゃん is in `settled`; 姉ちゃん is not dropped when お姉ちゃん is; おにいちゃん is not dropped when にいちゃん is (second character not kanji);
- the existing 兄さん, あたしちゃん様 and every-honorific tests pass unchanged.

`tests/translation/test_prepare*.py`:

- `SYSTEM` holds the new sentence and no longer says "recurring phrase";
- with five お姉ちゃん lines, a prepare run proposes no お姉ちゃん when 姉ちゃん is a flagged or declined glossary proposal or a pending audit proposal, and proposes it when 姉ちゃん was rejected;
- with five ご苦労様 lines and a declined 苦労様 (glossary, or audit "not a term"), no ご苦労様 is proposed;
- an Audit terms run on translated お姉ちゃん lines proposes no お姉ちゃん when 姉ちゃん is a flagged glossary proposal.

## Field check

All on copies; never `open_db` on a live project while the server runs. Copy `one-night-after`'s `project.db` and open the copy with `GT_CONFIG_DIR` pointed at a temp folder.

1. **Candidate diff (no model).** Run `find_candidates` on the copy with the old code (a worktree at `main`) and the new code, empty `skip` and `settled` and the project's `name_term_filter(characters)`; list every term whose count changed as `old -> new`, the terms that appear, and the terms that fall below 5 and go away. Then with the live skip sets: お姉ちゃん is absent.
2. **Prompt (model).** Freeze two glossary batches from the copy by hand, with `skip` built without the three flagged keys:
   - **Target:** 責任取, two or three other kanji runs from the copy's candidates that are cut from an everyday verb or adjective phrase (the new sentence names 責任取 itself, so it alone would only test recall), the next candidates by count up to ten, and one cut setting noun from another project's candidates (for example dc5fl's) as a control.
   - **Regression:** up to ten glossary terms the owner accepted on `one-night-after`, with at least one phrase-type entry if the project has one, taken out of `skip` and out of the `entries` passed to the request (otherwise "Existing glossary entries" in the header lists them and both arms decline them as duplicates).

   Samples come from `ReferenceEvidence(by_id, config).glossary(c, sample_limit(c, by_id))`, as the run takes them; the request from `glossary_request(...)`; the old arm is `dataclasses.replace(request, system=OLD_SYSTEM)`; the runner from `prepare_runner_for(settings, project)`, with the live `settings.json` copied into the temp `GT_CONFIG_DIR` (keys stay in the keyring). Send each batch 5 times per arm on `codex-gpt-6.2-sol` (a codex runner, the one that made the proposal; Codex logs in on one machine at a time, so run it on the Windows box) unless the owner picks another runner (then the result says so; not agy: some samples come from h-scene files). The old arm must propose 責任取 at least once, or the check shows nothing. Bar: 責任取 proposed in 0 of 5 new runs; each other cut-verb fragment the old arm proposed at least once proposed in at most 1 of 5 new runs (with none proposed by the old arm, the result says the check covered 責任取 only); the cut noun proposed in every new run where the old arm proposed it; no accepted term declined by the new arm more often than by the old. Report every other propose/decline that differs between the arms.
3. Backend suite: the known failures only.

## Amended after the field check (2026-12-17)

Field check on a read-only copy of `one-night-after` after deploy (`0b79073d`):

- **Candidate diff passed.** With the project's name filter and no skip, the お/ご forms replaced their bare forms (姉ちゃん 12 became お姉ちゃん 10, bare 姉ちゃん 2; 姉さん 34 became お姉さん 34; 兄さん 11 became お兄さん 10; 客様 24 became お客様 24; 嬢さん 5 became お嬢さん 5; 嫁さん 7 became 5). お客さん (28) is dropped as a known name: it is a speaker tag. 爺ちゃん (6) went away on a 4 + 2 split, as ruled. With the live skip sets, お姉ちゃん, お姉さん, お兄さん and お客様 are not proposed.
- **The prompt as specified failed its regression bar.** Same frozen batches, 5 runs per arm on `codex-gpt-6.2-sol` (Windows desktop session, as a hidden scheduled task: Codex is not visible over SSH). 責任取 was proposed in 3 of 5 old runs and 0 of 5 new. 頑張, 出来, 美味 and 可愛 were never proposed by either arm, so only 責任取 was tested. The cut-noun control 魔法使 was proposed 5 of 5 in both arms. But the owner's accepted terms were proposed 18 of 50 times against 23 of 50: ノーコメント, 攻略 and 初詣 each fell from 2 of 5 to 0, and 出張店舗 from 4 to 2.
- **Variant C, adopted by the owner.** It keeps "recurring phrase" and adds only: "A fragment cut off an everyday verb or adjective phrase (責任取 from 責任取る) needs no entry; a coined or setting-specific word cut before its okurigana is still a term (魔法使 from 魔法使い)." 5 runs each: 責任取 0 of 5, 魔法使 5 of 5, accepted terms 31 of 50. Only 初詣 still fell (2 to 0, within the noise of five runs).

Change 3 above is replaced by variant C.
