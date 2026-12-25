# Owner-pick predictor: protocol (2026-12-01)

Experiment only, with no product change and no owner read. Frozen before any length statistic or model call. Scripts and records are in `.superpowers/pick-predictor/` (git-ignored).

## Question

Can a cheap signal predict the owner's blind picks between two pipeline versions? If one can, it may pre-screen which arms reach the owner. It never replaces the owner's read.

## Data

**Included: every pipeline-against-pipeline blind read with the owner's own picks on file.** That is 8 pilots and 151 units, 147 of them decisive (A or B):

| Pilot | Packet | Units |
|---|---|---|
| hymt-draft | short packet | 12 |
| stack-pilot | two short packets | 12 + 5 |
| stack-doinaka | short packet | 12 |
| source-history | short packet | 12 |
| fluency-runner | two short packets (no strength line quoted) | 24 |
| fluency-unit | differing lines of the unit-size read, from `unit5-vx-owner-read.csv` | 12 |
| restore-blind | one line each, with two lines of context | 33 |
| restore-blind-2 | one line each, with two lines of context | 29 |

- **Packet fix:** the unit read's diff aid has one broken row ("B: 1", window 10, line 3). That window is built from the CSV the aid was made from.
- **Integrity check, done before freezing:** in the short packets, the line the owner quoted sits on the picked side in 65 of 65 windows, after the fix.

**Left out:**
- reads against the official English (a different task, and the owner may recognise the official text);
- the three-way read;
- the recompose read (the owner adopted Codex's verdicts there).

**Built by:** `build.py` writes `dataset.json`.

## Predictors

**(a) Shorter wins.** No model. The side whose shown lines hold fewer characters (spaces excluded) is the prediction. Equal length gets half credit.

**(b) Codex `gpt-6-luna`, reasoning high.** One session per held-out pilot (leave one pilot out), 8 sessions in all.
- **Running:** each session runs `codex exec` in a fresh, empty folder outside the repo (`-s read-only`, `--ephemeral`, `--ignore-user-config`). The brief is the prompt, and the packet arrives on standard input (`prep.py`, `run.sh`).
- **Part 1 of the packet:** the owner's decisive picks from the other 7 pilots, as PREFERRED and OTHER lines with the strength given.
  - Where the owner quoted a line, only that pair is shown.
  - Otherwise the whole window is shown.
  - A pair is dropped from Part 1 when any of its lines shares its first 30 normalised characters with a line of the held-out pilot.
- **Part 2 of the packet:** the held-out pilot's units, with sides A and B swapped by a seeded coin (seed 20261201) and mapped back after.
- **What it must answer:** A or B for every window.
- **Failures:** a session that fails or gives no JSON runs once more. After that, its units get half credit and are reported.
- **Void sessions:** a session whose event log shows a command touching a path outside its folder is void and runs again.

## Scoring (`score.py`)

- Owner "same" units are left out.
- **All tier:** the 147 decisive units.
- **Clear tier:** the 15 units the owner marked "clear".
- Reported alongside:
  - each predictor per pilot;
  - the owner's side-A rate;
  - Codex's A rate, after mapping back.

## Rules

**Pass: (b) is a usable pre-screen only if all three hold:**
1. at least 70% on the all tier;
2. at least 75% on the clear tier;
3. on the clear tier, at least 10 points above (a).

A pass means later pilots may use (b) to decide which arms reach the owner. The owner's read stays the only judge of style.

**Plan 2 (length budget):**
- If (a) scores 55% or less on the all tier, plan 2 is dropped.
- Above 55%, plan 2 goes to its own frozen protocol.

**Limits:**
- Many picks are "slight", and the owner leans to side A in some reads, which caps any predictor below 100%.
- The clear tier has only 15 units.
- The guidance comes from the same games, though never from the held-out pilot.
