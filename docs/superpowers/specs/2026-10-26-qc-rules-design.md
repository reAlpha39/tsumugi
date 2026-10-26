# QC rules (M2e)

**Design Specification**
**Date:** 2026-10-26
**Status:** Approved by the owner 2026-10-26, not built
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`: section 6 for the rules, section 10 for the re-cut). Everything not mentioned here stays as the v1 spec says. The part's place in the plan is M2e in `docs/superpowers/plans/2026-10-23-master-plan.md`. M2f (Auto-fix) builds on it.

---

## 1. Intent

QC today knows two rules, `TAG_PRESERVATION` and `EMPTY_TRANSLATION`, both errors. The G1 draft on D.C.5 showed what they miss: about 40 lines that may overflow a three-line box, and glossary terms that drift (`秤事` as both `Hyouji` and `Hakarigoto`). The draft also showed that the cheap defects (residual Japanese, full-width punctuation) can appear without anyone noticing, because 3,556 lines were accepted unseen. M2e adds the four warning rules from the v1 spec, and the means to act on them: re-checking lines that were accepted before a rule existed, one-click punctuation repair, and dismissing a warning that is wrong for a line.

### 1.1 Goals

1. Four new warning rules, each a pure function of the line, the project settings and the glossary: `RESIDUAL_JAPANESE`, `JP_PUNCTUATION`, `BOX_OVERFLOW`, `GLOSSARY_CONSISTENCY`.
2. A line that trips a rule shows the issue in Needs you and All lines, and counts under its own reason group.
3. A line that was accepted before the rule existed, or before the glossary or box settings changed, is found and sent back to Needs you without the owner remembering to look.
4. The owner can fix punctuation in one click and dismiss any warning for one line.
5. Every re-check says what it did, and the owner can see how many lines it would move before the explicit one moves them.

### 1.2 Non-goals

- Auto-fix, `Alt+Q`, the `autofix` stage, its runner setting (all M2f). A warning is repaired by hand, by the one-click punctuation fix, or by Re-translate.
- Any change to export or build. Warnings never block either, and a warned line exports its translation as it is.
- Re-checking `reviewed` or `approved` lines into Needs you. They are the owner's; they show the warning in All lines only.
- A history row for a line sent back by QC. The QC issue in Needs you is the reason, as it is for every QC issue today. Approvals still write no history row either.
- Dismissing an error. `TAG_PRESERVATION` and `EMPTY_TRANSLATION` cannot be dismissed, because an error line exports as the original Japanese on purpose.
- Accepting a line again outside a Run. A line that becomes clean (an entry fixed or deleted, a box size restored, Dismiss, Fix punctuation) stays `drafted` until the next Run pipeline's acceptance pass, as a line left by a stopped run does today (see 3.2).

### 1.3 Anti-goals

- A re-check that moves lines silently.
- A rule that needs the owner to configure it before it works. The four rules run from the data the project already has.
- Needs you filling with false positives. A rule that flags many lines the owner would not change is a failure even if it matches the spec (see 5).

## 2. The rules

All four are warnings. Each runs on the line's translation only when there is one, and skips when its name is in `qc_ignored` (for the glossary rule, see 4). Each is a function in `qc/rules.py` next to the two existing rules; `run_qc` gains the inputs it needs (the project's `chars_per_line` and `lines_per_box`, and the glossary entries, loaded once per batch).

| Rule | Check | Message and label |
| :--- | :--- | :--- |
| `RESIDUAL_JAPANESE` | a character from `[぀-ヿ㐀-䶿一-鿿ｦ-ﾟ]` in the translation, with tag text left out (a keep-tag's attributes are not the translation) | "Japanese text left: ..." the first few characters; label `Japanese left` |
| `JP_PUNCTUATION` | a character from the CJK symbols block, the full-width forms block, or the typographic set `… — – ‘ ’ “ ”`, tag text left out | "Non-ASCII punctuation: ..." the characters found; label `Punctuation` |
| `BOX_OVERFLOW` | `wrap_lines(translation, chars_per_line)` gives more than `lines_per_box` lines, the same function export uses | "Wraps to N lines, the box holds M"; label `Too long for box` |
| `GLOSSARY_CONSISTENCY` | per glossary entry with both terms non-empty: the source text contains `source_term` and the translation lacks `target_term`, case-insensitive | "Glossary: <source> should be <target>", one issue per entry; label `Glossary` |

Notes that decide behaviour:

- `GLOSSARY_CONSISTENCY` finds `source_term` in the same masked source text the draft prompt's glossary block uses (`names.glossary_block`), so a term the model was told about is a term QC checks.
- The labels are new reason labels. `needs_reasons.py` gets four new reason groups, in the order above after `Tag problem`, and `_qc_label` in `api/lines.py` maps the issues to them. The frontend's reason tone map gets the four. (A label with no group counts only under All; this is the known limit in AGENTS.md.)
- The punctuation fix table: full-width forms U+FF01 to U+FF5E map to ASCII by offset, U+3000 to a space, `「」『』` to `"`, `、` to `,`, `。` to `.`, `～` to `~`, `…` to `...`, curly quotes to straight, `—` and `–` to `-`; `［` is the exception to the offset rule and maps to `[[`, the escaped form, because stored translations escape `[`. A character in the check set that the table does not map is reported and left alone; the fix never guesses.

## 3. When QC runs, and what it does to accepted lines

### 3.1 Triggers

- **Per line, already automatic:** a pipeline write, a line edit, a re-translate. The new rules ride on `run_qc`.
- **Batch, already calling `apply_qc`:** a re-import that changed some sources, and a save of the parser settings. Both now also send lines back (3.2), so both report (3.3).
- **Batch, new and automatic:** saving a glossary entry (create, edit, delete, and Accept or Accept all of glossary proposals) re-checks the translated lines whose source contains the entry's old or new `source_term`, read as the rule reads it (masked, ruby readings removed, so `杉《すぎ》並` contains `杉並`). Saving `chars_per_line` or `lines_per_box` re-checks every translated line. These run when the save happens, with no preview, because the owner just made the change that causes them.
- **Batch, new and explicit:** a Re-check QC button re-checks every translated line. It exists because rules live in code: after a `git pull` and a restart, old lines have never met a new rule, and no data change says so. The first press on D.C.5 is the field check. It works in two steps (3.4).

### 3.2 Sending lines back

`apply_qc` becomes the one place that keeps the invariant "an `accepted` line is QC-clean": if a line is `accepted` and its issues are not empty, its status becomes `drafted`. A drafted line with a QC issue is already a Needs you line, so nothing else moves. Because it lives in `apply_qc`, every path above gets it, including a re-import that breaks a tag. A line whose status is `reviewed`, `approved`, `untranslated` or orphaned is never changed by QC.

A line sent back keeps its translation. A run drafts only untranslated lines unless the owner asks (`include_drafted`), so a run does not re-draft it, and the acceptance pass leaves it alone while the issue stands.

The move is one way. When the issue later goes away, the line stays `drafted`, clean and unflagged: out of Needs you, and accepted by the next Run pipeline's acceptance pass. `apply_qc` does not accept, because the same state is what a stopped run leaves and a stopped run must accept nothing. This is a known limit, not a defect to fix here.

### 3.3 The report

Every batch re-check that moves at least one line stores one record on the project: when, what caused it ("glossary entry", "box settings", "parser settings", "re-import", "Re-check QC"), how many lines it checked, how many it sent back, and the count by rule. A re-check that moves nothing leaves the previous record alone. Needs you shows the latest record as a one-line note above its list ("QC sent 41 lines back, 2 minutes ago, after Re-check QC: Too long for box 40, Glossary 1"). One record serves every path, so no endpoint's response changes, glossary delete stays a 204, and Accept all needs no new field.

The record is a JSON value on the project (a column added the way earlier parts added theirs, or an existing JSON column if one fits; the builder picks). The counts come from comparing each line's status before and after `apply_qc`.

### 3.4 Re-check QC in two steps

- **Preview:** the button asks the server what a re-check would do. The server runs every rule over every translated line and writes nothing. The answer is the number checked, the number it would send back, the count by rule, and ten sample lines (id, the start of the translation, the issue message), spread across the rules.
- **Apply:** if the preview would send back none, the button applies at once (the issues are still written to every line). Otherwise the owner sees the preview with a Send back N lines button and a Cancel. Applying runs the batch and writes the record of 3.3.
- The button is on the Needs you screen next to the note, because that is where its result lands. It is disabled while a pipeline run is in progress, and the server refuses it with a 409 then, as Re-translate is refused. The automatic triggers are not refused during a run.

## 4. Acting on a warning

- **Fix punctuation:** a button on a line that has a `JP_PUNCTUATION` issue, in the inspector of Needs you and All lines. It applies the fix table to the translation, saves a history entry (stage `qc`, author `rule`, the note listing what changed) and re-runs QC. It does not move a line by itself: the status changes only through `apply_qc`'s rule, so an `accepted` line whose issue remains after the fix (a stale state from before the first re-check) goes back to `drafted`. It is refused on an orphaned line, as an edit is.
- **Dismiss:** a button on each warning in the same inspector. For a single-issue rule it adds the rule's name to `qc_ignored`. For `GLOSSARY_CONSISTENCY`, which gives one issue per entry, it adds `GLOSSARY_CONSISTENCY:<source_term>`, so dismissing one term hides neither another term on the line nor a term added later; a glossary dismissal without its key is refused. The rule check skips an entry when either form is present. Dismiss re-runs QC and writes no history row. It is refused for an error rule.
- **A dismissal belongs to the translation it was made on.** Any write of a new translation clears `qc_ignored` for that line: a draft, an edit, a re-translate, and Fix punctuation. So a `BOX_OVERFLOW` dismissed before `…` became `...` is judged again afterwards.
- The inspector shows issues as a list with these buttons, not as the joined message string it shows now.

## 5. Risks and the field check

- **False positives are the risk.** `GLOSSARY_CONSISTENCY` is the one most likely to over-fire: D.C.5's glossary holds `兄さん → Nii-san`, which appears in many lines where the translator may have written "brother". `BOX_OVERFLOW` depends on `chars_per_line` being right for the game (D.C.5 uses 46; the column default is 60).
- **Field check on D.C.5:** press Re-check QC and read the preview before applying. Expected, from the G1 sweep: no `RESIDUAL_JAPANESE`, no `JP_PUNCTUATION`, about 40 `BOX_OVERFLOW`, and some number of glossary hits. If the preview would send back more than a few hundred lines, do not apply: bring the number and the samples to the owner, because a rule may need softening. Then apply, and exercise Fix punctuation on a throwaway edit, Dismiss, a glossary save that sends a line back, and a box-setting change. The automatic triggers have no preview, so the first glossary save and box-setting change should be small ones.
- A glossary entry the owner deletes leaves its old issues on lines until those lines are re-checked; the delete's own re-check covers the lines whose source contains the term.
- Stale note: the Needs you note shows the last record even after the owner has cleared those lines. It is a log line with a time, not a count of what remains.

## 6. Done when

- Each rule has a passing and a failing test, and a case with its name in `qc_ignored`; the glossary rule also has a case for the per-entry key.
- `apply_qc` demotes an `accepted` line with an issue and leaves `reviewed`, `approved`, `untranslated` and orphaned lines alone, with a test for each.
- A glossary save, a box-setting save, a parser-settings save, a re-import and the Re-check QC button each re-check the right lines and write the record of 3.3; the preview writes nothing, and the button is refused during a run.
- The issues, the four reason groups, the note, Fix punctuation, Dismiss and the Re-check QC button show in Needs you and All lines (the button and note in Needs you), in both themes.
- The D.C.5 field check above is done and its numbers are in the master plan.

## 7. Calls the author made (the owner may change any of them)

1. The punctuation set includes the typographic characters and the fix table above; the v1 spec says only "other full-width forms".
2. Errors cannot be dismissed.
3. A dismissal is cleared when a new translation is written, Fix punctuation included; a glossary dismissal is per entry.
4. Fix punctuation and Dismiss leave the status to `apply_qc` (they never restore an old one) and Fix writes a `qc` / `rule` history entry.
5. Re-check QC is a button with a preview step, and the automatic triggers (glossary, box settings, parser settings, re-import) run with no preview; there is no run at server start.
6. No history row for a line QC sends back. The report is one stored record shown as a note on Needs you.
7. The button lives on Needs you, not on Run or Setup, and is refused during a pipeline run.
8. A line that becomes clean again waits for the next Run's acceptance pass; nothing re-accepts it sooner.
