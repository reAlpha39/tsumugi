# Project Overview page (design)

Date: 2026-10-31. Status: approved in conversation; the written-design review's questions are answered below.

## Why

The owner's role in Tsumugi is small by design: agents draft, review, check and fix; the owner handles Triage, approves Reference proposals, spot-checks a sample and play-tests. Each of those lives on its own page, and the Run page (renamed **Pipeline** on this branch) is about one run, not the project. There is no single place that says how close the patch is to shippable, what is waiting for the owner, and what the work has cost so far.

The Overview page answers those three questions. It is a read-only page; it points to the pages where work happens.

## Decided

- **Name and place.** Nav item **Overview**, first in the project nav, URL `/p/<slug>/overview`. It becomes the page a project opens on (`/p/<slug>` index redirect, the Projects list link, the post-import navigation). Pipeline (`/p/<slug>/pipeline`, formerly Run) keeps the live run view, the stage strip, Run pipeline, Pause and Stop. The nav reads: Overview, Pipeline, Triage, Spot-check, Reference, Scripts, Patch, Logs (then Assistant when set); Settings sits in the bottom block with the run card, All projects and the theme switch (moved there on this branch, 2026-10-31).
- **Sections, top to bottom** (a mockup is in `.superpowers/brainstorm/15832-1793450641/content/overview-layout-v3.html`, not committed):
  1. **Progress.** Headline "N of M lines", where N counts accepted, approved and edited (`reviewed`) lines and M is all lines. One horizontal bar split by status with the counts under it as a legend. The segments are mutually exclusive and add up to M: accepted, approved, edited, in Triage, drafted (not in Triage), untranslated (not in Triage). Orphaned lines are left out, as `total` already leaves them out. `queries.progress` has no drafted or untranslated count, so the route computes them.
  2. **Usage.** The project's whole spend: number of pipeline runs, tokens in, tokens out, cost, total run time. Below, one row per runner: the runner name, the stages it ran, calls, tokens in, tokens out, cost. Three more sources count in the totals, each as its own row: **Scan** (prepare jobs from the Reference page), **Speaker naming** (the extra call `run_pipeline` makes for unnamed speaker tags, and any naming job), and **Assistant** (chat messages; `AssistantMessage` carries tokens, cost and model but no runner name, so the row is labelled "Assistant" with the model).

     **Runner attribution (owner's call).** Today a run records only the draft runner (`Job.runner`); reply events and `AiResponse` rows carry the stage, not the runner, and stage runners come from the mutable `project.stage_runners`. From now on each job records, per stage, the runner name and kind (`api` or `agy`) it used, and the per-runner figures (calls, tokens in, tokens out, reported cost) are kept on the job so they survive event pruning (extend `Job.summary["figures"]`). Every job made before this change goes into one row, "Earlier runs (runner not recorded)"; its counts still add to the totals. Old runs are never credited to the runner configured now.
  3. **Waiting for you.** Only the items that have something waiting, each with a link to its page: lines in Triage (`/triage`; counted as the Triage page counts them, orphaned lines with a translation included, so it matches the nav badge; field-check fix 2026-11-02), pending Reference proposals (`/reference`), an unfinished Spot-check sample (`/spot-check`), and a patch that is not built, or built before the latest translation change (`/patch`). `patching.readiness` returns only the progress counts today, so this needs a new record: the build time is saved when a patch is built (on the project), and the patch is stale when any `Revision` is newer than it. A status change (accept, QC) is not a translation change. Builder's call (mine): no separate item for "built but not installed". When nothing is waiting, one calm line says so.
  4. **Last run.** The latest pipeline run: number, status pill, start time and duration, lines handled, tokens. Links to Pipeline and Logs. Under it, **Reference**: character count (and how many were auto-named), glossary entry count, and whether a style guide is set (with its length).
  5. **Files.** One row per script file: name, line count, a small done bar with percent, lines in Triage. Files with lines in Triage sort first, then by file order. The first few rows show, with "Show all" expanding the rest in place.
- **Cost is provider-reported only.** No prices are entered in the app. Today only OpenRouter reports cost (`usage.cost`, saved on `reply` events and Batch draft `batch_done` events, summed by `events.event_figures`; the assistant saves `cost` on its chat messages). A runner with no reported cost shows "subscription" when its recorded kind is `agy` and "not reported" otherwise (also for the Earlier runs row). Totals add only reported cost; when some runners report none, the cost total says so (for example "$3.41 reported").
- **Old runs.** Pruned runs keep their figures in `Job.summary["figures"]`; the Usage totals read those, so trimming events does not shrink the totals.
- **Run time** (my call) is the sum of `finished_at - started_at` over finished jobs, paused time included (pauses are not recorded); a job with no `finished_at` adds nothing.
- **Look.** The existing Paper Soft cards, both themes, IBM Plex Sans, no charts beyond the one status bar and the per-file mini bars, no all-caps. It must pass the compact layout sweep (`frontend/e2e/layout.spec.ts`: add `overview` to `PAGES`) at 896, 1024, 1280 and 1440 px.

## Non-goals

- No editing, approving or starting runs from this page.
- No charts over time, no per-day history, no budgets or alerts.
- No hand-entered prices per runner (revisit only if a paid provider that does not report cost is used).
- Prompt Studio tries are not counted: they live in server memory only (newest 20) and leave no record.

## Anti-goals

- A dashboard that looks AI-generated: gradients, shadows, sparkle icons, a wall of equal cards. The page leads with Progress and Waiting for you; the rest is reference.
- Showing a cost total that silently leaves out unreported runners.

## Left to the builder

- Whether the data comes from one new summary route (for example `GET /api/projects/{slug}/overview`) or from existing routes (`GET /api/projects/{slug}`, `/triage/counts`, `/proposals`, `/spot-check`, `/patch/readiness`, `/files`, `/jobs/latest`, `/characters`, `/glossary`). A route that sums usage across every job in SQL is expected; per-runner grouping may need the runner name each run or reply event carries.
- How many file rows show before "Show all", and whether the page polls while a run is live (the Pipeline page already does).
- Component split and file names under `frontend/src/components/overview/`.
