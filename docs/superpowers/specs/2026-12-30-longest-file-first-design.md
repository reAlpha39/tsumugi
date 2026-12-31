# Longest file first

Status: approved by the owner on 2026-12-30.

## Why

A stage gives each file to one worker from start to end, and hands the files out in id order. A long file that comes late keeps one worker busy at the end while the others have nothing to do. Simulated from the timings of a real run (6 workers, Draft plus Fluency, 22 routes one after another), longest first takes about 51 hours where id order takes about 61.

## What it does

- **Order.** `pipeline._run` hands the files to its worker pool by the number of lines they have in the stage, most first. A continued run counts the lines done before the Stop too (2026-12-31; it went by the lines left, which put a long file that was nearly done at the bottom of the list). Files of equal size keep id order. This holds for Draft, Review, Fluency, Auto-fix, Re-review and Escalate.
- **Files list.** The Pipeline page lists the files in the order the stage hands them out, so done and running files sit above the waiting ones and the list opens at the right place.
  - The run saves that order when the stage starts (`summary["stage_order"]`); the list does not guess it from the sizes.
  - In a continued run, files the stage finished before the Stop keep their place by length (2026-12-31). Files with nothing to do in the stage come last.
  - A completed run lists its files in the order of its routes, those on no route last, and without Read-through by file id. Read-through saves the order of its routes too (2026-12-31).

## What does not change

- One worker keeps story order: it gains no time, and a stopped run then leaves the first scripts done.
- Draft, Fluency and first Review on a batch runner keep story order. The other stages of a batch runner are normal calls and are sorted.
- Read-through has its own pool and reads routes in story order. The lines it leaves to Re-review are sorted with that stage.
- Prompts, chunks, chunk numbers and the order of the chunks of a file. The log can start with "Chunk 63 of 162".

## Accepted effects

- A run stopped partway has the longest scripts done, not the first ones.
- A new form of a flexible glossary entry shows up in the prompts of every later chunk, and an entry takes at most 4 forms, so the order can decide which forms an entry gets. With several workers this already depended on timing.
- The re-review check shows up to 4 earlier lines, some from the file before. That file may now not be re-reviewed yet, so such a line can show a Fluency text that is restored later. One worker already showed later lines in that state.
- Longest first is not faster in every case, and line count says little about time in Re-review and Escalate. No gain is claimed for those stages.
- The order of the list can change at each stage.

## Approaches

1. **Sort at the pool, for every stage (picked).** One stable sort, no list of stages.
2. Sort in `_start`: would also reorder the batch stages.
3. Move only files above the median to the front: simulated, slower on 12 of 22 routes, because the short files at the end are what evens out the workers.
4. For the list, keep story order and only scroll to the first running file: smaller, but wrong when the page is already open as a stage starts.

Splitting one file between workers (about 48 hours in the same simulation) is left out by the owner.
