# Task 2 report: parser blocks and controls

Implemented `ParserBlocks` and its controls, with tests covering schema order and apply pills, extraction-key hiding, block removal, toggle updates, names and pair chips, tag attributes, per-block problems, and the `tag_classes` JSON action.

## Verification

- RED: the new test initially failed because `ParserBlocks` did not exist.
- Focused Vitest: `9 passed`.
- `npm run build`: passed.
- `npm run lint`: passed with the three existing `react(set-state-in-effect)` warnings in `GetScriptsPanel.tsx`.
- `git diff --check`: passed.

## Concerns

No known concerns. The full E2E suite and visual checks were not part of Task 2's specified verification.
