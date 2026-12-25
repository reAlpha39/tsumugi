# Context line from spread samples (design)

2026-12-15. Builds variant E of the Context-sentence research (`docs/records/2026-12-15-context-sentence-protocol.md`, results beside it). Changes only how the style guide's `Context:` line is written; every other part of the style step stays as it is.

## Why

The `Context:` line opens every prompt, so a wrong premise misleads every stage. Today it is written inside the style-guide call from `style_samples`, which takes the first line of each of the first ten files: alphabetically first scene openers. That is why one-night-after got "married life with Nana-chan" (its first ten files are one heroine's) and dracuriot got "waking in unfamiliar places". On 9 games, today's method scored 1.10 of 5 with 6 invented premises; E scored 3.29 with none. On a 9-game holdout, E (3.33) held against a stronger-looking variant F (3.41, 7 invented premises), and it scored the same on `vertex-gemini-3.8-flash` as on agy hydrogen.

## What changes

### 1. A Context call in the Reference run

A new batch kind, `context`, runs first in phase 1, before the style batch, on the `context` slot's runner, or the Reference runner when the slot is empty (owner ruling 1). It goes through the same retry ladder and project Fallback runner as the other Reference batches. It runs when:

- the guide is empty and the style batch runs (it will be written from the base guide); an empty guide with a style proposal waiting makes no Context call, or
- the guide is saved and the project has no `context` proposal other than declined ones (pending, flagged, accepted or rejected stop it; only the run declines a row, when the guide it was for was not written). So each existing project gets one proposal at its next Reference run, and never again by itself.

### 2. The evidence (`app/translation/context_evidence.py`, new)

Built exactly as measured in the experiment:

- **Samples:** files with at least 20 non-choice lines; 16 windows of 6 consecutive lines, spread evenly across those files in file-id order, each window placed in the middle of its share of the file. Each line is `[<speaker tag or "narration">] <plain text, 160 characters at most>`.
- **Facts:** the 12 speakers with the most lines (with the character's English name when known); narration lines containing each of 俺, 僕, 私, わたし, あたし, うち; the 30 most frequent recurring terms from `find_candidates`; 40 script file names spaced through the game.
- **Screen before the call (always):** leave out files whose names mark an adult scene (`_h.`, `3h.` and the like), any sample line holding ♥ ♡ ❤ or a word from a fixed explicit-word list, and any explicit word in the term list. This is not a fallback: no such line is ever sent. The 2026-12-15 run on the screened prompts had no block in 80 calls. Before, unscreened prompts were refused 21 times and the Mac agy account was disabled.
- **Blocked retry:** the facts only, with no samples.

The prompt is the experiment's `SYS_E`, word for word: at most three plain sentences and 450 characters (premise, cast, tone), dark or adult premises stated plainly, no names, no romanized words, no Japanese, nothing built on one scene. The reply is the usual `{"1": {"text", "note"}}`.

### 3. A fixed opening sentence

The written Context is always `Context: This is the English localization of a fictional Japanese visual novel. <generated text>`. The opening sentence is fixed in code, never generated.

- **Why:** the Context goes into every Draft, Review, Fluency, Auto-fix, Escalate and Judge prompt, and most of those run on agy Gemini under a whole-prompt filter. E's text states adult premises plainly ("trapped and sexually exploited").
- **What it keeps:** several saved guides already open this way (dc5, dc5fl, jktm, niizumalc, daunyasan: "This is the English localization of …", some with "a work of fiction"). Replacing their span with bare generated text would drop that framing.
- **Not measured:** whether the sentence lowers blocks. The block check in the field check is what decides rollout.

### 4. Checking the reply

The reply is unusable, and goes down the ladder as an unreadable reply would, if its text is:

- empty or a placeholder;
- over 600 characters;
- holding any kana, kanji or `<`.

A character name in it is allowed: names were never the harm, only wrong readings of them, and an English name from the database is the right reading.

### 5. Empty guide

The style batch's base guide gets its `Context: <...>` placeholder replaced in code with the Context text (with the fixed opening sentence) before the request is built. The system prompt says to keep the Context line as given. After the reply, code puts the Context text back into the first paragraph if the model changed it. The guide is then accepted as today ("Style guide written from the base guide.").

If the Context call failed on both the runner and the fallback, the style batch runs as today: the model fills the placeholder from the samples. A warning names the failure.

### 6. Saved guide

The answer becomes a `Proposal` of kind `context`, key `context`, status `pending`. Its payload is `{"text": <new Context text>, "replaces": <old span>, "sample_line_ids": [...]}`.

- **The span:** the text after `Context:` on the first line that starts with `Context:`, up to the base guide's next sentence (`Translate every line`) when that sentence is on the line, else to the end of the line.
- **A guide with no Context line:** Accept puts `Context: <text>` before the first line.

On Reference > Style guide, a waiting Context proposal sits above the guide, like a waiting addition. It shows the old span struck red and the new text green, with three buttons: **Accept**, **Edit then accept** (one text box), and **Reject**.

- **Accept** reads the guide as it is at that moment, replaces the span (re-found, not the stored `replaces`) and records a History version labelled "Replaced the Context". The 10,500-character limit applies as for additions.
- **While the whole guide is in Edit**, the three buttons are disabled, as for additions.

A `context` proposal does not block style additions, and they do not block it. It counts in the Style guide tab's waiting count, the nav badge and Reject remaining. Accept all leaves it alone, as it leaves style additions.

### 7. Code places the plan must touch

- The `context` stage slot: `stage_runners` validation, Settings > Pipeline's slot list (with its runner dropdown), and the runner table's Used by pills.
- `reference_counts._PROPOSAL_KINDS` and the reject-all sum, and the frontend `types.ts` proposal kinds.
- The stale-proposal sweep in `prepare.py` (around line 768) treats rejected style additions (`rules`) specially. A `context` proposal is never swept: it is decided once.
- The assistant's generic proposal tools refuse `context`, as they refuse `family_name`. `tests/assistant/test_rights.py` must still pass.
- Roll back is refused on an accepted `context` proposal. The guide's own History Restore undoes it.

## What does not change

- Translations: the Context line changes only future prompts, and no line is sent back.
- Style additions and the judge phases.
- The assistant's style tools.
- Prompt Studio and every other stage prompt. Settings gains only the `context` slot.

## Limits (to `docs/known-limits.md`)

- **Once per project:** after the owner rejects or accepts a Context proposal, no run proposes one again. A new one means editing the guide by hand, or a button later if the need shows.
- **The screen is a word list:** it is crude. A game whose explicit text avoids the listed words can still reach the runner, and a non-explicit line with a listed word is dropped. Upgrade path: a per-game list, or the prompt-filter signal from the runner.
- **Sampling is by file-id order:** a game whose files are not in story order still gets spread samples, but the windows' order says nothing about the story. The premise rule already tells the model not to build on one scene.
- **Known misses on the test games:**
  - a one-night stand coming before the romance;
  - daunyasan's owner-and-pet dynamic;
  - anemoi's windmill town and time capsule;
  - dc5fl being an after-story.
  The holdout scored 3.33 of 5, not 5.

## Tests

- **Evidence:**
  - window count, length and spread on a fake project;
  - files under 20 lines skipped;
  - the screen drops h-scene files, lines with hearts and explicit words, and explicit terms;
  - the blocked retry carries the facts only.
- **The reply check:** rejects Japanese characters, `<`, more than 600 characters and empty text; accepts a name.
- **Span finding:** the base layout; an older layout with no `Translate every line`; no Context line at all.
- **Planning:**
  - an empty guide asks for Context with its style batch, and not while a style proposal waits;
  - a saved guide asks once;
  - a saved guide with a pending, flagged, accepted or rejected `context` proposal does not ask; a declined one does not count.
- **Empty guide:**
  - the Context text is in the written guide even when the model changed the line;
  - a failed Context call falls back to today's behaviour with a warning.
- **Accept:**
  - replaces the span on the current guide and records the History label;
  - Edit then accept saves the edited text;
  - Reject.
  - Accept is refused past the limit.
- **Counts:** the waiting count and the nav badge include the proposal.
- **Frontend:** the waiting Context box with its buttons, disabled during Edit, in Light and Dark.

## Owner rulings (2026-12-15)

1. **Runner:** the Context call gets its own stage slot, `context`, and falls back to the Reference slot when the slot is empty. The project Fallback runner still answers a failed call.
   - The owner will set the slot to `vertex-gemini-3.8-flash`, the measured runner.
   - Settings > Pipeline lists the slot beside Reference, as the Judge's own slot is listed. `PATCH /projects/{slug}` takes it like any `stage_runners` key.
2. **Block check:** on `vertex-gemini-3.8-flash`. It does not measure the agy filter. Blocked agy calls in the first real runs after rollout are watched instead (the job log counts blocks).
3. **Windows agy:** confirm it answers a harmless prompt before any field check that uses agy.

Amended while building (2026-12-15): declined `context` rows are ignored when deciding whether to ask; Accept is refused while the guide is empty; a leading fixed opening is stripped from accepted text; a bare `Context:` line takes the lines right under it.

## Field check

0. **Block check, which decides rollout:**
   - Games: toriko, s-tran-c-xe, torikoifshirabe, kamimachisana-2.
   - Render 5 real Draft prompts per game twice: once with the old Context, once with the new.
   - Send each on `vertex-gemini-3.8-flash` (owner ruling 2) and count the refusals.
   - Stop rollout if the new Context is refused more often than the old.
1. **Empty guide:** a Reference run on a copy of a project with an empty guide (`hpywkd` or `ousama`). The written guide's Context reads as a premise, with no Japanese and no name romanized from kana.
2. **Saved guide:** a Reference run on `dc5t4lm-2b` or `dc5fl-test`.
   - A Context proposal waits on the Style guide tab.
   - Accept replaces only the span, and History shows "Replaced the Context".
   - A second run proposes none.
3. **Layout:** the Style guide tab in Light and Dark at 896 and 1440 px, and on a phone.
