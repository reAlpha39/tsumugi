# Reference: one person under two names

Status: built 2026-12-11 on `feat/same-person-names` (owner: "merge it and build the feature"); see "Amended while building" at the end.

## Why

Play-testing dc5fl (2026-12-11) found eight accepted lines where Mizuha talks about herself, or is talked to, as "she" or "her" (#17818, #17819, #19387, #19514, #19515, #19523, #19527, #19528). 由岐子 (Yukiko) is Mizuha's real name. The script says so outright (#17585 「由岐子って瑞花の本名なんですか？」, #19617 「瑞花ではない、由岐子様だ」), but Reference holds 瑞花 (id 6) and 由岐子 (id 22) as two characters with nothing linking them. 由岐子 appears in 177 lines across 25 `5fd_mzh*` scenes.

The prompts already carry what is needed once it exists: `names.characters_block` lists every speaker and every character the chunk mentions, with its notes. A note "由岐子 is 瑞花's real name" on both records would reach Draft and every later stage. The gap is that the Reference scan never writes a note: a character proposal carries only a name and a speaking style (`prepare._character_proposal`).

Separate records are right here and stay: the 77 lines spoken under the 由岐子 tag must keep "Yukiko" in the name box, so the fix is a link in the notes, not a merge into aliases.

## Goals

- A Reference run proposes, from evidence in the script, that two characters are one person, with a one-sentence note for each.
- Accepting writes the note onto both characters, so every later prompt carries it.
- Settled like other character proposals: the Judge when its slot is set, otherwise the owner on the Characters tab.

## Non-goals

- No merge of two characters into one, and no change to speaker tags, `speaker_en` or the name box.
- No automatic redraft of lines translated before the note existed. The owner re-runs the scenes (the accepted proposal names how many lines mention the other name, so the owner knows the size).
- No detection from address alone (someone present called by the other name with no statement of identity). It needs scene-level reasoning and gives false links; the 本名-style statements cover the cases seen.

## Approaches

- **A. A dedicated identity step with code-picked evidence (picked).** Code finds pairs of character names that occur together, within a few lines, near an identity marker. One model call per batch of pairs decides same person or not and writes the notes.
- B. Ask the existing character-style batch for "other names". Its samples are the speaker's own ten lines, which rarely hold the statement of identity, so it would miss most cases.
- C. Leave it to the owner to type notes on Characters. Already possible, but it needs the owner to find the problem first, which is what play-testing did here.

## Design

**Candidates (code, no model call).** For each pair of characters (both with at least `MIN_SPEAKER_LINES` lines or mentions), collect evidence lines: a line, or a window of ±3 lines in the same file, where keys of both characters occur and one line in it holds an identity marker. Markers: 本名, 偽名, 正体, 名前, 名乗, 呼び名, 同一人物, and a quoted correction of the form 「Aではない、B」. Keys are `character_keys` (name, parts, aliases); a key under `MIN_MENTION_KEY` characters does not count. Pairs are ranked by evidence count; at most 20 pairs per run, up to 5 evidence windows each. A pair with an open, accepted or rejected identity proposal is never asked again.

**Model call.** One request per batch of up to 5 pairs, on the Reference runner (fallback as for the other Reference calls). For each pair it answers `same` (true or false), `note_a` and `note_b` (one sentence each, at most 200 characters, naming the other name and which is the real name, the alias or the title), and `note` (why). The prompt shows each pair's names, their English names and the evidence windows with speakers. A false answer is recorded as declined and not shown.

**Proposal.** Kind `identity`, keyed by the two character ids in order (`<low>-<high>`), payload: both ids, their names, `note_a`, `note_b`, the evidence line ids, and `mention_lines`: how many lines mention the other name. Listed in the Characters tab's Waiting list with both names, the two notes (editable before accept) and the evidence lines linked to Scripts.

**Judge.** When the Judge slot is set, the Reference run's judge phase settles open identity proposals: accept, edit the notes, or flag. A code gate flags any proposal whose evidence holds no marker line (the model cannot accept a link the code did not find evidence for). Accepted by the judge is not an owner edit.

**Accept.** Appends each note to its character's `notes` as its own sentence (never replacing text already there) and records the proposal as accepted. Refused (409, nothing written) when either character is gone, or either note would push `notes` past `NOTES_CUT`. Roll back removes exactly the appended sentence when it is still there unchanged, and is refused otherwise. Not part of Accept all, as with person and family-name proposals.

**Counts.** `job.summary["identity"]`: `pairs`, `asked`, `proposed`, `declined`, `failed`; the Characters tab's waiting count includes open identity proposals.

## Also in this part: place-name compounds in the glossary scan

The same play-test found カガミ, ミズ and サクラの国 rendered "Land of" and "land of" in different lines, 二つの国 as "two nations", and no glossary entry for ミズ. The glossary scan prompt gains one sentence asking for recurring world and place names in their full form (`カガミの国`, not only `カガミ`), and for a recurring generic word such as 国 when the setting uses it as a name ("land", not "nation"). No code change beyond the prompt text.

## Tests

- Candidate finder: a 本名 line with both names gives a pair; the same names with no marker give none; a one-character key does not count; a pair already proposed in any status is skipped.
- Reply parsing: `same: false` is declined; a note over 200 characters is cut; a missing pair id fails only that pair.
- Accept appends to both notes and leaves existing text; refused on a gone character and on the length cap; Roll back removes only its own sentence.
- Judge gate flags a proposal with no marker line.
- The characters block of a chunk where 瑞花 speaks and 由岐子 is mentioned carries both notes (pinned on a fixture modelled on #17816–#17819).

## Field check

On a copy of dc5fl: a Reference run proposes 瑞花 = 由岐子 with #17585 and #19617 as evidence and no other pair of the main cast; Accept puts a note on both; Prompt Studio's Draft render of #17818 shows both notes; a re-run of `5fd_mzh19610123d` gives "Tokiko strips me…" and "You were away…". The Characters tab fits in Light and Dark at 896 and 1440 px and on a phone.

## Amended while building (2026-12-11)

Measured on a copy of dc5fl before any model call (`find_identity_pairs` over 29,382 lines):

- **Markers.** With ではない/じゃない as general markers the finder gave 20 pairs of ordinary conversation and left 瑞花 = 由岐子 out. Now the strong markers (本名, 偽名, 正体, 同一人物, 名乗, 呼び名, 旧姓) take names from ±3 lines, and a correction (ではない, ではなく, じゃなくて) counts only when both names are in that same line; 名前 and sentence-final じゃない are not markers. Result: 17 pairs, 4 calls, with 白河 灯莉 / あいか (あいか posed as 灯莉, #3166, #3715) and 桜来 瑞花 / 由岐子 ranked first; the model answers "different" for the rest.
- **No line-count minimum per character.** The marker is the filter; a pair whose notes already name each other is skipped too.
- **No Judge phase in this part.** Identity proposals wait for the owner on the Characters tab (a few per game). The code gate is the finder itself: no marker line, no pair.
- **No `mention_lines`.** The detail shows the evidence lines (`sample_line_ids`, the marker lines) instead.
- **Counts.** `job.summary["identity"]` is `{"pairs": n}`; the asked pairs are logged by name, and `proposed`/`declined` count with the other batches.
- **Place names.** The glossary scan's candidates are found by code, so the prompt cannot add カガミの国 as a term; the sentence asks for the full English in the entry's `entry_note` ("Land of Kagami" for カガミの国). 国 as "land" against "nation" is left to that note.
- **Row id** `i<proposal id>`, pill "Same person", subline the evidence line count.
- **From the branch review.** Accept and Roll back check that each id still holds the proposed name (SQLite reuses an id after a delete). The identity step counts its own failures: a bad reply is logged and can end the run as `done_with_errors`, never `failed`, and the judge phases still run. Roll back keeps the owner's line breaks.
- **Known limits.** An accepted identity proposal leaves the Characters list, so Roll back is reachable only through the API (`POST /proposals/{id}/rollback`); in the UI, edit the two characters' notes. The run line's batch count grows when the identity step starts.
