# Grouped re-review check (Verify)

Date: 2026-12-24. Status: built, merged (`0f1ccee1`), deployed and field-checked on `dc5fl-test` (2026-12-24; result in `AGENTS.md`); reviewed (sonnet, 2026-12-24); revised after review. The owner kept both choices below as they stand (2026-12-24). Plan: `docs/superpowers/plans/2026-12-24-grouped-verify.md`.

"The check" below is the re-review check: code stage `rereview_check`, shown as **Verify** in the UI.

## Why

When a review wants to restore, flag or rewrite a line whose only earlier change is Fluency's, the check asks the Escalate runner about that line, one line per call. On real `one-night-after` rewrites Sol disputes about 13% of the lines, so a full pass needs about 1,330 calls and about 310 Sol credits (est.).

A test on 2026-12-24 sent all disputed lines of one review request in one call (`docs/records/2026-12-24-grouped-check-results.md`). It passed its frozen bars:

| | Grouped | One line per call |
|---|---|---|
| Real errors caught | 10 of 10 | 10 of 10 |
| Good lines cleared (same 30) | 14 | 14 |
| Sol credits per line | 0.103 | 0.231 |

Estimated for a full pass: about 340 calls and 140 credits, saving about 170 credits. The credit and token figures assume Custom agent is on for Codex; with it off, every call carries more fixed input, so grouping saves more.

The test never hit a failed, blocked or incomplete call, never asked about more than eight lines at once, and ran only on Sol. This spec decides those paths.

## What changes

1. **Grouping rule.** The lines a review chunk wants checked (`check_cases`) are taken in story order. A line joins the current group while the group has fewer than `CHECK_GROUP_MAX = 8` lines and the line is at most `CHECK_GROUP_SPAN = 80` ordinals after the group's first line. Otherwise it starts a new group.
   - Both limits sit just outside what the test held: at most 8 lines, 2 to 71 ordinals apart, in scenes of up to 96 lines. They would have split none of its groups.
   - A review chunk holds one file, so a group does too.
   - The span limit matters where Fluency rewrote few lines. A 30-line review request can then cover hundreds of story lines, and one group would show up to 240 lines of scattered scene.

2. **A group of one line is today's request, byte for byte,** with the `rereview_check` template. The test's single calls ran this request.

3. **Request for two or more lines.** A new `build_check_group_request` in `app/translation/rereview_check.py`, as the test built it:
   - **Characters and glossary:** built over all the group's lines.
   - **Scene:** every line that the single calls would show (15 before and 14 after each line), once each, in story order. A line of this group is marked `>> [#id]` with `(line under review)` as its English. `...` stands where live lines are left out; orphans do not count as a gap.
   - **Earlier lines of the story:** each line's own recall (at most four), in group order, each story line once (by line id). A line the scene already shows is left out. With none left the block reads `(none)`.
   - **Lines under review:** today's block for each line, separated by a blank line.
   - `line_ids` and the reply schema hold every line of the group.
   - **Disputed lines of the chunk's other groups** are not marked, since the model is not asked about them. Their English reads `(English not shown)`, as today.

4. **Template stage.** A new prompt stage, `rereview_check_group`, holds the grouped wording.
   - **Default:** built in `prompt.py` from `REREVIEW_CHECK_SYSTEM` and `REREVIEW_CHECK_USER` with the test's five anchored edits, which fail loudly when an anchor is gone. The helper that does this for Escalate is shared.
   - **Variables:** the same five as `rereview_check`. No new variable.
   - **Registered in:**
     - `STAGE_VARIABLES` and `DEFAULT_TEMPLATES` in `prompt.py` (`CHIP_VARIABLES` follows by itself), and a `_seed_template` call in `open_db`;
     - `STUDIO_STAGES`, `_BUILDERS` and the stage conditions in `random_line_ids` in `studio.py`;
     - the runner mapping in `assistant/tools/try_prompt.py`;
     - the frontend's `PromptStage`, `PROMPT_STAGES`, labels ("Verify (grouped)") and `runnerFor` in `PromptsPage.tsx`;
     - tests that list the stages: `test_prompts_api.py`, `test_person_prompt_pin.py`, `test_studio.py` (its `STUDIO_STAGES[:-1]` assumes `rereview_check` comes last) and the `getPrompts` mocks in `PromptsPage.test.tsx`.
   - **Edits stay separate.** An edited `rereview_check` template keeps governing one-line calls and is never copied into the grouped one, as with grouped Escalate.
   - No `AiResponse` or event is written under the new name. Records stay under `rereview_check`.

5. **When a group does not come back whole.** The lines without a valid answer are asked again one at a time, through today's path and template. This covers every case with one rule:
   - the call failed, timed out, was blocked, or its reply could not be read: every line of the group;
   - the prompt was over the runner's limit (agy on the command line): every line of the group, with no call spent on the group;
   - the reply left lines out or gave an unknown action: only those lines.

   A line that also fails alone is handled as today: the review's answer applies, with a `fallback` line in the log. One `info` event says why: "Verify could not settle 4 of 4 lines together: <reason>. Asking them one at a time." The reason is the runner's error. An API runner returns an unreadable reply as an empty answer with no error, so there, and for left-out lines, it is "no valid answer for these lines".

   A runner that is down costs one extra call per group. As today, failed checks do not count towards the pipeline's failure streak.

6. **Stop and quota: today's rules, applied per call.**
   - **Stop** is read before each call, the one-line calls after a partial group included. When it is set there, or when it kills a running call, the review's answer is dropped for every line the chunk wanted checked, settled ones too.
   - **A call that completes although Stop was pressed** is applied, as today, when the chunk needs no further check call (no line left out, no group queued). With one group per chunk this now covers all of the chunk's checked lines. They have been checked, so the result is safe to keep.
   - **No quota and no wait allowed:** the lines not yet settled keep Fluency's text and wait for the next run. The group is not split, since single calls would meet the same quota.

7. **Records: unchanged.** Each line keeps its own `settled` event, `AiResponse` row, History note and place in `job.summary["rereview_check"]`. Token use is recorded once per call. The check gate counts calls, so a group takes one slot.

8. **Prompt Studio.** A "Verify (grouped)" tab renders the chosen line together with up to three other lines of its file that Fluency changed: the nearest by ordinal, the earlier one on a tie, orphans left out, within `CHECK_GROUP_SPAN`.
   - Which lines a review will dispute is not known outside a run, so this is a sample. Four is the usual size of a real group.
   - The chosen line must be one Fluency changed, with the Verify tab's error otherwise. With no other such line it is `NotRenderable`: "No other line Fluency changed within 80 lines."
   - The random-line pool holds only lines that render. It reuses the one pass over the project that the Verify tab's pool already makes, then compares ordinals within each file.
   - **Small fix:** both Verify tabs default to the Escalate runner, which is the one that runs the check. Today the Verify tab starts on the first runner in Settings, and the assistant's try tool refuses the stage with "no runner set".

**No new setting.** "Check re-review restores" still turns the check off.

**Not changed:** which lines are checked, what a decision does to the line, the one-line prompt, re-review itself, and Escalate.

## Decisions the owner may want to overrule

- **Every runner gets grouping,** though only Sol was tested. Grouped Escalate shipped the same way. The other choice is to group only on Codex runners until another one is measured.
- **No off switch.** Turning grouping off needs a deploy. The other choice is a "Verify lines per call" setting like Escalate's.

## Tests (written first)

- **Grouping:** at most eight lines per group, story order, nine lines make eight and one, a line 81 ordinals after the group's first starts a new group, no lines make no group.
- **Request:**
  - one line renders byte-identical to today;
  - two far-apart lines show both scenes with `...` between, and overlapping scenes show each line once with no `...`;
  - an orphan between two lines is not a gap;
  - only the group's own lines are marked; a disputed line of another group shows `(English not shown)` with no mark;
  - recall holds a story line once and none that the scene shows, and reads `(none)` when nothing is left;
  - `line_ids` and the schema keys equal the group.
- **Grouped default:** an anchor missing from the one-line default raises; the template is seeded in an existing database; an edited one-line template is not copied.
- **Pipeline, with a fake runner:**
  - four disputed lines make one call and four settled lines, with mixed keep and restore answers applied per line;
  - two groups in one chunk settle every line once;
  - a failed, blocked or too-long group is asked line by line, and the log says why; so is an empty answer with no error;
  - a reply that leaves one line out asks only that line again;
  - a line that also fails alone takes the review's answer;
  - a Stop that kills the group call, or that is set between the one-line calls after a partial group, leaves every disputed line of the chunk unrestored; a group call that completes after Stop is applied;
  - no quota during a group call leaves its lines for the next run, with no single calls; no quota during the one-line calls after a partial group keeps the lines already settled;
  - a batch Review takes the same path;
  - the summary counts lines, not calls.
  - `test_stop_between_checks_leaves_the_chunk_unrestored` is rewritten: its two restores become one call, so it needs a group that comes back partial.
- **Prompt Studio and assistant:** the grouped tab renders four lines when three neighbours exist and two when one does, refuses a line with no neighbour, and both Verify stages default to the Escalate runner.
- **Frontend:** the tab shows with its label and default runner; the e2e layout sweep passes.

## Check before merge (no model call)

Build the test's grouped requests of two or more lines (39 of the 40) with the product code on the saved copy, and compare them with `.superpowers/check-group/requests.json`. The fortieth had one line, which the product sends as a one-line request.

33 must be identical. The other six (`g-6-1`, `g-11-0`, `g-51-0`, `g-53-281`, `g-64-2`, `g-67-307`) must differ only by one entry: the test repeated a line under review inside the earlier-lines block, and the product leaves it out. The earlier-lines rule was already run against the 39 requests and gives exactly these six. The rest of the prompt is compared once the product code exists.

## Field check (after deploy, on `one-night-after`)

1. Run Review with Fluency on over two or three files.
2. In the log, one Verify reply covers several lines, and there is about one Verify call for every four lines asked.
3. Compare Verify's input tokens per line with the 2,104 of the test. That figure needs Custom agent on for Codex.
4. Read ten lines the check settled against their Japanese.
5. Open the "Verify (grouped)" tab in Light and Dark at 896 and 1440 px.

## Limits (for `docs/known-limits.md`)

- Tested on one game, one run per arm, 10 real errors, Sol only, without h-scenes. One line of difference would be noise.
- The two group limits are taken from what the test happened to hold; larger groups were not tried.
- A failed group costs one extra call before its lines are asked alone.
- One blocked or guarded word anywhere in the wider scene stops the group, so such scenes save nothing.
- An owner who edited the Verify prompt must edit the grouped one too.

Existing entries to reword:

- "Checks run one at a time within a chunk": now one group at a time.
- "A check prompt over the runner's limit ... fails once and falls back to re-review's answer": a group is split into one-line calls first.
- "A resumed run can therefore make thousands of one-line check calls": now grouped calls, up to eight lines each.
