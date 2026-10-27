# Auto-fix (M2f)

**Design Specification**
**Date:** 2026-10-27
**Status:** Approved by the owner 2026-10-27, not built yet
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`: 5.2 and 5.4 for the stage, 5.5 for the prompt variables, 3 for the Activity log, the shortcut table for `Alt+Q`). Everything not mentioned here stays as the v1 spec says. The part's place in the plan is M2f in `docs/superpowers/plans/2026-10-23-master-plan.md`. It builds on M2e (QC rules).

---

## 1. Intent

M2e finds the defects and sends the lines back; it does not repair them. On D.C.5, 94 lines sit in Needs you for QC reasons (60 too long for the box, 39 against the glossary, 5 both). Repairing them by hand is per-line work, which the owner wants the agent to do. M2f adds the `autofix` stage to Run pipeline: lines with an open QC issue go back to the runner with the issue named, the result is checked again by QC, and what is clean is accepted by the same run. Lines the agent cannot repair stay in Needs you, now with the agent's note.

### 1.1 Goals

1. One Run pipeline press repairs every line that has an open QC error or warning and that no human holds, with no per-line approval.
2. A repair never makes a line worse: it is kept only if QC finds strictly fewer issues in it than before.
3. The Activity log and the line's History show what was repaired or not, with the agent's note and the before and after text.
4. `Alt+Q` repairs one line on demand, on any status, like `Alt+R` re-translates.

### 1.2 Non-goals

- Fixing a line the QC rules do not flag (that is Review and Fluency, M3a and M3b).
- A second attempt in the same run. One attempt per line per job (v1 spec 5.2).
- A code-only punctuation step inside the stage. The agent gets a `Punctuation` issue like any other; the Fix punctuation button stays as it is.
- Touching `reviewed` or `approved` lines in a run, or a line Spot-check sent back (it has no QC issue, and it is the owner's verdict).
- A Prompt Studio screen (M3d). The prompt is a seeded template, editable later.

### 1.3 Anti-goals

- A repair that quietly drops content to fit the box. QC cannot see meaning loss, so the prompt forbids it, History keeps the old text, and every repair shows its diff. Spot-check already samples accepted lines.
- A repair that forces the glossary onto a line when the owner meant the entry to change. The glossary stays the source of truth (see 7); the owner fixes a wrong entry before the run.

## 2. The stage

### 2.1 Where it runs

Inside Run pipeline: speaker naming, the draft job, then the `autofix` stage, then the acceptance pass. It runs on every pipeline run, including one with nothing left to draft (the D.C.5 case). A Stop, or a halt of the draft job, skips it and acceptance, as today. A halt inside the stage (repeated failed, timeout or blocked calls) ends the run `failed` with an info event, but acceptance still runs: the draft finished, and the pass accepts only clean lines (my call). The stage reuses the existing chunk loop, retry ladder, failure streaks and Pause and Stop checks; it does not copy them. Chunk numbering continues the job's (draft 1 to m, the stage m+1 to m+k) and `chunks_total` becomes m+k when the stage starts, so `chunk_index` stays unique per job; the Logs Failures view pairs events by it (my call). A chunk failure goes to the job log as in the draft stage, so the job ends `done_with_errors`.

### 2.2 Which lines

`status == drafted`, a translation, `qc_status` not `clean`, source still parses, inside the run's scope (`file_ids`). Dismissed rules are already out of `qc_issues`. Never `accepted`, `reviewed`, `approved`, orphaned or untranslated lines. Lines are grouped per file in ordinal order and chunked by the draft stage's chunk size (builder may pick a smaller size if the prompt grows; see 8).

### 2.3 What is sent

Per line: id, speaker, masked source, the current translation (masked, so tags are `[[T0]]` placeholders as in the draft prompt), the issue messages, and the two lines before it in the file (source and current translation). Per chunk: the style guide, the characters block and glossary block for the chunk's lines (the draft's own builders), and the box size (`chars_per_line` and `lines_per_box`). The prompt tells the agent to make the smallest change that clears the listed issues, keep every fact, name, honorific and placeholder, never drop a sentence to fit, and follow the glossary exactly. The reply is the draft stage's shape: `{"<id>": {"text": "...", "note": "..."}}`, so the existing runner parsing and the missing-id retry apply unchanged. The note stays optional, as in the draft: the prompt asks for one only when the change is not straightforward, and an empty note is fine (owner's call, 2026-10-27). A `fixed` event without a note shows the diff alone. The note on a `kept` attempt is written by the code from the issues that stood, so it is never empty.

### 2.4 The guard and the save

For each reply, the text is unmasked as in `save_translation`, then QC runs on it with the line's current `qc_ignored`. Each issue is identified by `(rule, key)`; a tag issue also by its message, so clearing one of several tag problems counts as progress (my call). A shrinking overflow (5 rows to 4) is the same issue and is not progress; the attempt is kept as `kept`, which costs nothing because the line stays flagged either way.

- The new issue set is a strict subset of the old set: **fixed**. Save a `Revision` (stage `autofix`, author the runner's), set the translation, keep `qc_ignored`, run `apply_qc`, write an `AiResponse` (stage `autofix`, action `fixed`, the agent's note). Status stays `drafted`; the acceptance pass accepts it if it is now clean and unflagged. A partial fix (one issue cleared, one left) is kept and the line stays in Needs you.
- Otherwise (nothing cleared, an issue added, an empty or identical text): **kept**. The old text stays; write an `AiResponse` with action `flagged` and a note naming what the attempt did not clear. It adds no entry to `Line.flags` (my call): the line is in Needs you through its QC issue, and a flag would keep it out of acceptance after the issue goes away, which is M3a's flag semantics, not this part's.
- Not applied at all, and no row: the line is no longer `drafted`, or its translation is not the text that was sent. A person edited, approved or re-translated it while the run worked, and the run never overwrites that.

`save_translation` clears `qc_ignored`; the autofix save does not, so a dismissed warning stays dismissed.

### 2.5 What the log shows

- `autofix_queued`, once: "Auto-fix: 94 lines with QC issues, 10 chunks".
- `fixed`, per line: the note, the cleared and remaining issue labels in `data`, and `data.diff = {before, after}`, which the Decisions row already renders.
- `flagged`, per line kept: the note and the issue that stood.
- An `info` event at the end: "Auto-fix: 94 lines, 71 repaired (66 now clean), 23 kept as they were", also stored as `summary["autofix"]` with the three counts.
- A `qc` event per chunk, as the draft stage writes. The stage filter chip on the Run screen is `Auto-fix` (`stages.ts` gets the entry).

Run screen counters (my call): `lines_processed` and each file's `processed` count distinct lines across both stages, so a run that only repairs still shows its work. When the stage starts, `summary["files"]` adds the lines it selected that the draft did not select, so a file's `processed` never exceeds its `total`, and a file with only repaired lines appears in the list.

## 3. Runner and Settings

The stage has its own runner slot, `stage_runners["autofix"]`. When it is unset or empty, the stage uses the draft runner. Settings, Pipeline gets a second row, Auto-fix, with the runner select and a first option "Same as draft"; the choice saves at once like the draft row. The start of a run resolves both runners, so a set but missing autofix runner or a bad agy path refuses the run with a 409 before a job exists, as the draft runner does. The job's `runner` field keeps the draft runner; the stage's events name the runner they used.

## 4. The prompt

A new seeded template, stage `autofix`. `DEFAULT_TEMPLATES` gets it, and `open_db` seeds it into a project that lacks an active `autofix` template (D.C.5 was made before it existed). `VARIABLES` gets the new names the template uses (the box size and the lines-with-issues JSON); `validate` and `render` stay as they are.

## 5. `Alt+Q`: one line

`POST /api/projects/{slug}/lines/{id}/autofix`, synchronous like `retranslate` (a person asked, no job, `job_id` None). It works on any status, including `reviewed` and `approved` (v1 spec 5.2: a direct action replaces them and sets `drafted`), but a line with no open QC issue is a 409 "nothing to fix". It runs the same send, guard and save as the stage for that one line, and returns the line plus the outcome (`fixed` or `kept`, with the note). A runner error is a 502, no autofix runner and draft runner both missing is a 409. In the UI, an Auto-fix button beside Re-translate in the Needs you detail, with `Alt+Q`; the All lines grid gets `Alt+Q` only, because the grid and its inspector have no Re-translate button either (built that way after the plan narrowed it; a button there is open for the owner). A `kept` outcome shows `Auto-fix: <note>` as a short muted status message (not an error) and changes nothing else; both pages ignore a held key's repeats and a press while that line's call is pending.

## 6. Calls made beyond the v1 spec

- The guard is the strict-subset rule above; v1 only says "QC again".
- Two lines before each flagged line as context, because a flagged line is rarely next to the previous flagged line, so a chunk has no shared history.
- A fix is saved as a `Revision` with stage `autofix`; a kept attempt writes only an `AiResponse`, so History shows it as a note-only entry.
- The stage never rewrites a line that has flags and no QC issue; those are M3's.

## 7. Before the field-check run on D.C.5

The 4 lines where the draft says "Kiriko-nee" against the entry `桐子 → Touko`, and the 10 where it says "my brother" against `兄さん → Nii-san`, will be forced to the entry. If an entry is wrong the owner changes it first; a glossary save re-checks the affected lines by itself (M2e), so the list shrinks before the run.

## 8. Left to the builder

- How the stage plugs into the chunk machinery (a stage parameter, a small stage object), as long as the draft path's tests stay as they are.
- The chunk size for this stage, and the prompt's exact wording; both are tuned on the first D.C.5 run (the draft's 30 lines per chunk may be too many with the issues and context attached).
- The exact shape of the `autofix` route's response and the button's message text.

## 9. Tests and field check

Unit: selection (each status, a clean line, a dismissed rule, an unparseable source, scope); the guard (fixed, partial, nothing cleared, issue added, empty, identical); `qc_ignored` kept; a line edited or approved mid-run is untouched; the missing-id retry; Stop; runner fallback and a missing autofix runner at start; seeding into an existing database; the route on each status and on a clean line. Frontend: the Settings row, the button and shortcut, the stage chip. Field check on D.C.5: press Run on the 94 lines, read the summary and the Decisions view in both themes, check a fixed overflow line for lost meaning, check a kept line's note in History, run `Alt+Q` on one line, and run a second time to see only what is left being asked.

## 10. Known limits to record in AGENTS.md when done

- QC cannot see meaning loss in an overflow repair; History and Spot-check are the audit.
- A line left clean by a repair is accepted only by the run's acceptance pass, so a stopped run accepts nothing. A halt inside the autofix stage still accepts.
- A repair that only shrinks an overflow (5 rows to 4) is kept as `kept`, not saved.
- An `Alt+Q` repair of a `reviewed` or `approved` line replaces the owner's text, like `Alt+R`; the old text is in History.
