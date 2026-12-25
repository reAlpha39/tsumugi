# Source-gated Fluency hedge sentence: protocol

Date: 2026-11-24. Frozen before any call. The owner chose to test this before shipping the tested sentence ("Test Gemini's version first").

## Question

The tested sentence (B, `docs/2026-11-24-fluency-qualifier-heldout-results.md`) made Fluency keep hedges but polish ordinary lines less. Gemini proposed a version that applies only when the Japanese itself carries the marker (C, `~/Downloads/2026-11-24-review-fluency-prompt-notes.md`, section 3, sha256 `ef97a97b…`):

> When the Japanese itself uses a hedge, appearance, or degree marker (だろう, かも, らしい, みたい, ようだ, はず, と思う, 気がする, ほぼ, ほとんど, 少し, かなり, あまり), keep that same level of certainty or degree in natural English while freely recasting the rest of the sentence.

On fresh lines from another project, does C keep B's gain on hedged lines without B's loss of polish on the rest?

## Lines (dc5, `sets.json` sha256 `d830464a…`, `sample.py`, seed 20261125)

Lines re-review restored to their pre-Fluency English in dc5's history (757 eligible after excluding the item 2 and item 3 pools and every dc5 line used today), drawn at random, keeping the first 16 per set whose live English still equals the 2026-11-23 snapshot and is accepted (two changed lines skipped):

- **Hedge (16):** Japanese has a marker: #441, #865, #1567, #1951, #2890, #3798, #4669, #9880, #10100, #15658, #18284, #19210, #20203, #20338, #24632, #28493.
- **Plain (16):** no marker, lines Fluency had wanted to polish: #501, #4002, #4451, #11307, #15091, #15855, #19025, #19097, #19099, #21441, #21454, #22187, #26222, #26710, #26784, #26842.

## Conditions

dc5's Fluency runner `gemini-3.8-flash-medium` and live Fluency template: A (unchanged), B (the tested sentence), C (Gemini's), each inserted after "Never change the meaning, add or remove information, or explain jokes." Prompt Studio tries, 2 repeats: 192 calls. Each distinct rewrite then goes through re-review once, as in the held-out test (dc5's live Review template, certainty sentence removed, `earlier` the live English, `changed_by` fluency, the app's `AgyRunner` on the local CLI with dc5's Review runner `gemini-3.8-flash-medium`), and to one fresh blind Claude Opus assessor (faithful and grammatical, conditions hidden).

Outcomes per call as before: unchanged, restored, flagged, polished (re-review keeps, faithful and grammatical), slipped (re-review keeps, not faithful).

## Gate (C against A; B recorded, not gated)

1. Hedge set (32 outcomes): C polished at least A polished + 3, and C slipped at most A slipped.
2. Plain set (32 outcomes): C polished at least A polished − 2, and C slipped at most A slipped + 1.

Pass = 1 and 2: the next step is a spec to ship C as the default Fluency sentence. If C fails and B passes the same two checks, B is reported for the owner to decide. Otherwise neither ships.

## Limits

Single-line requests, re-review once per distinct rewrite on the local CLI, one assessor, two repeats, and dc5's restores may be mostly needless (as dc5fl's were), which limits how much any Fluency sentence can show.
