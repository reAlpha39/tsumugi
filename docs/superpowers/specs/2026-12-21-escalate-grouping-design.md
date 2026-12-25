# Grouped Escalate calls

Date: 2026-12-21. Status: reviewed (opus, 2026-12-21); revised after review.

## Why

Escalate makes one call per line: `ESCALATE_CHUNK_SIZE` is 1, and each call carries about 19.5k input tokens of scene. On live `one-night-after`, job 31 escalated 1,142 lines. Sol's quota ran out part way, and 765 lines went to the DeepSeek fallback.

The pilot on 2026-12-20 grouped up to 5 lines of one file per call, with one view of the scene (`docs/records/2026-12-20-escalate-grouping-results.md`). It passed every bar the owner had set:

| | One line per call | Grouped |
|---|---|---|
| Same action as today's calls | Reference (a second run agreed on 40 of 40) | 36 of 40 |
| Material meaning errors found only in this arm | 1 | 0 |
| Input tokens per line | 19,472 | 4,321 (78% lower) |
| Codex five-hour limit used | 12% | 4% |

The owner decided on 2026-12-21 to build it, with a 20-line span instead of the pilot's 40, so each call keeps more of the earlier scene.

The pilot ran with no fallback runner and made no Judge calls, and it never hit an over-budget group, a block or a split. This spec decides those paths.

## What changes

1. **Grouping rule.** Escalate's chunks come from a new `make_escalate_chunks(lines, size, span)` in `app/translation/escalate.py` (the harness's `group_lines`):
   - lines are sorted by file, then by position;
   - a line joins the current group when it is in the same file, the group has fewer than `size` lines, and the line is at most `span` ordinals after the group's first line;
   - otherwise it starts a new group.

   A group never holds lines from two files. `ESCALATE_GROUP_SPAN = 20`. The distance counts live lines that no longer parse, which the span block then leaves out. Orphans sit at `ordinal = -id` and never fall inside a span.

2. **Setting.** `Project.escalate_group_size` is an integer from 1 to 5, default 5. `open_db` adds it with `server_default` 5, and `PATCH /projects/{slug}` takes it as `Field(ge=1, le=5)`.
   - Settings > Pipeline shows it as a select labelled "Escalate lines per call", beside "Check re-review restores", disabled when Escalate is Off.
   - The stage reads the size once when it starts; a change applies from the next run.
   - A size of 1 gives today's requests byte for byte.

3. **Chunking.** The Escalate stage builds its chunks once with `make_escalate_chunks(lines, size, ESCALATE_GROUP_SPAN)` and passes them in. The count `_start_queued_stage` logs and the chunks `_prepare_pipeline_stage` runs come from that one list; Escalate does not thread a `chunker` argument through both. The queued log reads as it does today: "Escalate: N lines, K chunks of up to 5 lines".

4. **Request.** `build_escalate_request` keeps today's path, unchanged, for a piece of one line.
   - **Pieces of two or more lines** get the pilot's request (`build_group_request` in the harness):
     - the scene before the first line, then a span block from the first line to the last with each line to decide marked `[#id]`, then the scene after the last line;
     - `lines` lists every target, each with its own `box` from `box_for` with the line's `font_size`;
     - glossary, characters and term notes are built over the whole view, and the restore block covers every target;
     - history is trimmed from its far start and preview from its far end, down to `ESCALATE_MIN_BEFORE` and `ESCALATE_MIN_AFTER`, under `ESCALATE_PROMPT_BUDGET`.
   - **Budget by runner.** Whether the Escalate runner caps its prompt is read from a new runner attribute, `prompt_cap`: `AgyRunner` gives `MAX_PROMPT_CHARS`, and every other runner gives None, `AgyAcpRunner` included once it exists. The pipeline binds it into the builder with `partial`, as it does `judge_on`.
     - **Capped (agy on the command line):** a group is trimmed under `ESCALATE_PROMPT_BUDGET`, as the pilot ran.
     - **Uncapped (Codex, API, agy over ACP):** a group's history and preview get the same room a single line of the group would get: `ESCALATE_PROMPT_BUDGET` minus a one-line request's fixed part for the group's first line. The span block, the extra items and the extra restore blocks come on top. So a group keeps the scene before and after that one line gets, and the prompt can pass 28,500 characters. A ceiling, `ESCALATE_GROUP_MAX_CHARS = 60_000`, stands in for the budget in `over_budget` and the over-budget split.
     - One-line pieces keep `ESCALATE_PROMPT_BUDGET` on every runner, so a group size of 1 stays byte-identical to today.
     - If the group goes to a fallback that caps its prompt (an agy command-line runner), a prompt over its cap fails `too_long` there, and the existing handling applies. Every project's fallback today is an API runner.
   - **`judge_on`** arrives through the pipeline's `partial(..., judge_on=True)`, as today.
   - **Templates.** The builder takes two templates, the single one and the group one. A Prompt Studio `template=` override applies to the one the piece uses.
   - **A piece is not always a whole group.** A half from a split, or a missing-lines retry of 2 to 4 lines, also gets the grouped request. In a missing-lines retry, lines just answered appear in the span with their old English, because they are saved after the retry.

5. **Template stage.** A new prompt stage, `escalate_group`, holds the grouped wording.
   - **Default.** Built in `prompt.py` from `ESCALATE_SYSTEM` and `ESCALATE_USER` with the harness's anchored edits (`candidate_templates`), not pasted text. A test pins it to the measured `esc5-system.txt` and `esc5-user.txt`. A later change to the Escalate default must be carried to the grouped default too; the anchored edits fail loudly when an anchor is gone.
   - **Where the stage is registered:**
     - `span` goes into `VARIABLES`, `_VARIABLE_ORDER` and `STAGE_VARIABLES["escalate_group"]` (Escalate's variables plus `span`);
     - `DEFAULT_TEMPLATES` and a `_seed_template("escalate_group")` call in `open_db`;
     - `STUDIO_STAGES` and the `_BUILDERS` list in `studio.py`, and the stage check in `api/prompts.py`;
     - frontend `PromptStage`, `PROMPT_STAGES` and their labels.

     No `AiResponse` is written with stage `escalate_group`, so `run/stages.ts` does not change.
   - **Edits stay separate.** An owner-edited `escalate` template keeps governing one-line pieces. It is never copied into the grouped template.
   - **Known leftovers in the measured wording:** "saw only a few lines around this one", and a global `{{box}}` (no font size) beside each line's box. They stay as measured. On a BGI project with a default font size set, the two boxes can differ; the line's own box is the one QC checks.

6. **Prompt Studio.** The "Escalate (grouped)" tab renders the group holding the chosen line, found the way the pipeline would find it:
   1. `select_escalate_lines(scope={"file_ids": [line.file_id]}, options={"escalate_again": True})`;
   2. `make_escalate_chunks` with the project's group size and `ESCALATE_GROUP_SPAN`;
   3. the chunk that holds the line.

   A line whose chunk is a single line is `NotRenderable`: "No other Escalate line within 20 lines." The random-line pool picks only lines in a chunk of two or more. The group a real run builds can differ, because a run's scope and `needs_escalation_filter` decide which lines are selected.

7. **Failures.**
   - **Over budget: new.** An Escalate piece of two or more lines that is still over budget after trimming is split into halves, each tried again, down to single lines. Only a single line keeps today's `ESCALATE_TOO_LONG` failure with no call. Today, `pipeline.py` fails the whole chunk when `over_budget(request)` is true, which would fail all five lines of a group whose lines would each fit alone.
   - **Blocked: new.** On a multi-line Escalate piece, the blocked ladder skips `ESCALATE_STEPS` and splits at once (one condition on the `steps = ...` line in `_solve`). Single lines keep the full ladder. The steps shrink history and preview, but a group's span block stays whole, so the steps' "Answered with 3 lines before and 0 after." and "Answered with no context." notes would be false, and a blocked word inside the span would never be removed.
   - **Blocked with a fallback runner: unchanged code, wider effect.** With a fallback runner set and no content guard, `_solve` hands the blocked piece to the fallback before any step, and a content-guard hit also ends at the fallback. A group is handed over whole: one blocked line takes its clean neighbours to the fallback with it, where today only that line goes.
   - **Quota: unchanged.** The whole group goes through `_call` and `QuotaGate`, so it waits, or goes to the fallback runner, together.
   - **Missing answers: unchanged.** A reply that leaves lines out goes through the existing missing-lines retry, which may send a smaller grouped piece (see 4).

8. **Saving: unchanged.** `_save_escalate` applies each line's answer through `escalate_apply`, so a refusal (QC, glossary) holds only that line. Tokens are recorded once per reply event, not per line.

**Not changed:** `select_escalate_lines` and `needs_escalation_filter`, Escalate apply, the Judge, and the re-review check (it builds its own one-line check request on the Escalate runner).

**Known under-report:** the Context log line takes its window from `request.window`, which counts history and preview only, so for a group it under-reports the context sent. It stays as it is.

## Tests (written first)

- **`make_escalate_chunks`:**
  - one file per group;
  - at most `size` lines per group;
  - a line more than `span` ordinals after the group's first line starts a new group;
  - size 1 gives one line per chunk, in the same order as `make_chunks(lines, 1)`;
  - lines are returned in file and position order.
- **`build_escalate_request`:**
  - a one-line piece renders byte-identical to today at size 5 and at size 1;
  - a group renders the span block with `[#id]` marks, a `box` per item, `line_ids` equal to the piece, and a restore block per target;
  - a group is trimmed at both ends down to the minimums under `ESCALATE_PROMPT_BUDGET` for a capped runner;
  - for an uncapped runner, a group's history and preview get the same room as the group's first line alone, and the prompt may pass 28,500 characters but never `ESCALATE_GROUP_MAX_CHARS`;
  - a `template=` override reaches the template the piece uses;
  - an unknown `{{...}}` in an edited grouped template fails as an edited one-line template does today.
- **Grouped default:** equals the measured `esc5-*.txt`; an anchor missing from the Escalate default raises.
- **Pipeline, with a fake runner:**
  - size 5 makes the expected number of calls and saves one answer per line;
  - a group still over budget after trimming splits down until each piece fits; only a single line that cannot fit fails with `ESCALATE_TOO_LONG`;
  - a blocked group with no fallback splits with no ladder step, so neither "Answered with ..." note is written for it; its halves render grouped and its single lines run today's ladder and template;
  - a blocked group with a fallback runner goes to the fallback whole;
  - a reply that leaves lines out retries only those lines;
  - a quota hit on a group sends all its lines to the fallback;
  - one line's Escalate apply refusal does not touch its neighbours;
  - at size 1 the requests match today's.
- **Prompt Studio:** the grouped tab renders the line's group, refuses a line with no neighbour within the span, and the random pool picks only grouped lines.
- **API:** `escalate_group_size` takes 1 to 5, refuses 0 and 6 with a 422, and is in the project reply; `open_db` sets 5 on an existing database.
- **Frontend:** the select saves and is disabled when Escalate is Off; the Prompt Studio tab shows; the e2e layout sweep still passes.

## Field check (after deploy, on `one-night-after`)

1. Run Re-check, then the pipeline with Escalate on over a few files.
2. The Escalate queued log shows "N lines, K chunks of up to 5 lines".
3. Compare against job 31 over the same scope: Escalate calls, Codex five-hour limit used, and the Triage count.
4. Read 10 grouped rewrites against their Japanese.
5. Check Settings > Pipeline and the Prompt Studio tab in Light and Dark at 896 and 1440 px.

## Limits (for `docs/known-limits.md`)

- On agy over the command line, grouped calls keep less of the earlier scene than one-line calls: in the pilot, at a 40-line span, a median of 50 lines against 101. At 20 the loss is smaller. On uncapped runners a group keeps a single line's context, which the pilot did not run: about 35k to 40k characters per call instead of 28.5k, which by estimate still cuts input tokens per line by about 65%.
- `ESCALATE_GROUP_MAX_CHARS` (60,000) was chosen, not measured.
- The 20-line span itself was not measured; it only shortens what the pilot measured.
- Not measured in the pilot:
  - grouped prompts on the fallback runner;
  - Judge calls asked about several lines;
  - blocked, split or over-budget groups.
- A blocked group with a fallback runner sends its clean lines to the fallback too.
- The pilot was one game and 40 lines, and its agreement passed exactly at the bar. Setting the group size to 1 turns grouping off with no deploy.
