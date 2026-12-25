# Relationship facts on characters: protocol (2026-12-11)

Experiment only. No product code, template or project changes.

## Question

On 2026-12-11 one note per character (由岐子 is 瑞花's real name) fixed all eight lines Draft had wrong. Can the same shape, code-picked evidence plus one model call, give characters correct family and household facts (who is whose mother, grandchild, master) without wrong ones?

This measures fact quality only. Whether a fact changes Draft is not measured here; the 2026-12-11 redo only shows that character notes reach Draft.

## Material

The pre-job-41 dc5fl copy (`dc5fl-try.db`, read-only). The finder (`.superpowers/story-notes/rel_find.py`) takes lines where a character's name, with an optional honorific or 家, is followed by の and a family or household word (母, 父, 姉, 妹, 兄, 弟, 娘, 息子, 祖母, 祖父, 孫, 叔母, 伯母, 婚約者, 夫, 妻, 嫁, 当主, 使用人, メイド, 執事, 従者 and a few more), keeps characters with at least 2 such lines, and gives up to 6 hits each with 2 lines around them.

Measured before any call: a looser finder (kinship word anywhere near two names) gave 60 pairs of ordinary school talk, so it was dropped. The possessive finder gives **6 characters, 29 hit lines**: あいか (13, あいかのお母さん), 白河 灯莉 (5), 玖星 創眞 (5, 創眞の孫), 桜来 瑞花 (4, 瑞花の父/お母さん), 八坂 愛乃亜 (3, 愛乃亜の妹/兄), 由岐子 (2, 由岐子さんの娘). That small number is itself a finding: most relationships in this game are shown by address (お母様, お姉ちゃん), which this finder does not read.

## Calls

- Prompt: `REL_SYSTEM` in `.superpowers/story-notes/win/story_harness.py`, frozen by hash; 2 batches of 3 characters.
- Same arms, timing and retry as the scene-notes protocol: `vertex-gemini-3.8-flash` after job 42, `gemini-4-neon-high` after the agy reset; 3 runs each (12 calls).

## Labelling

Facts are pooled with run and arm hidden. Claude labels each fact against its evidence lines and the scenes they come from:

- **correct**: stated by the lines, and new (not in the character's notes);
- **known**: correct but already in the notes;
- **wrong**: not stated, or wrong about who is who.

## Rule

- **Per arm, all 3 runs together:** at least 80% of non-known facts correct, at most 2 wrong, and at least 5 distinct correct facts across the runs.
- **If an arm passes:** write a spec for relationship facts as Reference proposals (like `identity`), with the finder widened only after its own dry run.
- **If both fail:** stop; character facts stay manual or from VNDB.
- Reported: facts per character, which characters gave none.
