# Name reading checks in the Scan and the judge: design

Small change. Date: 2026-11-23.

## Why

On `dc5t4lm` the Scan proposed a new character for the speaker tag `一登` named "Kazuto" (proposal 191), and it was accepted as character 28. The protagonist is Tokisaka Ichito (dc5 and dc5fl use "Ichito" in every accepted line). The same Scan also proposed `常坂一登` = Ichito Tokisaka and the nicknames いっくん and いっちゃん, but nothing compared those readings with "Kazuto". Once the character existed, the judge's gate treated "Kazuto" as the truth, so `一登` = Kazuto and `一登君` = Kazuto-kun were accepted into the live glossary and the correct `常坂一登` was flagged.

The same Scan showed two more faults:

- The gate `NAME_MISMATCH` (`prepare_judge.settle`) compares the English with the holder's full `name_en` ("Sagisawa Arisa"). A key that is only the given or family name (`有里咲` Arisa, `美嶋` Mishima) is always flagged: 8 of the 12 name flags were false.
- The gate `UNBACKED_EDIT` flags any judge edit whose English appears in no translated sample. A project with no translations yet flags every edit, including the judge's correct reordering of "Ichito Tokisaka" to "Tokisaka Ichito".

The owner wants the Scan and the judge to stop letting a contradicted name reading through, and to stop flagging correct ones.

## Goals

- A glossary key that is a known character's name, or a part of it, gets the character's English for that part, without a model guess and without a flag.
- Two name readings that contradict each other inside one project (proposals, glossary entries, characters) reach the owner as a flag naming the other reading, before anything is accepted.
- The gate stops flagging a correct part name or a word-order change.

## Non-goals

- No VNDB lookup (option 2, kept for later) and no extra model call or judge prompt change (option 3).
- No change to the live data of `dc5t4lm`: character 28 and glossary entries 1 and 43 are corrected separately, through the API.
- It cannot catch a reading every source gets wrong the same way. It catches a reading another source in the project contradicts.

## Anti-goals

- Never change an owner-approved character or an accepted glossary entry. A check may only flag a pending proposal.
- No new per-line work for the owner: the number of name flags per Scan must fall, not rise.

## Approaches

The owner picked option 1.

1. **Deterministic checks in code (picked).** Part-aware name gate, the character's English filled in at proposal time, a containment check between readings, and a reorder counted as backed. No model call, testable, catches this case.
2. Option 1 plus a VNDB name lookup for a new character. Best evidence for a reading, but needs network and a VNDB link, and the VNDB import on `dc5t4lm` did not hold the protagonist anyway. Deferred.
3. Option 1 plus showing the judge the related proposals. The same model family made the misreading, it adds tokens to every judge call, and it can still choose wrong. Rejected.

## What changes

### 1. Name parts of a character (new helper, `app/characters.py`)

`name_part_english(character, key) -> str | None`, the English a key must have when it names this character:

- `name_jp` split on whitespace into family and given (`鷺澤 有里咲`). A key equal to the family part expects `family_en`, a key equal to the given part expects `given_en`.
- A key equal to the whole name, with or without the space (`鷺澤有里咲`), expects `name_en`; the reversed order ("Arisa Sagisawa") also matches.
- A one-part name (`杉並`, `一登`) expects `name_en`.
- Any other alias (a nickname such as `ひよりん`, `そら姉`) returns None: the name check does not apply to it.
- An empty expected English returns None.

### 2. The character's English at proposal time (`prepare._glossary_proposal`)

When `name_part_english` gives an English for the candidate's key, the proposal's `english` is that English, whatever the model replied, and the note says so (for example "English from character 桜来 瑞花"). The kind is already forced to fixed for a character key; that stays. This fixes Mizuka and Anoa without the judge.

### 3. Part-aware gate (`prepare_judge.settle`)

`NAME_MISMATCH` compares with `name_part_english` instead of `holder.name_en`, case-insensitively. A key whose expected English is None takes the ordinary path, so a nickname edit is checked by `UNBACKED_EDIT` like any other term. A judge that disagrees with the character's English is still flagged, because the character itself may be wrong (the Kazuto case seen from the other side).

### 4. A word-order change is backed (`prepare_judge.settle`)

An edited English whose words are the proposal's English words in another order (casefolded, same multiset) is not `UNBACKED_EDIT`.

### 5. Name reading conflicts (new module `app/translation/name_conflicts.py`)

A reading is a Japanese key with its English, taken from:

- characters: each `name_jp` part and whole name with its English from rule 1 (owner data);
- glossary entries: `source_term` and `target_term` (owner data);
- glossary proposals that are pending, flagged or accepted: `key` and `payload.english`;
- character proposals that are pending and new (`is_new`): `key` and `payload.name`.

Two readings A and B conflict when A's key is at least two characters long, is contained in B's key and differs from it, A's English starts with a capital letter (a proper noun), and A's English does not occur in B's English as a word start, casefolded (so "Anoa" inside "Menoa-san" is a conflict, "Nino" inside "Nino-chan" is not, and "mage" inside "archmage" is never compared because it is lowercase).

`find_conflicts(readings)` is pure and returns each conflicting pair. The Scan calls it once, after the glossary and character batches and before the judge phase. For each conflict, every side that is a pending proposal is flagged with the gate reason `name reading conflicts with <key> = <English>` naming the other side; owner data is never changed. A flagged proposal is not asked of the judge (the judge only takes pending ones), so the conflict goes to the owner.

When the judge's edit changes a name's English, `settle` checks the edited reading against the same set and flags with that reason on a conflict.

On the `dc5t4lm` Scan this flags `常坂一登` = Ichito Tokisaka against character proposal `一登` = Kazuto (and the reverse), and `愛乃亜` = Anoa against `愛乃亜さん` = Menoa-san, before either is accepted.

### 6. A flagged character proposal is visible

`flag()` works for any kind, but the Flagged tab lists only glossary proposals (`SetupPage.tsx`, `isFlaggedGlossary`). The builder checks how the Characters tab shows a flagged character proposal; if it does not show the status and the reason, the Characters tab shows it with the reason and the same Accept and Reject as a pending one. The flag reason reads "Flagged by the name check" for these, not "by the judge".

## What is left to the builder

- Where exactly the conflict pass sits in `run_prepare` and how it records its log lines (one `judged`-style line per flag, like `_scan_flag_line`).
- The test files: one passing and one failing test per rule, with the `dc5t4lm` names as fixtures (Arisa, Mishima, Mizuha, Menoa, Ichito, Kazuto).
- Whether the audit job's use of `settle` (`audit_job.py`) needs anything: it shares the gate, so the part-aware gate applies there too; no conflict pass is added to the audit.
