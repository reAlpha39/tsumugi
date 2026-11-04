# Pipeline and runners settings page (U4)

**Design Specification**
**Date:** 2026-11-04
**Status:** Approved by the owner, 2026-11-04 ("lgtm"), after the mockup `mockup-pipeline.html` was reviewed change by change: stage rows in pipeline order, no numbered markers, no monospace outside tag chips, no `·` metadata joins, no left status rule, no `On` / `Off` labels, the honorifics checkbox on its own line, the Review-without-Fluency warning as a banner plus an ochre select, and the runner list collapsed to name and kind with a red Remove runner.
**Extends:** the R2 runner card spec (`2026-10-30-lines-per-call-design.md` §4), the compact layout spec (`2026-10-29-compact-layout-design.md`) and the Paper Soft design rules in `AGENTS.md`. Everything not mentioned here stays as those say.

---

## 1. Intent

Settings › Pipeline and runners is the one screen that sets what every run does, and it reads badly. The stage table lists Auto-fix before Review, which is not the order anything runs in. A stage's runner select, its description and its status are crammed into three table cells. The rule "keep Review on when Fluency is on" is a clause inside the Fluency description. Runner cards, each a full six-column form, stack below the table, so finding a runner means scrolling past six stages first.

This part reorders the stage list, gives every stage one fixed three-column row, surfaces the Review/Fluency trap as a warning, and collapses the runner list to one line per runner with the form opened on demand.

### 1.1 Goals

1. Stage rows read in the order the pipeline runs.
2. Each stage row states name, what it does, which runner it uses, and whether it is on — in the same place for every row.
3. Turning Review off while Fluency is on is visible as a warning, not a sentence to be found.
4. A runner is identified at a glance and edited in place, without six expanded forms on the page.

### 1.2 Non-goals

- Any backend change. Every field shown already exists in `RunnerView` and the project settings.
- Changing what a stage does, what it calls, or the order in which the pipeline executes. Only the list on this screen is reordered.
- The run screen (`RunPage`) and its progress strip.
- Adding a runner health check (a key that is stored but invalid still reads as stored).

## 2. Stage list

`components/settings/PipelineStages.tsx`. Rows are shown in pipeline order — draft, review, fluency, qc, autofix, rereview, escalate — with fallback last. This is display order only; the pipeline's own order is `pipeline.py` and does not change.

Every row is a three-column grid: `150px | minmax(0,1fr) | 216px`.

| Column | Content |
|---|---|
| Name | The stage name in 500 weight. QC gets the sub-line "Always on"; Re-review gets "Runs with Review". |
| Description | Muted body text, full sentences. |
| Control | A runner select for draft, review, fluency, autofix, escalate and fallback. A muted status line for qc ("Automatic, no runner") and rereview ("Uses the Review runner"). |

- **No numbered markers.** The list is a sequence but the numbers carry nothing the position does not.
- **No left status rule.** Rows are separated by a hairline top border only.
- **No `On` / `Off` labels.** A stage's state is readable from its select value. "Off, skip review" and "Off, no fallback" are the off state.
- **Selects:** the em-dash label form is gone. Options read `Off, skip review`, `Off, skip fluency`, `Off, skip escalation`, `Off, no fallback`, `Same as Draft`.
- **QC and Re-review** have no select. QC is `apply_qc` inside every write. Re-review is a second Review-runner pass over lines Auto-fix repaired or Fluency rewrote (`pipeline.py:1824`); it uses the Review runner slot, so there is no separate choice.
- **Honorifics checkbox** sits on its own line under the Fluency description, at the description column's left edge, not inline with the sentence.
- The Draft row keeps no extra label: it is required, and a run cannot start without it. Its description is one line, "Translates every line from the Japanese." — the old clause about Auto-fix and Reference is cut, since Auto-fix has its own `Same as Draft` option and Reference has its own card.
- **Fallback** keeps its name, which is what the code, the log line and `summary.fallback` call it. Its description states the two triggers rather than the symptom, so it covers any stage's runner: "Takes over a line in two cases: the runner was blocked by a prompt filter, or it failed after its retries. Put it on another provider, so the same block does not stop it too."
  The last sentence is advice, not a rule — nothing enforces that the fallback sits on a different provider.

### 2.1 Reference card

A second card, below Stages and above Runners, titled **Reference**, holding one row in the same three-column grid:

| Column | Content |
|---|---|
| Name | `Reference`, sub-line `Also names speakers` |
| Description | Reads the scripts and proposes glossary terms, characters and a style guide for you to check on the Reference page, and names the speaker tags no character matched. One careful pass, not the throughput of a whole run. |
| Control | A runner select: `Same as Draft` (default) or a named runner. |

It is a separate card because it is not a pipeline stage: it runs when the owner starts it from the Reference page, not as part of a pass over Lines. The backend already supports it — `prepare.py:188` `prepare_runner_for` reads a `prepare` slot and falls back to `draft`, and `api/jobs.py:171` runs speaker naming on `runner_for(..., "draft")`. Nothing surfaces the `prepare` slot in the UI today, so in practice it is always empty.

- The Draft description is one line, "Translates every line from the Japanese." It keeps no clause about Auto-fix or Reference: the Auto-fix default is conveyed by that row's own `Same as Draft` option.
- Speaker naming has no slot of its own and still uses the Draft runner. The row states this by covering both jobs under one choice; a separate speaker-name runner is not part of this part.

## 3. Review without Fluency

The rule is that Fluency rewrites the English with no sight of the Japanese, and only Review re-reads the source. With Fluency on and Review off, nothing checks a rewrite against the source.

Three signals, one message:

1. A banner above the stage card, shown only when `fluency !== ''` and `review === ''`:
   **Review is off while Fluency is on.** Fluency polishes the English without the Japanese, so nothing checks a rewrite against the source. *Choose a Review runner*, or turn Fluency off.
   The link focuses the Review select.
2. The Review select takes an ochre border and the ochre tint while the condition holds.
3. The Review description is otherwise unchanged. (An earlier draft repeated the warning under the description; it was cut as a duplicate of the banner.)

The banner is a `role="status"` live region, so a screen reader announces it when turning Fluency on raises it.

## 4. Runners

`components/settings/RunnerEditor.tsx`.

**Collapsed row** — one line, name in 500 weight, the kind (`API` or `agy`) in muted 12px, and a button on the right: `Edit` when closed, `Close` when open. Nothing else on the line: parallel, chunk size and key state live in the open form, and are identical across runners, so showing them on every row is noise.

**Open row** — the row's own form below it, with no divider between the header line and the form. Fields stay as R2 sets them: Name, Kind, Model, Parallel, Lines per call, Timeout, then Endpoint (API only), the key field, and a footer with `Remove runner` (danger button). Saving is global; see §4.1.

- **Removing is destructive** — it deletes the runner's keyring entry. The button uses `dangerButton` (`border-crimson bg-surface text-crimson`, hover `bg-crimson-tint`), not a neutral one.
- **Key state** shows only in the open form: "Key stored in the OS keyring" or the key field itself. `has_key` is true for every working runner, so it earns no space on a collapsed row.
- **Model** is shown as configured, never humanized. A humanized name drifts from what the runner actually calls.
- **Add runner** appends a new row at the bottom, expanded, with Name focused and defaults API / parallel 2 / 30 lines / timeout 120. Its header reads `Untitled runner` until a name is typed.
- The header count (`Runners 4`) is server state and updates only after a successful save.

### 4.1 Saving is global, and stays that way

`PUT /api/settings/runners` replaces the whole runner list and deletes the keyring entry of every saved runner missing from the payload (`api/settings.py:144`). A per-row save is therefore not implementable on this backend: sending one row would delete every other runner's key.

So there is one `Save runners` button for the whole list, as today. It moves into the card header beside `Add runner`, so it is reachable without scrolling past every open form, and it carries the state that was previously only discoverable by pressing it:

- Disabled while no row differs from the server.
- Beside it in ochre when something differs: `1 unsaved change`, `3 unsaved changes`.
- Row footers keep `Remove runner`, and a new row keeps `Cancel`; they lose any save.

The validation message numbering rows across the whole list (`Runner 6: name is required.`) is correct — card 6 is the sixth `aria-label` — and does not change.

## 5. Wording removed

- The page help loses "with a Review runner set, only after review, and with a Fluency runner set, only after polish." It becomes one line: *Each stage uses one runner. A line that comes through clean is accepted automatically.*
  **Cost, accepted:** that clause was the only place the page said setting a Review or Fluency runner changes what "clean" means. The banner covers the failure case only.
- The Review row loses the note "Nothing checks a draft against the source." The banner carries that message when it is true.

## 6. Layout

- The three-column stage row collapses at the container breakpoint already used by the table (720px): columns stack, name first.
- The open runner form keeps R2's `@container` behaviour: one row above 850px, stacked below.
- `e2e/layout.spec.ts` covers this section through `SECTION_GROUPS`; the new rows must be added to nothing, but the sweep must still pass at 896 and 1440 in both themes.

## 7. Tests

- `PipelineStages.test.tsx`: rows render in pipeline order; QC and Re-review show no select; the banner appears only when Fluency is set and Review is not; the banner link focuses the Review select; the honorifics checkbox is disabled while Fluency is unset.
- The Reference card: `Same as Draft` is selected when `stage_runners.prepare` is unset; choosing a runner writes `stage_runners.prepare`; the Draft description no longer mentions Reference.
- `RunnerEditor.test.tsx`: collapsed rows show name and kind only; Edit opens the row, Close collapses it; the open form has no divider above it; Remove runner is the danger button; Add runner appends an expanded row with defaults; `Save runners` is disabled with no changes and enabled with one, and the header states the count; Save still validates and reports as it does today.
- No backend tests change. This part touches no Python. The `prepare` runner slot already exists and is read by `prepare_runner_for`; the UI only starts writing it.
