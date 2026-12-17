# Heal flags that name only known people

Date: 2026-12-17. Extends `specs/2026-12-17-reference-self-healing-design.md` (item 2, the heal pass). Status: reviewed twice 2026-12-17 (sonnet, then opus); this version takes both reviews in.

## Problem

The `one-night-after` field check (Rescan job 10, judge `codex-gpt-6.2-sol`) re-asked 11 judge-accepted styles decided on mixed samples. Four answers were flags whose only objection was a name the project knows:

| Proposal | Character | Judge reason |
|---|---|---|
| 204 | 久保寺 月子 | The address form 'Nana-chan' is absent from Known characters and Glossary. |
| 208 | シゲ | The address form 'Nana-chan' is absent from Known characters and Glossary. |
| 218 | 予備校職員 | The address form 'Kubodera-san' is absent from Known characters and Glossary. |
| 219 | 父さん | The register shift fits, but 'Miyama-san' is absent from the approved names and glossary. |

Nana is 深山 ナナ's given English, Kubodera 久保寺 月子's family English, Miyama 深山 ナナ's family English. The judge header listed only `name_en` (`深山 ナナ = Miyama Nana`), and Sol read the prompt's name rule literally. The heal rolled back the four accepted styles (the heroine's among them); they are now `flagged`, `labeled: true`, `waiting: []`.

Already merged (`542ff8b3`, deployed 2026-12-17): the style judge header lists given and family English; the prompt says such a part, with or without an address suffix, counts as listed; and a heal re-ask that flags an **accepted** style only for known names keeps it (`known_names_only` in `style_judge.py`: the reason has not-listed wording, `NOT_LISTED`, quotes at least one name, and every quoted name `is_known`).

What is left: flags already written this way are never asked again. `heal_reason` re-asks a flag only when its `waiting` names have become known (`names`) or it was judged on unlabeled mixed samples (`samples`). These four have `waiting == []` and `labeled == true`, so they stay flagged until the owner accepts them by hand. The same holds for any such flag on another project, and for a first-pass flag of a pending style written the same way.

## Change

1. **A tighter known-names test** (`style_judge.known_names_only`). It passes only when every sentence of the reason that quotes a name also holds not-listed wording, at least one name is quoted, and every quoted name `is_known`. Sentences split on `.`, `;`, `!` and `?`. `NOT_LISTED` drops the bare words `missing` and `unknown`; it keeps `absent`, `unlisted`, `not listed`, `isn't listed`, `not (in|among|on) the`, `not known`, and adds `missing from`. So "The heroine's warmth is absent; she calls him 'Nana-chan'." no longer passes, and all four job-10 reasons still do.
2. **The override moves into `style_verdict`** (`style_judge.py`), the function the first pass and the heal both use. A `flag` answer whose reason passes `known_names_only` is not returned as a flag. Its reason becomes `Its only objection named known names ('<names>').`, and it falls through to the existing code gate (`unknown_name` on the proposal's style). That gives an accept, or a gate flag `UNKNOWN_NAME: <name>` when the style names someone unknown. The `Settled` gains `overrode: str = ""` holding the judge's own text. `judged_record` writes it as `judged["overrode"]` when set. The accepted-only branch in `prepare._settle_heal_batch` is deleted: an accepted style now gets `verdict: accept` from the heal like any other accept, and `apply_heal` leaves its note alone.
3. **A third heal reason, `known_names`** (`style_heal.heal_reason`), for flags written before this change, such as the four live ones. A `flagged` proposal is asked again once when all of these hold:
   - its holder has no style;
   - `personality_prompt` is not in the holder's `user_edited_fields`;
   - its judge record has no `gate`;
   - its `reason` passes `known_names_only` against the current characters and glossary.
   
   This reason is checked after `names` and before `samples`. The existing exclusions still apply: owner decisions, `is_new`, walk-on holders, the `name check` runner. The `user_edited_fields` check is added to the flagged branch as a whole, so an owner who emptied a style on purpose is never overwritten, on the `names` path either.
4. **Logs.** `_heal_why("known_names")` quotes the names: `'Nana-chan' is known`. The heal's line `Judge re-checked the style of "<key>" (<why>): <outcome>` gains `: <settled.reason>`, so an override reads `...: accepted: Its only objection named known names ('Nana-chan').` The first pass's line already carries the reason.

No loop. After a `known_names` re-ask, one of three things happens:
- the proposal ends accepted, through accept, edit or the override;
- it ends gate-flagged, with `waiting = [gate name]`, and the `names` path asks it once that name is known;
- it ends flagged for another reason, whose new reason fails `known_names_only`.

A second known-names-only answer cannot stay a flag, because `style_verdict` overrides it.

## Why re-ask the old flags instead of accepting them in code

The old flags were written with the old header, which listed only `name_en`. Asking once with the new header and prompt lets the judge raise any other objection. Only an answer that again objects to known names alone is overridden. Cost: one batch of judge calls per project with such flags, once. New flags never need this, because the first pass now applies the override directly.

## Edge cases

- A gate flag (`judged.gate` set) is never `known_names`, because the code gate found an unknown name.
- A reason that quotes no name, or holds a quoted name in a sentence with no not-listed wording, is not `known_names`. This is unchanged behaviour.
- A reason quoting a known and an unknown name gets `[]` from `known_names_only`. The unknown name is in `waiting`, so the `names` path handles it.
- The owner edits the style or settles the proposal during the run. `_settle_heal_batch` re-reads it and leaves it alone (an existing check).
- A proposal flagged before labels (`labeled` missing) with mixed samples and a known-names reason: `known_names` is checked first, one re-ask covers both, and the new record is labeled.

## Tests

- The four job-10 reasons, on a flagged and labeled proposal with `waiting: []`, are asked once on the next Rescan. A `fine` answer accepts the style. A second Rescan asks nothing.
- The answer again flags only 'Nana-chan' (known): the style is accepted, the note ends `(Accepted by the judge: Its only objection named known names ('Nana-chan').)` with no flag text, and `judged` has `verdict: accept`, `labeled: true`, no `waiting`, and `overrode` holding the judge's text. The log line carries the reason, and `style_judge.accepted` counts it.
- An `edit` answer is applied as a heal edit.
- The answer flags "Two voices; 'Nana' and 'Tsukiko' both speak": the proposal stays flagged and is not asked on the next Rescan.
- The mixed reason "The heroine's warmth is absent; she calls him 'Nana-chan'." is not overridden.
- The answer flags only known names but the style names an unquoted unknown 'Foo-kun': it stays flagged with the `UNKNOWN_NAME` gate and is not asked on the next Rescan until 'Foo' is known.
- A first-pass pending style flagged only for known names is accepted in the first pass, and the heal does not ask it in the same run.
- An accepted style re-asked on mixed samples and answered with a known-names-only flag stays accepted with `verdict: accept`. The old `kept` test is updated.
- A `names` re-ask answered with a known-names-only flag is accepted.
- An unusable reply leaves the proposal flagged.
- An owner-cleared style (`personality_prompt` in `user_edited_fields`, empty) is never asked.
- A gate flag with a known-names reason is not asked, and a flag quoting an unknown name is not asked by `known_names`.
- `heal_reason` unit tests: `known_names` on a labeled flag, and on an unlabeled flag with mixed samples.

## Field check

1. **Before the Rescan, read-only:** confirm proposals 204, 208, 218 and 219 on `one-night-after` are still `flagged` with no `gate`.
2. **Rescan with the judge set.** Each of the four is asked once, and ends either accepted with its style back on the character or flagged with a reason that names something other than a known name.
3. **Read the log.** List every proposal the heal asked for `known_names`, and read each overridden accept (`judged.overrode`) against the limit below. Check that the `style_judge` counts add up.
4. **A second Rescan** asks nothing.

## Limits

- The not-listed test is per sentence. A sentence that says a known name is absent and also raises another objection ("Tone is off and 'Miyama-san' is absent") is still overridden. `judged.overrode` keeps the judge's words, and Roll back on the Characters tab undoes the accept.
- `known_names_only` needs the name in single quotes and English not-listed wording. Any other wording keeps the flag for the owner.
- An unusable reply or a failed accept writes nothing, so the proposal is asked again on the next Rescan, as with `names` and `samples`.
