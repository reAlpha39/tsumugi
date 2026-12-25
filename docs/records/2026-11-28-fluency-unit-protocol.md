# Fluency unit-size pilot: protocol (2026-11-28)

**Question:** with the same starting state, template, model and later stages, does Fluency give final English the owner clearly prefers when each call revises 5 lines instead of about 30, while still reading the scene around them? And does it do so with no new material meaning error detected?

**Why this test:**
- In the recompose pilot (`docs/2026-11-27-fluency-recompose-results.md`), a stronger brief still kept 78% of lines.
- Tan et al., "What Does LLM Refinement Actually Improve?" (ACL 2026), found that refining a whole document at once makes few edits. Refining short segments after a whole-document translation gave stable gains, mainly in fluency.
- Both research answers (`.superpowers/research-localization/`) name output scope as a variable not yet tested. Citation check: `.superpowers/research-localization/verification.md`.

**This is an end-to-end product test,** as in the recompose pilot. Later stages may treat the arms differently, and that is part of the result.

## What is reused (owner's choice, 2026-11-28)

- **The checkpoint** from the recompose pilot: job 39, `db/checkpoint.db`, sha256 `ef8d1f1c…`.
- **Its control arm:** job 40, `db/control.db`, sha256 `396c58cf…`, run 2026-11-27 with the default Fluency.
- **The same 12 windows.**
  - The owner has not read them: the recompose read used Codex's verdicts.
  - Codex has read them.
  - The owner does not do an own read of the recompose pairs, because the control text appears in both reads.

## The candidate

- **Unchanged from control:** the Fluency template (the default, checked against `control-fluency-system.txt`), the Fluency runner (`gemini-3.8-flash-medium`), and every other stage and runner.
- **Fluency lines per call:** 5 instead of the runner's 30, for Fluency only. Other stages keep their runners' sizes.
- **Fluency context:** 15 lines before and 15 after, instead of 10 and 3. Context lines show English only, as now; the lines being edited carry their Japanese, as now.
  - The context is widened so each line still sees about as much of the scene as in a 30-line call. A control line in mid-chunk sees the whole 30-line chunk plus 10 before and 3 after.
  - This is a deliberate part of the candidate ("read the scene, revise a small unit"), not a second variable to separate later.
- **How it runs:** one normal pipeline job (Fluency, QC, Auto-fix, re-review, Escalate) on a fresh copy of the checkpoint, through `win/unit_harness.py`. That harness reuses the frozen `fx_harness.py` and overrides only the Fluency chunk size and context.

## Before the run

- **Inputs check on Windows:** record the inputs again and compare them with `records/inputs.json` from 2026-11-27.
  - If the git head, the stage runner slots or the runner configs differ, stop and report.
  - Differences in live templates, glossary or characters are recorded only, because the arm uses the checkpoint copy's own.
- **Copy check:**
  - the uploaded checkpoint's hash must equal `ef8d1f1c…`;
  - Draft and Review must select nothing;
  - Fluency must select the same 919 lines as on 2026-11-27.

## Gates, read and decision

As in `docs/2026-11-27-fluency-recompose-protocol.md`, with the candidate arm `unit5` in place of `candidate`.

**Gates:**
- no candidate-only export omissions;
- Triage at most control + 3;
- at least 10 of 12 windows differ.

**Read:**
- new seals, written before any model call: read order and sides with seed 20261207 (6 windows with the candidate on side A, 6 on side B); X/Y with seed 20261208.
- answers per window: `A, B or same | slight or clear | <optional line>`.

**Decision:** the candidate advances only if:
- the gates pass;
- it wins at least 10 of 12 windows, at least 6 of them clear;
- it passes the meaning gate. The meaning gate runs only after a read that passes, as in the recompose protocol.

**Failures:**
- no regeneration;
- one restart only, for an infrastructure interruption.

## Recorded, descriptive

- Fluency calls, rewrites requested and saved, QC and guard refusals.
- Re-review restores with their denominator; Auto-fix and Escalate counts.
- Words per line, lines changed from the checkpoint, Triage, wall time and tokens.

## Limits

- The control ran on 2026-11-27 and the candidate a day or more later, so a change in the model behind the runner is possible.
- One game, 12 windows, one run per arm. The windows were already seen by Codex.
- Five lines per call means about 190 Fluency calls instead of 35. With agy at concurrency 1, the arm takes about 2.5 to 3.5 hours.

## Amendment 1 (2026-11-28, before any candidate output was read)

**What changed:** at the owner's request, for speed, Fluency now runs on `vertex-gemini-3.8-flash` in **both** arms, instead of `gemini-3.8-flash-medium` (agy). That runner goes through OpenRouter with reasoning medium and up to 6 calls at a time.

**Why both arms:** changing only the candidate would change two things at once, the lines per call and the runner. So the control is re-run from the same checkpoint too.

**The arms:**
- `control-vx`: 30 lines per call, default context (10 before, 3 after).
- `unit5-vx`: 5 lines per call, 15 before and 15 after.
- Every other stage and runner is unchanged.
- The arms run one after the other, control first.

**What is not used for this read:**
- The 2026-11-27 control, which had agy Fluency.
- The first agy run of the candidate. It started at 02:29:31Z, was stopped about 5 minutes in (about 02:34Z), and its output was not read. It is kept as `%TEMP%\tsumugi-fx2` on Windows until clean-up.

**Unchanged:** the seals, the gates, the read and the decision rule. "Candidate" means `unit5-vx` and "control" means `control-vx`.

**Time:** each arm should take well under an hour.
