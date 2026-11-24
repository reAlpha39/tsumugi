# Pipeline page on a phone

Date: 2026-11-24. Status: built on branch `feat/pipeline-phone`, field check outstanding. Mockups: `assets/2026-11-24-pipeline-phone-mockup.html` (three phone frames at 390 px) and `assets/2026-11-24-pipeline-desktop-mockup.html` (the desktop page with a Before / Show removed / After switch); both have a Light and Dark switch and invented sample data.

## Why

The owner checks long runs away from the Windows box. On a phone the Pipeline page is unusable today: the Live log and the "This run" column share a fixed grid (`minmax(0,1fr)` and 340 px), so at 390 px the log is about 20 px wide. The shell already has a phone layout (48 px top bar and navigation drawer up to 720 px, from the Scripts redesign part C); only the Pipeline page body needs one.

What the phone is for: see whether a run is going and which stage it is in, spot failures, Pause, Resume or Stop it, read recent decisions, and sometimes start a run.

## Goals

- At 720 px and below the Pipeline page fits the screen with no horizontal page scroll, and every control is usable by touch.
- The live log stays the centre of the page, as the owner's rules require.
- Drop the project-wide "N accepted, N in triage" totals from the stage strip at every width.

## Non-goals and anti-goals

- No change to the page above 720 px except the totals removal.
- No server change; the page uses the job, events and project data it reads today.
- Not a summary-only phone page: losing the live log on a phone counts as failure.
- No nested scrolling on the phone (a scrolling log inside a scrolling page).

## Approaches

- **A. Stack everything in one scrolling page:** cheapest (mostly CSS), but the log would scroll inside a scrolling page, which is clumsy on a phone and fights Auto-scroll.
- **B. One view at a time, like Scripts on a phone (picked):** the header and a compact status stay on top; a switch picks the live log or the run details to fill the rest, and only that part scrolls. Reuses the Scripts phone pattern, keeps the log central, and leaves the log's Auto-scroll logic alone.
- **C. Summary only:** state, stage and Pause/Stop, with the log behind a link to Logs. Least work, but it drops the live log.

The owner reviewed B in the mockup and asked for the totals to go.

## Design

### Every width

- `PipelineStrip` no longer shows the accepted and in-triage totals (its `progressBlock`). The "This run" card keeps its rows; "Accepted so far" there counts this run only and "In triage" is project-wide, as today. The project-wide accepted count stays on Overview.

### Phone (720 px and below, the same `max-[720px]` breakpoint the shell and Scripts use)

From the top: page padding 16 px (Scripts' phone value), gap 12 px.

1. **Header.** Row 1: "Pipeline" and the state pill (plus "Waiting for batch" when shown). Row 2: the elapsed and start time in muted text. Then the buttons at full width and 40 px tall: Pause and Stop side by side while running; Resume and Stop while paused; Run pipeline alone when idle, with the two "Also ... already accepted" checkboxes stacked under it; "Stopping after the current chunk" text while stopping. The error line stays under them.
2. **Reference note** (`SetupNote`), when there are pending proposals: the text and the "Review in Reference" link stack.
3. **Status card**, replacing the stage strip on a phone: the current stage's name in indigo, "stage N of M" in muted text, and its count on the right (the strip's figures: "1,240 of 3,152", "QC 3,152 checked", the batch wait text); a thin progress bar under it; then the fallback and judge lines the strip shows today, when present. A finished run shows "All N stages done" with a check and a full moss bar; a stopped or failed run shows the stage it stopped in, with no check. No job yet: no status card.
4. **Switch:** two equal segments, "Live log" and "This run". "Live log" carries the count of failed events in the run (`kind === 'failed'`, the Errors view's rule) in crimson when above zero. It opens on Live log each visit; the choice is not remembered.
5. **Selected view**, filling the rest of the height; only it scrolls:
   - **Live log:** the existing `ActivityLog` card. Its toolbar's first row holds Decisions/Errors/Verbose and Auto-scroll; the stage chips go on a second row that scrolls sideways instead of wrapping. Rows already reflow below 480 px.
   - **This run:** one scrolling column of three cards: **Stages** (every stage of `job.stages` as a vertical list: a moss check when done, a filled indigo dot and indigo text for the current one, a hollow dot when waiting, its count on the right; the fallback line under the list), then the existing **This run** totals, then **Files**. In this view Files is not its own scroll region.

Above 720 px the page keeps its current layout (header, note, strip, the log and the 340 px column).

## Tests

- Unit tests first for each new rule: the strip without totals, the status card's text for running, finished, stopped and no-stages jobs, the failed-event count, and the switch showing one view at a time.
- `e2e/layout.spec.ts`: add Pipeline at 390 px in Light and Dark with both views open, checking no horizontal page overflow and that the log fills the space below the switch. The existing 896 and 1440 px sweeps stay.
- Field check on the Windows box: open Pipeline on the owner's phone during a real run; Pause, Resume and Stop work, the log follows new rows, and This run scrolls.

## Left to the builder

- How the phone and desktop layouts share components (CSS classes at the breakpoint, or a small media-query hook where the markup differs). Prefer CSS where the markup is the same.
- Exact spacing within the cards, matching the mockup and the existing tokens.
