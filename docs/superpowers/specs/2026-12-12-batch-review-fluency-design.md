# Review and Fluency by OpenRouter batch (B2)

**Design Specification**
**Date:** 2026-12-12
**Status:** Approved by the owner, 2026-12-12 ("lgtm"). Checked by a builder-check subagent (sonnet) on 2026-12-12; its four questions are settled as the assistant's calls in sections 2 and 4. Direction chosen by the owner, 2026-12-12: the reason is cost on a full first pass of a new game; approach B (first Review and Fluency go by batch, the re-review always makes normal calls).
**Extends:** B1, `2026-10-29-openrouter-batch-draft-design.md` (Draft by OpenRouter batch). Everything B1 says about submitting, polling, saving, falling back, Pause, Stop, deleting and cost holds for the two new stages unless this spec says otherwise.

---

## 1. Intent

A full first pass of a new game (dc5fl: 29,382 lines) runs Draft, Review, Fluency, QC, Auto-fix, re-review and Escalate. B1 halved the Draft stage's price by sending it as one OpenRouter batch. Review and Fluency send as many lines again, and Fluency more requests than Draft (10 lines per call, `FLUENCY_LINES`), so on a first pass they are most of what is left of the bill. B2 lets those two stages go by batch too.

### 1.1 Goals

1. A batch runner (B1's `batch` switch on an OpenRouter API card) in the **Review** slot sends the **first Review** by batch; in the **Fluency** slot it sends Fluency by batch. This holds in a pipeline run (`run_pipeline`) and in a single-stage job (`run_job`, `POST /jobs`), as B1 does for Draft.
2. Every answer is saved by the same code as a normal call of that stage, so the History, events, outcomes, QC and the judge are the same as a normal run's.
3. The Pipeline page shows the wait for these stages as it does for Draft.

### 1.2 Non-goals

- **The re-review never goes by batch.** It runs with the Review slot's runner (`run_job(stage="review", repairs_only=True)`); with a batch runner there it makes normal calls with that runner, as every non-batch stage does today. Reasons (owner's pick, approach B): it covers only the lines Fluency or Auto-fix changed (dc5fl jobs 36 and 37: 3,152 re-reviewed against 14,974 Fluency outcomes), it is the safety stage and carries the re-review check, and it would add a fourth wait.
- Auto-fix, Escalate, Prepare, speaker naming, the judge, the re-review check and Prompt Studio's Try it, as in B1.
- Waves (chunk 1 of every file, then chunk 2, ...) for fresh history: at 10 lines per Fluency call a 400-line file would take about 40 waits.
- Resuming a batch after a server restart (B1 section 6 still holds, and with up to three waits per run it now bites more often; see 6).
- A per-stage batch switch in project settings. The switch stays on the runner card; a project picks the batch card in the slots it wants.

### 1.3 Anti-goals

- A batch answer overwriting a line a person edited or approved during the wait (`_writable`, and the policy stamps B1 captures, checked at save time).
- A run that looks stalled or finished while a Review or Fluency batch is out and billed.
- A judge call, a re-review check call or a missing-line retry made while the stage holds SQLite's write lock.

## 2. Accepted trade: older English at chunk edges

Review's prompt shows the 10 earlier lines with their English (`review.py`, `format_context(history, with_translation=True)`); Fluency's shows 15 before and 15 after with English (`FLUENCY_HISTORY`, `FLUENCY_PREVIEW`). In a normal run one file's chunks go in order, so chunk N's history holds chunk N−1 after this stage edited it. In a batch every request is built before any answer comes back, so the history and preview hold the English from before the stage: for Review the Draft English, for Fluency the reviewed English before Fluency. For Fluency at 10 lines per call, the 15 history lines are always lines this same stage is about to rewrite.

This is B1's option 1 applied to two more stages, and it is accepted for the cost. The field check (section 8) reads chunk edges for it. No prompt or template changes.

The same holds for the term and character blocks (assistant's call after the builder check, 2026-12-12): every request is built before any answer is saved, so a judge verdict saved for one chunk (a new form, an entry made flexible) or a form a stage adds is not in any other chunk's prompt in that batch. A normal run shows it from the next chunk of the file on. The Fluency guard checks the forms current at save time, so a later chunk's rewrite is judged against the new forms, but its prompt did not list them. Accepted for the same reason; the field check notes any line where this shows.

## 3. What the owner sees

- **Settings › Runners.** The batch checkbox label becomes "Batch: about half price, answers in minutes to hours. Draft, Review and Fluency; other stages make normal calls." The "Used by Draft" pill gains its siblings: a batch card in use shows "Used by Draft", "Used by Review" and/or "Used by Fluency" for the slots that hold it (builder's call whether this is one pill per slot or one pill listing them).
- **Pipeline page.** A Review or Fluency stage by batch shows the same three steps as Draft (B1 section 2): "Batch sent: …", a status event only on change, "Batch … completed in …", then the per-chunk replies and saves. The header pill "Waiting for batch", the run card's "Review, waiting for batch" / "Fluency, waiting for batch" and the strip's figure work for these stages as for Draft (`batchWait` in `components/run/stages.ts` today returns nothing unless the stage is `draft`).
- **The re-review** with a batch card in the Review slot runs as normal calls; its log reads as today.
- Pause, Stop, the billed note on Stop, Cost on "This run", the Logs page and Copy log: as B1.

## 4. How a Review or Fluency stage runs with a batch runner

`pipeline._run` today branches to `run_batch_draft` when `stage == "draft"` and the runner is a batch runner. It branches to the batch path when the runner is a batch runner and **either** the stage is `draft`, **or** the stage is `review` and `repairs_only` is false, **or** the stage is `fluency`. Every other case uses the per-file worker pool as now.

The batch path is B1's, generalised over the stage (rename `batch_draft.py` to something like `batch_stage.py`; builder's call):

1. **Build.** Each chunk's request comes from `run.build_request(db, project, chunk, config, None, True)`, the stage's own builder with the run's settings (`judge_on` included), and its context from `build_context` as `_chunk` does for `review` and `fluency`. Draft keeps building through `pipeline._request`. A chunk whose source no longer parses fails here, as now. Fluency's chunk size stays capped at `FLUENCY_LINES`. Kept per chunk beside the policy stamps (assistant's calls after the builder check):
   - **the request itself.** `save_batch` today parses an answer against a blank `ChunkRequest` with only the line ids, which is enough for Draft. Review and Fluency answers must be parsed against the chunk's real request, because `parse_reply` reads its `review`, `note_optional` and `restore` flags; a blank request would misread every action.
   - **each line's English as built** (`{line id: translation}`). `apply_review` and `apply_fluency` skip a line whose English is no longer the `selected` text; in the batch path `selected` is this snapshot, not the chunk reloaded at save time (which would always match). So an answer about English that changed during the wait is skipped even when the change left the line `drafted`.
2. **Submit, poll, Pause, Stop, 413 split, 402 and the poll-error limit:** as B1.
3. **Save,** per completed batch. The answered chunks are saved file by file, files in parallel up to the stage runner's `max_concurrency` and each file's chunks in order, each worker inside `procs.owned_by((slug, job id))` so Stop kills an agy judge call, as `_work_file` does (assistant's call after the builder check: a serial save would make every judge call one after another, and the Judge is an agy runner). Each worker checks `_proceed` before each chunk: Pause holds there; Stop makes no further runner call (no `_finish` resend, no judge) but still saves the answers already paid for, each without its follow-up calls, and the run ends `cancelled`. For each answered chunk, in this order, as `_chunk` does:
   1. `_finish` (lines the reply left out are retried alone as normal calls), only when the run is not halted and the chunk's policy stamps still match;
   2. `_ask_judge` for the stage's term questions, when the run carries a judge and the stamps still match (normal calls to the Judge runner, under the run's judge gate);
   3. `_save` with the results, failures, `judged` and the policy stamps.
   No runner call is made while a write lock is held: commit before `_finish` and before the judge, as `_chunk` does (it commits only inside `_save`).
4. **Fallback** for failed chunks, and the guard that stops the stage instead of falling back when the batch ended badly or more than half of it failed: as B1, with one change for every batch stage, Draft included (assistant's call after the builder check): a chunk whose answer could not be read at all (`parse_reply` raised `InvalidReply`, so the result carries a `diagnostic_reason` and no replies) counts as failed for the guard. Today it counts as answered and `_finish` resends all its lines at full price, so a model that ignores the reply format in batch would cost a normal call per chunk, the case the guard exists for. Below the guard such a chunk falls back like a failed one. A fallback chunk runs through `_chunk`, so it gets its judge exactly as a normal call does.
5. **Delete** a completed batch: as B1.

The stage's summary (`_record_stage_summary`, including Fluency's `rewrote` count, which decides whether the re-review runs) comes from the saved outcomes, so it needs no change. A batch runner still gets no Fallback runner (`_fallback_for`), as in B1.

## 5. Where the code goes

- `pipeline.py`: the branch in `_run` (section 4). Nothing else, so the file does not grow.
- The batch stage module (today `batch_draft.py`): the stage-aware build and the judge step in the save. `save_batch` and `run_batch_draft` keep their shape.
- `api/settings.py`: no change; `batch` is still refused off OpenRouter and on a preset.
- Frontend: the checkbox label, the "Used by" pills, and `batchWait` accepting `review` and `fluency`.

## 6. Known limits (accepted)

- **Older English, and the term and character blocks as they were at submit, in every request** (section 2).
- **Up to three waits per run** when Draft, Review and Fluency all hold batch cards (B1 measured a 7-minute median; up to 24 hours before OpenRouter expires a batch). The re-review, Auto-fix and Escalate between and after them make normal calls.
- **A server restart during any of the waits fails the job** (B1 section 6). The batch is billed and its answers lost; the next run sends those lines again. With three waits instead of one this is more likely; resuming stays a later part.
- **Batch cards must name a model id, not an OpenRouter preset** (`/batches` refuses presets). A slot that uses a preset today needs a second card with the model id and the reasoning level written out.
- **Today every project's Review and Fluency slots hold `gemini-4-hydrogen-medium`, an agy runner, which has no batch mode.** B2 saves nothing until the owner puts an OpenRouter batch card in those slots for a new game.
- **The batch provider is OpenRouter's choice** (the cheapest that serves the model in batch), so a batch Review or Fluency may run on a different provider than the same card's normal calls.

## 7. What is left to the builder

- The module's new name, and whether the "Used by" pills are one per slot or one listing the slots.
- Event kinds stay B1's (`batch_sent`, `batch_status`, `batch_done`, `batch_stopped`), recorded under the stage that runs.
- Whether the batch path reuses `_chunk`'s commit-before-call steps by calling a small shared helper or by repeating the two lines; either, as long as section 4.3's order and lock rule hold.

## 8. Done when

1. **Backend tests** (fake transport, B1's recorded fixtures):
   - a batch runner in the Review slot sends first Review by batch and the re-review as normal calls with the same runner (`repairs_only=True` takes the worker pool);
   - a batch runner in the Fluency slot sends Fluency by batch, in chunks of at most `FLUENCY_LINES`;
   - a Review and a Fluency batch answer save with the same History, outcomes, events and QC as the same answer through a normal call (Fluency's guard and `selected` translations included);
   - a term question in a batch Review or Fluency answer asks the judge (a normal call) before the save, and the verdict lands as in a normal run; with no judge, nothing is asked;
   - a Review answer with `keep`, `restore` and `flag` actions and a Fluency answer parse against the chunk's real request;
   - a person's edit during the wait is kept, and so is an English change that left the line `drafted` (the build-time snapshot); a changed policy stamp skips the chunk's save as in B1;
   - an unreadable answer counts toward the more-than-half guard, for Draft too, and below the guard falls back as a failed chunk;
   - the save runs files in parallel, each file in order; Pause during the save holds before the next chunk; Stop during the save makes no further call, saves the answers without their follow-up calls and ends `cancelled`;
   - a failed chunk falls back through `_chunk` (judge included); the more-than-half guard stops the stage;
   - Stop during a Review or Fluency wait ends `cancelled` with the billed note; Pause holds the poll;
   - Fluency's `rewrote` count after a batch Fluency still starts the re-review;
   - a single-stage Review job and a Fluency job with a batch runner both go by batch;
   - Draft by batch is unchanged (B1's tests pass as they are).
2. **Frontend tests:** the new checkbox label; "Used by Review" / "Used by Fluency"; `batchWait` and the header pill for a running or paused Review or Fluency stage with an open batch, and not for the re-review (which records no batch rows).
3. **Field check** on a copy of a project with fresh drafts (not live data), with the owner's OpenRouter card copied as a batch card with a model id, in the Review and Fluency slots, one or two files:
   - the Pipeline page shows "Waiting for batch" during Review and during Fluency, in Light and Dark at 896 and 1440 px;
   - the re-review runs as normal calls;
   - the Cost row shows the batch part for each stage, and matches OpenRouter's activity page;
   - read the lines at chunk edges (the first two lines of each Fluency chunk and the last line before it) against the middle of chunks, for repetition, a changed name or form of address, or tense drift that a normal run would not have; note what is found in the results doc.
