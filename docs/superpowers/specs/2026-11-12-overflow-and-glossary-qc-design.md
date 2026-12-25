# Overflow repair cost and glossary QC false warnings

Jobs 34 and 35 on `dc5fl` (box 44 x 3) showed four things downstream of Draft: Auto-fix costs as much model time as Fluency and times out on larger chunks; the re-review rightly restores lossy shortenings, after which Escalate shortens the same line again and repeats the loss the restore named; the glossary QC rule reports correct English (plurals) as wrong, and each false warning buys an Auto-fix call; and most Auto-fix answers from agy carry no note. This part fixes the causes that are deterministic, passes information that already exists in the database to the stage that lacks it, and puts every change to what a model is told behind a small measured check on copies. Pipeline order, runners, guards, restore policy and automatic acceptance stay as they are.

## Goals

- Glossary QC stops reporting a regular English plural of a fixed term as a violation.
- Every Auto-fix "fixed" answer records a why, even when the model leaves the note empty.
- Escalate and a later Auto-fix know what the re-review said a rejected shortening lost, and the rejected text itself, so they do not repeat it.
- Auto-fix and Escalate learn how long the line is and about how much of it is over, provided a measured check shows this saves model time without losing meaning.

## Non-goals

- Re-checking Escalate's rewrite for meaning in this part. It stays the known limit in `docs/known-limits.md` until Part E (owner rulings); Escalate keeps its existing mechanical QC test (`escalate_apply.py`: strict progress, or no new issue for a flagged line).
- Address-pronoun substitutions (兄さん as "you", 12 of the 17 兄さん warnings). The address-approval studies (`docs/records/2026-11-10-daunyasan-address-expanded-results.md`, `docs/records/2026-11-11-server-address-results.md`) found automatic exemptions not ready; those warnings stay.
- Irregular plurals, a plural glossary target matched by a singular text, and the Fluency guard's own term matching (`fluency_guard.py`), which this part leaves alone.
- Changing glossary entries on `dc5fl`. Those are owner actions, listed below.
- The idle notes layer and Judge on `dc5fl` (problem 6). That is an owner action on the project's glossary, not code; see "Owner actions".

## Anti-goals

- No per-line approval, no new setting, no new table, no new stage, no new runner call per line.
- No row-by-row wrap payload (row breaks, per-row lengths). The 2026-11-09 probe found no advantage for it and two of two measured-row Auto-fix replies dropped a source detail.
- No pressure to shorten lines that already fit.
- No weakening of the strict-progress guard, the restored-candidate guard, or re-review.

## Constraints

Owner rules from `AGENTS.md`: agent-centric; a runner never overwrites a line a person reviewed or approved (`_writable`, unchanged); every AI action records a why; Fluency keeps cultural terms; tests first; small files; untouched default templates upgrade on database open while edited ones stay. This part changes no default template, so no upgrade is needed. A change to what a model is told is measured on copies before it ships, with fresh, blind native Sol assessors (owner override 2026-11-09).

## What the evidence says, and one correction

The brief read problem 1 as "the model is not told the length, so it reasons at length to count characters". The numbers support that only partly:

- Shortening to fit is what costs, not the runner or the chunking. Job 35 is the clean comparison: the same 37 lines, the same runner, about 1.5 lines per call in both stages. Fluency wrote about 2,600 output tokens per call (63,357 over 24 calls); Auto-fix wrote about 15,500 (186,219 over 12).
- Job 34's 23 Auto-fix replies, read one by one, grow with the chunk: single-line calls wrote 5,500 to 19,000 tokens (mean about 11,600), 5-line calls 21,000 to 26,000, 9- and 10-line calls 31,000 to 41,000. That is roughly 10,000 tokens per call plus 3,000 per line, at about 125 tokens a second. The runner's 300 s print timeout is therefore reached somewhere between 6 and 10 lines: the 6-line calls took 254 and 278 s, the 9- and 10-line calls 206 to 268 s, and the two timeouts were a 6-line and a 16-line chunk. Whether agy's output count includes reasoning tokens is unverified (the earlier probes said the same).

So the cause is not shown to be counting characters; it is shown to be this task. A length may shorten the reasoning, or may not, which is why problem 1's change is gated on a measurement whose main outcome is model time, not fit. The timeouts, on the other hand, are predictable from chunk size and need no experiment (owner actions).

The brief also said nothing checks Escalate's output. Mechanically it is checked (QC progress, above); its meaning is not. Job 35's history shows the consequence. On #27079 Escalate's rewrite repeated exactly the loss the re-review's restore note named (自らを and 約束します dropped again, in nearly the words Auto-fix had used). On #994 the outcome is arguable: Escalate kept "what looked like a ghost", which is not the literal claim the note objected to. Job 34's five lines on the same path were not read against their notes. Escalate's request (`escalate.py` `build_escalate_request`) carries the line's flags and QC issues but not the restore note, which is stored only on the `AiResponse` of the restoring revision, nor the rejected candidate in `Revision.rejected_autofix`; a restore adds no flag (`review.py` `apply_review`).

## Decisions

### 1. Plural-tolerant glossary matching (problem 4; code, no measurement needed)

`glossary_matching.target_mentioned` lets each alphabetic word of a target form take a regular English plural ending: `s`, `es`, or `y` to `ies`. Everything else stays: case-insensitive, whole-word boundaries, possessives accepted because `'` is not a word character. "magical tools" then matches "magical tool", and "heads of the family" matches "head of the family", which clears 18 of the 26 当主 warnings and the sampled 魔具 ones. "tooling" still does not match "tool". Allowing the ending on every word, not only the last, is my call: the head noun of an English term is often not the last word ("heads of the family"), and nonsense such as "ofs" or "thes" does not occur in real text, so the looser rule costs nothing in practice.

`target_mentioned` is used only by the QC glossary rule (`qc/rules.py`), despite the module docstring saying the module is shared with prompts (that is true of `source_mentioned` only). The change therefore touches QC alone. After deploying, the owner runs Re-check QC (`POST /qc/recheck`, `recheck_lines`) once, which refreshes the stored warnings on drafted lines; nothing else re-runs QC on untouched lines.

Dropped: a per-entry plural flag (a setting for a value that does not vary in practice); adding plurals as flexible forms (uses up the four-form cap, turns fixed entries flexible, and has to be repeated per entry); a lemmatiser (a dependency for a suffix rule).

Not fixed by this: "head of the Tokisaka family" (7 lines). A name inside the term is a different shape, and gap-tolerant matching would be ad hoc. That is an entry edit (owner actions below).

### 2. A deterministic note when Auto-fix leaves none (problem 5; code, no measurement needed)

The cause is the default Auto-fix template: its reply format, copied from Draft, asks for a note that is "empty if straightforward", and a shortening reads as straightforward. When a "fixed" reply's note is empty, `autofix.apply_fix` records a note built from what it already computed, for example `Shortened from 144 to 125 characters; cleared Too long for box`, and still passes it through `with_answered`. The length is the visible length (`wrap.visible_len`) before and after; the cleared part reuses `FixOutcome.cleared`. Kept answers already carry a note. A model note, when present, is kept as is.

Dropped: rewording the template's note instruction. It changes what the model is told (so it would need a check), adds output tokens to every call, and the deterministic note already satisfies the owner's rule.

### 3. Tell Escalate and a later Auto-fix what a restore said (problem 3; model input, measured)

When the line's current text is the text a re-review restored over an Auto-fix candidate, and the source is unchanged, the Escalate request and the Auto-fix request append one short block for that line holding the rejected candidate (masked, as the bounded retry does) and the re-review's note, with an instruction to keep what the note says was lost and to fit the box another way. "Current text is a restore" uses the same walk as `autofix._was_restored`: back through review, fluency and autofix revisions, stopping at a human edit, fresh draft, TM or Escalate revision. The note comes from the `AiResponse` whose `revision_id` is the restoring revision. One helper serves both stages and `_was_restored`.

The block is appended after the rendered template, exactly as the bounded overflow retry appends its feedback (`build_autofix_request`, `feedback`). That needs no template field description, no default-template change and no upgrade, and edited templates get it too, which is consistent with the retry. Within a run this reaches Escalate (Auto-fix has already run); in a later run it reaches Auto-fix first. `_was_restored` keeps refusing the exact rejected candidate.

Dropped:
- Telling the re-review the box and letting it rewrite to fit. Review on a changed line may not rewrite by design (`apply_review` turns that into a flag), Review's job is meaning, and a box in its prompt would push it to keep lossy shortenings.
- A second Auto-fix plus re-review pass after a restore. It adds a stage pass and calls for 5 to 7 lines per run, while Escalate already makes that second attempt and only lacks the information.
- Re-reviewing Escalate's rewrite inside this decision. It addresses the known limit in general and is a larger change; the owner scheduled it as Part E.

### 4. Length and overage in the overflow message (problem 1; model input, measured)

The BOX_OVERFLOW message keeps its prefix and gains the visible length and how much of it does not fit: `Wraps to 4 lines, the box holds 3: 144 characters, about 14 too many`. The overage is the visible length of the wrapped rows past row `lines_per_box`, joined by single spaces; it comes from the `wrap_lines` result the rule already has. Cutting that much does not guarantee a fit, because the rows re-wrap, hence "about"; the strict-progress guard and the bounded retry stay as they are. The change is in `qc/rules.py` alone, so Auto-fix's `issues`, the bounded retry's `failed_qc`, Escalate's `issues` and the owner's Triage view all get the same two numbers. `issue_ids` compares rule and key only, so progress logic is unaffected. The frontend only displays the message.

Review change: the first draft of this spec gave a fixed target, `(chars_per_line - 3) * lines_per_box` (123 for 44 x 3). Job 34's data refuses that constant: 58 of its 99 clean repairs are longer than 123 characters and 36 are longer than 126, up to 131. A fixed target low enough to be safe asks most lines to cut more than they need, which is the pressure the row-payload probe showed costs meaning. A per-line overage has no constant to tune.

How this differs from the row payload already tried: that probe gave the actual row breaks, each row's length and the box constraint, which is a picture of the wrapped text. This gives two numbers: how long the line is now and about how much is over. Whether the difference matters is not known. The probe's failure, a lost detail under pressure to fit, is the same risk here, which is why the check below includes meaning as a stop condition. If the check shows no saving, the change is dropped, not tuned.

Dropped: an Auto-fix chunk cap in code (an `AUTOFIX_CHUNK_SIZE` like Escalate's). The cap is right for this agy runner (see the evidence section) and wrong for API runners that handle 30-line chunks, and both `chunk_size` and `timeout_s` already exist per runner (`RunnerConfig`). The fix is therefore configuration: a dedicated Auto-fix runner (owner actions). Also dropped: the number as a separate request field, which needs a template change and gives the Triage view nothing.

### 5. Draft length hint (problem 2): not in this part

Overflow is concentrated: 3.3% of job 34's lines needed Auto-fix, against 46% of one verbose speaker's fresh drafts; the project has 616 open overflow warnings on 29,456 drafted lines (2.1%). A box hint in Draft would act on every line to help a few, and nothing yet measures how much it compresses lines that would have fit. Decisions 3 and 4 also lower what each overflow costs downstream. My call is to defer it. If the owner wants it later, it would be its own part: allow `box` in `STAGE_VARIABLES["draft"]`, supply it in the Draft request builder (Prompt Studio currently refuses `{{box}}` on draft because the request sends none), add one soft sentence to the default Draft template with an exact-default upgrade, and measure it on the 37 Suginami lines plus 37 matched lines from other speakers that fit. It would stop if the controls' median length falls more than 5% or if jointly judged material errors rise. Fluency stays without the box: Review already restores about one Fluency rewrite in five, and a length goal invites drops that only QC would see.

## Parts and order

Each part is under eight tasks and ships on its own.

- **Part A (decisions 1 and 2):** deterministic, no measurement. About four tasks: matcher plus QC tests, the fallback note plus tests, docs (`docs/known-limits.md` for irregular plurals and the name-inside-term case), and verification. Ship first.
- **Part B (decision 3):** build on a branch, run the measured check on copies with that branch, merge only if it passes. About four tasks plus the check.
- **Part C (decision 4):** the same way, after B, so that B's effect on Escalate is not confounded with C's. About three tasks plus the check.
- Part D (decision 5): not scheduled (owner ruling 4).
- Part E (meaning check on Escalate rewrites, owner ruling 3): after B, with its own short spec.

## Tests

- **A:** `target_mentioned` accepts `tools`, `boxes`, `families`, a plural on a middle word (`heads of the family`), possessives and capitals; refuses `tooling` and a missing term; the QC rule clears GLOSSARY_CONSISTENCY for a plural and still raises it for a wrong term; a flexible entry's forms get the same plural rule. A "fixed" reply with an empty note saves the built note on the `AiResponse` (with the answered-by suffix on a fallback answer); a non-empty note is kept unchanged.
- **B:** the helper returns the candidate and note only while the current text equals the restoring revision's text and the source is unchanged, and not after a human edit, fresh draft, TM or Escalate revision, or for a Fluency-only restore (no `rejected_autofix`); Escalate and Auto-fix requests carry the block only for such lines and with an edited template too; the exact candidate is still refused.
- **C:** the message format and overage for 44 x 3 and 46 x 3, including a text that overflows by two rows and one whose over-wide word sits alone on a row; `is_progress` is unchanged when only the numbers change; the bounded retry's `failed_qc` carries the candidate's own numbers; existing tests that assert the message prefix still pass.

## Measured checks (on copies, serial, configured runners)

**B.** Sample: the lines in jobs 34 and 35 that went Auto-fix fixed, re-review restored, Escalate rewrote (5 and 2, possibly overlapping), frozen at the state Escalate saw. Arms: the current Escalate request, and the request with the restore block; `vertex-gemini-3.8-flash` as configured; three repeats each. Two fresh, blind native Sol assessors judge each distinct candidate against the source and the restore note: keeps the named fact (yes or no), other meaning loss (none, minor, material), fits (QC clean). Proceed if the block keeps the named fact in more outcomes than the current request and adds no jointly material loss. Otherwise stop and record the result. The sample is tiny; this is a direction check, not a rate.

**C.** Sample: job 35's 17 Auto-fix inputs plus 23 drawn at random from job 34's other Auto-fix inputs, in fixed 5-line chunks used by every arm. Arms: the current message, and the message with length and overage, on `agy-gemini-medium` (owner, 2026-11-12: Auto-fix stays on medium; no low-runner arm). Two repeats per arm, serial: 32 calls. Primary measures: output tokens and wall time per call. Secondary: QC-clean rate, how often the bounded retry fires, and meaning judged by two fresh blind assessors as in B. Proceed if median output tokens per call fall by at least 25% with no longer wall time, the QC-clean rate is not lower, and jointly material losses are not higher than in the current arm. Otherwise drop decision 4. The thresholds are my call.

## Field check (owner's Windows box, `dc5fl`)

- **A:** after deploy, run Re-check QC and see the 魔具 and plural 当主 warnings go while "head of the Tokisaka family" and the 兄さん/"you" warnings stay. On the next run, Auto-fix History shows a note on every fixed line.
- **B and C** (if merged): on the next run with a restore, Escalate's note or rewrite keeps what the restore named. Overflow messages in Triage show the length and overage in both themes at 896 and 1440 px (text only, no layout change expected).

## Owner actions (no code)

- Auto-fix timeouts (do this first; it needs no deploy): give the Auto-fix slot on `dc5fl` its own runner, a copy of `agy-gemini-medium` with `chunk_size` 5. At about 10,000 tokens per call plus 3,000 per line, a 5-line call takes about 170 s against the 300 s limit. Smaller chunks cost roughly a quarter more tokens than 10-line chunks would, and remove the timeouts, each of which wasted five minutes and sent its lines to the weaker Fallback runner (7 of those 22 stayed unfixed and went to Escalate).
- 当主: the 26 warnings split into 歴代当主 and other plurals (cleared by decision 1) and compounds with a family name, which the sources do hold (常坂家当主, 常坂家の当主, 八坂家の当主; about 6 lines). Ruled: add those compounds as their own fixed entries (常坂家の当主 and 常坂家当主 as "head of the Tokisaka family", 八坂家の当主 as "head of the Yasaka family"); the existing nested-term rule then covers the shorter entry inside them.
- 世話役: make it flexible, main form "caretaker", note kept (ruled).
- Problem 6: the notes layer and Judge only engage on flexible entries and Draft's term notes. `dc5fl`'s Draft template is the current default and asks for `term_notes` (checked 2026-11-12), and the two flexible entries occur in 41 and 33 source lines, yet `term_note` holds no row. Either those lines were drafted before the entries became flexible, or the agy Draft replies carry no term notes, or the notes are lost on save. Read one Draft reply for a line holding 副会長 before deciding; the last case would be a defect in the notes layer and its own fix.

## Left to the builder

Helper names and placement (keep `autofix.py` and `escalate.py` under their current size, or put the helper in `earlier.py` beside the other revision walk); the exact wording of the appended block and the fallback note; the matcher's regex construction; the check's private storage, following the earlier protocols (IDs and hashes public, raw text private).

## Owner rulings (2026-11-12)

1. Auto-fix on `dc5fl` stays on `agy-gemini-medium`; Part C has no low-runner arm.
2. QC never enforces singular versus plural. Japanese does not mark number (歴代当主 is "heads of the family"), so English grammar decides it; decision 1 stands.
3. Escalate rewrites get a meaning check, as Part E after Part B: Review reads each Escalate rewrite and may keep or flag it, never restore (a restore brings back the overflowing text and loops). A flag sends the line to Triage. Expected volume is small (22 Escalate rewrites in job 34). Its own short spec when B is done, because B's result changes how much E catches.
4. The Draft length hint (Part D) is not measured now. Revisit only if Auto-fix is still a large cost after the dedicated Auto-fix runner and Parts B and C.
5. 当主: add the family compounds as their own fixed entries, not a shorter "head" target (that would also match "head out" or "my head" and hide real misses). 世話役: flexible, main form "caretaker", note kept.
