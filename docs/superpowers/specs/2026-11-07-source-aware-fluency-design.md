# Fluency sees the Japanese

2026-11-07. Asked for by the owner after the naturalness experiments (`docs/records/2026-11-07-naturalness-experiments.md`, experiment 6 and its checks). Changes the Fluency stage of the v1 spec and M3b: Fluency stays a polish of the English, but each line it edits now carries its Japanese source.

## Why

Fluency (M3b) sees only the English. It cannot tell when a smoother sentence drops what the Japanese says, so it drops hedges (ようだ, みたいだ), modifiers, tense and address forms, and Review restores about a fifth of its rewrites (254 of 1,293 on `daunyasan`). Relaxing Review's restore rule was tested and rejected: it let through 22 meaning errors for 9 clear improvements.

On fresh `daunyasan` drafts (eleven 30-line chunks, two runs each, 660 lines per version, `gemini-3.8-flash-medium`, current Review after Fluency, every rewrite blind-judged against its draft):

| | Rewrites | Shipped: clearly better | Shipped: worse or wrong | Shipped: sideways |
| --- | ---: | ---: | ---: | ---: |
| English only (today) | 157 | 21 | 9 | 86 |
| With the Japanese | 96 | 20 | 1 | 51 |

The same gain, about 3% of lines clearly better, with one bad line shipped instead of nine and far less churn. The judge was a model (sonnet), not a bilingual human. The tested request added about 1,300 characters to a 30-line prompt (12,900 to 14,200 on average) and about 4% to the call time.

## What changes

### 1. Each line Fluency edits carries its source

- `build_fluency_request` (`app/translation/fluency.py`) adds `"source"` to every item in `{{lines}}`, right after `"id"`: the line's masked source, the same text Review gets as `"text"` (engine codes as `[[T0]]` tokens, ruby as `《》` hints). Item order stays `id`, `source`, `text`, `speaker`, `term_notes`.
- Nothing else in the request gains Japanese. History and preview stay English only, and the characters and glossary blocks stay English only (no `name_jp`, no `source_term`), because that is what was measured. Showing them is a later question.
- The change is unconditional: every Fluency request, on every runner, carries the source. There is no setting. The owner can still steer the stage through its template.

### 2. A new default Fluency template

- The system prompt becomes the measured one, plus the ruby line every source-reading stage has:

  > You are a bilingual editor polishing a translated Japanese visual novel. Each line comes with its Japanese source.
  > Make each line read like natural spoken or narrated English: fix stiff or overly literal phrasing, calqued connectives and word order, and keep each character's voice and register.
  > Use the Japanese only to keep the meaning, attitude and emphasis right; do not move the English closer to the Japanese wording.
  > Preserve the culture. Keep honorifics, Japanese terms, food, places, customs and references exactly as written, unless the style guide says otherwise. Natural English does not mean Western: never swap a Japanese element for a Western equivalent.
  > Never change the meaning, add or remove information, or explain jokes.
  > Tokens like [[T0]] are engine codes: keep every one, unchanged.
  > Keep most lines; rewrite only when a native reader would notice the English as translated. Use flexible glossary forms when their notes fit.
  > (then `RUBY_RULE`)

  The ruby line was not in the measured prompt; it is the same sentence Draft, Review, Auto-fix and Escalate carry, and without it the model may copy a `《》` hint into the English.
- The user template is today's `FLUENCY_USER` unchanged (with `{{term_rule}}`); the measured requests used it as is.
- The old "If a line seems wrong but you can't fix it without the original, flag it instead of guessing" is gone, because the original is now there. The `flag` action stays in the reply format for what the scene still cannot settle.
- `DEFAULT_TEMPLATES["fluency"]` points to the new text. The name stays "Default fluency".

### 3. Existing projects

- `open_db` upgrades an active Fluency template that is exactly today's default (system and user) to the new default, through `_upgrade_defaults`, the way earlier template changes were rolled out. The old default is kept in `prompt.py` under a `_PRE_SOURCE` name for that comparison.
- An edited template stays as the owner wrote it. Its requests carry `"source"` too; a template that still says "You see only the English" now contradicts the request. `docs/known-limits.md` says so.
- Prompt Studio's Fluency tab uses the same builder (`studio.py`), so its tries show and send the source with no change of its own.

### 4. Unchanged

- Review stays on behind Fluency, with today's restore rule. In the checks, Review restored 23 source-aware rewrites and flagged one: of those 24, 6 were better than the draft, 7 worse or wrong, 11 sideways. It still catches Fluency's mistakes.
- The Fluency guard, QC, the re-review, Auto-fix and Escalate. The Fluency runner slot and its Off default.
- Fluency's reply format and save path.

## Tests

- `tests/translation/test_fluency_request.py`: the chunk line's source now appears in `{{lines}}` as `"source"`, masked like Review's `"text"`. History and preview sources, `name_jp`, `source_term` and glossary notes still do not appear. One test each for a line with an engine code and with a ruby hint.
- `tests/translation/test_fluency_template.py` (or the template-upgrade tests beside `open_db`): an active template equal to the old default becomes the new default; an edited one is left alone; the new default renders with and without the judge (`{{term_rule}}`).
- A pipeline test runs a Fluency chunk through the fake runner and checks the prompt carries the source and the save path is unchanged.

## Field check

On `daunyasan` (Windows box, `agy-gemini-medium` on Fluency):

1. Open the project: Prompt Studio's Fluency tab shows the new default and a try shows `"source"` in each line.
2. Run Fluency then Review on one file that has fresh drafts. The log shows Fluency's rewrites and Review's restores; the run completes without a prompt-too-long error.
3. Read ten Fluency rewrites against their source: none drops a hedge, an address form or a tense the Japanese carries.
4. Settings > Pipeline and Prompt Studio in Light and Dark at 896 and 1440 px (the template text is longer; no layout change is expected).

## Docs to update when it merges

- `docs/known-limits.md`: the M3b line ("Fluency is English-only, so nothing in the stage can see a change of meaning") becomes: Fluency sees each line's source but not its neighbours' Japanese, and still got meaning wrong in about one shipped rewrite in seventy in the measurement; keep Review on. Add the edited-template note from section 3.
- AGENTS.md: the Architecture note on Fluency and the "Fluency cannot see a change of meaning" known limit.
