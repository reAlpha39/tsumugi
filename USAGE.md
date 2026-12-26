# Using Tsumugi

This guide takes one game from a new project to an English patch. To install and start Tsumugi, see [README.md](README.md).

## 1. Create a project

On the Projects page, click New project.

1. **Point at the game.** Enter a title, the game folder and the game exe.
2. **Get the raw scripts.** Pick one of the choices shown for the game's engine (see the table).
3. **Open the project.** Any script that could not be read is listed.

| Choice | Engines | What it does |
|---|---|---|
| Extract with bundled tools | Kirikiri, BGI, Yu-ris, Artemis, SiglusEngine, AdvHD | Reads the scripts from the game's archives. |
| Import raw scripts | Hibiki, CatSystem2, NScripter2, TyranoScript | Reads the scripts straight from the game's files. |
| Dump by playing | Kirikiri | Starts the game and saves the scripts it opens while you play. For protected games the tools cannot open. |
| Let an agent extract | Kirikiri | An agent tries to extract them. It asks you to Allow or Deny each tool it wants to run. |

If you already have the raw scripts, enter their folder under More options in the first step.

Extracting again later keeps your translations.

## 2. Add a runner

A runner is the AI model that does the work. In the project, open Settings > Runners and click Add runner. There are three kinds:

- **AGY:** the `agy` CLI.
- **Codex CLI:** OpenAI's `codex`.
- **API:** any OpenAI-compatible service. Enter its address, the model and your API key.

For AGY and Codex CLI, sign in to the CLI on the computer that runs Tsumugi, then set its path in Settings > Host and access.

All your projects share the same runners. API keys are kept in the system's keyring, never in a file.

## 3. Check the settings

Open Settings before the first run.

- **Pipeline:** pick a runner for Draft. The others are optional: Review, Fluency, Escalate, the Judge and a Fallback runner. If you use Fluency, keep Review on too, because Fluency can change the meaning of a line.
- **Text box and parser:** set how many characters fit on a line and how many lines fit in the message box. The English is wrapped to this size.
- **Prompts:** read or change what each stage is told.
- **Game and raw scripts** (Kirikiri): if the game does not start with the patch, set Patch loader to KrkrPatch.

## 4. Build the Reference

The Reference keeps names and style the same through the whole game. Open Reference and click Run Reference. Agents read the scripts and propose:

- a **style guide**
- **characters**, with English names, gender and speaking style
- **glossary** terms

Accept, edit or reject each proposal. You can change them at any time.

Two extras:

- **Import from VNDB**, on the Characters tab, brings in the characters of a known game.
- **Audit terms** finds names that were translated in more than one way and asks you to choose. Use it after a run.

## 5. Run the pipeline

Open Pipeline and click Run pipeline. The stages run in this order:

| Stage | What it does |
|---|---|
| Draft | Translates the line. |
| Review | Checks it against the Japanese, then fixes or flags it. |
| Fluency | Makes the English natural, and keeps honorifics and cultural terms. |
| QC | Checks tags, glossary terms and text that does not fit the box. |
| Auto-fix | Repairs what QC found. |
| Re-review | Checks the changes. |
| Escalate | Gives the hardest lines to a stronger runner. |

Clean lines are accepted automatically. The rest go to Triage.

While it runs:

- The live log shows each decision and its reason. Verbose shows more, Decisions shows less.
- You can Pause or Stop at any time. Resume continues where it left off.
- If a runner has no quota left, the run waits or moves to the Fallback runner. You choose which in Settings > Pipeline.

To send accepted lines through Review or Fluency again, use the three-dots menu beside Run pipeline. Past runs are on the Logs page.

## 6. Clear Triage

Triage holds the lines that need you. Each one shows its scene and the reason it is there. For each line, do one of these:

- **Approve** it, after an edit if it needs one.
- **Re-translate** it to get a new version.

Approve and next (`Ctrl+Enter`) goes straight to the next line. A later run never overwrites a line you approved or edited.

## 7. Spot-check

Spot-check shows a sample of the lines that were accepted automatically. Mark each one Looks good, or Send back with a reason. `J` and `K` move through the sample.

## 8. Read and edit lines

Scripts lists every scene and its progress. Open a line to edit it, see it in a preview of the game window, or read its History: every version, who wrote it and why. Search covers the whole project, in Japanese or English.

## 9. Build, install and play

Open Patch.

1. **Build** makes the patch from the translated lines. Lines without a translation stay Japanese.
2. **Install** puts the patch into the game. Files it replaces are kept as a backup.
3. **Launch** starts the game, so you can play-test.

**Uninstall** puts the original files back.

## Good to know

- **From another device:** Launch and Dump by playing work only on the computer that runs Tsumugi. Creating a project, Let an agent extract, Install and Uninstall work from another device only after you turn on Allow host actions from the LAN, in Settings > Host and access on that computer.
- **Assistant:** this button in the navigation opens a chat that can look things up and change things in the project for you. It asks first when a change matters.
