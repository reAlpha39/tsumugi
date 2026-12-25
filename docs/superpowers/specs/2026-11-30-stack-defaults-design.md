# Stacked translation defaults: design (2026-11-30, short)

**Intent:** ship the "stack" from the stacked pilot as the default for every project, at the owner's request ("just apply it for now"; "Every project (new defaults)"; "go ahead").

**Evidence:**
- **dc5fl:** the owner preferred the stack in 13 of 17 windows, and it had 3 meaning errors in 164 lines against the control's 4.
- **DOINAKA replication:** it did not replicate (7 of 12, bar 9; meaning 4 against 2).
- The owner chose to apply it anyway. See `docs/records/2026-11-29-stack-pilot-results.md` and `docs/records/2026-11-30-stack-doinaka-results.md`.

## What changes

1. **Base style guide** (`backend/app/translation/base_style_guide.md`): the pilot's edits, applied mechanically as in `.superpowers/stack-doinaka/build_guides.py`:
   - the Context sentence asks for what a professional localizer would ship;
   - "Restructure freely…" replaces "You may reorder…";
   - the register bullet allows a softer or stronger word;
   - a new "What stays exact" bullet;
   - the direct address rule;
   - the 16 example pairs (8 DRACU-RIOT!, 8 DOINAKA word-choice pairs).
   - The result is 8,882 characters.
2. **Guide limits** (`prepare_style.py`): `BASE_GUIDE_CUT` 6,500 → 9,000 and `STYLE_GUIDE_CUT` 8,000 → 10,500. The 1,500 characters of room for what a game adds stay the same.
3. **Default Review template:** the first-Review sentence becomes the pilot's fact-level sentence, and `{{certainty_rule}}` leaves the default.
   - The variable stays available for edited templates.
   - The re-review paragraphs are unchanged.
4. **Default Fluency template:** the recompose brief.
5. **Upgrades:** `open_db` moves a stage whose active template is exactly the previous default to the new default; an edited template stays. The existing upgrade chains end at the new defaults.
6. **Fluency unit:**
   - each Fluency call takes at most 5 lines (`FLUENCY_LINES`), whatever the runner's Lines per call;
   - its context is 15 lines before and 15 after (`FLUENCY_HISTORY`, `FLUENCY_PREVIEW`);
   - the failure ladder's smaller context still applies.
7. **Existing projects' saved guides:** after the deploy, a one-off script applies the same edits to each saved guide on the Windows box.
   - It works on a backup first.
   - Every old guide is saved to a file for rollback.
   - A guide missing an anchor sentence is skipped and listed.
   - This is not product code.

## Approaches

- **Chosen, the pilot's texts as the new defaults:** this is what the owner read.
- **Rejected, the 16 examples in the Draft prompt instead of the guide:** it fits the old limits, but it is not what was tested, since Review and Fluency also saw the examples.
- **Rejected, per-project settings only:** the owner chose every project.

## Non-goals

- Narration tense: it stays present.
- The Draft template.
- The re-review rule.
- Runner slots.

## Costs and risks

- **Fluency calls:** about 2× the tokens.
- **Meaning:** more meaning errors on DOINAKA. Review stays on whenever Fluency is on (`docs/known-limits.md`).
- **The example pairs** are game-specific lines; for other games they serve as style examples.
