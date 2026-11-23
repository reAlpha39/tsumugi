# Judge suggestion on a flag: design

Small change. Date: 2026-11-23.

## Why

When the Scan's judge flags a glossary proposal it cannot settle from the samples, the owner gets only its doubt. On `dc5t4lm` the judge flagged 彼氏殿 = Boyfriend-dono with "style guide requires dropping honorifics on translated address nouns": it saw the problem but could not say what it would use, because its prompt forbids a rendering the samples do not back and the `UNBACKED_EDIT` gate turns such an edit into a flag. The owner then has to work out the English (Mr. Boyfriend), the kind (flexible, it is a form of address) and the category by hand. The judge should be allowed to say what it would pick, as advice the owner applies with one click, never applied by itself.

## What changes

- **Judge prompt (`JUDGE_SCAN_SYSTEM`).** A `flag` may carry a suggestion: the same fields as an `edit` (`english`, `kind`, `category`, `entry_note`), only those it would change, all optional. An `edit` may now change `category` too.
- **`settle()` (`prepare_judge.py`).** `_edits` also reads `category` (one of `CATEGORIES`, otherwise ignored). A flag's suggestion is read with `_edits`; an unusable English drops the suggestion and keeps the flag. When a gate turns an edit into a flag, that edit (all its fields) is the suggestion. `Settled` gains `suggested: Mapping[str, str]`. The suggestion is never run through the gates: the owner decides.
- **Stored** in the Scan's `_settle_batch` as `payload.judged.suggest` (only when non-empty). `judged.english` stays as now for the gate-turned edit, so older data and the log line keep working.
- **Log line.** A flag with a suggestion says so: `Judge flagged "彼氏殿" ("Boyfriend-dono") for you: <reason> (suggests "Mr. Boyfriend", flexible)`. `_scan_verdict_line` names a category change instead of calling it a note rewrite.
- **Reference > Flagged (`FlaggedItems.tsx`).** A row "The judge suggests" lists the suggested fields that differ from the proposal (for example `Mr. Boyfriend · Flexible · concept`), shown for a plain flag and a gate flag alike, below the gate's reason when there is one. An **Accept suggestion** button accepts the proposal with those fields as the edit (`acceptProposal(slug, id, suggest)`). An older flag with only `judged.english` shows it as the suggestion. Accept, Edit and Reject are unchanged.

## Approaches

- **Suggestion in the flag's payload with an Accept suggestion button (picked).** Same reply, no extra call, one click.
- Suggestion in the reason text only: the owner still copies it by hand.
- A second judge call asking for a suggestion: extra cost for the same answer.

## Not in scope

- The style judge's flags (a suggestion would be a whole style text) and the term audit's judge (`audit_job.py` calls `settle()` too; it ignores `suggested` and its prompt does not ask for one).
- Applying a suggestion automatically or gating it.

## Risk

A name-check flag (`NAME_MISMATCH` or a reading conflict) could carry a misread name as its suggestion; Accept suggestion would then save it in one click. The gate's reason stays shown above the suggestion, and the owner's click is the decision.

## Checks

- `settle()`: a flag with a suggestion keeps it; an unusable suggested English drops only the suggestion; an unknown category is ignored; a gate-turned edit's fields become the suggestion; an edit may change the category.
- `_settle_batch` stores `judged.suggest`; the log line names it.
- `FlaggedItems`: the row and button show for a suggestion, Accept suggestion sends exactly the suggested fields, an older `judged.english` shows as the suggestion, no row without one.
- Field check on `dc5t4lm`: the judge only reads pending proposals, so proposals already flagged get no suggestion. A Rescan with the Judge set that flags new proposals shows suggestions where the judge gave one, and Accept suggestion on one saves it.
