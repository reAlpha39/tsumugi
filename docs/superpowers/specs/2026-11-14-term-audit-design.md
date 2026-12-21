# Term audit and derived-form glossary QC: design (2026-11-14)

Two parts, built and merged in this order: **Part 1, derived forms in glossary QC** (small, no model call), then **Part 2, the term audit** (a Reference job that reads the translated lines, finds names rendered more than one way and turns them into glossary entries).

## Why

Evidence from `dc5fl` and `dc5`, 2026-11-13 and 14:

- `dc5fl` has 39 glossary entries for 29,382 lines. Its Scan ran before any line was drafted, so it saw only Japanese, and `find_candidates` (`app/translation/candidates.py`) keeps only terms in at least `MIN_LINES` = 5 lines, capped at `CAP` = 200. A name in two to four lines is never proposed.
- 羽休山 sat in 4 lines: three said "Haneyasumi", Escalate's rewrite of #27193 said "Hayasume". Nothing caught it; a meaning assessor did by chance. Fixed by hand with glossary entry 39 (羽休 = Haneyasumi).
- Glossary QC raises warnings a person has to dismiss. Re-check QC on `dc5fl` sent back 3 lines, all false ("presidential", "Mikagamisaurus"); its preview on `dc5` would send back 56 accepted lines, mostly false ("hijacked", "reversible", 体育 rendered as PE where the entry says "sports festival"). `target_mentioned` (`app/glossary_matching.py`) accepts only regular plurals (Part A of the overflow/glossary spec, 2026-11-12).
- So adding entries is costly today: each new entry can send back correct lines. Part 1 lowers that cost before Part 2 adds entries in bulk.

The owner's rule holds: the owner handles exceptions only. The audit adds what is clear without asking and shows the owner only what is not.

## Part 1: derived forms in glossary QC

**Scope.** `target_mentioned` has one caller, the QC glossary rule (`app/qc/rules.py`). `candidates.form_evidence` and the Judge's edit gate (`prepare_judge.py`) use `candidates._word_pattern`, a separate exact-word match; Part 1 leaves them as they are.

**Change.** `target_mentioned` accepts, for each letter run of the English target with at least `MIN_DERIVED_LETTERS` = 4 letters, the word followed by one suffix from a fixed list, in addition to today's plural forms:

- `ed`, `d` (after a final `e`), `ing`, `er`, `ers`, `al`, `ial`, `able`, `ible`, `ly`;
- a final silent `e` may drop before a suffix that starts with a vowel (`reverse` → `reversing`, `reversible`);
- a final single consonant after a single vowel may double before `ed`, `ing`, `er` (`stop` → `stopped`).

Words shorter than 4 letters keep today's rule. The match stays case-insensitive and whole-word (no letter may follow the suffix).

**Coordinated phrases** (owner ruling 2026-11-14, after the term audit re-check): a target of two or more words also counts when its last word follows its earlier words across a coordination: the earlier words, then "and" or "or" and at most two other words, then the last word (with its plural or derived form): "culture and sports festivals" and "a sports or culture festival" render "sports festival". Only "and"/"or" between, nothing else.

**Not in Part 1:**
- A term inside an arbitrary English compound ("Mikagamisaurus"). Rare; the owner dismisses it.
- A different word for a different sense (体育 as "PE" against "sports festival"). That is glossary content: the entry should be flexible with both forms. The audit (Part 2) and the existing flexible entries handle it.
- Automatic compound exclusions. Not needed: `source_mentioned` already ignores a short term inside a longer glossary entry (当主 inside 常坂家の当主 stops warning once the compound is an entry), so the fix for a compound is an entry for it, which Part 2 proposes.

**Check before merge.** On SQLite copies of `dc5` and `dc5fl` (the scheduled-task method is not needed: no runner call), run the Re-check QC preview with the old and the new matcher. Report how many lines each would send back and list every line the new matcher clears. Read each cleared line: it passes only if every cleared line really renders the term (a derived form of the entry's English). Any cleared line that does not is a defect to fix before merge.

## Part 2: the term audit

### What it is

A job started from Reference ("Audit terms"), alongside Rescan, over the project's translated lines. It finds Japanese terms that have no glossary entry, reads how each is rendered in the English, and turns them into glossary proposals of a new kind, `audit`. It never edits a line: an accepted proposal becomes a glossary entry, the existing `recheck_terms` sends back accepted lines that do not use it, and the next pipeline run's Auto-fix and re-review repair them with History notes. Lines a person reviewed, approved or edited are never sent back (`recheck_lines` only demotes `accepted` lines); they show the warning.

### Proposal kind (builder's call, settled in review)

Audit proposals are a new `Proposal.kind`, `audit`, not `glossary`: the Rescan's judge phase and Reference's "Accept all" take `glossary` proposals, and must not settle or sweep up audit items waiting for the owner. Every place that branches on `kind == "glossary"` (`proposals.py` accept, rollback and accept all; the recheck triggers in `api/setup.py`; the frontend proposal detail) gets an `audit` branch where it applies (accept, rollback and recheck do; accept all does not). One live proposal per term: the audit skips a term that has a pending or accepted `glossary` proposal (a declined Scan proposal may be asked again, because the translations are new evidence), and the Scan's skip set includes every `audit` key.

### Step 1: candidates (code, no model)

Over translated, non-orphaned lines, reuse `find_candidates` with audit settings:
- katakana runs (as today) in at least `AUDIT_MIN_LINES` = 2 lines;
- kanji runs in at least 2 lines only when they end in a name suffix from a fixed list (山 島 家 部 会 学園 学院 高校 神社 寺 町 村 駅 店 屋 湖 川 橋 院 堂 館 荘 亭 号 団 組 祭); other kanji runs keep `MIN_LINES` = 5;
- skip terms that are a glossary entry's source, contain one or sit inside one (羽休山 is skipped while 羽休 is an entry: an entry for the longer term would silence the shorter one's check inside it), or sit inside an entry's `source_exclusions`; character keys (as today); and keys of `audit` proposals the owner has accepted or rejected;
- no count cap; the plan measures the candidate count on a `dc5fl` copy first and sets `AUDIT_CAP` from it if the count would make the run unreasonable (more than about 300 model calls).

### Step 2: renderings (model)

Batches of terms per call (the builder picks the batch size from the prompt budget). Per term, send the term and up to `AUDIT_SAMPLES` = 12 of its lines (all of them when fewer), each with its masked Japanese and current English **in full** (no `SAMPLE_CUT`), plus the line before and the line after it in the same file (Japanese and English, also in full), marked as context. Today's Scan sends each sample alone and cut to 70 characters, which hides a term's sense and longer lines' ends; the audit does not reuse `pick_samples`' cut, and the Scan stays as it is. Ask per term:
- `is_term`: is it a name or a setting term that needs one fixed English rendering (not a common word);
- `renderings`: for each line id, the exact English substring that renders the term, or empty if the line leaves it out;
- `english`: the rendering it would make the entry;
- `category` (location, item, concept, other) and a one-sentence `note`.

Runner: the project's Reference runner with its fallback, like the Scan (`prepare_runner_for`). Each call is logged like the Scan's.

### Step 3: grouping and the decision (code)

- A rendering counts only if it is found, case-insensitively, in that line's English.
- Renderings are grouped by `target_mentioned` equivalence (case, plurals and, after Part 1, derived forms).
- **Each line belongs to one group** (owner ruling 2026-11-14, after the measured check): the group whose spelling it holds that is longest, so a shorter rendering inside a longer one ("sports" in "sports festival") covers only the lines that hold it alone. Group sizes are then exclusive, and "consistent" means a single group.
- **Possessives and articles** (owner ruling 2026-11-14, after the re-check): a trailing possessive `'s` (or `'`) does not count as a word when renderings are grouped, so "Kougen-san's" joins "Kougen-san"; the entry's English drops a leading article ("the", "a", "an"), so 本島 becomes "mainland", not "the mainland".
- **The decision uses every line of the term, not only the sample.** The model's renderings give the groups; code then checks each of the term's lines against each group's spellings with `target_mentioned`. A line matching no group is "not found" (the line leaves the term out or renders it some way the sample did not show).
- **A term with any not-found line is never accepted automatically** (owner ruling 2026-11-14, after the measured check, replacing the earlier "at most a third" call): a not-found line is often a name or address form rendered as a pronoun or "you", which is right, and an entry would send it back. Such a proposal waits for the owner, and its card lists the lines that leave the term out. The Judge is not asked about it. The audit does not write `qc_ignored`.
- `is_term` false: the proposal is stored as declined with the model's note (shown collapsed, reversible like today's declined Scan proposals).
- **Consistent** (one group across every found line, and at least 2 found lines): accepted automatically as a fixed entry with that English, when no line leaves the term out. Nothing is sent back.
- **Clear majority** (the top group has at least two thirds of the found lines and at least twice the next group): with the Judge On, the Judge settles it (accept the majority, edit, or flag); with the Judge Off, it is accepted with the majority form. Accepting sends the minority lines back (a term with a not-found line never gets here).
- **The Judge on an audit proposal** (builder's call, settled in review) sees every group with its spelling and count and a few lines of each, not the Scan's `form_lines`/`term_lines`. Its request is its own (the Scan's `judge_scan_request` stays as it is); `settle`'s gates still apply. An edit may pick any group's spelling (a group is backed by construction) or make the entry flexible, in which case every group becomes a listed form, up to `FORM_CAP`, so nothing but not-found lines is sent back.
- **No majority**: pending for the owner.
- The model's `english` is only a suggestion; the entry takes the chosen group's most frequent exact spelling.

Every proposal stores its evidence: each group's spelling, count and line ids, and the "not found" line ids.

### What the owner sees

Reference gets an Audit list (the plan decides tab or section; it follows the existing Reference patterns and the UI rules in AGENTS.md):
- by default only proposals waiting for the owner (no majority, or flagged by the Judge);
- each shows the term, each rendering with its count and `#line` links, the model's note;
- actions: pick a rendering (accept as a fixed entry), keep several (accept as a flexible entry with those forms, up to `FORM_CAP`), reject (not a term);
- automatically accepted and declined proposals are listed collapsed, with Roll back on accepted ones (as for Scan proposals: it removes the entry the audit created, if nobody edited it since). An entry the audit created flexible, with listed forms, counts as edited under `glossary_edited_since_accept` and cannot be rolled back; that is accepted.

**A second run** (builder's call, settled in review): accepted and rejected audit proposals stay as they are and their terms are skipped; pending, flagged and declined ones are asked again and replaced with fresh evidence, because their lines may have been fixed since. Amended 2026-12-21: a term the audit found not a term is not asked again (that verdict is about the word, not its lines); on one-night-after a rerun would have re-asked 997 such terms.

The job's log line at the end says how many terms were checked, accepted automatically, settled by the Judge, declined, and left for the owner, and how many lines were sent back.

### Not in Part 2

- Editing lines directly; characters' names (Characters); common nouns, style and tone; relationship notes (who calls whom what), which may be a later part.
- Running on its own: the owner starts it, like Rescan.

### Check before merge

On a SQLite copy of `dc5fl`, as a scheduled task (the runner needs the desktop session), run the audit with the project's Reference runner and the Judge as configured. Record candidates, calls, time and tokens. Two fresh assessors read every proposal with two or more renderings, with the lines in full scene context (five lines either side was too short on 2026-11-14), and label each as a real inconsistency or not. It passes if:
1. at least 80% of the proposals with two or more renderings are real inconsistencies by both assessors;
2. at most 30 proposals are left for the owner;
3. no automatically accepted entry would send back a line both assessors call correct.

## Known risks

- Kanji suffix heuristics will miss some names and catch some common words; `is_term` filters the second, Step 1 thresholds govern the first.
- A term with two real senses (体育) shows as no majority; the owner keeps both forms as a flexible entry.
- The model may mis-locate a rendering; the substring check in Step 3 drops what is not in the English.
