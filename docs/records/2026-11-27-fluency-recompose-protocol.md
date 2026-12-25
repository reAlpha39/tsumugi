# Fluency recompose pilot (dc5fl): protocol

Date: 2026-11-27. Status: draft, revised after two Codex reviews, for the owner's approval. Freeze it before any window is drawn or any model call is made. Experiment only: no product change unless it passes and then replicates on a second game.

## Question and why

The owner prefers official localizations' word choice and flow. DRACU-RIOT! read 4–1 for the official; DOINAKA read about even.

**Diagnosis from the DOINAKA run:** 813 of 900 final sampled lines are exactly Draft's text. Fluency, told to "keep most lines", rewrote 93, and re-review restored 16 of those. Five earlier attempts that appended economy or register sentences to the same conservative task changed nothing the owner could see.

**This pilot changes the Fluency task itself.** It asks Fluency to recompose each line as a localizer would.

**Question:** with the starting state, inputs and later stages the same, does a recompose brief in the Fluency slot give final English the owner clearly prefers, with no new material meaning error detected?

**This is an end-to-end product test.** Later stages may treat the arms differently because their wording differs: re-review sees denser chunks, Auto-fix runs on different lines. Those effects are part of the result and are recorded. The result is not attributed to Fluency's writing alone.

## The one change

**Control:** the active Fluency system template on dc5fl at freeze time. It is asserted equal to the current default (`FLUENCY_SYSTEM` in `backend/app/translation/prompt.py`) and recorded by sha256.

**Candidate:** the following text, then `RUBY_RULE`, exactly as the default ends. Set only in the candidate copy. Verbatim:

```
You are a bilingual editor localizing a translated Japanese visual novel. Each line comes with its Japanese source and its current English.
Recompose every editable line in idiomatic English, choosing its sentence structure and words afresh for the character's voice and register. Use the Japanese to establish meaning, not as an English sentence pattern; use the current English as a fallible reference, not a wording template. Return "rewrite" whenever your recomposed line differs. Return "keep" only when you would independently write the existing line exactly as it stands. Do not make cosmetic synonym changes merely to show activity.
Keep each line's meaning, attitude, emphasis and certainty, and keep its content in that line. If the supplied context cannot settle the meaning or referent, flag the line rather than guessing.
Preserve the culture. Keep honorifics, Japanese terms, food, places, customs and references exactly as written, unless the style guide says otherwise. Natural English does not mean Western: never swap a Japanese element for a Western equivalent.
Never change the meaning, add or remove information, or explain jokes.
Tokens like [[T0]] are engine codes: keep every one, unchanged.
Use flexible glossary forms when their notes fit.
```

**Unchanged in both arms:** the Fluency user template (keep, rewrite or flag per line), the Fluency guard and the QC check on rewrites.
- **The guard still applies:** it protects name-honorific pairs and fixed glossary terms. So, for example, replacing an addressed name with "you" may still be refused.
- This boundary of the pilot is stated in the results.

## Frozen inputs

Recorded with sha256 values or exact values before any model call:
- the code revision on Windows;
- the active prompt templates of every stage;
- the dc5fl style guide;
- character records and the glossary as initial state;
- parser and box settings;
- each runner's full configuration (model id, reasoning, chunk size, concurrency, timeout), and the fallback runner, quota action and Judge slot;
- the complete job options of every job.

**Within-arm glossary updates stay on and are recorded.** Fluency may add pending forms and the Judge may add forms; ordinary pipeline behaviour is not switched off. The initial glossary is identical in both arms.

**Missing runners:** if dc5fl's Fluency or Review slot is empty, both arms use the DOINAKA setting for it (`vertex-gemini-3.8-flash`), recorded before the run.

**Model attribution:** each call's configured runner is recorded from the response author. This records the configured runner, not the model the provider actually served.

## Material (drawn once by a frozen script, before any model call)

**Source:** dc5fl, read from a read-only snapshot (SQLite backup API).

**dc5fl is fully translated** (all 29,382 lines at the snapshot). The window files are therefore re-drafted from scratch on the scratch copy (see Procedure step 3), and freshness means the owner has not read them. The owner has read dc5fl's English only in Triage and spot checks (owner, 2026-11-27).

**Eligible files** meet all of these:
- no line was edited or approved by the owner: no line is `reviewed` or `approved`, and no revision has a human author;
- no line, and no line used as context, appears in a known earlier dc5fl experiment. The run plan lists those manifests by path, and the script matches them on dc5fl line ids and source-text hashes;
- the whole file passes a content screen: no H scene, by file name and a keyword scan of every line. Assessors decline sexual scenes with a school-age cast of unstated age.

**Windows:** 30 consecutive lines on 30-line boundaries from the file start. A window is eligible when every line has Japanese text, is message text (not a choice or system line), and parses.

**Strata, by share of lines with a speaker:**
- dialogue-heavy: at least 70%;
- narration-heavy: at most 40%;
- mixed: in between.

**Draw:**
- Seed 20261203, never used before.
- Shuffle the eligible files, then walk them in that order. Each file contributes at most one window per pass: a seeded random eligible window from a stratum still short of its quota. Fill 6 dialogue-heavy, 4 mixed and 2 narration-heavy, at most 2 windows per file, at least 6 files.
- If the quotas cannot be filled, stop and report; do not relax them.

**No reserves.** The 12 windows are fixed. A window an assessor declines and that stays unresolved prevents advancement.

**What gets run:** the pipeline runs over the whole files holding the windows, so stages see real context. Only the 360 window lines are read and checked.

**Freeze:** before any model call, these are written and hashed: the script, the window list, the A/B and X/Y seals, the arm order, the job options and all briefs.

## Procedure

1. **Scratch copies:**
   - Each scratch project lives in its own directory under the workspace, copied from the snapshot.
   - After copying, only the fields that tie the project to its directory and slug may change, and that is verified. Live dc5fl paths are never written.
2. **Speaker naming:** run once on the scratch base before Draft, as `run_pipeline` would, or verify that every speaker in the window files already resolves.
3. **Shared checkpoint:**
   - A harness calls the pipeline's Draft and then first Review stages through `run_job(..., finish=False)`, then ends the shared job without pipeline acceptance. Saves still run QC.
   - The checkpoint Draft re-drafts every line of the window files: `include_drafted` is true, so `accepted` lines are selected. `overwrite_reviewed` and `review_again` are false. Draft shows only the Japanese for upcoming lines, and earlier lines carry this job's fresh drafts, so the old English never enters a Draft prompt.
   - The checkpoint is complete when every window-file line has a Draft revision from the checkpoint job and a valid Review response later than it.
   - Review flags are legitimate outcomes, counted and kept; Fluency will skip those lines in both arms.
   - If the checkpoint is incomplete, the pilot stops. It is not completed separately per arm.
4. **Fork:**
   - Copy the checkpoint into control and candidate. Verify that both copies match apart from the fields allowed in step 1.
   - Before either arm runs, assert:
     - the initial Draft and Review selections are empty;
     - both copies select the same non-empty set of Fluency-eligible line ids.
   - Record Fluency exposure per window. Stop if no window line is Fluency-eligible.
   - In the candidate copy only, set the Fluency system template to the frozen text.
5. **Arm runs:**
   - Each arm runs one normal pipeline job over the window files with the frozen options and slots. Fluency, QC, Auto-fix, re-review and Escalate run within that job.
   - Arm order is drawn once with seed 20261205 and recorded.
6. **Failures:**
   - The pipeline's own retries, ladder and fallback apply, as in production.
   - **No whole-arm regeneration for model or output failures.** An arm that cannot finish fails to advance.
   - **One restart only:** an arm may be restarted once from the checkpoint copy, and only for an external infrastructure interruption (the Windows box, network or server going down). The failed attempt's logs and costs are kept and reported.
   - An arm is complete when its job ends `done` and every window line has a recorded outcome for each stage it was eligible for.
7. **Capture:**
   - A harness records every Fluency reply as returned, before guards and QC, so refused rewrites are not lost.
   - It also records the post-Fluency text, the final text, and the line ids and context span each later stage call saw.
   - Both arms are snapshotted, and the Windows temp copies deleted.

## Mechanical gates (evaluated before the owner reads)

1. **Export:**
   - Compute the exportable line-id set of each arm with the application's export logic (`backend/app/patching.py`).
   - A scored line that exports in control but not in candidate fails the pilot.
   - Lines that don't export in either arm are reported.
2. **Triage:** the candidate's Triage lines among the 360 scored lines, by the application's own Triage definition, must be no more than the control's plus 3. Whole-file Triage and call costs are reported, not gated.
3. **Pair difference:** after the frozen normalization, if fewer than 10 of the 12 window pairs differ, stop without a read (10 wins would be impossible). Identical pairs count as ties.

Any failed gate stops the pilot before the read; the reason is recorded.

## The owner's read

**Frozen normalization (typography only, both arms, exactly what the reader sees):**
- curly quotes and apostrophes become straight;
- `…` becomes `...`;
- runs of spaces collapse;
- engine tags are removed, the player-name tag becomes `[Name]`.

Nothing else: no change to punctuation function, tense, names, wording or sentence structure. Any other one-sided mark is recorded after the read, not normalized.

**The file:** 12 windows, each as two complete passages, A and B.
- Identical formatting and shared speaker labels.
- No highlighting, stage or status information.
- Candidate in A for 6 windows and in B for 6, balanced by seal.
- Window order shuffled with seed 20261204.

**Answer per window:** `<window>: A, B or same | slight or clear | <optional line>`.
- "Clear" means a passage-level preference, not one preferred word.

**Nothing is shared with the owner before the read:** no arm identities, tells, expectations, counts or findings.

**Only the owner judges English quality.**

**Locking:** the owner's answers are hashed into the freeze record before any meaning work starts or any seal is opened.

**If the read misses the threshold** (fewer than 10 wins, or fewer than 6 clear), the pilot ends there. The meaning check is not run.

## Meaning gate (only if the read meets the threshold)

Every session is fresh Codex, launched by the owner. Replies go into answer files, and the owner does not need to read them.

**A. Two assessors.**
- **Files:** windows split into 2 files of 6; each assessor does both files, 4 sessions in all.
- **What each window shows:** the Japanese with 10 lines before and 3 after, and both arms labelled X and Y by the X/Y seal.
- **The brief:** the DOINAKA Gate 1 brief, with "10 chunks" changed to 6. Each error line gives: line id, version, what the Japanese says, the offending English, the material discrepancy, and a quoted Japanese span as evidence.

**B. Independent check of single-assessor allegations.**
- **What goes in:** every line and version that only one assessor flagged, in either arm, goes to one fresh session.
- **What it sees:** the Japanese with the same context, and that version's English for the line. It is blind to the arm and to the allegation.
- **The brief:** a short single-version brief, frozen in the plan. Is there a material meaning error in this line: error (with the same fields as A), fine, or insufficient context?
- **Insufficient context:** that line is asked again once, with context expanded to the whole window plus 20 lines before, keeping the original following lines. If it is still unresolved, it blocks a clean pass.
- **New errors:** a distinct error that this check finds, which no assessor named, goes through B once more in a new session. If unresolved, it blocks a clean pass.

**C. Adjudication.**
- **What it sees:** one fresh session, arm-blind (X/Y), gets every line with any allegation from A or B. For each it sees the Japanese with context, both versions' English, and all allegations about that line, anonymized.
- **What it rules, per allegation:**
  - which allegations describe the same error;
  - whether the error is confirmed. A joint A pair, or an A allegation that B found independently, counts as confirmed; the adjudicator rules only on whether they are the same error;
  - for each confirmed error in one version: is the same error present in the other version (absent, equal, or worse)?
- **Shared verdicts:** English identical in both arms, with identical context, gets one verdict that counts for both.

**Pass (frozen):** no confirmed material error in the candidate that the control lacks.
- This includes a different or additional error on a line the control also gets wrong.
- An error inherited from the control must not be "worse".
- No unresolved item, and every window, version, refusal and skipped item is accounted for.
- A pass means "no new material meaning error detected in the sample", not a guarantee that meaning was kept.

**Claude's role:** Claude builds the files, groups allegations by line and tallies the adjudicated ledger. It does not decide whether errors are the same or whether they are errors.

## Decision rule (frozen)

**The candidate advances only if all of these hold:**
1. the mechanical gates pass;
2. the owner's read: it wins at least 10 of 12 windows, ties are not wins, and at least 6 of those wins are "clear";
3. it passes the meaning gate.

**If it advances:** replicate on a second game before any product change.

**If it does not:** it "did not meet the advancement threshold". That does not mean recomposition has no benefit. The candidate is not tuned or re-run on these windows.

## Recorded, descriptive (no gate)

**Per arm:**
- **Fluency outcomes:** keeps, rewrites and flags as the model requested them; no-op rewrites; guard refusals; QC refusals by rule; saved rewrites.
- **Later stages:** re-review restores with their denominator; Auto-fix runs; Escalate outcomes; changes that survive to the final text.
- **Sizes:** words per line, Triage count and lines that differ from Draft.
- **Meaning:** settled errors by class, if the gate ran.
- **Cost:** call costs, and any restart with its cause.

**Also reported:** Review flags at the checkpoint, Fluency exposure per window, results by stratum, the owner's reasons, and context spans of later-stage calls.

**Optional diagnostic:** a freshly blinded read of the Fluency output itself, only after the primary scores are locked.

## Approaches considered

1. **Recompose brief in the existing Fluency slot (chosen):** it changes the editing task, not the wording of the same task. No product code change; a harness for the checkpoint and the capture.
2. **A new whole-scene localization stage:** more risk (moved information, revelation timing), and no evidence that the 30-line unit is the limit.
3. **Other options:**
   - **A different model family in Fluency:** possible later; it would change two things at once.
   - **Literal pass then adaptation:** gives the literal pass false authority.
   - **Relaxing re-review:** small coverage and known safety losses.
   - **More economy sentences:** already failed five times.

## Limits

- **Scale:** one game, 12 windows, one run per arm.
- **What a pass means:** a strong-signal pilot, not a sensitive test of small gains. Windows from the same scene are correlated.
- **The assessors:** Codex assessors are close to one judge; on DOINAKA they shared 52 of 57 errors. Errors both miss stay invisible.
- **Blinding:** prose style may reveal the candidate even with labels hidden; that cannot be blinded.
- **Wasted read:** because the read comes first, the owner may read a candidate that later fails the meaning gate.
- **Run order:** the arms run one after the other in a seeded order, so a quota or runner change between them is possible.
