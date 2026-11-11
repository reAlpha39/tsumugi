# Address honorific prompt consistency implementation plan

> **For agentic workers:** Use superpowers:subagent-driven-development. The owner requested implementation, tests and verification before commit.

**Goal:** Make prompt honorific rules agree with the style guide and resolve the live servant-chan conflict.

**Architecture:** Small instruction edits and exact-default migration, using existing builders and upgrade helpers. No new guard behavior or dependencies.

**Tech stack:** Python, SQLAlchemy, SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-11-11-address-honorific-prompts-design.md`.

## Global constraints

- Honorifics follow the project guide; translated address nouns drop Japanese suffixes and retain tone in English.
- Keep Japanese names/romanized address honorifics and the self-styled-title rule.
- Preserve historical strings, edited/inactive templates, QC, guards and re-review.
- Never store tokens or keys; no push, product deployment or server restart.
- Preserve the workspace's unrelated edits; stage only this task's changes.

## Review focus

- Old active Auto-fix default upgrades on reopen; a second reopen is idempotent.
- Edited system, edited user and inactive templates remain unchanged.
- Older migrations still recognize their frozen defaults.
- Actual stage builders receive the corrected guide without contradictory system instructions.
- Live guide corrections do not alter translations or unrelated guide wording.

### Task 1: Align prompt instructions and exact-default migration

**Files:** `backend/app/translation/prepare.py`, `backend/app/translation/prompt.py`, `backend/app/translation/base_style_guide.md`, `backend/app/assistant/prompt.py`, `backend/app/db/session.py`; focused tests under `backend/tests/translation/` and `backend/tests/assistant/`.

- [x] Write regression tests for guide-driven glossary/assistant/Auto-fix instructions and rendered requests. Include the original 下僕ちゃん case and Japanese name honorific controls.
- [x] Add migration regressions: old active exact default upgrades, edited system/user and inactive templates are preserved, reopen is idempotent. Use literal historical data so changing a historical constant cannot hide a regression.
- [x] Run new tests and observe the intended failures.
- [x] Make the minimal instruction edits; preserve historical constants and reuse `_upgrade_defaults` for the previous active Auto-fix pair. Clarify the existing base-guide rule with the servant example.
- [x] Run focused regression, template, builder, preparation and assistant tests; report exact commands and results. Do not commit yet.
- [x] Review fix: add style-guide propagation to the pipeline Judge builder, its allowed variables and default prompt; migrate only its exact prior active default pair. RED→GREEN tests must cover default/custom rendering, evidence trimming, API variable exposure and edited/inactive migration preservation. Preserve verdict rules and existing budget handling.

### Task 2: Live guide correction, model verification and commit

**Owner:** controller. **Files:** this plan/spec, verification report, handoff updates; Windows project guides via a targeted transaction.

- [x] Snapshot read-only evidence and check active jobs; test current versus corrected requests on disposable copies with sequential real runner calls, keeping keys in memory.
- [x] Replace only the exact conflicting guide sentences in `dc5`/`dc5fl` under a write lock with compare-and-swap checks; verify translations and unrelated settings unchanged. Correct the single conflicting line in local untracked `style-guide.md` without adding the file to the commit.
- [x] Run the backend suite, record any baseline failures by name, inspect the diff and obtain an independent native Sol review; fix and re-review any substantive finding.
- [x] Update handoff and verification evidence, stage only this work, verify the staged diff, then commit locally. Do not push.
