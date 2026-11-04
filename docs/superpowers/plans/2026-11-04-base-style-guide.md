# Base style guide: plan

Spec: `docs/superpowers/specs/2026-11-04-base-style-guide-design.md`. Branch `feat/base-style-guide`, worktree `../game-translator-basestyle`. Tests first in every task (RED, GREEN). Run the backend suite with `cd backend && .venv/bin/python -m pytest -n auto -q`; frontend with `cd frontend && npm test`, `npm run build`, `npm run lint`.

Already on the branch (commit "feat: start an empty style guide from a base guide"): `backend/app/translation/base_style_guide.md`; `prepare_style.py` sends the base when the guide is empty, `BASE_CONTEXT_MARK` and the unusable-reply guard; tests in `tests/translation/test_prepare_style.py`; the sample counter in `tests/translation/test_prepare_kinds.py`.

## Task 1: the base guide setting and its routes (spec 2.1)

- `app/core/config.py`: `Settings.base_style_guide: str | None = None`.
- A resolver `base_style_guide_text(settings) -> str` (the setting when set, else the shipped file) and `BASE_GUIDE_CUT = 6500`. Put them where `prepare_style.py` can import them without a cycle; `prepare_style.BASE_STYLE_GUIDE` stays as the shipped default text.
- `app/api/settings.py`: `GET` and `PUT /api/settings/base-style-guide` as the spec says, under `settings_lock`, saved with `save_changes`, `app.state.settings` updated, the way `put_assistant` does it.
- Tests: default answer; save and read back; `null` and a text equal to the default store `None`; empty and over-cut answer 422; the saved value survives `load_settings`.

## Task 2: the request takes the base text (spec 2.2 step 2)

- `style_guide_request(project, samples, base_text)` sends `base_text` (not the module constant) when the guide is empty. Update callers and tests.

## Task 3: the two-phase Reference run (spec 2.2, 2.3)

- `start_prepare` (`app/api/setup.py`) reads `base_style_guide_text(request.app.state.settings)` and passes it to `run_prepare` (new parameter, kept in `_Env`).
- `_plan`: a style batch only when `Project.style_guide` is empty after trimming; remove the `rejected_text` lookup, the cut log line, and anything left unused.
- `run_prepare`: run the style batch alone first (`_run_batches` with one batch), then the rest. After phase 1, when its proposal is usable, accept it with `proposals.accept` in the same session that stores it, record the info event, and continue with an `_Env` whose project carries the accepted guide. Otherwise record the warning and continue with the base text as the guide for glossary and character requests only (`glossary_request`, `character_request` read the guide from the project they get: pass a copy, never write the base to the DB).
- Stop in phase 1: phase 2 does not start, job cancelled. `FAILED_LIMIT` shared.
- Tests (`tests/translation/test_prepare_kinds.py` style, fake runners): empty guide, usable reply: guide written, proposal `accepted`, glossary and character prompts contain the accepted guide, style batch ran before any other; unusable reply (`-`, placeholder kept): nothing written, glossary prompt carries the base; failed style batch: same, warning logged; guide not empty: no style request at all; Stop during phase 1: no glossary request, job cancelled; Rollback of the accepted proposal empties the guide.

## Task 4: Settings section (spec 2.4)

- `services/api.ts`: `getBaseStyleGuide`, `putBaseStyleGuide` through `request()`.
- `sections.ts`: `{ id: 'base-style-guide', label: 'Base style guide' }` in the App group; `settingsRoute.tsx`; a page modelled on `StyleGuidePage.tsx` with Save and Restore default (disabled while default), one help line, errors shown as text.
- Vitest: loads, saves, restores, shows a 422 message. Add the section to `e2e/layout.spec.ts` if its sweep does not read `SECTION_GROUPS` itself.

## Task 5: docs

- Mark the part in the master plan and `AGENTS.md` ("Built, field check outstanding", with the spec's field check), `docs/handoff-detail.md` short entry.
