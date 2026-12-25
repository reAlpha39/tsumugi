# Tsumugi against an official English release (DOINAKA): results

Date: 2026-11-27. Protocol: `docs/2026-11-27-doinaka-official-benchmark-protocol.md` (frozen; sha256 and every later file in `.superpowers/doinaka-bench/FROZEN.txt`). Descriptive, not a ship gate.

**Possibly contaminated (the protocol's pre-set flag, stated first).** 67 of the 900 sampled lines (7.4%) are near-identical to the official English (difflib ratio ≥ 0.9), above the 5% flag; DRACU-RIOT! had 4.9%.
- Most are short: 41 of the 67 have one or two words, and 47 match exactly after normalization ("Thank you very much.", "The sound of water?").
- Six have eight words or more, two of them almost word for word (#619, #724).
- **No pipeline leak:** distinctive official strings (#614's "spinning up the washing machine", #724's "Hey now. That might", #2339's "sincere desire of my own heart") appear nowhere in the after-run database (all 17 tables), and no Japanese source line holds English.
- So the excess is either model familiarity with the public Steam script or convergent wording; the data cannot separate the two.

**Reading.**
- **Meaning:** Tsumugi is far more faithful. Both assessors named 4 Tsumugi lines and 48 official lines.
- **English, the owner's read:** official 3, Tsumugi 2 on the five chunks. By the pre-set rule that is "official modestly better; the owner decides", not "gap replicates" (which needed 4 of 5).
  - **The owner's decision (2026-11-27): "it quite the same".** On this game the two versions read about the same to the owner, so the DRACU-RIOT! readability gap did not replicate here. Tsumugi's English holds level while its meaning is far more faithful.
  - The read was not blind: the owner remembers all of the official text, and Claude's hand-off named some surface tells (see Deviations).
  - The owner's own summary: the official wording "flows better and the choices of words is much better", as on DRACU-RIOT!.
- **English, Codex (second opinion):** Tsumugi 15, official 11, 4 ties (mean +0.23, sign test p = 0.56). Codex named Tsumugi as the machine translation in all 30 chunks, so it was not blind to the arms either.

## What ran

- **Tsumugi arm:** run by Claude on the live `doinaka` project at the owner's request ("do it for me"), the normal way, with no change of code or templates.
- **Settings:** box 54 × 3; Draft `gemini-3.8-flash-medium`; Review, Fluency and Auto-fix `vertex-gemini-3.8-flash`; Escalate and Judge `gemini-4-hydrogen-medium`; Reference `gemini-4-argon-medium`; Fallback `vertex-deepseek-4.1-flash`; quota action fallback, 60 min.
- **Scan, job 2:**
  - 196 glossary candidates: 15 proposed, the judge accepted 6 and flagged 4.
  - 16 speakers auto-named (せんせい = Doctor, あすみ = Asumi, お兄ちゃん = Brother).
  - Style guide written from the base guide (6,759 characters).
  - The style judge accepted 1 and flagged 3 speaking styles.
  - **The 7 flags stayed pending, for the owner,** as on dracuriot: the glossary flags are the reading of 阿姉 (Ane-sensei, Ane or Anee-chan; the script gives 阿姉（あね）先生 once) and "Dad".
- **Pipeline, job 3, all 35 files:** 07:31 to 09:14 UTC.
  - Review kept 3,467, rewrote 43 and flagged 1.
  - Fluency rewrote 362 of 3,510.
  - Auto-fix fixed 20 of 44.
  - Re-review restored 65 of 377 and flagged 6.
  - Escalate rewrote 2 of 32.
  - **Result:** 3,487 accepted, 24 in Triage, 0 untranslated.
  - **Sampled lines:** 3 sit in Triage as `drafted` (#1320, #1797, #3250). They are compared as they are, per the protocol.
- **Snapshot:** SQLite backup API on Windows, scp, temp copy deleted. `db/after/project.db` sha256 `eb8519a1…`. Job records in `.superpowers/doinaka-bench/run/`.

## Making the two versions look alike: giveaway check

After the packets were built and before any read, the check found three marks only one version showed. They were normalized outcome-blind in `build.py` (both versions, one rule each), as the protocol allows:
- **Dashes:** the official text has no dash in all 3,501 lines; Tsumugi had 9 in the sample.
  - Its cut-off mark is a line-final hyphen ("Sorr-", 21 lines), so a line-final dash became `-`.
  - Its mid-line pause is "... " (206 lines), so any other dash became "... ".
- **Inner quotes:** inner double quotes appeared only on the official side (the game mixes 48 single and 12 double), so `"` became `'` after the wrapping pair is removed.
- **Apostrophes:** a curly apostrophe `’` appeared on the official side only; it became `'`.

**Known tells left as wording, not typography:**
- `-sensei`: Tsumugi 7, official 2.
- `-kun`: Tsumugi 1, official 0.
- Tsumugi's "Doctor" against the official's "Sensei" in the text.
- "Anee-chan" against "Ane-chan".
- **Narration tense, found after scoring.**
  - The official narration is past tense ("I said that to Asumi, who was holding the remote control"). Tsumugi's is present tense ("I call out to Asumi as she holds the remote control"), as the base style guide requires: "Narrate in first person, present tense…".
  - Of 348 sampled narration lines, 209 official lines and 58 Tsumugi lines carry past-tense markers. The official version has more past tense in all 30 chunks.
  - This marks the arms in every chunk and cannot be normalized.

The near-identical count was 67 before and after.

## Gate 1: meaning (source visible)

Two Codex assessors, run by the owner. Each took three fresh sessions of 10 chunks, with the X/Y labels from a separate seeded seal.

| | Tsumugi | Official |
|---|---|---|
| Named by both assessors (counted) | **4** | **48** |
| Named by one assessor only | 0 | 10 |

**Tsumugi is not worse on meaning** (pre-set rule: Tsumugi ≤ official + 3), by a wide margin.
- **Official's 48 by class:** meaning changed 19, certainty or hedge changed 10, wrong tense, timing, scope or negation 7, omission 7, wrong referent 4, addition 1.
- **Examples:**
  - #610 "cleaning Nii-sama's laundry" (she dreams of hanging it out).
  - #711, "start looking to replace it" (the doctor said: if anything else happens).
  - #714, "I had mumbled" (he only thought it).
  - #3479, "brother-in-law" (he claims to be a blood half-brother).
- **Tsumugi's 4:**
  - **#679:** "seeing as he was in the hospital" (it was Asumi who was in hospital).
  - **#1613:** "the teacher" for 先生, who is the doctor. There is no glossary entry for 先生, though the speaker tag せんせい is named Doctor.
  - **#3469:** "near a hospital" (the mother means in a hospital).
  - **#3479:** "stepbrother" for 義兄, where the man claims a shared father. The official is wrong on the same line.
- **The assessors barely differ:** 52 of each one's 57 errors are shared, often in near-identical wording. So the both-named filter did little here (see Limits).

## Gate 2: English quality (source hidden)

### The owner's read (blind positions 1–5)

| Blind position | Chunk | Owner's pick | Note |
|---|---|---|---|
| 1 | 19 | **Tsumugi** | Quotes Tsumugi's #1587 as better: "I call out to Asumi as she holds the remote control." |
| 2 | 23 | **Tsumugi** | Quotes Tsumugi's #2047; notes a stray "?", which is in the official version of the same line ("...in the mirror?", in its own text). |
| 3 | 28 | Official | Quotes the official's #3147: "Your generation should know EXACTLY what I'm talking about." |
| 4 | 8 | Official | Quotes the official's #711. Both Gate 1 assessors named this line as a meaning error. |
| 5 | 15 | Official | "but i still prefer Anee-chan-sensei in B": Tsumugi's #1320, one of the three sampled lines left `drafted`. |

**Official 3, Tsumugi 2, no "same".** Official share of decisive picks is 60%. The pre-set rule therefore reads **"official modestly better; recorded, the owner decides"**: not "gap replicates" (at least 4 of 5) and not "competitive" (under 60%).
- **Recognised:** the owner gave no per-chunk field but wrote "i remember all the official translation". So every pick is recorded as recognised, and the protocol's reading without recognised picks has no chunks.
- **Not blind to the tells:** Claude's hand-off message before the read said which side writes "Doctor" or "Sensei" and "Anee-chan" or "Ane-chan" (Deviation 4). The chunk 5 note touches exactly that tell.
- **Against DRACU-RIOT!:** the owner preferred the official English 4–1 there; here 3–2 with full familiarity.

### Codex, all 30 chunks (second opinion, descriptive)

**Tsumugi 15, official 11, ties 4.** Mean +0.23 for Tsumugi; sign test p = 0.56. On positions 1–5 the mean was +0.20, and on positions 6–30 +0.24.
- **Codex named Tsumugi as the machine translation in 30 of 30 chunks.** On DRACU-RIOT! it was the one judge that could not tell, and scored 13–9 with 8 ties (mean +0.13).
- **Where Codex faulted the official:**
  - grammatical slips (positions 2, 18, 27, 28);
  - missing words (6);
  - broken sentences or phrasing (13, 20);
  - errors (9);
  - "lifecycle", "use it up fully" (4);
  - ornate descriptions (16).
- **Where it faulted Tsumugi:**
  - stiff or over-explaining lines (3, 8, 23);
  - less lively banter (14, 15, 19, 29);
  - "That way of calling me" (5);
  - "We're allowed to love you?" (10);
  - "parting forever" (12);
  - a repeated "Understood" (30).
- **Agreement with the owner:** 3 of 5 positions. It agreed on positions 2, 3 and 5. It called position 1 even where the owner picked Tsumugi, and preferred Tsumugi on position 4 where the owner picked the official.

**Owner's decision, as the rule leaves it to them:** "it quite the same". The two versions read about the same on this game. No product change follows from this benchmark.

## Recorded, descriptive (no gate)

| Per version, 900 sampled lines | Tsumugi | Official |
|---|---|---|
| Words per line (after normalization) | 9.92 | 10.20 |
| Narration lines starting "That" | 7 | 8 |
| "first" | 13 | 16 |
| Honorific suffixes (-chan, -san, -sama, -kun, -sensei) | 70 | 61 |

The official English averages 10.45 words per line across all 3,501 aligned lines. Unlike on DRACU-RIOT!, Tsumugi is not the wordier version here, and the "That…" and "first" habits do not stand out.

## Deviations

1. **Files added after the protocol hash:** the Gate 1 X/Y seal (`SEAL-gate1-do-not-share.json`) and the three prompt files were written after the protocol was hashed. They were hashed in `FROZEN.txt` before any output existed; the protocol doc is unchanged.
2. **Who ran the arm:** Claude ran the Tsumugi arm at the owner's request, where the protocol says "the owner". Settings, runners and steps were the protocol's; the 7 Reference flags were left pending.
3. **Normalization after the run:** `build.py` gained the dash, inner-quote and apostrophe rules after the run and before any read, under the protocol's giveaway rule. New sha256 values are in the FROZEN addendum.
4. **Tells named before the read:** Claude's hand-off message named surface tells by arm before the owner's read (Doctor/Sensei, Anee-chan/Ane-chan, and the `-kun` and `-sensei` counts).
5. **No per-chunk "recognised" field:** the owner gave none. All five picks are recorded as recognised, from the owner's statement.
6. **Unlabelled Gate 1 set:** the first set of Gate 1 answers came unlabelled and was recorded as assessor 1.
7. **How the Codex sessions were set up:** each session ran in its own folder holding only its prompt and packet. The prompt was prefixed with "Read only this file, and no other file: <path>"; the brief's text was unchanged.

## Limits

- **Coverage:** one game, and only the all-ages Steam cut of its base scenario (about 16% of the full text). One pipeline run.
- **The owner's read is not blind,** for two reasons:
  - The owner remembers the official text.
  - The tells were named before the read.
- **Codex's style read is not blind either:** it identified the machine translation in every chunk. The narration tense tell (present against past, in all 30 chunks) is a plausible route for that, and for part of what the owner recognised.
- **Same blind order as DRACU-RIOT!:** the order of all 30 positions repeats DRACU-RIOT!'s blind file (positions 1–5 are chunks 19, 23, 28, 8 and 15 in both). The cause is not checked; a shared seed is likely.
  - The A/B map differs: 13 of 30 positions agree, about chance, and 2 of the owner's 5. So the key could not be predicted from the opened DRACU-RIOT! one.
  - Use a fresh seed next time.
- **The two Gate 1 assessors are close to one judge:** they share 52 of 57 errors, often in near-identical wording. Codex may be close to deterministic, or the sessions may not have been fully separate. The 4-against-48 gap is large enough that this does not change the meaning reading.
- **The official English is a loose adaptation.** Several official "errors" may be deliberate localization; the brief excused only adaptations that keep what the reader understands.
- **Contamination:** flagged at 7.4% (see the top).

## Product notes (not fixed here)

- **#1613 "the teacher":** 先生, meaning the doctor, has no glossary entry, although the speaker tag せんせい is named Doctor. Whether a Reference entry would have caught it is unchecked. The pending flags were about 阿姉's reading and "Dad", not 先生.
- **Present-tense narration:** the base style guide's present-tense rule is a readability variable none of the DRACU-RIOT! follow-ups tested. DOINAKA's official narration is past tense; DRACU-RIOT!'s was not checked. It is a lead for a future test, not a shown cause of the owner's preference.
- **Playable text not extracted:** Extract with bundled tools reads the `steam_` scenes in `data.xp3`, not the `bsis_` full-game scenes in `upgrade.xp3`, which the game likely plays (protocol, "Product limit").

## Cost

- **Pipeline:** 6.50M tokens in and 2.15M out over 503 calls (Draft 138, Review 176, Fluency 140, Auto-fix 17, Escalate 32), 1 h 43 min.
- **Scan:** 0.73M in and 0.02M out.
- **Billing:** the agy runners are on subscription, and the Vertex runner reported no cost.
