# Address terms rendered as "you", and hyphen-dropped honorifics, in glossary QC

Date: 2026-12-21. Status: reviewed (opus, 2026-12-21); revised after review.

## Why

On `one-night-after`, Triage's Glossary group is mostly correct lines. Japanese uses a form of address or a name where English says "you": Nana's 「おにいさんの部屋で」 is "in your room", and Tsukiko's 「正臣にとっては」 is "for you". The glossary entry asks for "Onii-san" or "Masaomi", so glossary QC warns, Auto-fix cannot make progress, and the line waits for the owner. The 2026-12-20 Auto-fix fix (`AiResponse.kept_state`) stopped the repeated Auto-fix calls, but the lines still sit in Triage. AGENTS.md counts 785 such lines on the live project, 月ねえ included.

Two earlier answers were measured and rejected:
- **"you" as a glossary form** (2026-11-10, daunyasan): QC then accepts "you" on every line, narration and third-person mentions included. One independently judged meaning error passed QC and the Fluency guard.
- **Review approves "you" per line** (2026-11-10 expanded test): correct on the real substitutions, but it also approved two genuinely uncertain references. Verdict "not ready to enable".

This spec takes a third route: a rule in QC, with no model call. "you" is accepted for an entry only where it can be right: the line is speech, and the person the entry names is in the conversation.

A second, smaller cause is a matching bug: "Tsukiko-oneesan" does not match the target "Onee-san", because the target's hyphen is required.

## Measured (read-only, no model call)

Material: a copy of `one-night-after` taken 2026-12-18 (before 月ねえ had an entry): 652 glossary warnings on drafted lines. Scripts: `.superpowers/address-you/` (`classify.py`, `addressee.py`, `measure.py`; git-ignored).

| Kind | Warnings | Example | Fix |
|---|---|---|---|
| Hyphen dropped | 21 | おねえさん → "Tsukiko-oneesan" (target "Onee-san") | Change 1 |
| Address as "you" | 416 (おにいさん 366, 正臣 50) | 「おにいさんのお顔見えるから」 → "I can see your face" | Change 2 |
| Kinship as a plain noun | ~95 (姉貴) | 姉貴 → "my sister" (target "Aneki") | Owner: add the form `sister`; no code |
| Other | ~120 | 旦那様 → "husband", 久保寺家 → "the Kubodera house", a thought line "his smell" | Stays in Triage |

With 主人公（名） linked as the owner of おにいさん and 正臣, and アズ as the owner of 姉貴:
- Change 1 clears all 21 hyphen warnings and nothing else (it only relaxes matching).
- Change 2 clears 348 of 366 おにいさん warnings, 50 of 50 正臣 warnings and 7 姉貴 warnings.
- After both, 412 lines have no warning left.

Precision, read against the Japanese by Claude (not blind):
- 40 random cleared lines from conversations with only the speaker and the protagonist: 40 of 40 right.
- Every cleared line with a third speaker nearby, or on 姉貴 (40 lines): 40 of 40 right. The one doubtful case, #3729 (「これから正臣とナナちゃんの…」 with Ran nearby), is Tsukiko answering the protagonist's question on the line before.

The field check adds a blind Codex read before rollout.

`measure.py` approximates the rule. It differs in these ways:
- it reads the stored `qc_issues` instead of re-running `run_qc`;
- it strips only `[...]` tags, not everything `visible_text` strips;
- it tests the hyphen fix by removing the target's hyphen, not with the new pattern;
- it finds group speakers by splitting `name_jp` on `・` and matching each part to a `name_jp` exactly, not with `is_group` and the holder's keys;
- it does not filter orphans (the copy has none).

## What changes

### 1. A hyphenated target also matches its spelling without the hyphen

`target_mentioned(text, target, *, hyphen_optional=False)`. With `hyphen_optional=True` and a target that holds `-`, the pattern is `(?:<today's pattern>|<the target with every hyphen removed, escaped, exact>)`, inside today's word boundaries.
- "Onee-san" then matches "oneesan" and "Tsukiko-oneesan".
- No plural or derived forms are added to the joined spelling: "oneessan" and "oneedsan" do not match.
- A target without a hyphen matches as before.
- Not covered: a target written without a hyphen against an English with one ("Oneesan" against "Onee-san").

Only the glossary QC rule passes `hyphen_optional=True`. The term audit (`audit.py` `_related`, `group_renderings`) keeps today's strict matching: there, loosening it would move a line holding only "Oneesan" into the "Onee-san" group, and the audit could report a split rendering as consistent.

### 2. An address term may be "you" where its person is in the conversation

**Which entries.**
- An entry of category `person` with exactly one owner by `person_names.owners_of` (its `character_id` link, else the name and nickname match).
- Entries of any other category, and person entries with no owner or several owners, keep today's check.

`qc_env` stores that owner's id as `GlossaryTerm.holder` (None otherwise). It also stores on `QcEnv`:
- `holders`: the ids of the characters that hold a term (the keys they are matched by stay inside `person_names`);
- `groups`: each group speaker's id mapped to the holder ids it includes.

`qc_env` computes the group set once, instead of once per term inside `owners_of`: `is_group` rebuilds every other character's keys on each call, so per term it is quadratic in the number of characters.

**The rule.** When the glossary check would raise a warning for a term with a holder, it raises none if all of these hold:
1. **Speech.** `line.line_type == "dialogue"` and the visible source does not start with `（` or `(`. A thought line is narration in English: #407 「（おにいさんの匂い…）」 is correctly "his smell".
2. **Someone else speaking.** The line has a `character_id`, and it is neither the holder nor a group speaker that includes the holder. A dialogue line whose tag never resolved keeps the warning.
3. **The holder is in the conversation.** Among the lines of the same file within `ADDRESS_WINDOW = 6` positions before or after, at least one is spoken by the holder or by a group speaker that includes the holder. The importer parks orphans at ordinal −id (`importer.py`), which a live line near the start of a file could otherwise reach, so the window's low end is clamped to ordinal 0.
4. **Second person in the English.** The visible translation contains `you`, `your`, `yours`, `yourself` or `yourselves` as a whole word, case-insensitive. `you're` counts, because the apostrophe ends the word.

A group speaker includes the holder when `person_names.is_group` holds for it and one of its `・` parts is a key of the holder. A line with no `character_id` counts as nobody.

The rule clears only the glossary warning for that term. Other terms on the line, and every other QC rule, are unchanged. It writes no issue and no note: a cleared line reads as clean, like a line that wrote "Onii-san".

**Where the line's surroundings come from.**
- `run_qc` stays a pure function. It gets one new keyword, `address: Address | None = None`, where `Address` is a frozen dataclass in a new `app/qc/address.py`:

  ```python
  @dataclass(frozen=True)
  class Address:
      speaker: frozenset[int]   # the line's speaker, expanded to a group's members
      present: frozenset[int]   # every speaker within ADDRESS_WINDOW, expanded the same way
  ```

  With `address=None` the rule is off and `run_qc` behaves as today.
- `app/qc/address.py` provides:
  - `address_of(db, line, env) -> Address | None`: one query on `(file_id, ordinal)` (the unique index) for the window. It returns None at once when no term in `env` has a holder, so projects with no linked address term pay nothing.
  - `addresses_of(db, lines, env) -> dict[int, Address]`: the same for many lines, one query per file, for Re-check and its preview.
  - `line_issues(db, line, text, config, env) -> list[Issue]`: `run_qc` on `text` with the line's `qc_ignored`, `line_type`, `font_size` and `address_of(db, line, env)`.

**Callers.** Every place that runs QC on a line gets the address:
- `apply_qc` computes it when it was not given one. That covers:
  - every save path that goes through `apply_qc`;
  - the `api/qc.py` routes that pass their own env: Fix dialogue quotes (a loop over all lines), Fix punctuation and Dismiss.
- The four direct `run_qc` calls become `line_issues`: `autofix.py` (both), the `fluency.py` candidate check and `escalate_apply.py`. A future caller then cannot forget the address.
- `recheck.py` (`preview` and the Re-check itself) uses `addresses_of`.

Prompt Studio, the assistant tools and the Scripts preview (`lines.py` `_preview`, which only wraps) run no QC.

**Re-check triggers.** A line's result now depends on the glossary link and on its neighbours' speakers. Each of these re-checks the lines of every `person` term, held or not (`recheck_terms`), because a term can gain or lose its holder when another character is added, renamed or deleted:
- **Glossary PATCH.** `api/glossary.py` skips the re-check on a change to `character_id` alone ("the link alone changes no English"). On a `person` row it no longer skips it.
- **New character from a row.** `create_entry_character` re-checks the row's term.
- **Character delete** (`api/characters.py`): after it unlinks rows and re-resolves speakers, it re-checks.
- **Speaker re-resolution.** After every `resolve_speakers` call (`characters.py`, `vndb_import.py`, `translation/speakers.py`, `proposals.py`, `family_names.py`, `api/projects.py`), when the project has a `person` row. Accept all batches its new characters and re-checks once at its end.

Without these, a line cleared while a link or speaker was wrong would stay accepted after the fix, and that is the unsafe direction.

### Owner setup (no code)

On `one-night-after`:
- **おにいさん and 正臣.** Category `person` (the entry editor's category select), then Belongs to 主人公（名） on the Characters tab.
- **姉貴.** Category `person`, Belongs to アズ, and add the form `sister` (it is flexible already).
- **Others.** The same for any other address term whose owner is not found by name. 月ねえ is owned by 月子 through `nickname_owners`, so it needs no link, as long as it is already a `person` row.

With the Re-check triggers above, each link change re-checks its term. A full Re-check QC is still needed once after deploy, for the hyphen fix.

The cleared drafted lines are accepted by the next pipeline run over their files (`accept_clean`). That run accepts only lines with clean QC and no flags, and reviewed or polished when those options are set. A line Escalate flagged stays in Triage.

## Not changed

- **Prompts.** Draft is not told that "you" is fine; it already writes it.
- **The Fluency guard.** It protects an entry's English where the old text has it, so a Fluency rewrite of "Onii-san" to "you" is still refused.
- **`qc_ignored` and per-line Dismiss.**
- **Narration, thought lines, and lines with no resolved speaker:** an address term there keeps today's check.

## Limits

- **Condition 4 looks for a "you" anywhere in the line**, not for the term rendered as "you". A line whose "you" is someone else's, and whose term was dropped or mistranslated, is cleared while the holder is nearby. In the measured set this only happened where the term was also rendered right (#5653 "Sorry, Nana-chan. I dragged you into my sister's mess."). Tying the pronoun to the term would need word alignment; not built.
- **Being nearby is not being addressed.** A line is cleared when the speaker talks about the holder to a third person, the holder is present, and the English wrongly uses "you". None was found in the 80 lines read.
- **The window is a guess.** 6 lines each side was measured on one game. A long stretch with no line from the holder (more than 6 lines) keeps its warnings, which is the safe side.
- **The player-named protagonist.** Where the protagonist's tag is a placeholder (主人公（名）), the default name (正臣) is not found by name and needs a manual link.
- **Rename preview.** Once 正臣 is a `person` row linked to the protagonist, renaming the protagonist may offer to change 正臣's English.
- **Hyphen fix one way only** (see change 1).

These go in `docs/known-limits.md` under a new section "Address terms as 'you'".

## Tests

Backend, written first:
- **`glossary_matching`:**
  - "Onee-san" with `hyphen_optional=True` matches "Tsukiko-oneesan" and "oneesan", and not "oneessan", "oneedsan" or "onee" alone;
  - with the default, "oneesan" does not match;
  - a target without a hyphen is unchanged;
  - the term audit's grouping is unchanged.
- **`qc/rules`:**
  - for a held term, each of the four conditions failing alone leaves the warning, and all four holding clears it;
  - a dialogue line with no `character_id` keeps the warning;
  - `address=None` keeps today's behaviour, and a term with no holder is never cleared;
  - other terms on the line still warn, and a thought line `（…）` keeps the warning;
  - `your` and `you're` count; `young` and `youth` do not.
- **`qc/address`:**
  - the window stops at the file's edge and at 6 positions;
  - a group speaker expands to the holders it includes;
  - `address_of` returns None when no term has a holder;
  - `addresses_of` agrees with `address_of` line by line.
- **`qc_env`:** the holder is set for a linked person row and for a nickname owner, and is None for an `other` row and for a row two characters own.
- **Callers:** for `line_issues` through Auto-fix's two checks, the Fluency candidate check and Escalate apply; for `apply_qc` through a line PATCH and Dismiss; and for Re-check preview and Re-check, a held "you" line comes out clean.
- **Re-check triggers:**
  - linking or unlinking a person row re-checks its term's lines;
  - deleting the holder character returns a cleared accepted line to `drafted` with the warning;
  - a speaker re-resolution that removes the holder from the window does the same.

## Field check (owner's Windows box, after deploy)

1. On `one-night-after`, note Triage's Glossary count, then do the owner setup above.
2. Re-check QC preview: 0 accepted lines sent back. Then Re-check, which clears the stored hyphen warnings (the hyphen fix has no trigger of its own).
3. Triage's Glossary count drops by about the measured share (on the 2026-12-18 copy, 412 of 652 warning lines). 月ねえ lines drop too. Lines Escalate flagged stay.
4. Before rollout to other projects, with the owner's OK: a blind Codex meaning check (two `gpt-6-luna` assessors plus an adjudicator, whole scene) on 40 cleared lines, half of them with a third speaker in the window. Any confirmed material error stops the rollout.
5. A pipeline run over a few files accepts the cleared drafted lines that carry no flag.
