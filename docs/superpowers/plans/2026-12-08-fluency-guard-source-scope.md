# Fluency guard follows the line's Japanese (plan)

Spec: `specs/2026-12-08-fluency-guard-source-scope-design.md`. One task.

- [x] Tests first in `tests/translation/test_fluency_guard_scope.py`: an entry the line's Japanese does not mention is not protected (rewrite saved); one it mentions is (rewrite flagged); an exclusion counts as not mentioned; a character name stays protected without its Japanese; a shared form stays protected when one owner entry is mentioned; an unparseable source protects everything; a proposed new form's rebuild only holds mentioned entries.
- [x] `glossary_forms.guarded_entries(db, source_plain)` and `guard_terms(db, source_plain=None)`.
- [x] `pipeline._save_fluency` passes `glossary_source(line.source_raw, config)`; `apply_fluency`'s rebuild uses `guarded_entries`.
- [x] Backend suite, review, merge to local `main`, update AGENTS.md.
