# Prompt Studio (M3d)

**Design Specification**
**Date:** 2026-10-28
**Status:** Draft, for the owner's review. Direction approved by the owner, 2026-10-28 ("lgtm" on the recommendation; the screen settled over a mockup session: B's layout with D's live prompt, one System/User switch, History-style diffs, clickable rows, "Saved template" and "Unsaved edit" columns, a Random lines button, the Save behaviour in 4.6). Checked by a builder-check subagent (sonnet); its findings are folded into 4.1, 4.2, 4.5 to 4.7 and 7. The owner chose tuning on lines whose newest text is still Fluency's over a replay of a line's past state (2026-10-28, "go with your recommendation").
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`, section 5.5 and the `PromptTemplate` model in 3). Everything not mentioned here stays as it says. The part's place in the plan is M3d in `docs/superpowers/plans/2026-10-23-master-plan.md`.

---

## 1. Intent

Each LLM stage (draft, review, fluency, auto-fix, escalate) reads one active `PromptTemplate` row, seeded from `DEFAULT_TEMPLATES` in `translation/prompt.py`. Nothing in the app can show or change them: tuning a prompt today means an offline script (the F1 spike ran the repo's own request builders by hand) and a code change.

Prompt Studio is a Settings section where the owner edits a stage's template, sees the exact prompt it makes for a chosen line while typing, and tries the edit against the saved template on a few lines with a real runner, side by side, before saving. A try never writes anything.

The first expected use is the review restore bar: about 9 of 44 restores in the M3c2 field check lost style only (Huh/Hah, quote marks). The owner would add a sentence to the review template and see whether the edit keeps style-only Fluency changes while still restoring real meaning losses. A line review already restored cannot be replayed as it was before the restore (4.1); the try uses lines whose newest text is still Fluency's or auto-fix's (in D.C.5, the 21 Fluency rewrites job 34's review kept, or fresh ones from a `fluency_again` run).

### 1.1 Goals

1. Edit the template of any of the five stages, with Save, Discard and Reset to default.
2. See the exact prompt a run would send for one chosen line, live as the template is typed, with no runner call.
3. Try the saved template and the unsaved edit on the same few lines with the same runner, and read both answers side by side.
4. A template that would break a run cannot be saved.

### 1.2 Non-goals

- **Several named templates per stage.** The model allows it (v1 spec: one for a small local model, one for a cloud model); nothing has needed it. One active template per stage, edited in place.
- **Prepare and speaker-naming prompts.** They live in code (`prepare.py`, `prepare_characters.py`, `prepare_style.py`, `speakers.py`), run once per project, and their problem in the M2d checks was the agent judging differently from run to run, not wording.
- **Automatic prompt tuning, scores across tries, template version history.** Reset to default is the only way back. History of each line already shows what text it got from which run.
- **Moving the reply format out of the template.** The JSON reply contract stays inside the editable text, so existing projects need no migration (4.5 guards it instead).
- **A "From a run" or "Needs you" line picker.** Typing or pasting ids (the Logs page's Copy log carries them) and Random lines cover it for now; add a picker when typing gets tedious.

### 1.3 Anti-goals

- A try that writes to a line, a revision, an `AiResponse`, a job event or a job row.
- A prompt shown in the Studio that differs from what a run would send for that line.
- A save that changes a template while a pipeline run is reading it.

## 2. Where it lives

A new Settings section **Prompts** in the Translation group, after Style guide (`sections.ts`; route `/p/<slug>/settings/prompts`). The section has the usual unsaved-changes prompt (`UnsavedPrompt`, `useBlocker`) when leaving with an unsaved edit.

## 3. Layout

From top to bottom (the mockup the owner approved):

1. **Template card.**
   - Stage tabs: Draft, Review, Fluency, Auto-fix, Escalate. A tab shows a small ochre dot when its saved template differs from the default.
   - One **System / User** switch above both panes. It switches the editor and the prompt pane together, so both always show the same part. There is no second switch.
   - **Left pane: the template editor** for that part. Under it, the variables this stage supplies, as chips (`{{style_guide}}`, `{{characters}}` and so on).
   - **Right pane: the prompt for one line.** A line id box ("Prompt for line #3346") and the character count of the exact text against the runner's limit (agy: 30,000). The pane shows the rendered prompt, updated as the template is typed, with no runner call.
   - In the right pane, text added by the unsaved edit is marked green and text it deleted stays in place, marked red, with no strikethrough (the History diff colours, `--add-strong` and `--del-strong`). The character count counts only what would be sent, so red text is not counted. The marks compare the unsaved edit with the saved template; with no unsaved edit the pane shows the plain prompt.
   - Save bar: **Save**, **Discard**, **Reset to default**, then an **Unsaved edit** pill while there is one.
2. **Try it card**, full width.
   - A line id box (ids typed or pasted, `#` optional), a **Random lines** button, a runner select, and **Run both** (or **Run** when there is no unsaved edit).
   - A table, one row per line. Columns:
     - **Line:** the #id, then the Japanese source, then the line's current translation, each on its own row.
     - **Saved template:** the answer to the prompt built from the saved template.
     - **Unsaved edit:** the answer to the prompt built from the unsaved edit. The column is left out when there is no unsaved edit.
   - An answer shows the action as a pill (Keep, Rewrite, Restore, Flag; a draft answer has no action) and its note. A rewrite, restore or draft shows its text as the History word diff against the line's current translation: the same component as History (`HistoryDiff`), a − row and a + row, changed words on the strong colours, no strikethrough.
   - A whole row is clickable. Clicking it selects the row (highlighted, with a bar on the left) and puts its line into the prompt pane above.

The screen follows the owner's UI rules: IBM Plex Sans in the editor and the prompt pane; monospace only in the variable chips and the line ids; Light and Dark themes; no shadows except the selected row's left bar.

## 4. Behaviour

### 4.1 The prompt for a line

The prompt pane and every try build the request with the stage's own request builder (`_build_draft_request` / `_request` in `pipeline.py`, `build_review_request`, `build_fluency_request`, `build_autofix_request`, `build_escalate_request`), passing the template text (saved or unsaved) instead of the active row. Today every builder reads the active row itself (`pipeline.py:102`, `review.py:82`, `fluency.py:148`, `autofix.py:84`, `escalate.py:104`), so each builder and its pipeline wrapper gains an optional template parameter; a run passes none and behaves as now. So a review of a line Fluency changed carries `earlier` and `changed_by`, auto-fix gets its issues and box, and Escalate gets its window, exactly as in a run.

A review prompt is built as a `review_again` run builds it (earlier review answers ignored, `earlier_text(..., ignore_reviews=True)`): a try asks "what would review say about this line now", and a run without `review_again` would not select an already reviewed line at all. `earlier` is present only when the line's newest revision is still a Fluency or auto-fix one (`translation/earlier.py`), so a line review already restored has no `earlier` and is reviewed as a plain line. The Studio does not rebuild a line's past state: that would break "the prompt shown is the prompt a run sends". (The assistant's call.)

The character count is measured against the limit of the runner chosen in Try it (agy: 30,000 characters and the Windows command-line check in `agy_runner.py`). For a runner with no limit (an API runner) the count is shown alone.

A line is rendered **alone in its request**: `{{lines}}` holds that one line, and history and preview are its real neighbours. A run sends chunks of several consecutive lines; a try picks scattered lines, which a run would never send together, so one line per request is the only way the prompt shown is the prompt sent. (The assistant's call.)

The pane shows a clear message instead of a prompt only for structural reasons: the line does not exist, has no source, or (for every stage but draft) has no translation. Otherwise it shows whatever the builder makes, even where a run's selector would skip the line (auto-fix on a line with no QC issue renders `"issues": []`). Rendering the pane must not call a runner and must not write; the builders read ORM rows, so the render must not mutate any (no autoflush of a changed attribute).

### 4.2 Try it

- Up to **20 lines** per try. Each line is one request per column, so Run both on 20 lines makes up to 40 runner calls. Calls run in parallel up to the runner's `max_concurrency`. (The assistant's calls.)
- The runner select lists every configured runner, defaulting to the stage's runner (for auto-fix, the draft runner when the auto-fix slot is empty, as in a run).
- The reply is read with the same parser and options the stage uses (`parse_reply` with `review`, `note_optional`, `restore` as that stage sets them). A cell shows the **model's answer as parsed**, not what a run would then save: the rules after the reply (`apply_review` turning a rewrite on a changed line into a flag, Fluency's guard, the QC progress checks) are code the template does not change. (The assistant's call.)
- A cell whose line got no usable entry in the reply shows "No usable answer", with the runner's raw text folded under it when the runner gives one (agy's `RunnerError.detail`; `ApiRunner` today drops an unreadable reply and returns no entries, which also reads as "No usable answer"). A runner error or a blocked prompt shows as what it is ("Blocked by prompt filter"). The Save warning in 4.5 keys on "No usable answer".
- A try makes one call per cell: no ladder, no split, no missing-id retry. An `ApiRunner`'s own HTTP back-off on 429 and 5xx (`runners.py` `_post`) stays as it is.
- A Stop button ends a try in progress and kills its runner processes, as a run's Stop does (H1b). Process ownership today is keyed by `(slug, job_id)` (`proc.py`); a try has no job, so it gets its own owner key, each worker thread enters it itself (`owned_by`, as `pipeline.py` does), and a stop flag keeps workers from starting new calls after the kill. An `ApiRunner` call in its back-off cannot be interrupted; its cell is dropped when it returns. An agy process started by a try is tracked for the exit handler like a run's.
- A try is allowed while a pipeline run is active; it uses its own calls and does not touch the run.
- Results live in the page only. They are lost on reload or when leaving the section. Nothing is stored on the server: no `Job`, no `JobEvent`, no `AiResponse`, no `Revision`, no line change.
- Each try shows its token counts if the runner reports them, small, under the table.

### 4.3 Random lines

Random lines replaces the line id box with **5** random lines from the whole project that the current stage could take: draft, any line with a source; review and fluency, translated lines; auto-fix, translated lines with an open QC issue; escalate, `drafted` lines holding a flag or an open QC issue. If fewer exist, it takes what there is; if none, the box is left as it was and a short note says why. (The assistant's calls: the count, the whole project, and the per-stage pools.)

### 4.4 Save, Discard, Reset to default

- **Save** writes the system and user text to the stage's active `PromptTemplate` row. It is refused (409, with a plain message) while a pipeline run is queued, running or paused, because a run reads the active template for every chunk and a save would change prompts mid-run. (Re-check QC is refused the same way.)
- **Discard** drops the unsaved edit.
- **Reset to default** loads the stage's `DEFAULT_TEMPLATES` text into the editor as an unsaved edit; the owner then Saves or Discards it. So Reset can be tried first like any other edit.
- The existing default-template migrations (`_update_review_template`) only touch a template that still equals an older default word for word, so a saved edit is never overwritten by a later migration.

### 4.5 What Save checks

Save is refused, with the reason shown next to the save bar, when:

1. the text uses a variable the stage does not supply. Each stage's set is declared once as a constant beside `VARIABLES` in `prompt.py`, with a test that it equals the keys the stage's builder fills, so the check and the chips cannot drift from the builders. Today draft, review and fluency supply no `{{box}}` (a review template using it would fail every review call, an AGENTS.md known limit this closes); auto-fix fills `history` and `preview` with empty strings, so its chips leave those two out while the check still allows them;
2. the user part lacks `{{lines}}` (no line would reach the agent);
3. either part is empty.

Save is allowed, with a warning the owner must confirm, when the most recent try of this unsaved edit had a cell whose reply could not be read. (Untried edits save without a warning; the variable checks still apply.)

### 4.6 What Save and Discard do to the Try it table

- **After Save:** the Saved template column is dropped (that template no longer exists). The Unsaved edit column stays with its answers unchanged and is renamed **Saved template**, because that is what it now is. Nothing is re-run. The line ids, the selected row and the prompt pane stay. Run both becomes Run until a new edit is typed.
- **After Discard:** the Unsaved edit column is dropped; the Saved template column stays.
- With no unsaved edit, Run tries the saved template alone, in one column.
- Each column keeps the template text it ran with. If the editor text changes after a try, the Unsaved edit column's header says "Unsaved edit, older text" until the next Run. On Save, that column is renamed Saved template only if its text equals what was saved; otherwise it is dropped. The 4.5 warning reads only a column whose text equals the text being saved.

### 4.7 Switching stage tabs

Each stage keeps its own unsaved edit, line ids, try results and selected row while the section is open; switching tabs keeps them and does not prompt. Leaving the section prompts if any stage has an unsaved edit (the section reports dirty when any stage is). A try in progress keeps running when the owner switches tabs. (The assistant's call.)

The answers of two columns can differ even for the same prompt, because the model is not deterministic (in the F1 spike two runs of one template differed by 20 points). A few lines are a hint, not proof; the screen does not claim more.

## 5. API (the assistant's sketch; the builder may reshape it)

- `GET /api/projects/{slug}/prompts`: per stage, the saved system and user text, the default text, whether they differ, and the stage's variable set.
- `PUT /api/projects/{slug}/prompts/{stage}`: Save, with the checks in 4.5; 409 during a run.
- `POST /api/projects/{slug}/prompts/{stage}/render`: `{line_id, system, user}` returns the rendered system and user prompt for that line and their lengths, or the reason it cannot be rendered. No runner call, no write.
- `POST /api/projects/{slug}/prompts/{stage}/try`: `{line_ids, runner, templates: [{system, user}, ...]}` starts a try and returns its id; `GET .../try/{id}` reads per-cell results as they finish; `POST .../try/{id}/stop` stops it. A try's state lives in server memory only and is dropped when the page stops polling or the server restarts.
- `POST /api/projects/{slug}/prompts/{stage}/random-lines` (or a query on the lines route): up to 5 random ids from the stage's pool.

The render and try routes take the template text from the request, so they never read or write the active row for it.

## 6. Done when

1. The owner can edit the draft template (and each of the other four), see the exact prompt for a chosen line update as they type, with added text green and deleted text red, and the length against the limit.
2. Try it runs the saved template and the unsaved edit on the same lines with a chosen runner and shows both answers side by side with History diffs; nothing on the server changes (tests assert no new `Revision`, `AiResponse`, `JobEvent` or `Job` row and no line change).
3. Save refuses an unknown variable, a missing `{{lines}}`, an empty part, and any save during a pipeline run; Reset to default loads the default as an unsaved edit.
4. Save and Discard leave the Try it table as 4.6 says.
5. Field check on D.C.5: on the Review tab, add a sentence about style-only changes, try it on lines whose newest text is a Fluency rewrite (some of the 21 job 34's review kept, read from its events, or fresh ones from a `fluency_again` run on a small file) and check the prompt carries `earlier` and `changed_by`, save it, check that the next review run's prompt (Verbose log length or a re-render) carries the sentence, then Reset to default and save to put the default back (or keep the edit if the owner decides so). Both themes.

## 7. Left to the builder

- Component split, state handling and how the prompt pane debounces its render calls.
- How the try runs its calls on the server (a thread pool per try or the existing worker machinery), as long as 4.2 holds: parallel up to `max_concurrency`, Stop kills the processes, nothing written.
- How the red and green marks are computed, within one limit: never run `diffWords` (`HistoryDiff`'s word diff, a tokens-by-tokens table) over a whole prompt; an Escalate prompt reaches 28,500 characters. Diff by line first and by word only inside changed lines, or diff the template texts and map the change onto the render. The pane renders the marks inline, which `HistoryDiff` (separate − and + rows) does not; the Try it table uses `HistoryDiff` as it is.
- Whether the editor grows with its text or scrolls.

## 8. The assistant's calls (check these)

- One line per request in the prompt pane and in a try (4.1).
- Review prompts built with `review_again` semantics (4.1). (No rebuild of a line's past state is the owner's choice, not a call.)
- A cell shows the parsed answer, not what a run would save (4.2).
- The character count follows the Try it runner; structural reasons only for "cannot render" (4.1).
- Per-stage state kept across tab switches (4.7); stale-column handling (4.6).
- The 20-line cap, the parallelism and one call per cell with no ladder (4.2).
- Random lines: 5 lines, from the whole project, from the per-stage pools in 4.3. The owner was asked whether it should use the whole project or a chosen file and did not answer before the spec.
- Save refused during a pipeline run; a try allowed during one (4.2, 4.4).
- Reset to default as an unsaved edit rather than an immediate write (4.4).
- The warning on Save after an unreadable reply (4.5).
- No stage label (such as "Fluency · #a4479") after the current translation in the Line column; the owner was offered it and did not take it up.
- Try results kept in the page only, lost on reload (4.2).
