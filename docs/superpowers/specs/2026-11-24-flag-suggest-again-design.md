# Suggestions for older flags: design

Small change. Date: 2026-11-24. Follows `2026-11-23-judge-flag-suggestion-design.md`.

## Why

The judge's suggestion on a flag (2026-11-23) only reaches proposals flagged after it shipped, because the judge reads pending proposals only. On `dc5t4lm`, 彼氏殿 = Boyfriend-dono stays flagged with a reason and no suggestion, and a Rescan never asks again. The owner wants the next Scan to ask the judge once about such a flag, only to add a suggestion.

## What changes

- **Which proposals.** Glossary proposals with status `flagged` whose `payload.judged` has no `suggest` and no `suggest_asked`. That covers flags written before the suggestion existed and flags the name check wrote (`flag_conflicts` replaces `judged`, so the judge never had its say on those).
- **When.** In the Scan's judge phase, after the glossary judge (so name-check flags from this Scan are included) and only when a Judge runner is set. Batches of `JUDGE_BATCH`, the same request builder (`judge_scan_request`), the same fallback and failure handling as the glossary judge.
- **What the reply may do.** Only add a suggestion. The suggestion is the reply's fields read with `_edits` (`english`, `kind`, `category`, `entry_note`; an empty `entry_note` dropped; an unusable English gives none), whatever its verdict: an `accept` gives none, an `edit` or a `flag` gives its fields. The status, the proposal's own fields, the note and the existing `judged` reason are never changed, and no gate runs (advice only).
- **Once.** A usable answer writes `judged.suggest_asked = true` (and `judged.suggest` when non-empty). A missing or unusable answer, or a failed call, writes nothing, so the next Scan asks again. A proposal the owner settled meanwhile (no longer flagged) is skipped.
- **New flags are not asked twice.** The glossary judge's `_settle_batch` writes `suggest_asked: true` on every flag it writes: the judge already had its chance to suggest.
- **Counts and log.** `job.summary["flag_suggest"] = {"asked", "suggested", "failed"}` and one summary line, `Judge suggestions for flags: N asked, M suggested, K failed`; per proposal with a suggestion, `Judge suggests for flagged "<key>": <parts>` (the same parts as the flag line's tail).

## Not in scope

UI changes (Reference already shows `judged.suggest` with Accept suggestion), style flags, term audit flags.

## Checks

- An old flag without `suggest` gets one from an `edit` or `flag` reply; status, english, note and `judged.reason` unchanged; `suggest_asked` set.
- An `accept` reply sets `suggest_asked` and no `suggest`.
- A failed call or unusable reply leaves the payload as it was; the next Scan asks again.
- A flag with `suggest_asked` or `suggest` is not asked; a pending, accepted or rejected proposal is not asked.
- A flag the judge writes in this Scan carries `suggest_asked` and is not asked again in the same Scan.
- No Judge runner: nothing asked.
- Field check on `dc5t4lm`: a Rescan with the Judge set asks once about 彼氏殿; Reference > Flagged shows a suggestion if the judge gives one; a second Rescan does not ask again.
