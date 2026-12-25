# Glossary quality independent review

2026-11-09. The owner requested “use review here” after the local Sonnet CLI was not logged in and the Windows OAuth session had expired. A fresh Codex reviewer with no implementation conversation reviewed `991b621..6064952`, then re-reviewed the correction below. This is the owner's exception for this review, not a change to the project's standing subagent-model rule.

## Finding and correction

**P2: exclusion-only owner edits were not protected from Reference rollback.** After accepting a glossary proposal, changing only `source_exclusions` left the live state `same`; rollback deleted the entry and the owner's exclusions. The reviewer reproduced this with the actual persistence functions in an in-memory database.

The fix extends `glossary_fields_edited` to count nonempty exclusions as an owner edit: Accept never writes exclusions. Reference serializes and displays the excluded phrases alongside the other live fields, explaining the edited status. Clearing exclusions returns to the accepted baseline and permits ordinary rollback again.

An API regression was observed failing before the fix, along with the live-edit matrix and a new comparison-panel test. It now covers save, edited state and live payload, rollback 409 with the entry retained, clearing, and subsequent successful rollback. The UI test verifies that the comparison shows the owner-only excluded phrases.

## Verdict

**Clean after the correction: no remaining actionable findings.** The independent reviewer re-read the complete fix and independently replayed protection, entry retention, live serialization, clearing and subsequent rollback. The reviewer did not modify files.

The reviewer also checked migrations, API validation/rechecks, nested terms across Draft/Fluency/QC, exact rejected repairs and TM reset boundaries. The cultural guard's protection of an existing English glossary term remains unchanged even when a source exclusion suppresses the prompt/QC entry; that is an explicit retained limitation, not a new defect.

## Verification

- macOS post-fix backend regression set: **173 passed**.
- Frontend post-fix Reference/Glossary regression set: **62 passed**.
- Frontend build: passed.
- Reference comparison layout check with a long exclusion: **1 passed**, sweeping both themes at 896/1440 px.
- Windows corrected Reference API and rollback tests: **80 passed in 13.83 s**, using the existing isolated Temp checkout.

Original broad suites and Windows real-project-copy evidence remain in `docs/2026-11-09-glossary-quality-verification.md`. No model-quality experiment was repeated. The reviewed implementation was subsequently merged to `main` `e35e63c` after the owner authorized merge and push; the owner will pull and restart the live server. See the verification document for integration results.
