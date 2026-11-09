# Glossary quality fixes

The owner authorized the first two recommendations from the 2026-11-09 translation-quality review. Keep the existing pipeline order, Review restore policy, automatic acceptance and cultural guards. No additional runner calls or dependencies.

## Approach

Reuse the glossary's existing bilingual formatter for Fluency so the source term, main-form note, alternative when-notes, pending status and judge hints survive. Keep its existing English relevance matching. Source exclusions also suppress entries when the source contains only excluded mentions; an unrelated English occurrence alone must not override that exclusion.

This amends the English-only glossary requirement in the source-aware Fluency spec. History, preview and character context remain English-only. Translation-quality gains from the richer glossary have not been measured yet.

Use explicit per-entry `source_exclusions` rather than a Japanese tokenizer or blanket word boundaries. Store a JSON list with an empty default on old databases. Each exclusion is a trimmed, nonempty longer string containing the entry's source term. Exclusions mask only their own spans; a real mention elsewhere still counts. Prompts and QC share this decision, including the existing nested glossary term behavior. English QC requires whole terms, case-insensitively, accepting punctuation and possessives but not `cat` in `catastrophe`.

Expose exclusions in Settings > Glossary as a labelled textarea (one longer phrase per line), using the existing row save and dirty-state behavior. API create, patch and list preserve it, validate source-term changes against retained exclusions, and recheck affected lines. Existing callers may omit the field. No automatic exclusion inference or project edits.

Record an Auto-fix candidate rejected by Review on the restoring revision as nullable JSON `rejected_autofix` containing the source and candidate. Older history has no snapshot and cannot prove a rejection. Auto-fix refuses that exact candidate when the source and restored baseline still match, up to the latest human edit, fresh draft, TM or Escalate revision. Different repairs remain eligible. Preserve the current translation and open QC issues, recording a clear why-note for escalation. Do not reinterpret every Review restoration as an Auto-fix rejection.

## Alternatives

A morphological tokenizer adds a dictionary and uncertainty; explicit exclusions solve the observed cases with less machinery. Prompting Auto-fix with prior rejection is stochastic; an exact deterministic guard prevents the demonstrated loop. Adding a new rejection table is unnecessary because the restoring revision already owns its evidence.

## Proof and field check

Tests cover source exclusions alone and beside real mentions, nested and overlapping spans, English boundaries and possessives, API validation and rechecks, old-database migration, rendered Fluency notes, and exact rejection versus changed source/baseline/human edit/fresh draft. Check the exclusions editor and dirty state in both themes at 896 and 1440 px. On the owner's Windows box render Fluency for an entry with two contextual forms, exercise the Purin exclusions and a restored repair, and confirm faithful wording survives. Source exclusions are owner edits: Reference must show them in the live comparison and refuse proposal rollback while they remain. The field check and independent review are required; after Sonnet authentication failed, the owner selected a fresh Codex review here on 2026-11-09. Its rollback-protection finding was corrected and the scoped re-review was clean.
