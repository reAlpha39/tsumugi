# Tsumugi against an official English release (DRACU-RIOT! trial scenes): protocol

Date: 2026-11-25. **The sample was drawn and frozen before any Tsumugi output existed** (`sets.json` sha256 `ed8badec…`). Asked for by the owner the same day, after the Gemini research agent named an official-release benchmark as the one diagnostic worth running (`docs/2026-11-25-draft-rsp-results.md`). This is a descriptive benchmark, not a ship gate.

## Question

How far is Tsumugi's live pipeline output from a recent professional English localization of the same lines? Two parts:
- **Meaning:** with the Japanese visible.
- **English as a reader experiences it:** with the Japanese hidden.

The answer decides whether to stop optimizing for voice, or gives a concrete target if the gap is large.

## Material

**Game.** DRACU-RIOT! (Yuzusoft; English by NekoNyan with HIKARI FIELD, Steam, released 2026-02-27), the owner's copy at `E:\models\Dracu-Riot`, project `dracuriot`.

**What was extracted.** Extract with bundled tools (Cxdec_Tools recover) read `data.xp3` only. That gave 6 story scenes plus `end_of_trial.txt.scn`: 4,148 lines, where the trial ends. The rest of the game sits in `upgrade*.xp3` and `adult*.xp3`, which the extraction does not read.

**Where the English comes from.** Each `.scn` stores every language in the same text entry: `[speaker, [[name, text, …] for ja, en, cn, tw], …]` (`languages: ["en", "cn", "tw"]`). Tsumugi imported the Japanese.

**Alignment.** `align.py` (session scratchpad `dr/`, using the read-only PSB decoder `psb.py`) matches each Tsumugi line to its scene entry by Japanese text, with tags and spaces removed.
- 4,133 of 4,147 story lines align. The 14 that don't include the two choices.
- Every text count equals Tsumugi's line count per file.

**The official English never enters any Tsumugi request.** The import reads the Japanese only, and the comparison happens after the run.

## Sample (frozen)

- 30 chunks of 30 lines: 5 per story file, at Tsumugi's own 30-line piece boundaries.
- No two picked pieces are adjacent, and every line in a picked piece has aligned official English.
- Drawn by `draw.py`, seed 20261126.

## Tsumugi arm

- **Who runs it:** the owner, on the live `dracuriot` project, the normal way.
  - Stage runners set as on other projects.
  - A Scan, with Reference handled as the owner normally would.
  - Then Pipeline over the 6 story files.
- **Snapshot:** afterwards the database is copied with SQLite's backup API. The runners, the Reference state (style guide, characters, glossary counts) and the pipeline job ids are recorded in the results.
- **What is compared:** each sampled line's final `translation`, whatever its status. A line left in Triage is compared as it stands, and the number of such lines is recorded.
- **If a sampled line has no translation:** the chunk is dropped and recorded.

## Making the two versions look alike

The same rules apply to both versions before the packets are built:
- engine tags and `[...]` markup are removed;
- `\n` breaks become spaces;
- one pair of quotes wrapping a whole line is removed, because the official script has none and Tsumugi adds them to dialogue.

**Added after checking the packets, before any assessment** (still outcome-blind), so that surface marks cannot give a version away:
- engine codes `%…;` are removed (the official script's font switches, such as `%fスキップ;～%fuser;`, and `%125;`);
- every kind of dash becomes `—`, `…` becomes `...` and `～` becomes `~`;
- a symmetric `"…"` wrap counts as one pair.

The Gate 1 packets give the Japanese and the context lines without Tsumugi's Characters and Glossary blocks, because those would match one version's romanization.

The speaker column shows the official English name for both versions. Names and honorifics inside the text are left as written; that is part of what is compared.

## Contamination check (recorded before the gates)

A sampled line is **near-identical** when Tsumugi's normalized text and the official text have a `difflib` ratio of at least 0.9.
- More than 5% near-identical lines: the result is marked possibly contaminated (the Draft model may have seen the official script), and that is said first in the results.
- The near-identical lines themselves still count.

## Assessors

Fresh blind Claude Opus agents, a non-Gemini family. Neither Tsumugi's Gemini runners nor the official translators judge.
- Versions are labelled X and Y per chunk by a seeded draw. The map (`seal.json`) stays sealed until every file is in.
- No agent is told that one version is official.
- Each agent takes at most 10 chunks.
- A chunk an agent will not assess is skipped, then dropped from both gates and recorded. Assessors may decline suggestive scenes.

## Gate 1: meaning (source visible)

Two independent assessors, with the same brief and classes as `docs/2026-11-25-draft-rsp-protocol.md` Gate 1. Each gets:
- the Japanese chunk, with 10 lines of Japanese before and 3 after;
- both versions.

One addition to the brief: an adaptation that keeps what the reader understands is not an error. This matters because a professional localization adapts.

An error counts when both assessors name the same line in the same version, whatever class each gives.

**Reading (pre-set):** Tsumugi is "not worse on meaning" when its counted errors are at most the official's + 3.

## Gate 2: English quality (source hidden)

The same design as the RSP pilot's Gate 2:
- Judges P and Q each see both versions per chunk, P in a seeded order and Q in the reverse order.
- They score −2 to +2 for which reads better as English visual novel dialogue and narration.
- The chunk score `s` is the mean of the two, mapped so that positive means Tsumugi better.

**Reading (pre-set):**
- **Competitive:** mean `s` ≥ −0.25, and the official version wins under 65% of decisive chunks. The voice gap is too small to chase; stop optimizing prompts and ship.
- **Official decisively better:** the official version wins at least 70% of decisive chunks and mean `s` ≤ −0.5. The judges' reasons for Tsumugi's losses become a target list for the next experiment, probably on the Fluency writer.
- **Otherwise: official modestly better.** Recorded; the owner decides.

Also recorded:
- wins, losses and ties;
- how often the two judges agree;
- an exact sign test;
- the number of Tsumugi lines in Triage among those sampled.

## Limits

- The trial portion only: 6 scenes, all early-game, one game and one genre.
- A single draw of the pipeline.
- AI judges only.
- Normalization cannot hide every house-style difference (romanization, honorifics), so a judge may tell the two versions apart. Nothing tells them which one is official.
- The official English is a professional adaptation, not a gold literal reference. Gate 1 flags some of its liberties too.
