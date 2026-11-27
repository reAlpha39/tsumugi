# Tsumugi against an official English release (DOINAKA): protocol

Date: 2026-11-27. **Status: frozen 2026-11-27, before any Tsumugi output exists and before any read.** The owner set the open choices (Codex assessors for Gate 1 and Gate 2, both run by the owner; N = 5; box 54 × 3; familiarity declared), then the draw ran once.

**Frozen files** (`.superpowers/doinaka-bench/`, git-ignored):
- `sets.json` sha256 `9721d4ea526cb2fe6150cfc9bbe79e4381626277bb2b65d86eec5cfadaf9ff5e` (30 chunks: 24 `ev`, 6 `main`; files not drawn: `end_002`, `ev_013`, `ev_015`, `main_003`, and `ev_012`, which has no eligible piece);
- `SEAL-do-not-share.json` sha256 `40b46660…` (blind order and A/B map; Tsumugi is A in 2 of blind positions 1–5 and 12 of 6–30);
- `align.json` sha256 `73faca0f…`; the pre-run snapshot `db/project.db` sha256 `beee096d…`.
- The sha256 of this file as frozen is in `FROZEN.txt` beside them; any later change to this file is listed under "Deviations" in the results.

A second-game replication of `docs/2026-11-25-dracuriot-official-benchmark-protocol.md`. Descriptive, not a ship gate.

## Question

On a second game and a different localization team, does the DRACU-RIOT! result hold?
- **Meaning:** Tsumugi at least as faithful as the official English (DRACU-RIOT!: 0 joint errors against 25).
- **English as the owner reads it:** the owner preferred the official English in 8 of 10 chunks across the first two DRACU-RIOT! reads, but put it first in only 1 of 4 on the prologue chunks.

## Material

**Game.** エッチで一途なド田舎兄さまと、古式ゆかしい病弱妹 (DOINAKA; English title *Sickly Days and Summer Traces*), Steam build, files dated 2026-06-27, the owner's copy at `E:\Sickly Days and Summer Traces A1-5`, project `doinaka` (Kirikiri Z, Cxdec HxCrypt).

**What was extracted.** Extract with bundled tools (Cxdec recover, job 1) read `data.xp3`: 35 story scenes `scn/steam_*.txt.scn` (7 `main`, 27 `ev`, 1 `end`), 3,511 lines (2,157 dialogue, 1,354 narration). This is the base Steam scenario, not the whole game: `upgrade.xp3`, `patch_append1–5.xp3`, `eventx.xp3` and the `_evx` archives hold more (see "Other archives").

**Where the English comes from.** Each `.scn` stores every language in the same text entry: `[speaker, [[name, text, …] for ja, en, cn, tw, kr], …]` (`languages: ["en", "cn", "tw", "kr"]`). Tsumugi imports the Japanese only; the official English never enters a Tsumugi request.

**Alignment.** `align.py` (`.superpowers/doinaka-bench/`, from `.superpowers/benchmark-tools/`) matches each Tsumugi line to its scene entry by Japanese text, tags and spaces removed.
- **Method change from DRACU-RIOT!:** the scene text carries engine codes the import turns into tags (`%f$ハート$;`, `#00ff69b4;`, `%r`, `$_embex_player_name("jp");`). They are removed from both sides before matching.
- **3,501 of 3,511 lines align.** The 10 that don't are the two choice lines at the start of `main_003` to `main_007`. Every other file's text count equals Tsumugi's line count.
- No aligned line lacks English.

**Other archives (read-only probe, 2026-11-27).** Each archive was unpacked with Cxdec recover into a temp folder on `D:` (game exe and one archive copied in; the game folder untouched; the folder deleted afterwards). Names were restored for `data.xp3` only (817 of 1,409); `upgrade.xp3` restored 8 of 6,070. So scene files in the later archives were found by their header (`PSB`/`mdf`) and decoded; PSBs over 8 MB (68, images and motion data by size) were not decoded.
- **`upgrade.xp3`** holds 144 `bsis_*` scenes (16,601 text entries), the full version of the game. Each of the 35 `steam_` scenes has a `bsis_` counterpart of the same number (`steam_main_002` and `bsis_main_002`); the `bsis_` copy is often longer (added lines). **On all 3,501 shared lines the English is identical**, so no archive carries a revised official English for the sampled scenes.
- **`patch_append1–5.xp3`** hold 8 scenes each (5,782 entries), the appends; they share only short stock lines with the Steam set.
- **`eventx.xp3` and the `_evx` archives** hold no decodable scene under 8 MB.
- **Share of the game:** the 3,501 aligned Steam lines are about 16% of the roughly 22,400 text entries in `upgrade.xp3` and the appends.

**Content screen.** The 35 `steam_` scenes are the all-ages Steam cut of the `bsis_` scenes (the `bsis_` copies run longer where lines were cut). A keyword scan of all 3,511 lines found no sexual content (every hit was スイッチ, 胸ポケット or 胸をなで下ろす). The text suggests an adult brother (he speaks of having left school and a company job), his younger sister Asumi, who has lived in hospital, and her doctor (せんせい); no school setting. So no file is excluded. Any chunk an assessor declines is still dropped and recorded.

**Product limit found on the way (not fixed here):** with `upgrade.xp3` present, the game likely plays the `bsis_` scenes, not the `steam_` ones (not checked in game). Extract with bundled tools did not get them, because their names are hashed and Cxdec restored 8 of 6,070. So this project cannot translate the playable full game from the current extraction.

**Tsumugi state at the probe (snapshot sha256 `beee096d…`):** 0 of 3,511 lines translated; no style guide, characters or glossary; `stage_runners` empty; box at the default 60 × 3.

## Sample (frozen before any Tsumugi output)

- 30 chunks of 30 lines, **one chunk per file from 30 of the 34 files** that have an eligible piece (`ev_012` has 3 lines).
- A piece is a 30-line block from the file's start in line order; it is eligible when every line has aligned official English. 98 pieces in 34 files are eligible.
- `draw.py`, seed 20261128: the files are shuffled, the first 30 kept, and one eligible piece drawn in each.
- The same run fixes the blind-file order and the A/B map in `SEAL-do-not-share.json`, balanced separately within the owner's blind positions 1 to 5 (2/3, the odd one seeded) and within the other 25 (12/13). It stays sealed until every read is in.
- N is fixed with the owner's OK, before the draw runs. The draw runs once; the sha256 of `sets.json` and of this protocol are written here before the owner starts the pipeline.

## Tsumugi arm

**Who runs it:** the owner, on the live `doinaka` project, the normal way.
- **Scope freeze:** between the draw and the snapshot, no re-extraction, import or added files (the draw is keyed by line id, and Reference reads what is imported).
- **Box size:** 54 characters per line, 3 lines (the owner's value, 2026-11-27), set in Settings > Text box before the Scan and Draft (Auto-fix's overflow rewrites depend on it).
- **Runners, mirroring dracuriot so the two benchmarks compare:** Draft `gemini-3.8-flash-medium`; Review, Fluency and Auto-fix `vertex-gemini-3.8-flash`; Escalate and Judge `gemini-4-hydrogen-medium`; Reference `gemini-4-argon-medium`; Fallback `vertex-deepseek-4.1-flash`.
- A Scan, with Reference handled as the owner normally would; then Pipeline over all 35 files.
- **Snapshot afterwards:** SQLite backup API on Windows, scp, temp copy deleted. Runners, Reference state and job ids recorded in the results.
- **Compared:** each sampled line's final `translation`, whatever its status; the Triage count is recorded. A chunk with an untranslated sampled line is dropped and recorded.

## Making the two versions look alike

The DRACU-RIOT! rules (tags and `[...]` markup removed, `\n` to space, one wrapping pair of quotes removed, `%…;` codes removed, dashes to `—`, `…` to `...`, `～` to `~`), plus, for this script:
- `#rrggbbaa;` colour codes and `%r` removed; `♥` removed from both (the official text keeps it in some lines and drops it in others);
- the player-name macro (`$_embex_player_name`, Tsumugi's tag for it) becomes `[Name]` in both;
- runs of spaces collapse to one and trailing spaces go (the official narration ends in spaces);
- runs of three or more dots become `...` (the official text mixes `...`, `…` and longer runs).

**Giveaway check before any read:** after the packets are built, count per version the surface marks a reader could key on (inner quote style, ellipsis and dash forms, honorific suffixes, trailing punctuation). A mark that only one version shows is normalized (outcome-blind) or listed here as a known tell.

The speaker column shows the official English name for both versions.

## Contamination check (recorded before the gates)

A sampled line is near-identical when the two normalized texts have a `difflib` ratio of at least 0.9. More than 5% near-identical lines: the result is marked possibly contaminated, said first in the results.

## Gate 1: meaning (source visible)

Two independent blind assessors per chunk, the DRACU-RIOT! brief and classes, including "an adaptation that keeps what the reader understands is not an error". Each gets the Japanese chunk with 10 lines before and 3 after, and both versions; no Characters or Glossary blocks. Versions labelled X/Y per chunk by a seeded draw; no agent is told one is official; at most 10 chunks per agent.
- **Assessors: Codex (GPT), run by the owner.** Two fresh, independent Codex sessions (assessor 1 and assessor 2), each given every Gate 1 packet and the same brief; neither sees the other's answers. Gate 1 sessions are separate from the Gate 2 sessions, so no Codex session that has seen the Japanese judges style. Claude prepares the packets and the brief and scores the returned files; it does not assess.
- An error counts when both assessors name the same line in the same version.
- **Reading:** Tsumugi is "not worse on meaning" when its counted errors are at most the official's + 3.

## Gate 2: English quality (source hidden): the owner's blind read

The owner's read is the only judge of English quality. Claude and Gemini do not judge style.
- **Blind file:** all 30 chunks in the sealed order, versions A and B, Japanese hidden, the DRACU-RIOT! blind-file format.
- **The owner reads blind chunks 1 to 5** (N = 5, fixed by the owner on 2026-11-27, before the draw). Each pick is A, B or same.
- **Familiarity:** the owner has read this game's official English. With each pick the owner notes whether they recognised one version as the official text (A, B or no). Recognised picks still count; the results give the reading with them and, beside it, the picks without them.
- **Second opinion:** GPT/Codex, run by the owner in fresh sessions, scores all 30 with the DRACU-RIOT! judge prompt (−2 to +2, plus an MT guess). Descriptive only.

**Reading (pre-set, on the owner's 5 chunks; d = decisive picks, "same" is not decisive):**
- **Gap replicates:** official picked in at least 4 of the 5 chunks. Readability stays the open target on a second game.
- **Competitive on this game:** official picked in under 60% of decisive chunks (at most 2 of 5, 2 of 4, 1 of 3, 1 of 2, 0 of 1).
- **Otherwise:** official modestly better; recorded, the owner decides.

No result on 5 chunks is statistically significant on its own (4–1 gives a two-sided sign test p = 0.375, 5–0 gives 0.0625); the reading is a direction, as on DRACU-RIOT!'s first read.

## Recorded, descriptive (no gate)

Per version on the 30 chunks: words per line (official across all aligned lines: 10.45), narration lines starting "That", the count of "first", honorific suffixes; Gate 1 class counts; GPT's mean score, wins, losses and ties, MT-guess accuracy, and its agreement with the owner.

## Limits

- One game, the all-ages Steam cut of its base scenario only (about 16% of the full text); a single pipeline run.
- The official English is a professional adaptation, not a literal reference.
- The owner has read this game's official English, so the blind read may recognise it; recognised picks are reported apart.
- Normalization cannot hide every house-style difference.
- A chunk can sit across a seam where the Steam cut removed lines; that affects both versions the same way.
