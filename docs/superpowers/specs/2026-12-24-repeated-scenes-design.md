# Repeated scenes: translate once, copy the English

Date: 2026-12-24. Approved by the owner 2026-12-25, with a first copy still in Triage copied as it stands (see "Accepted"). Plan: `plans/2026-12-25-repeated-scenes.md`.

Found on `tengoku-no-vinea`: the side stories opened from the game's Select menu (`ain_00`, `ain_00_1`, `ain_00_2`, `laf_00`, `vin_05`) replay scenes of the main story (`main_36`, `main_37`, `main_23`, `main_47`). The game stores each replay in its own script, so the import rightly makes two lines, and the pipeline translates both.

The owner asked for one translation used twice, to save tokens.

M2g (translation memory) was parked on 2026-10-28 because copying single lines is risky and saves little inside one game. Its note already asked for this rule: fill a line only when its neighbours match too. This part does only that, inside one project. M2g across projects stays parked.

## Measured (read-only, 28 projects, 620,098 lines, 2026-12-24)

A repeated scene is a run of consecutive lines with the same speaker and the same Japanese as an earlier run. Test copies of projects are left out, and so is `amanee`, whose repeats are menu entries.

Most repeats are single lines, and those are not copied. In a count that included `amanee`, 82% of repeated lines had different neighbours (「はい」, 「え？」, 「…………」). Where both copies of such a line are translated, 36% have different English, and some of those differences are right for their scene.

Calls saved with a minimum run of 10 lines. "Calls" is Draft and Review at 30 lines per call plus Fluency at 10; the chunk split described below is included.

| Project | Lines copied | Calls saved | Of all calls |
|---|---|---|---|
| toriko | 631 | 95 | 2.9% |
| rearohx3-2 | 951 | 154 | 2.7% |
| tengoku-no-vinea | 659 | 101 | 2.1% |
| rearo | 409 | 41 | 0.9% |
| one-night-after | 271 | 33 | 0.5% |
| all 28 projects | 3,259 | 444 | 0.4% |

Re-review, Auto-fix and Escalate save a little more; that is not counted. Calls are not tokens: a cached style guide makes a call cheaper than its size suggests.

**Why 10 lines.** Each copied scene splits a chunk (see "Chunks"), which costs about half a call. A short run therefore costs more than it saves:

| Minimum run | Lines copied | 30-line calls saved, per stage | 10-line calls saved | Worst project, 30-line calls per stage |
|---|---|---|---|---|
| 5 | 4,027 | 52 | 339 | 12 more calls (anemoi) |
| 8 | 3,552 | 71 | 312 | 4 more (jktm) |
| **10** | **3,259** | **73** | **298** | **2 more (jktm)** |
| 15 | 3,083 | 77 | 285 | 2 more (jktm) |

Over the three stages the totals are nearly level: 443, 454, 444 and 439 calls. 8 saves the most by a hair; 10 is chosen for caution, because a longer run is stronger proof that it is the same scene, and because it equals the number of held lines that splits a chunk.

The second gain is consistency. In `one-night-after`, 96 of the 362 lines in repeated runs of 5 or more have the same English in both places.

## Change

### Which lines are copies

A new module, `app/translation/repeats.py`, holds a pure function over the project's lines that are not orphaned, ordered by `file_id`, then `ordinal`. "Earlier" and "earliest" below mean this order:

1. Two lines match when `line_type`, `speaker_raw` and `source_raw` are all equal.
2. A run of `MIN_RUN` (10) consecutive lines of one file that matches an earlier, non-overlapping run, in the same file or another, links each of its lines to the matching earlier line. Longer scenes are covered by their overlapping runs of 10.
3. Lines linked directly or through each other form a group. A scene stored three times gives groups of three.

From those groups, `held_lines(db, scope)` returns each copy's id with its file, its ordinal and its first copy's id:

- Only an **`untranslated`** line inside the run's scope can be a copy. A redraft (`include_drafted`) holds nothing that already has English.
- The **first copy** is a line of the group that already has English, anywhere in the project: approved or reviewed first, then accepted, then drafted; within a status, the earliest. A `drafted` line outside the run's files with clean QC and no flags does not count: it is waiting for its own stages, which this run will not give it, so its copy would be an unread draft with nothing in Triage. With no such line, it is the group's earliest `untranslated` line in scope, and that one is translated normally.
- A line whose source no longer parses with the parser settings is never held. Draft skips it and says so, as today.

Nothing is stored. The result is worked out again whenever it is needed, so a Resume, a server restart, or an owner's edit during the run needs no special case.

### Draft

Only when `job.options["pipeline"]` is set. `_start` is shared with the single-stage job (`POST /jobs`), which works as today.

After `select_lines` and `_keep_blank_sources`, Draft leaves out the held lines. `select_lines` itself does not change, so speaker naming still sees every tag. The held lines stay `untranslated`, so Review, Fluency, Auto-fix, Re-review and Escalate leave them out with no change to their selection.

When lines are held, the log says: `Held 659 lines of repeated scenes; they get the first copy's English when the run ends`.

### Chunks

A chunk today is the next 30 selected lines of a file, whatever lies between them. The model sees 10 lines before the chunk and 3 after, but not a gap inside it. With a 175-line scene held, one chunk could join two unrelated scenes.

So `make_chunks` takes the held lines as `(file_id, ordinal)` pairs, since it sees only the selected lines, and starts a new chunk when 10 or more of them lie between two selected lines. Review and Fluency chunk in two places (`_start_queued_stage` for the count, `_prepare_pipeline_stage` for the work); both must get the same chunks, which the existing `chunks=` parameter allows. The new chunk's history then shows the end of the held scene in Japanese. This applies to Draft, first Review and Fluency. Re-review, Auto-fix and Escalate already work on scattered lines and are unchanged. With nothing held, every chunk and prompt is byte-identical to today's.

### Copying at the end

In `_finish_pipeline`, after `accept_clean` and before the "awaiting review" and "awaiting polish" counts, in the same transaction. Not when `outcome` is `failed`: the Auto-fix and Escalate halts call `_finish_pipeline` too. A Stop never reaches it. For each held line whose first copy now has English:

1. Skip it unless it is still `untranslated` (the owner may have typed one).
2. Write the first copy's current text with a `Revision` (stage `tm`, author `rule`) and an `AiResponse` (stage `tm`, author `rule`, action `copied`, note `Copied from #16.`), both with this run's `job_id`.
3. When the first copy is `drafted`, take over its `flags`, as a new list. Whatever its status, take over its `qc_ignored`, but only when both lines have the same `font_size`: a dismissed box warning says nothing about a larger font.
4. Run QC on the copy, with one `qc_env` for all of them. Its result can differ from the first copy's: the box follows the font size, and the address rule reads the lines around it.
5. Status `accepted` when the first copy is accepted, reviewed or approved, and the copy's QC is clean; otherwise `drafted`. A copy never becomes `reviewed` or `approved`, since nobody looked at it there.

Held lines whose first copy still has no English stay `untranslated`. They go into `job.log` as one entry with the error `Not copied: the first copy has no translation`, so they show in Triage beside the line that failed, and the run ends `done_with_errors`. It is one entry for all of them because Logs counts each entry as a failed chunk. "Not copied" is a new Triage reason, because an error without a known prefix is shown as "Invalid reply", which would be wrong here. Without this, a line the prompt filter always blocks would keep its copies Japanese with nobody told.

The run's figures: copies count in `accepted`, and each file's copies are added to `summary["files"]`, so no file shows more lines done than it has. The log says `Copied 655 lines of repeated scenes, 651 accepted`.

`needs_review_filter` and `needs_polish_filter` add `tm` to the revision stages they compare with. Otherwise a review answer from before the owner discarded the line would count for the copied text.

On screen, History titles the entry "Copied" (the existing fallback) and `stages.ts` gets `tm` with the label "Repeated scene". Scripts' "Agent changes" filter does not list copies: it is for changes to a draft. There is no setting.

## Accepted

- **A first copy still in Triage is copied as it stands, as `drafted`.** Leaving the copy Japanese would put a hole in the scene if the owner builds before the next run. The cost: a flag or a QC issue shows in Triage once per copy, so the owner settles the same line twice, and the next run can spend Review, Auto-fix or Escalate calls on the copy, after which the two can differ. The other choice is to copy only from an accepted, reviewed or approved line, and leave the rest Japanese until the first copy is settled and the pipeline runs again.
- **A later edit to the first copy does not reach the others.** The owner edits each, as today.
- **"Review accepted lines", "Polish accepted lines" and a redraft treat a copy as its own line.** They cost calls for both, and the two can drift apart.
- **A discarded line gets the same English back** on the next run while another place still has it, the first copy too. For a fresh draft, discard both. To change one, type over it.
- **The first copy is first by file id, not by story.** On `tengoku-no-vinea` the replay `ain_00_1` has the lower file id, so it is translated and `main_36` gets the copy. The text is the same scene either way.
- **A scene stored three or more times can mix sources,** because the first copy is picked per line. It only happens when the copies were partly translated or approved before the run.
- **The first copy is translated in its own surroundings.** Only the edges of a scene of 10 or more lines see different neighbours, so a pronoun or a "you" at an edge can fit one place better than the other.
- **Review and Fluency see no English for a held scene** next to the lines they work on: Review shows it in Japanese, Fluency leaves it out. This touches up to 10 lines (Review) or 15 (Fluency) at each edge.
- **During the run the held lines read `untranslated`**, and a Build made then ships them in Japanese, like any line the run has not reached.
- **Short replays are still translated twice.** `dc5` has 「おまじない？　どんな？」 as "A spell?" and later "A charm?", in runs of 6 to 8 lines.
- **The assistant's run card still counts held lines** ("about N lines").

## Left out: lines that are only an ellipsis

The owner was offered a second rule: write 「…………」 as "..." without a model. It is not in this part.

- It would cover 8,537 lines (1.4%) and save 1.3% of the 30-line calls (3.2% on `tengoku-no-vinea`), only because chunks get filled with other lines instead.
- A chunk shows the model only its own lines. With 「…………」 taken out, the model reads a question and the next remark with no sign that someone stayed silent between them. How much that hurts is not measured.
- The accepted English also varies more than expected: 「…………」 is "......" 876 times and "..." 469 times, while the base style guide asks for "...".

It could come back as its own part if silent lines stay visible inside the chunk as context. That changes the prompts, so it needs a test on the runners in use.

## Approaches

1. **Hold the copies, fill them when the run ends** (this spec). It saves every stage's calls and gives both places the same final English.
2. **Copy right after Draft.** The copies would still go through Review and Fluency, which are most of the calls, and could drift apart again.
3. **Show the first translation to the model as a hint.** This helps consistency and saves nothing.
4. **Copy by hand through the API, per project.** No code, but it has to be repeated for every game, and the lines would be marked as human edits.

## Tests

`tests/translation/test_repeats.py` (the pure function and `held_lines`):

- A run of 10 matching lines in another file links all 10; a run of 9 links none.
- A different speaker, or a different line in the middle, breaks the run.
- A repeat inside one file links; a run that overlaps itself does not.
- Three copies give one first copy and two held lines.
- The first copy is the approved line even when it comes later; a `drafted` one beats an untranslated one; an orphan is never used.
- Only `untranslated` lines in scope are held; a first copy outside the scope that has English is used, and one without English is not.

`tests/translation/test_pipeline_repeats.py` (with `FakeRunner`):

- No request in any stage holds a held line's id, and the copy ends `accepted` with the first copy's final text (after a Fluency rewrite), with its `Revision` and `AiResponse`.
- A first copy left `drafted` with a flag gives a `drafted` copy with the same flag, in Triage; a copy with a QC issue of its own is `drafted`.
- `qc_ignored` is taken over with the same `font_size` and not with another.
- A line reviewed, discarded and then copied as `drafted` still needs review.
- An owner's edit to a held line during the run is kept.
- A stopped run copies nothing; its Resume does.
- A first copy whose Draft failed leaves the copy `untranslated`, in `job.log` and in Triage.
- A run that halts in Escalate copies nothing.
- After the run, no file in the job's `files` has more lines processed than its total, and a fully held file is listed.
- A chunk breaks at 10 held lines and not at 9.
- With no repeated scene, the requests equal those made without this part.
- A single-stage Draft job holds nothing.
- The Review and Fluency chunk counts in the log match the calls made.

## Field check

On `tengoku-no-vinea`, whose run (job 6) ended as failed at 19 of 1,001 chunks:

1. Deploy, then Resume job 6. The log says 659 lines are held: 377 in `main_36`, 175 in `main_37`, 51 in `main_23`, 46 in `vin_05` and 10 in `ain_00`. If the other files were translated in a run of their own first, run these files instead; the counts are the same.
2. When it ends, compare `ain_00_1` #16 to #99 with `main_36` #23479 to #23562: the English is identical and History names the first copy.
3. Read the lines just before and after a copied scene in `main_36` for a jump in sense.
4. Build, Install, and read one copied scene in the game in both places.

## Review

Reviewed against the code by a fresh agent on 2026-12-24. Fixed from it: flags are taken over (a flagged first copy would have given an unflagged copy that the next run could accept), `tm` in the two filters, the order that defines "earliest", how `make_chunks` learns of the held lines, the per-file figures, copies of a line that keeps failing, the place in `_finish_pipeline`, and the reason for 10. Checked in the code after it: BGI, AdvHD, Artemis and CatSystem2 put engine codes back from each entry's own script text (`bgi/adapter.py:268`, `advhd/export.py:142`, `artemis/adapter.py:151`, `catsystem2/english.py:98`), so two lines that look equal but hold different codes still export their own. Checked on 2026-12-25 while writing the plan: Hibiki and Kirikiri `.ks` keep inline tags in the source text, so equal lines hold equal tags, and they splice only the message's own span. Yu-ris and Kirikiri `.scn` store the message as it stands. Siglus takes the `#Z` mark from the line's own row, and NScripter2 the voice tag from its own script line. No engine needs a special case.
