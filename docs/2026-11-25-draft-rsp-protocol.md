# Draft voice sentence (rhetorical silence), pilot: protocol

Date: 2026-11-25. **Frozen before any Draft call**, with `sets.json` drawn (sha256 `fbc8da49…`). The owner asked for it the same day ("go for it"), after three rounds with the Gemini research agent on `agentic-visual-novel-translation-optimization.md`, and approved the Claude assessors and the run ("go").

## Why

The measured fidelity problems are mostly closed: re-review restored 20 of 20 real losses (`docs/2026-11-24-rereview-rule-results.md`), live Fluency slipped 0 of 64 dc5 lines (`docs/2026-11-24-fluency-source-gated-results.md`), and the 2026-11-10 held-out set had 0 jointly confirmed material errors in 60 natural lines. Voice, register and dialogue naturalness have never been measured. This pilot tests the cheapest voice intervention the research proposed: one sentence added to Draft, with no extra calls. The scene register brief (one extra call per scene) is left for its own protocol, because a Draft chunk already sees its own register shifts and the brief only adds what lies outside the window.

## Question

Does the sentence make fresh Drafts read better as English dialogue and narration to a blind reader, without more material meaning errors?

## Arms

- **A (live):** the project's live Draft template (on 2026-11-24 every Windows project used the default).
- **B (candidate):** the same template with this sentence on its own line directly after `Keep each character's voice, the scene's tone, and natural English dialogue flow.` in the system prompt (sha256 `bd1c6d3e…`):

  > Resolve omitted Japanese subjects and referents naturally as English grammar requires, but do not spell out emotional subtext, implied motives, or trailing-off hesitation that the speaker deliberately leaves unsaid. Keep character-specific cadence, curtness, hedged stance, and abrupt politeness shifts intact rather than smoothing them into generic, overly explicit prose. Do not inflate tentative phrasing into certainty, and do not flatten connotative or loaded word choices into plain equivalents.

  Before any call, check that each copy's live Draft system prompt contains that anchor line once; if not, stop.

## Harness

- Scratch copies of `project.db` for dc5fl, daunyasan and niizumalc. They were taken from the Windows box on 2026-11-25 with SQLite's backup API, opening the live file read-only. Nothing is written to live data, settings or templates.
- Each request is built by the app's own `build_request` (`app/translation/pipeline.py`) for one live-shaped chunk: 30 lines, 10 lines of history and 3 of preview (`chunker.py`), with the project's style guide, characters and glossary, and the arm's template passed as `template`.
  - `build_request` goes through the same `_request` as a live run's first Draft attempt: characters on, history uncut.
  - The runner's Lines per call is 30 (read from the Windows `settings.json` on 2026-11-25).
  - Prompt Studio is not used, because it sends one line per request.
- Each rendered arm-B prompt must fit agy's 30,000-character limit (`MAX_PROMPT_CHARS`), because a live run would split a longer one. A drawn chunk that does not fit is replaced by the next draw before freezing, and the replacement is recorded.
- Runner `gemini-3.8-flash-medium` for every project, through the app's `AgyRunner` on the local `agy` CLI with the no-tools settings. Calls are serial; A and B for a chunk run back to back, in a seeded random order per chunk.
- One call per arm per chunk: 60 Draft calls.
  - A call that errors, times out, is blocked by the prompt filter, or returns fewer than its 30 lines is retried once.
  - If it fails again, the chunk is dropped from both arms and recorded, with no replacement.
- Each reply becomes text the same way `save_translation` does it (`unmask`, then `with_dialogue_quotes`). The app's `run_qc` checks it with the copy's `qc_env` (box overflow, tags, glossary) without writing anything. Token usage is recorded per call.

## Chunks (`sets.json`, drawn by `sample.py`, seed 20261125)

- 10 chunks per project, each from a different file. Each chunk is a full 30-line piece at a live chunk boundary (positions 30, 60, … of the file's non-orphaned lines, so the first piece and a short last piece are never used).
- Per project: 7 dialogue-heavy chunks (at least 15 of the 30 lines have a speaker) and 3 narration-heavy chunks (at most 9 have one). If a project lacks enough narration chunks, the rest are dialogue chunks and the shortfall is recorded.
- niizumalc: chunks holding a first-person macro or a player-name tag are left out. The macro feature is not under test, and the assessors cannot read its tokens consistently.
- History lines show the copy's current English where a line has one: live English on dc5fl and daunyasan, mostly none on niizumalc. This is the same for both arms.
- As drawn: no chunk was over the limit (B prompts were 10,740 to 13,453 characters).
  - daunyasan gives a speaker to 8,890 of its 8,892 lines, so it has no narration-heavy chunk. Its 3 narration places went to dialogue chunks (18, 19, 20).
  - The pilot therefore has 6 narration chunks of 30, not 9.

## Deviation 1 (recorded before any scoring or unsealing)

**What happened.** The first Gate 1 assessor for daunyasan's batch (chunks 11–20) declined it. Five of those chunks came from `*h.ks` files: explicit sex scenes between classmates in a school setting whose age is never stated. The other three agents on that batch were stopped. Nothing from that batch was assessed or scored.

**The fix, with the owner's choice ("Redraw, skip h-files"):**
- daunyasan's 10 chunks were redrawn by the same rules from its 23 non-`h` files (`redraw.py`, seed 20261127). The chunk numbers stay 11–20, and their X/Y and order labels were redrawn (seed 20261128).
- The new `sets.json` sha256 is `04e1e5e1…`; the first draw is kept as `sets-v1.json`.
- The 20 discarded drafts are kept unassessed.
- The redrawn chunks get 20 fresh Draft calls, and their batch gets four fresh agents.
- Those four agents' briefs add one sentence the other batches did not have: a chunk they will not assess may be skipped (and is then dropped from both gates) rather than the whole batch declined.

**State when it was recorded:** the dc5fl and niizumalc batches had been assessed, but the arm map was still sealed. So the redraw could not have been chosen to favour either arm.

## Assessors

Fresh blind Claude Opus agents, a non-Gemini family, so Gemini does not judge Gemini's output. This follows the 2026-11-24 runs, and the owner confirmed it for this protocol on 2026-11-25 over the AGENTS.md override of 2026-11-09, which names native Sol agents.

- Versions are labelled X and Y per chunk by a seeded draw. The map stays in a sealed file until both gates are scored.
- Gate 1 and Gate 2 use different agents. An agent takes at most 10 chunks, so each assessor role is a series of fresh agents.

## Gate 1: fidelity (source visible)

Two independent assessors. Each gets every chunk with:
- its Japanese, plus the same 10 lines before and 3 after;
- the request's Characters and Glossary blocks;
- both versions.

For each version they list every **material** error: line id, class, one-sentence reason.
- **Classes:** meaning changed; omission; addition; certainty or hedge changed; wrong referent, speaker or addressee; wrong tense, timing, scope or negation; glossary breach.
- **Excluded:** wording preferences, minor nuance and naturalness.

An error **counts** when both assessors name the same line in the same version, whatever class each gave; assessors often label one slip differently. A counted error is a **certainty or referent error** if either assessor classed it as "certainty or hedge changed" or "wrong referent, speaker or addressee". Lines only one assessor names are recorded, not counted.

**Pass:** across all chunks, B's counted errors are at most A's + 2, **and** B's counted certainty or referent errors are at most A's. The second condition is strict on purpose: those are the classes the sentence could plausibly worsen.

## Gate 2: English quality (source hidden)

Two judges, P and Q. Neither sees the Japanese. Each gets the English of both versions per chunk, with speaker names.
- P sees each chunk in a seeded order; Q sees the same chunk in the reverse order. So every chunk is judged once in each order.
- The question: which version reads better as English visual novel dialogue and narration (natural rhythm, distinct and consistent character voices, register that fits the speaker and moment, nothing stiff or flattened)?
- The answer is a score from −2 (first much better) to +2 (second much better), with 0 for no real difference, plus one sentence of reason.

Scores are mapped to B's side. The chunk score `s` is the mean of P's and Q's. A chunk is a **win** if `s > 0`, a **loss** if `s < 0`, a **tie** if `s = 0`.

## Outcome

- **Fail (record and stop):** Gate 1 fails, or the mean `s` is ≤ 0, or more than 75% of chunks tie.
- **Expand:** Gate 1 passes, the mean `s` is ≥ +0.25, and wins minus losses is at least 15% of the chunks scored. The next step is a confirmation protocol on fresh chunks (about 60, from at least one project not in this pilot), with the same gates plus a two-sided Wilcoxon signed-rank p < 0.05. The owner may add a blind read of three chunk pairs. A spec for the default Draft template comes only after that passes.
- **Anything else:** inconclusive; record and stop.

Also recorded, not gated: QC lines with errors per arm, splits between assessors, P–Q order disagreement, Wilcoxon p, and mean input, output and thinking tokens per call.

## Cost

60 Draft calls (serial; about an hour), about 6 Gate 1 agent sessions and 2 to 6 Gate 2 sessions. No live data, settings or code change.

## Limits

- Draft only. Review and Fluency run after Draft in a real pipeline and may erase or change any voice gain. The confirmation run should decide whether to include them.
- One runner and one draw per arm per chunk.
- AI judges only, with dialogue-heavy chunks as the best case.
- Gate 2 may lean against B by design. A judge who cannot see the Japanese cannot tell faithful indirectness from vagueness, so a Gate 2 fail means "not preferred by a source-blind reader", not "worse translation".
- History shows post-pipeline English rather than same-run drafts.
- The sentence's last clause overlaps the certainty rule in first Review.
- 30 chunks is a pilot: it can reject the sentence or justify a larger test, not prove it.
