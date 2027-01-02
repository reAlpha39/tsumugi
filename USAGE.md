# Using Tsumugi

This guide takes one game from a new project to an English patch. To install and start Tsumugi, see [README.md](README.md).

1. [Create a project](#1-create-a-project)
2. [Add your AI](#2-add-your-ai)
3. [Check the settings](#3-check-the-settings)
4. [Set up names and style](#4-set-up-names-and-style)
5. [Run the translation](#5-run-the-translation)
6. [Clear Triage](#6-clear-triage)
7. [Spot-check](#7-spot-check)
8. [Read and edit lines](#8-read-and-edit-lines)
9. [Build, install and play](#9-build-install-and-play)

[Good to know](#good-to-know) covers other devices and the Assistant.

## 1. Create a project

On the Projects page, click **New project**.

![The New project page with a title, the game folder and the game exe filled in](docs/images/new-project.png)

1. **Point at the game.** Enter a title, the game folder and the game exe, then click **Create project**.
2. **Get the raw scripts.** Raw scripts are the files that hold the game's text. You see only the choices that work for your game's engine.
3. **Open the project.** Tsumugi lists any script it could not read.

| Choice | Engines | What it does |
|---|---|---|
| Extract with bundled tools | Kirikiri, BGI, Yu-ris, Artemis, SiglusEngine, AdvHD | Reads the scripts from the game's archives. Try this first. |
| Import raw scripts | Hibiki, CatSystem2, NScripter2, TyranoScript | Reads the scripts straight from the game's files. |
| Dump by playing | Kirikiri | Starts the game and saves the scripts it opens. Skip through every route, then close the game. Use it for protected games the tools cannot open. |
| Let an agent extract | Kirikiri | An AI agent tries to get the scripts out. It may download tools, and it asks you to Allow or Deny each one it wants to run. |

If you already have the raw scripts, enter their folder under More options in the first step.

You can get the scripts again later without losing your translations.

## 2. Add your AI

A **runner** is an AI model that Tsumugi can use. In the project, open **Settings > Runners** and click **Add runner**.

![The Add runner window, with the name, kind, model, endpoint and API key](docs/images/add-runner.png)

Give it a name, then choose its kind:

- **API:** any OpenAI-compatible service. Enter its address under Endpoint, the model's name and your API key.
- **Codex CLI:** OpenAI's `codex` tool. Enter the model's name.
- **AGY:** the `agy` tool. Enter the model's name.

You can leave the other fields as they are.

For Codex CLI and AGY, sign in to the tool on the computer that runs Tsumugi. Then open **Settings > Host and access** and enter its path: `codex` or `agy` if it runs from any folder, otherwise the full path to the `.exe`.

All your projects share the same runners. API keys are kept in the system's keyring, never in a file.

## 3. Check the settings

Set these two before the first run:

- **Settings > Pipeline:** pick a runner for Draft, and for Review if you want a second look at every line. [Step 5](#5-run-the-translation) explains the other stages.
- **Settings > Text box and parser:** set how many characters fit on a line in the game's message box, and how many lines fit in the box. Tsumugi wraps the English to this size and warns you when a line is too long.

You can leave the rest for later:

- **Prompts:** read or change what each stage is told.
- **Game and raw scripts** (Kirikiri): if the game does not start with the patch, set Patch loader to KrkrPatch.

## 4. Set up names and style

The Reference keeps names and style the same through the whole game. Open **Reference** and click **Run Reference**. Agents read the scripts and suggest:

- a **style guide**
- **characters**, with English names, gender and speaking style
- **glossary** terms

Go through the suggestions, and accept, edit or reject each one. You can change them at any time.

![The Characters page: a character's English name, speaking style and lines](docs/images/characters.png)

If the game is on VNDB, **Import from VNDB** on the Characters page brings in its characters.

After a run, **Audit terms** on the Reference page finds names that were translated in more than one way and asks you to choose.

### Routes

Routes are optional. With them you can translate one route at a time and see the progress of each in Overview.

1. Open **Reference > Routes** and click **Group scripts**. Tsumugi suggests which scripts belong together.
2. Check the routes. Drag a script to change the reading order.
3. Click **Link routes** to let the AI find which routes a reader must finish first.
4. Click **Save**.

## 5. Run the translation

Open **Pipeline** and click **Run pipeline**. Choose the whole game or some of its routes, then click **Run**.

![The Run pipeline window: the whole game, or a choice of routes with the number of lines in each](docs/images/run-pipeline.png)

Every line goes through these stages. Stages without a runner are skipped, except QC and Auto-fix.

| Stage | What it does |
|---|---|
| Draft | Translates the line. |
| Review | Checks it against the Japanese, then keeps, rewrites or flags it. |
| Fluency | Makes the English natural, and keeps honorifics and cultural terms. |
| QC | Checks tags, glossary terms and text that does not fit the box. Always on, and uses no AI. |
| Auto-fix | Repairs what QC found. Uses the Draft runner unless you pick another. |
| Re-review | Checks the lines that Fluency or Auto-fix changed. Runs with Review. |
| Escalate | Gives the lines that still have a problem to a stronger runner. |

Two more helpers are in Settings > Pipeline:

- **Read-through** reads each route in story order as the last stage, in place of Review, Re-review and Escalate. It needs routes and a Review runner.
- **Judge** decides questions about glossary terms, so fewer of them wait for you.

If you use Fluency, keep Review or Read-through on too, because Fluency can change the meaning of a line.

Tsumugi accepts lines without problems automatically. The rest go to Triage.

![The Pipeline page during a run: a live log shows each line the agents rewrote or flagged, and why](docs/images/pipeline.png)

While it runs:

- The live log shows each decision and its reason. Verbose shows more.
- You can Pause or Stop at any time. Resume continues where it left off.
- If a runner has no quota left, the run asks you, waits, or moves to the Fallback runner. You choose which in Settings > Pipeline.

To send accepted lines through Review or Fluency again, tick **Review accepted lines** or **Polish accepted lines** in the Run pipeline window. Past runs are on the Logs page.

## 6. Clear Triage

Triage holds the lines that need you. Each one shows the scene around it and the reason it is there.

![The Triage page: a line the reviewer flagged, with the reason, the scene around it and a box to edit the English](docs/images/triage.png)

**Approve** the line, after an edit if it needs one, or **Re-translate** it to get a new version. Approve and next (`Ctrl+Enter`) also opens the next line, and `J` and `K` move through the list. A later run never overwrites a line you approved or edited.

## 7. Spot-check

Spot-check draws a sample of the lines that Tsumugi accepted automatically. Click **Start a sample**, then mark each line Looks good, or Send back with a reason. `J` and `K` move through the sample.

## 8. Read and edit lines

Scripts lists every scene and its progress. Open a line to edit it, see how it looks in the game's message box, or read its History: every version, who wrote it and why. Search covers the whole project, in Japanese or English.

![The Scripts page: the scenes, the lines of one scene, and one line with its preview and history](docs/images/scripts.png)

## 9. Build, install and play

Open **Patch**.

![The Patch page: the number of translated lines with the Build button, and the game with Install and Launch](docs/images/patch.png)

1. **Build** makes the patch from the translated lines. Lines without a translation stay Japanese.
2. **Install** puts the patch into the game. Files it replaces are kept as a backup.
3. **Launch** starts the game, so you can play-test.

**Uninstall** puts the original files back.

If you find a bad line while playing, search for it in Scripts, correct it, then Build and Install again.

## Good to know

- **From another device:** Launch and Dump by playing work only on the computer that runs Tsumugi. To create a project, let an agent extract, Install or Uninstall from another device, first turn on Allow host actions from the LAN in Settings > Host and access on that computer.
- **Assistant:** a chat that can look things up in the project and change them. It asks before each change. In Yolo mode it asks only before it edits or approves a line, or replaces one you edited or approved. Choose its runner in Settings > Assistant, and its button appears in the navigation.
