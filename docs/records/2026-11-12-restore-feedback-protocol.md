# Restore feedback check: protocol (2026-11-12)

Written before any model call. Spec: `docs/superpowers/specs/2026-11-12-overflow-and-glossary-qc-design.md`, decision 3 and "Measured checks" B. Plan: `docs/superpowers/plans/2026-11-12-overflow-glossary-part-b.md`, Task 3.

## Question

When Escalate's request carries the Auto-fix candidate the re-review rejected and the re-review's note, does Escalate's rewrite keep the fact the note named more often, without adding a meaning loss?

## Sample

Every `dc5fl` line whose history in jobs 34 and 35 went Auto-fix fixed, then re-review restored, then Escalate. Seven states on six lines, each frozen at the state Escalate saw:

| State | Line | Restoring revision | Restoring review answer |
|---|---|---|---|
| j34-1064 | 1064 | 35239 | 75481 |
| j34-8532 | 8532 | 35241 | 75539 |
| j34-8554 | 8554 | 35242 | 75542 |
| j34-8639 | 8639 | 35243 | 75544 |
| j34-27079 | 27079 | 35249 | 75687 |
| j35-994 | 994 | 35372 | 75898 |
| j35-27079 | 27079 | 35373 | 75910 |

All seven restoring revisions hold `rejected_autofix`. Freezing: on a SQLite backup of the live database (read-only on the live file), delete the line's revisions and AI answers newer than the restore, set the translation to the restoring revision's text, status `drafted`, flags empty (the flags Escalate saw are not recoverable; for these lines Escalate was chosen for the open QC issue), and re-run QC. Job 34's five states and job 35's two states use separate copies because #27079 appears in both.

## Arms

- `current`: the Escalate request built by the branch code with `restore_block` replaced by an empty string, which is today's request.
- `block`: the same request with the restore block appended.

Both arms are built from the same copy in the same process; the script checks the block text is present in `block` and absent in `current` before sending.

## Runner and repeats

The project's configured Escalate runner, `vertex-gemini-3.8-flash` (API), as the pipeline builds it. Three repeats per arm per state, sent serially, alternating arms within a repeat: 42 calls. A failed call is recorded as a failed outcome and not retried. Replies are never applied to any database.

## Assessment

Candidates are deduplicated per state, shuffled, and labelled anonymously; arm and repeat stay hidden. Two fresh assessors in isolated contexts each receive per state: the Japanese source, five lines before and after (source and English), the re-review's restore note, the restored text, and the anonymous candidates. Per candidate they answer:

1. Does it keep the fact the restore note says was lost? (yes / no)
2. Other meaning loss against the source: none / minor / material.
3. Naturalness, 1 to 5.

QC fit (44 x 3 box) is computed with `run_qc` on the copy's settings, not judged. Tokens and latency come from the runner result.

## Decision rule (fixed now)

Proceed (merge Part B) if, counting outcomes (states x repeats, a failed call counting as not kept), the `block` arm keeps the named fact in more outcomes than `current`, where "kept" means both assessors say yes, and the `block` arm has no more outcomes with jointly material loss (both say material) than `current`. Otherwise stop: the branch stays unmerged and the result is recorded.

## Limits known in advance

Seven states on one project, one runner, three repeats: a direction check, not a rate. The note-named fact is judged by AI assessors only. Flags are not reproduced.

## Hygiene

Copies and code live in a temporary folder on the owner's box and are deleted after; the live `project.db` SHA-256 and job list are recorded before and after. No key or token is printed or stored. Raw replies and assessor packets stay outside the repository; the manifest lists IDs and SHA-256s only.
