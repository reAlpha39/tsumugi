# Draft liberties pilot: protocol (2026-11-28, frozen before any model call)

**Question:** if the style guide lets Draft take the liberties an English localizer takes, and first Review stops undoing them, does the owner clearly prefer the final English? And is it free of new material meaning errors?

**Why:**
- Two Fluency levers, a stronger brief (`docs/2026-11-27-fluency-recompose-results.md`) and smaller units (`docs/2026-11-28-fluency-unit-results.md`), each doubled the edits but got at most a slight preference.
- The recurring problems are already present in the shared Draft and Review output.
- The Draft prompt already asks for natural English. dc5fl's guide also says "Write idiomatic, readable English", "You may reorder, combine, or split ideas" and "Use contractions freely". Three earlier attempts to add more of the same had no measurable effect.
- What the pipeline also says pulls the other way:
  - the guide says "Translate every line, preserving its meaning…", "do not omit meaningful details" and "Do not soften";
  - first Review's certainty rule rewrites lines to put hedges back.
- The official releases take these liberties: DOINAKA's official text had 10 hedge changes among its 48 slips. The owner's reads favour them too: the owner preferred dropped hedges in 8 of 9 cases (2026-11-27), and preferred a softened word against the guide.

## The two arms

Both arms start from the same base copy and redraft the same 922 lines in 12 files.

| | Control | Candidate |
|---|---|---|
| Style guide | dc5fl's live guide (`win/control-style-guide.txt`) | the guide with the three edits below (`win/candidate-style-guide.txt`) |
| Review template | dc5fl's live Review (`win/control-review-system.txt`) | first-Review paragraph rewritten, `{{certainty_rule}}` removed (`win/candidate-review-system.txt`) |
| Everything else | live | same as control |

### Candidate guide edits (the only differences)

1. **Opening sentence.**
   - Control: "Translate every line, preserving its meaning, intent, and place in the scene."
   - Candidate: "Translate every line the way a professional English localizer would ship it: what the line means and does in the scene, in the words an English speaker would actually use."
2. **Third approach bullet.**
   - Control: "You may reorder, combine, or split ideas within a line when needed for natural English. Keep each line faithful and concise; do not omit meaningful details just to shorten it."
   - Candidate: "Restructure freely within a line: reorder, combine, split or rephrase its ideas. Leave out what English does not need: hedges and softeners that only mirror Japanese habit or politeness, filler, a name repeated where the listener is obvious, and a point the line or the scene has already made. When two wordings say the same thing, use the shorter. Never move content into another line, and never leave a line empty."
3. **End of the fourth approach bullet.**
   - Control: "…Use contractions freely in dialogue. Do not soften, censor, or add jokes."
   - Candidate: "…Use contractions freely in dialogue. Pick the word an English speaker would use in the moment, even if it is softer or stronger than a dictionary match. Do not censor or add jokes."
   - It is followed by a new bullet: "What stays exact: facts, who does what to whom, yes or no, numbers, names, honorifics, glossary terms, and the Japanese terms kept by the rules below. Never invent any of them."

**Unchanged:**
- honorifics, name order, romanization, self-styled titles, Japanese terms, punctuation and length;
- present-tense narration (question 1).

The candidate guide is 6,520 characters, under the 8,000-character limit for a project guide.

### Candidate Review edit (first Review only)

- Control: "Keep any accurate line even if stiff or better phrasing is possible. Rewrite only to repair a real error: dropped or invented meaning, wrong subject or voice, or a glossary or style guide violation.{{certainty_rule}}"
- Candidate: "Keep any line that gets the meaning across, even if it is looser or shorter than the Japanese. Rewrite only to repair a real error: a fact, who does what to whom, a yes or no, a number or a name changed, dropped or invented; a wrong speaker voice; or a glossary or style guide violation. A dropped hedge, filler or repeated name, softer or stronger wording, and restructuring within the line are what the style guide asks for, not errors."

The re-review paragraphs are unchanged. They protect whatever Draft and Review produced against later edits, so they keep the liberties too.

## Runners (owner, 2026-11-28: "test it using vertex gemini 3.8 flash medium")

- **Both arms:** Draft, speaker naming, Review and re-review, Fluency, Escalate and Judge all run on `vertex-gemini-3.8-flash`: the existing runner, model `google/gemini-3.8-flash`, reasoning medium, chunk 30.
- **Auto-fix:** stays on dc5fl's live `gemini-4-hydrogen-medium` (agy, chunk 5); it is not under test.
- **Fallback:** stays `vertex-deepseek-4.1-flash`.
- **Speaker naming:** none of the 922 lines has an unnamed speaker tag (checked on the base copy), so naming makes no call. The harness stops if either arm adds a character.

## Material and procedure

- **Base:** `db/dc5fl.db` from the recompose pilot (sha256 `1cd1728a…`), a backup of live dc5fl taken 2026-11-27. Live dc5fl has not changed since (`dbd84540…`).
  - It is uploaded to Windows and checked against its hash.
  - Live dc5fl is never opened for writing.
- **Windows:** the same 12 windows (`windows.json`). Their screening is done, and they leave out h-scenes with a school-setting cast of unstated age.
- **Per arm**, on its own fresh copy of the base:
  1. Set the arm's guide and Review template. The control's are asserted to equal the live text.
  2. Run Draft with `include_drafted`, then first Review, as the recompose checkpoint did.
  3. Check that every one of the 922 lines was redrafted and reviewed.
  4. Run the normal pipeline: Fluency, QC, Auto-fix, re-review, Escalate.
- **Order:** the arms run one after the other, in an order sealed with seed 20261211.
- **Records:** every model call in both phases, Draft included, is appended to the arm's call log.
- **Harness:** `.superpowers/draft-liberties/win/`, reusing the frozen `fx_harness.py`. Work folder `%TEMP%\tsumugi-fx5`; hidden scheduled task.
- **Inputs:** recorded fresh. There is no checkpoint to match, so differences from 2026-11-27 are recorded, not gated.
- **Failures:** no regeneration; one restart for an infrastructure interruption (for example, the vertex spend cap).

## Gates before the read

**Mechanical,** as in the earlier pilots:
- no candidate-only export omissions;
- Triage at most control + 3;
- at least 10 of 12 windows differ.

**Mechanism:**
- **Pass rule:** across all 922 lines, the candidate's final English averages at least 0.5 fewer words per line than the control's (whitespace split).
- **Why this measure:** tighter lines are the liberty that can be measured and the owner's stated cue.
- **If it fails:** the pilot stops without spending the owner's read, because Gemini ignored the guide again.
- **What the owner is told before the read:** pass or fail only. The figures wait until the answers are in.

## Read

- **Format:** as in the earlier pilots: 12 windows, A and B; `A, B or same | slight or clear | <optional line>`.
- **Seals:** new seals written before any model call:
  - read order and sides with seed 20261209 (6 windows with the candidate on side A, 6 on side B);
  - X/Y with seed 20261210.
- **What to expect:** both arms are redrafted, so nearly every line differs. The differing-lines aid will not help here.

## Meaning gate (only after a read that passes)

**Procedure:** as in `docs/2026-11-27-fluency-recompose-protocol.md` (two Codex assessors on X/Y files, an independent check of single-assessor allegations, then adjudication), with this definition of material (question 2):
- **Material:** a fact, who does what to whom, a yes or no, a number, a name, a speaker or referent (he and she), an honorific, a glossary or kept Japanese term changed, dropped or invented.
- **Recorded, not material:** a dropped or added hedge or change in certainty, softer or stronger wording, dropped filler, a repeated name or restated point, register.

**Pass (frozen):** no confirmed material error in the candidate that the control lacks.

## Decision rule (frozen)

**The candidate advances only if all of these hold:**
1. the mechanical and mechanism gates pass;
2. the owner's read: it wins at least 10 of 12 windows, ties are not wins, and at least 6 of those wins are "clear";
3. it passes the meaning gate.

**If it advances:** replicate on a second game before any product change, including the base guide.

## Recorded, descriptive

- words per line (all and windows), and lines changed by each stage;
- hedge-marked Japanese lines (だろう, かもしれない, かも, らしい, みたい, ようだ, 気がする, んじゃないか) whose English keeps a hedge;
- Review rewrites and flags; Fluency rewrites; re-review restores; Auto-fix and Escalate outcomes;
- Triage, tokens and wall time.

## Limits

- One game, 12 windows, one run per arm.
- Two things change at once (the guide and first Review). A win cannot say which did it.
- The owner read these windows once in the unit pilot, and Codex in the recompose pilot.
- The owner knows the candidate's aim (looser, tighter, fewer hedges). Lines that read tighter may hint at the side.
- Run-to-run noise for a full redraft is unmeasured and larger than Fluency's 159 differing lines.

## The owner's answers (2026-11-28, "1 yes, 2 yes", before the seals)

1. **Yes: past-tense narration is left out of this arm.**
   - The owner already knows the candidate was going to narrate in the past tense. In the read, every window with narration would name its side, so the read would measure tense rather than the liberties.
   - Tense can be its own later test, flagged as one that cannot be read blind.
2. **Yes: a dropped hedge counts as a recorded difference, not a material error,** in the meaning gate. Without this, the candidate fails by design.
