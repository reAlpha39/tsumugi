# Meaningful first-person macros

2026-11-18. **Approved by the owner (“lgtm”); implementation planning complete, execution pending plan review.** This covers item 1 of [translation-quality follow-ups](../../records/2026-11-18-translation-quality-followups.md). The approved mechanism and defaults below were developed after the investigation. [Implementation plan](../plans/2026-11-18-meaningful-macros.md).

## Problem, evidence and boundary

Niizumalc's `[一人称]` carries first-person meaning, but the shared masker hides it as a required engine token. This produces English such as a placeholder followed by third-person grammar or possessive `'s`; QC and Fluency then resist removing that placeholder. The opening has 28 occurrences; the frozen whole game has 4,026 across 3,989 rows, including `[一人称]たち`.

The owner observed the copied runtime probe displaying `Macro probe: 俺` and a greeting with the selected given name. Plain English also displayed, but “doors” split across rows. Restoring the copy's missing `arc/patch_system.dat` restored dialogue position. These are owner-reported runtime observations, not agent screenshots. 僕, surname substitution and a complete translated export remain untested. [Investigation and limits](../../records/2026-11-18-meaningful-macros-investigation.md) contain the trace and evidence.

The goal is natural grammatical realization of a known first-person macro while retaining actual runtime variables and unknown code. Source scripts, `source_raw`, source hashes, ordinals and historical revisions remain unchanged. This does not tune re-review judgments, solve referent/timing issues, redesign wrapping, infer arbitrary macro behavior, or change live project settings. Those other improvement items remain outside scope.

## Approaches

| Approach | Result |
|---|---|
| Explain the macro only in the style guide | Smallest edit, but mandatory placeholders and deterministic guards still conflict with resolving it. Rejected. |
| Reuse `reflow` to drop it and expose a pronoun in Draft | The disposable trial established feasibility, but `reflow` erases meaning elsewhere, and it leaves later stages, legacy English and saves inconsistent. Rejected as a product solution. |
| Explicit project-scoped semantic policy in shared masking | Adds one narrow semantic kind, reuses the pipeline and existing settings/QC paths, and leaves other projects unchanged. Selected in the owner-approved design. |

There is no need for a general macro interpreter, runtime English inflector, new dependency, new DB table or new translation stage.

## Configuration and activation

Use an optional `ParserConfig.semantic_macros` mapping, default empty and omitted from serialization when empty:

```json
{"semantic_macros": {"一人称": "first_person"}}
```

The first implementation supports only the `first_person` meaning, enabled only for **Hibiki dialogue and narration**. Reject a nonempty mapping on other engines. Hibiki choice-attribute text remains under its existing required-code/literal behavior: its runtime substitution has not been measured. A shared line-aware masking/QC entry point applies the effective policy from engine and line type; all builders, saves, editor views and export checks use it. Do not infer a region's eligibility from its brackets. This is a reusable semantic mechanism with one evidenced adapter/region binding; additional engines or choice regions need their own evidence before enabling it.

The game-settings endpoint must also refuse a switch away from Hibiki while the mapping is nonempty, explaining that the mapping must be cleared first. Do not silently delete parser settings. For outstanding replies, captured effective policy includes engine, line type and mapping, so a concurrent game/region change is handled as a stale policy rather than saving under a new interpretation. Existing source/ordinal/owner-edit guards continue to apply.

Mapping keys are nonempty parameterless tag names, not expressions, regexes, commands or replacement strings. Validate types and names; reject unsupported meanings, syntax-bearing keys, and overlaps with existing tag classes or structural tags that would give conflicting interpretations. `[名前]` and `[苗字]` are runtime name variables and cannot be configured as first person. Other unmapped names remain required code. There is no automatic global classification by Japanese spelling or project slug.

Recognition additionally requires an actual inline tag whose entire spelling is `[<configured name>]`: no attributes, trailing whitespace, `@` command form, prefix match or escaped literal `[[`. A parameterized variant stays required code. Semantic recognition does not affect message boundaries or import regions.

The current `_inline` helper normalizes a command such as `@一人称` to `[一人称]`, losing the distinction in translated storage. Do not redesign command storage in this feature. Instead, refuse activation of a mapping if any existing non-orphan source row in an eligible region contains a nonsemantic token whose normalized spelling collides with that mapping's semantic spelling. Return the file/line and token, and leave configuration and rows unchanged. An import under an active mapping must run the same collision validation before publishing new source/rows and fail without partial publication on a collision. This also covers whitespace variants that normalization makes identical. Unmapped commands retain existing behavior. Parameterized tokens whose normalized spelling remains distinct stay protected and usable; this is a deliberately bounded unsupported case rather than silent code loss.

Expose the mapping through the existing parser settings' JSON editor/object control and key validation, with a plain explanation that these are verified meanings rather than variables to preserve. Do not build a macro-discovery UI. Do not enable it automatically at database open or import. Tests and field checks enable it only on copies; changing the live project is a later explicit deployment action.

## One source of meaning and identity

Extend the existing `Masked` result with semantic-slot metadata. Keep `tags[n]` and the existing numbering for every previously kept inline tag, including a slot now classified as semantic. **Do not renumber the remaining required placeholders.** This keeps name/code identity stable when the mapping is enabled or disabled and prevents an older `[[Tn]]` edit from addressing a different variable.

For a recognized semantic slot, emit a distinct visible annotation such as `⟪SELF0:first-person⟫`, where `0` is its original tag index, instead of `[[T0]]`. This annotation means the speaking/narrating self, with case and number supplied by Japanese context. It does not choose 私, 僕 or 俺, invent a register, or require an English pronoun where a natural faithful construction omits it. Handle plural suffixes in context; do not mechanically replace them with `I`.

Required engine/name slots still emit `[[Tn]]` and retain exact tag bytes, attributes and multiplicity. A shared parsed-token policy decides semantic recognition for masking, required-tag counting and unresolved-macro detection. Do not duplicate lists or raw replacement rules across stage modules. Marker construction/recognition lives with masking, rather than in each stage. Reserved annotation collisions must be handled explicitly without converting genuine source text into a macro; the builder may choose a collision-free representation or fail that ambiguous line clearly.

Append one shared instruction block after the selected stage system template when the mapping is nonempty. It explains that SELF annotations are meanings to translate, may disappear into natural first-person English, and must not be copied into final text; `[[Tn]]` still denotes mandatory code. Older English containing a SELF annotation needs a whole-sentence grammatical repair, not literal token substitution. Apply this to Draft, Review/re-review, Fluency, Auto-fix, Escalate and Judge. Appending outside template rendering supports edited templates without migrating or replacing their text. Empty configuration leaves existing prompts byte-identical.

All source and context construction uses this same view: targets, history, preview, Auto-fix's before-context and rejected candidates, re-review's earlier English, Escalate's wider context and restored-candidate feedback. Retry/reduced-context paths must carry the same policy and instruction block.

## Saves, existing English and History

`mask_translation` displays a recognized raw semantic tag as its SELF annotation, including in earlier English and feedback. It does not rewrite stored text to `I`, which would turn existing `[一人称]'s room` into `I's room`. It preserves required tags and their original indices.

`unmask` restores required `[[Tn]]` slots as before. A recognized SELF annotation maps back to its original semantic tag, preserving an editor read/save round trip; a real English realization contains no annotation and saves as ordinary English. The old `[[Tn]]` spelling for a now-semantic slot also maps only to its own original raw tag, never to a player name. These unresolved forms fail the QC rule below rather than silently shipping. An unknown SELF annotation stays inert visible text and gets structural QC; do not throw a chunk-level exception, guess a tag, or execute it. Draft, Review and editor saves may retain that invalid text under their existing QC-error behavior; guarded Fluency/Auto-fix/Escalate writes apply their existing QC/progress refusal rules. Valid sibling replies proceed. Escaped literal bracket handling remains unchanged.

Before calling Judge, exclude a glossary ask if its baseline or any proposed option contains an unresolved/unknown SELF annotation or unresolved semantic tag under the effective line policy. Do not make glossary writes for that invalid ask. Other valid asks in the chunk continue. This precheck reuses the same pure structural validation as QC/export; it does not add semantic judging or change unrelated glossary behavior.

Draft and every rewriting save path reconstruct the same source mask and policy. Existing Fluency placeholder protection remains strict for `[[Tn]]`; SELF annotations are not mandatory engine placeholders. Do not relax glossary or honorific guards. Semantic fidelity still requires model Review; presence of the word “I” is neither necessary nor sufficient proof of fidelity.

History remains immutable. A re-review restore may restore the exact historical raw text under the existing keep/restore/flag contract, but it must immediately receive current QC. If it reintroduces the narrator macro, it becomes an unresolved error and cannot auto-accept or export. The next normal repair can resolve it. Do not add a merge action or suppress legitimate restores as part of this work. Keep provenance, owner-edit/Stop guards and review of repairs unchanged.

Scripts, History and assistant line views use the shared conversion, with no bespoke frontend decoding. A no-op editor save may retain the original unresolved raw tag and surface its QC error; it must not alter source or change the identity of neighboring variables. Human-reviewed/approved translations remain protected from agent overwrites.

## QC, activation and export

Add one precise structural error, `UNRESOLVED_MACRO`, for a configured semantic raw tag still present in English or a leaked/unknown SELF annotation. Detect actual tokens and honor escaped literals. This rule does not warn merely because the Japanese source contains a semantic macro, and does not guess whether ordinary English has retained all meaning. It is not dismissible as a harmless glossary warning. Give it a plain label such as “Untranslated game macro” in Triage and repair requests.

Exclude recognized semantic tags from the required-code counter, so resolving them does not cause `Missing tag`. Unknown commands and name variables retain existing preservation checks. Both checks must distinguish a configured parameterless token from a similar required parameterized tag.

Saving the mapping reuses the current project-update transaction, which already calls `recheck_lines` for parser changes. Old accepted translations retaining the macro become drafted with a visible QC reason; text and revisions are not rewritten. Reviewed/approved lines retain human ownership but receive current QC and cannot export while invalid. No source re-import or startup migration is needed.

A mapping change must not let an outstanding request save using a different interpretation. Refuse changes while an affected pipeline job (including paused/stopping work) or Prompt Studio try is active, reusing existing activity guards and coordinating the update with their start under the existing project/write locking scheme. Cover start/update races by checking the captured semantic mapping against the current mapping at save boundaries before interpreting/saving replies; mismatch discards the stale reply without a translation/revision write. **This includes standalone Scripts Re-translate and Auto-fix and their assistant-tool callers:** they bypass pipeline `_save` and are not necessarily jobs or Prompt Studio tries. Their runner entry points capture the policy and check it again under the existing write lock. A rejected standalone save returns an explicit settings-changed conflict; a job skips that stale result and records the reason. A Prompt Studio result is only a preview and does not authorize a later stale save. Do not broaden this into a pipeline refactor. The builder should reuse existing locks and refresh patterns. Removing the mapping applies the same controls and rechecks QC; it does not reverse ordinary English edits or History.

Build keeps the existing behavior of leaving invalid/untranslated lines Japanese. At export eligibility, use the same pure unresolved-macro validation under the current mapping so stale stored `qc_status` or ignored-rule metadata cannot ship an unresolved semantic tag/annotation. This check writes no project state. It must not reintroduce source macros into resolved English or alter protected engine/name tags. Export otherwise continues through `collect_exports`, word wrapping, Hibiki hash-checked splicing, CP932 validation and archive packing. No runtime settings or message-box coordinates are changed by the feature.

An already built archive must also be safe to install after a policy change. Add one small common build-policy sidecar recording the captured semantic mapping, engine and build timestamp, tied to the existing `patch_built_at`; write it only for a successful build. Compare that record with current project policy under the existing project/write lock before Install and when reporting Overview freshness. A mismatch or a missing record with a nonempty current policy means “Build again”; no game files are touched. Legacy artifacts with no record remain usable only when the current mapping is empty, preserving existing projects' behavior. A recorded nonempty policy also mismatches after disabling the mapping, requiring a rebuild. Coordinate policy updates with Build snapshot/final publication and Install under existing locks; a concurrent policy change must never label/install an old-policy artifact as current. Do not delete installed patches, source, History or a previous build merely to change settings. A sidecar is sufficient; no DB migration or general build-dependency framework is needed.

## Validation and acceptance

Software proof must exercise actual shared helpers and stage save paths, not only recreate the earlier monkeypatch:

| Area | Required cases |
|---|---|
| Mapping/masking | Empty policy unchanged; Hibiki dialogue/narration enabled; choices unchanged; non-Hibiki activation and a game switch away from Hibiki with a nonempty mapping rejected; exact configured token; subject/object/possessive/plural; repeated/mixed narrator/name/unknown tags; stable numbering; escaped literals; unknown and parameterized variants; invalid configuration; activation/import refuses ambiguous command-normalization collisions without partial writes. |
| Prompts and saves | Real builders and replies for every translating/editing stage, Judge context and retry paths; I/me/my/we/us/our realizations; no annotation left behind; unknown marker stays inert with QC and valid siblings proceed; invalid asks make no Judge glossary writes; current/earlier/rejected-candidate views consistent. Deterministic replies prove mechanics, not model quality. |
| Protection and existing data | Name/unknown-code drop, duplication and substitution still fail; other cultural guards unchanged; old macro-bearing English round trips; raw History is unchanged; a restore gets unresolved QC; owner-locked lines are not overwritten; stale pipeline and standalone/assistant requests cannot save across mapping changes; job/try start versus update races. |
| QC/export | Enabling/disabling rechecks existing translations atomically; unresolved tags/annotations cannot export even with stale/ignored metadata; resolved English exports with exact name variables; source bytes, hashes and ordinals match before/after; old-policy builds appear stale and cannot install; legacy empty-policy builds still work; update/build/install races. Existing parser JSON/block round trips retain the mapping. |

After focused checks, run the relevant backend/frontend suites and a clean build; report baseline failures separately. Keep setup/runner assignments and all assessment inputs frozen on copies. Compare a fresh baseline and candidate through all enabled stages over the same complete 299-line opening, recording calls, fallbacks, flags, restores, QC results and usage. Assess anonymous results against Japanese with enough context, separating grammatical macro handling from other meaning judgments. The earlier eight cached successes are regression examples, not fresh quality evidence.

The copied-game check must include its existing layout patch and a patch built through the production export path, rather than raw probe sentences. Verify subject/object/possessive/plural realizations, given name and surname with selected values, both first-person settings where accessible, word boundaries/fit and unchanged game control flow. The short probe's `do|ors` split justifies checking word wrapping here; it does not authorize a separate wrapping change without reproduction through production export.

Acceptance requires zero unresolved narrator macros/annotations in the candidate English for the complete opening, required variables retained, grammatical assessed cases and no new assessed material meaning errors. It also requires actual correctly wrapped in-game output for the checked export. State the one-scene/AI-assessment limits. Whole-game coverage is not established by the opening. Leave item 1 open until implementation and these checks pass; do not start items 2–4 as separate interventions.

## Review and next step

An independent native Sol builder check reviewed this draft against relevant code. Findings about normalized command collisions, standalone save paths, invalid Judge options, already-built patches, source-region scope and engine switching were resolved in the contract above. The final check reported “Nothing important remains unanswered.” This is a design review, not implementation verification.

The builder may choose helper placement, annotation representation and test organization within this contract. New languages/semantic kinds, automatic macro discovery, a dedicated settings UI and live activation require separate scope decisions.

The owner approved this design on 2026-11-18. The implementation plan is written and awaits review before execution. Live activation, deployment and pushing are not authorized by design approval.
