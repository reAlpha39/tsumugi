# Speaker naming follows the glossary: design

Small change. Date: 2026-11-23. Approved by the owner in conversation the same day.

## Why

A Pipeline run first names every speaker tag that has no character (`name_speakers` in `backend/app/translation/speakers.py`, also run by the Name speakers job `app/translation/name_job.py`) and creates an `auto_named` character for each with one model call. That call sees the style guide and the existing characters, but not the glossary and not the name checks the Scan now runs. On `dc5t4lm` the glossary holds `一登` = Ichito and `創眞さん` = Souma-san, yet a Pipeline run could create `一登` = Kazuto and `創眞` = Soma, the readings the Scan's name check just flagged.

## What changes

1. **A tag that is a glossary key takes the entry's English, with no model call.** When an unnamed tag equals a `GlossaryEntry.source_term` with a non-blank `target_term`, the character is created with that English (`一登` gives Ichito). Such tags are left out of the model request; when every tag is covered, no call is made (tokens and latency are then None and 0).
2. **The model sees the glossary names it needs.** The request gains a block `Glossary (Japanese = English):` listing each glossary entry whose `source_term` contains an asked tag or is contained in one (`創眞さん = Souma-san` for `創眞`), capped at the same count as the known names (`KNOWN_NAMES`).
3. **A guess the name check contradicts is not created.** Each model guess becomes a name reading `Reading(tag, name, None, is_name=True)` and is checked with `first_conflict` against `project_readings(db)` (`app/translation/name_conflicts.py`). On a conflict the tag stays unnamed and counts as skipped, and `Naming` gains `conflicts: dict[str, str]` (tag -> the conflict reason from `conflict_reason`) so the Pipeline log can say why. A glossary-derived name (rule 1) is not checked: the glossary is owner data.

## Never

- Never change an existing character or glossary entry.
- Never create a character for a tag a character already holds (unchanged).

## Approaches

- **Glossary first, then a checked model guess (picked).** Deterministic where the owner already decided, the model only for the rest, and its guesses pass the same check as the Scan.
- Prompt only (add the glossary to the request). Cheaper to build, but the model can still ignore it, which is how `Kazuto` happened.
- Stop auto-naming and leave every new speaker to Reference. Brings back per-speaker owner work the project avoids.

## Left to the builder

How the Pipeline and Name speakers job log the `conflicts` (one line per tag, in the style of their existing naming log line), and the tests in `backend/tests/translation/test_speakers.py`.
