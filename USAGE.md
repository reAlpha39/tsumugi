# Using Tsumugi

This guide walks through translating one game, from a new project to an English patch in the game. To install and start the server, see [README.md](README.md).

## 1. Add a runner

Runners are the models that do the work. Create a project first (step 2), then open its Settings > Runners.

- Click Add runner and choose the kind: AGY (the `agy` agent CLI), Codex CLI (OpenAI's `codex`), or API (any OpenAI-compatible endpoint, with its model and API key). The two CLIs must be signed in on the server machine; set their paths in Settings > Host and access. API keys are kept in the OS keyring, never in a file.
- Runners are shared by every project. Each project then picks which runner does which stage.

## 2. Create a project

On the Projects page, click New project.

1. **Point at the game.** Give a title, the game folder (the one with the game's `.exe` and its archives) and the game exe. Your game files are never changed by this step.
2. **Get the raw scripts.** Tsumugi detects the engine and offers what works for it:
   - **Extract with bundled tools:** reads the scripts out of the archives without running the game. This is the usual way, and the only way for BGI, Yu-ris, Artemis, SiglusEngine and AdvHD.
   - **Import raw scripts** (Hibiki, CatSystem2, NScripter2 and TyranoScript): reads the scripts straight from the game's files.
   - **Dump by playing** (Kirikiri): starts the game and saves the scripts it reads while you play. Use it for protected Kirikiri Z games the tools cannot open.
   - **Let an agent extract** (Kirikiri): an agent tries to extract them, asking you to Allow or Deny each tool it wants to run.
   - If you already have the raw scripts, set the raw scripts folder under More options instead.
3. **Open the project.** The scripts are imported and split into lines with their speakers. Scripts the importer could not read are listed so you know what is missing.

Extracting again later keeps every translation.

## 3. Check the project settings

Open Settings in the project before the first run.

- **Text box and parser:** the message box size in characters per line and lines per box. Check it against the game; English is wrapped to this box.
- **Pipeline:** pick a runner for Draft (required) and, optionally, Review, Fluency, Escalate, the Judge and a Fallback runner. Each optional stage can be Off. Keep Review on whenever Fluency is on, because Fluency can change meaning.
- **Prompts:** see and edit the prompt each stage sends.
- **Game and raw scripts** (Kirikiri): if the game refuses to start with the patch's `version.dll`, set Patch loader to KrkrPatch.

## 4. Build the Reference

Open Reference and click Run Reference. Agents read the scripts and propose:

- a **style guide** (written from the app's base style guide when the project has none),
- **characters** with English names, gender and speaking style,
- **glossary** terms.

Accept, edit or reject each proposal. This is the one-time setup approval; the pipeline uses what you accept in every prompt. You can also import characters from VNDB on the Characters tab, and edit characters, the glossary and the style guide on their tabs at any time.

Later, Audit terms finds names rendered more than one way in translated lines and asks you to settle them.

## 5. Run the pipeline

Open Pipeline and click Run pipeline. The stages run in order over the project's lines:

1. **Draft** translates.
2. **Review** checks each draft against the Japanese and fixes or flags it.
3. **Fluency** makes the English read naturally, keeping honorifics and cultural terms.
4. **QC** checks rules such as tags, glossary terms and text that overflows the box.
5. **Auto-fix** repairs QC problems, and **re-review** checks the fixes.
6. **Escalate** gives the hardest lines to a stronger runner.

Lines that come through clean are accepted automatically. The live log shows each decision and its reason; switch between Decisions and Verbose for more or less detail. Pause and Stop work at any time, and Resume picks up a paused, stopped or failed run where it left off. The three-dots menu beside Run pipeline lets you send already accepted lines through Review or Fluency again.

If a runner runs out of quota, the run waits or switches to the Fallback runner, depending on your setting. Past runs are on the Logs page.

## 6. Clear Triage

Triage holds the lines that need you, grouped by reason, with the scene around each line and why it is here. For each one, edit the English if needed and Approve, or click Re-translate for a new version. Approve and next (`Ctrl+Enter`) moves through the list. A line you approved or edited is never overwritten by a later run.

## 7. Spot-check

Spot-check draws a sample of automatically accepted lines. Mark each one Looks good, or Send back with a reason. Use `J` and `K` to move through the sample.

## 8. Browse and edit lines

Scripts lists every scene with its progress. Open a line to edit it, preview it in a game-window mock-up, and see its full History: every version, which stage or person wrote it, and the note on why. Search covers the whole project, in Japanese or English.

## 9. Build, install and play

Open Patch.

- **Build** collects the translated lines, wraps them to the text box and builds a patch for the engine. Untranslated lines stay Japanese.
- **Install** puts the patch into the game. Anything it replaces is kept beside it as a backup.
- **Launch** starts the game, so you can play-test in English.
- **Uninstall** restores the original files.

Launch and Dump by playing work only on the machine that runs the server. Install, Uninstall and other host actions work from another device on the LAN only while Settings > Host and access allows host actions from the LAN.

## Assistant

The Assistant button in the navigation opens a chat that can look things up and make changes in the project for you. Changes that matter ask for your approval first.
