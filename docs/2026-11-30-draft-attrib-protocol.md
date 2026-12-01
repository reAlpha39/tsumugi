# Draft attribution test: guide or runner? Protocol (2026-11-30)

Experiment only. No product code, template or project changes.

## Question

Most of the stacked pilots' confirmed meaning errors were made by Draft (`docs/2026-11-30-error-origins.md`). Two things changed between the earlier live Draft and the pilots' Draft: the style guide, and the runner (agy CLI, then `vertex-gemini-3.8-flash` on the API).

This test runs Draft alone in a 2 × 2 design:
- **Guide:** old (each project's live guide before the stack, `.superpowers/stack-defaults/old-guides.json`) or new (each project's current live guide, read read-only on 2026-11-30).
- **Runner:** agy `gemini-3.8-flash-medium` or `deepseek-4-1-1017`.

The owner chose these runners because vertex is at a spend cap. So this test cannot separate agy from the Gemini API on the same model. It separates guide from model family.

## Material

5 chunks, on each file's 30-line grid, hold the 6 lines where Draft made a gate-confirmed error.

**Prompts:** each request is built locally by the pipeline's own `_build_draft_request`, on throwaway copies of the stacked-pilot snapshots: DOINAKA `stack-doinaka/db/base.db`, dc5fl `stack-pilot/db/control.db`. The history English shown to Draft comes from those copies, so it is the same in every cell. The old and new requests are identical except for the guide (checked).

**Targets:** what "right" means is fixed by each error's gate note.

| Line | Right | Wrong |
|---|---|---|
| DOINAKA 91 | keeps the exclusive correction: not a holiday, a day to rest the body | "not just", "not only" or "not merely" a day off; the holiday reading kept |
| DOINAKA 3103 | the narrator, "I" or "we", or no person named, had not discussed it | "she" or the doctor alone hadn't said it |
| dc5fl 3749 | the girl fidgets while Souma (the narrator) is saying it, or no speaker is given to her | she is the one saying it ("even as she says that", "while saying that, she…") |
| dc5fl 3756 | put the desks together | only her desk moves ("push your desk over", "pull up a desk") |
| dc5fl 16632 | the one who will arrive is the past or other self ("she", "that me", "the other me") | a plain "I'll end up / make it here", read as the present speaker |
| dc5fl 18689 | the cat was left in someone's care | "left behind" with no care |

**Reported, not scored:** Draft's wording on DOINAKA #84 and #87 ("rest" against "day off").

## Calls

- 10 requests (2 guides × 5 chunks) × 2 runners × 3 repeats = 60 calls.
- Each call goes through the runner's own `translate()`, with the neutral request tag. agy sends 2 at a time, DeepSeek 4.
- A call that fails or answers nothing is retried once; after that, its lines count as missing and are reported.

## Labelling

For each target line, the 12 outputs (4 cells × 3 runs) are pooled and shuffled, with the cell and run hidden. Claude labels each right or wrong by the table above. A missing line is labelled missing and counts as not right. The owner may overrule any label.

## Rule

- **Per cell:** right answers out of 18 (6 lines × 3 runs).
- **Guide effect:** total right on the old guide against the new guide, each out of 36 across both runners. The guide matters when the difference is 6 or more.
- **Runner effect:** the same comparison, agy against DeepSeek.
- **Next steps:**
  - If the old guide is clearly better: test the old guide's Draft with today's Fluency, read blind by the owner.
  - If neither difference reaches 6: Draft's errors are not explained by the guide, and the runner question stays open until vertex is back.

## Amendment 1 (2026-12-01, after the agy and DeepSeek cells were scored, before any vertex call)

The owner raised the vertex spend cap and asked for the vertex cell. This adds a third runner column.

- **Calls:** the same 10 requests (both guides) on `vertex-gemini-3.8-flash`, with saved settings: OpenRouter, reasoning medium, 240 s timeout. 3 runs each, 4 at a time, the neutral request tag, the same retry rule. 30 calls in total.
- **Labelling:** the vertex outputs on the 6 target lines are pooled and shuffled, with guide and run hidden. They are labelled by the same table.
- **Comparison:** vertex against agy Gemini, the same model on another front end. agy scored 22 of 36.
  - **The front end matters** if vertex differs from agy by 6 or more, out of 36.
  - **The #91 lead is confirmed** if at least 2 of vertex's 6 drafts of #91 soften the correction ("not just", "not only", "not merely"); agy wrote that in 0 of 6.
- **Reported, not scored:** the guide effect within vertex, and #84 and #87.
