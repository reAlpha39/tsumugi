# Logs page: every run, with its result and why it failed

Status: design, awaiting the owner's approval (2026-12-11).

## Why

The Logs page lists only pipeline runs (`list_jobs` filters on `PIPELINE_RUN`). Reference, Audit terms, Name speakers and Extract runs leave no record the owner can open once the Reference header's run line is gone, and the header's "Failed · Logs" link (`runLine.ts`, `ReferenceHeader.tsx`) lands on a page that never shows the run it points at. The owner wants to see, for every kind of run, what it produced when it succeeded and why it failed when it did not.

## Goals

- Logs lists Pipeline, Reference, Audit terms, Name speakers and Extract runs.
- A run's detail shows its result counts for its kind, and the existing Failures, Decisions and Verbose views.
- The Reference header's Logs link opens that exact run.

## Non-goals

- No assistant actions in the list. They all go into one job that never finishes (`assistant/events.py`).
- No single-stage `POST /jobs` runs. They are not listed today either; that stays.
- No new log writes or new event kinds for failures. Failures already go to `job.log` (`{line_ids, error}`) and `failed` events, for Reference as well as Pipeline.
- No paging change (the list still loads every run, 500 at a time).

## Approaches

- **A. A result section for each kind (picked by the owner).** The list adds a kind field and kind chips. The detail swaps Pipeline's chunks, files and accepted counts for that kind's counts, read from `job.summary`.
- B. Pin the run's last summary event at the top. Less code, but a Reference run has no single summary event, and a run that fails early has none, so the result is missing exactly when it is needed.
- C. Show the last result on Reference. Part D removed the "Last audit" line from Reference on purpose, and it would give no history.

## Design

**Kind.** Derived on the server from `Job.options`: `pipeline` gives Pipeline, `prepare` Reference, `audit` Audit terms, `name_speakers` Name speakers, `extract` Extract. Every other job stays out of the list. `run_item` returns `kind`; `GET /jobs` lists those five kinds and keeps its `total`.

**List.** Kind chips (All, Pipeline, Reference, Audit terms, Name speakers, Extract, with counts) sit beside the existing status chips, and the two filters combine. Each row names its kind.

**Detail strip by kind.** Started, duration and status stay for every kind. Then:

- Pipeline: unchanged.
- Reference: candidates asked, proposed, declined, and the judge's accepted, edited and flagged counts when the judge ran (`summary.judge`, `summary.style_judge`, `summary.flag_suggest`).
- Audit terms: checked, accepted automatically, settled by the Judge, declined, left for the owner, lines sent back (`summary.audit`).
- Name speakers: named and left unnamed.
- Extract: new, kept, moved and orphaned lines, and the unreadable scripts by name.

**Two small server writes (my call).** Name speakers and Extract keep their result only in event data today. Their workers will also write it to `job.summary` (`summary.names` with `named` and `unnamed`, and `summary.import` with the import counts and `unreadable`). A run from before this change shows no result counts; its events still show.

**Failures view.** Kept as it is. For a Reference run it lists the failed batches' errors (their `line_ids` are empty, so it shows no line links). A run that failed outright shows its `failed` event's message as the reason.

**Deep link.** Logs reads `?run=<id>` and selects that run. The Reference header's link becomes `/p/<slug>/logs?run=<job id>`.

## Constraints

- UI rules: no explainer lines and no captions. Labels, data and actions only. Light and Dark at 896 and 1440 px and on a phone; add the new states to `e2e/layout.spec.ts`.
- Tests first, for each kind's mapping and for the list filter.

## Left to the builder

- How the strip mapping is split into files (one small map per kind is enough).
- Labels for the counts, kept short.
- Whether a running non-pipeline run on Logs updates live or on Refresh (today's RunDetail behaviour applies).
