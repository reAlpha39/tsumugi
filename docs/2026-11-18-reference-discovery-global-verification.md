# Global Reference discovery

Implemented locally on 2026-11-18. Not pushed or deployed. No live project data, runner assignments, translations, or saved custom base guides were changed by this implementation.

## Behavior and rationale

Reference now builds one source evidence index per scan. Character sampling includes distinct family addresses and possible self-naming (including explicit ruby readings), alongside ordinary speech. Organization candidates can receive identifying context and suffix-bearing usages even when the tokenizer joined the corporate prefix to the name. Existing translated examples remain available for drift detection, including when the same line is also contextual evidence. A relationship question can bring an ordered exchange into style review. Orphans and choices are excluded; windows never cross script files. Samples and evidence links stay bounded.

These changes address failures observed in the niizumalc source-only trial: the ordinary sample missed a child's self-reference and parent address, isolated company uses obscured what the name referred to, and a later relationship question depended on the earlier address. The implementation contains no game-specific names or desired translations such as Honoka, Inami, or Daddy. The runner decides what the evidence supports.

Character prompts request concrete habits and age/register-sensitive English while warning against inferring age or kinship from an address alone. Glossary prompts put exact operational wording first in a short note. The shipped base guide distinguishes companies from people and asks translations to preserve an ambiguity that a later exchange relies on. Its context example and one general instruction were shortened to retain space under the existing base-guide cap.

Saved style guides are reviewed during ordinary scans when there is room and no pending guide proposal. The runner returns at most two bullet additions; code appends them without rewriting the saved guide. Additions stay pending, and downstream requests continue using the saved guide until acceptance. Empty guides retain their initial auto-accept behavior. Stale-edit acceptance protection remains in force. Accepted guide proposals are retained with their existing IDs; later proposals use job-specific keys so suggesting an addition does not remove the current guide's provenance or Roll back action. The API and Reference UI already handle proposals by kind and ID.

Saved character speaking-style notes remain protected. Existing glossary entries and pending proposals retain their ordinary scan protections. Custom base guides remain authoritative.

## Verification

The new normal-job regressions first failed for missing evidence and missing saved-guide proposals. Additional failing tests reproduced ruby placement, translated evidence deduplication, duplicate guide additions, and the loss of an accepted guide's rollback path. All were fixed through the production scan/save path.

- Focused Reference checks: 208 passed, including 12 new discovery tests.
- Reference UI checks: 83 passed across SetupPage, ProposalDetail, and ProposalList.
- Independent code review found and rechecked the sampling and rollback fixes; final review clean. It also checked that the API/UI supports multiple style proposals without relying on a literal proposal key.
- Final full backend result: 5,916 passed, 8 skipped, 10 failed. Nine failures are the independently reproduced Siglus baseline cases listed below. The tenth, `tests/api/test_assistant_api.py::test_post_routes_honour_after`, is the existing parallel timing failure documented in `docs/known-limits.md:55`; it passed in a separate isolated run (1 passed). The first full run before the final regression fixes had 5,912 passes, 8 skipped and only the nine Siglus failures. No product code changed after the final full run began.

The full run's nine Siglus failures were independently reproduced using the unchanged HEAD application extracted to `/tmp`, with the imported baseline application path confirmed before running tests (153 related checks passed). They concern the missing `siglus-ssu` package and Windows-style case-insensitive archive paths on macOS:

1. `tests/api/test_siglus_extract_job_api.py::test_a_lan_device_without_host_actions_starts_siglus_extraction`
2. `tests/api/test_siglus_extract_job_api.py::test_get_extract_reports_the_siglus_job_as_cxdec`
3. `tests/api/test_siglus_extract_job_api.py::test_start_refuses_while_a_run_is_active`
4. `tests/engines/siglus/test_extract_job.py::test_start_refuses_while_a_run_is_active`
5. `tests/engines/siglus/test_extract_job.py::test_start_creates_an_extract_job_and_its_thread`
6. `tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[subfolder]`
7. `tests/engines/siglus/test_install.py::test_uninstall_restores_the_original_through_a_differently_spelled_record[game-root]`
8. `tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[subfolder]`
9. `tests/engines/siglus/test_install.py::test_uninstall_after_a_hand_restore_deletes_the_backup_through_a_differently_spelled_record[game-root]`

Commands: `cd backend && .venv/bin/python -m pytest tests/translation/test_reference_discovery.py tests/translation/test_prepare*.py -q`; `cd backend && .venv/bin/python -m pytest -n auto -q`; `cd frontend && npm test -- --run src/pages/SetupPage.test.tsx src/components/setup/ProposalDetail.test.tsx src/components/setup/ProposalList.test.tsx`.

## Limits and use

After deployment, run the normal Reference scan on another project and accept useful proposals. Existing custom guides and voice notes are not mass-rewritten. Pending guide proposals must be decided before a new guide proposal can be created; a guide at its existing 8,000-character cap is left alone.

The new evidence selectors are Japanese heuristics, not comprehensive story understanding. They may miss cues, and a selected address may be ambiguous rather than an actual habit. The deterministic tests establish retrieval, bounds, storage and owner protections; this change has not had a fresh real-runner field check or a held-out translation-quality evaluation on another game. Earlier niizumalc model calls establish feasibility, not cross-project quality. Narrator macro/export handling and the separate re-review prompt experiments are outside this change.
