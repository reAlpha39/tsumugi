# Changelog

## v0.2.0

You can now translate one route at a time, have a model read each route in story order as the last check, and keep all your data in one folder that is easy to copy.

### New

- **Routes:** Group scripts sorts the scripts into routes, and Link routes asks a model which routes come first. You can drag scripts into another order.
- **Run one route:** Run pipeline opens a window where you choose the whole game or some of its routes.
- **Read-through:** an optional last stage that reads each route in story order, in place of Review, Re-review and Escalate. It is off by default and works with every kind of runner.
- **Lost hearts:** QC warns when the English has fewer hearts than the Japanese. A run puts them back where their place is certain.
- **Overview** shows a map of the routes with their progress, what waits for you, the last run and the usage.
- **Reference** has a page each for Glossary, Characters, Style guide, Audit and Routes in the sidebar, and its own page lists what the agents decided and why.
- **Triage by term:** the Glossary filter lists the waiting lines by term. Correct an entry, and Tsumugi checks all its lines again.
- **More Kirikiri games:** Extract with bundled tools can take the archive key from the game's own exe, for some games with an older protection.

### Improvement

- A Reference run corrects names and terms the app chose itself, and links nicknames to the character they belong to.
- QC accepts the other wordings that a glossary note allows, so fewer correct lines stop in Triage.
- Each stage starts with the longest scripts, so one long script no longer holds up the end of a run.
- Pages show their layout at once and load faster.
- Every button answers with a short message when it has worked or failed.

### Fixed

- Text you typed in Triage, Glossary or Characters is no longer lost without a question.
- The live log stays on the newest row in a long run.
- The numbers of a finished run are right: a line counts once, and a stage that did nothing says Skipped.

### Install

You need Windows 10 or 11 (64-bit) with .NET Framework 4.8 or newer. Python is included.

1. Unpack `tsumugi-v0.2.0.zip`.
2. Double-click `Tsumugi.exe`. It is not code-signed, so Windows may show "Windows protected your PC": choose More info, then Run anyway.
3. The browser opens Tsumugi. The [user guide](https://github.com/reAlpha39/tsumugi/blob/main/USAGE.md) explains every step.

### Known limits

- Read-through needs a strong model. On 35 known mistakes, GPT-6.2 Sol repaired 34 and DeepSeek V4.1 Flash 5, and no later stage checks those lines again.
- Each engine was tested on a few games only, so another game on the same engine may need work.
- Japanese to English only. Text in images and in `.tjs` code is not translated.
- Machine translation makes mistakes. Clear Triage, read a sample and play-test before you share a patch.
- Your scripts are sent to the runners you set up. A provider may refuse adult content or act on an account that sends it, so check its terms first.
- The connection is plain HTTP behind an access token. Do not open Tsumugi to the internet.
- The full list is in [docs/known-limits.md](https://github.com/reAlpha39/tsumugi/blob/main/docs/known-limits.md).

## v0.1.0 (pre-release)

The first release of Tsumugi: a local tool that translates Japanese visual novels into English with AI agents and ships the result as a drop-in game patch.

### What it does

- **Extract** the scripts of a game with bundled tools and import every line with its speaker. Extracting again keeps the translations.
- **Reference:** agents propose a style guide, characters and a glossary; you accept, edit or reject them. Character names can come from VNDB.
- **Pipeline:** Draft, Review, Fluency, QC, Auto-fix, Re-review and Escalate, each on the runner you pick. Clean lines are accepted automatically and the rest go to Triage with a reason. Runs can be paused, stopped and resumed.
- **Runners:** any OpenAI-compatible API, the `agy` CLI and the Codex CLI.
- **Patch:** wraps the English to the game's text box, builds the patch, installs it and restores the original files on Uninstall.
- **Browser UI** for the desktop and the phone, in Light and Dark, with a chat assistant that asks before it makes changes that matter.

### Engines

Kirikiri / Kirikiri Z, BGI / Ethornell, Yu-ris, Artemis, SiglusEngine, AdvHD, Hibiki, CatSystem2, NScripter2 and TyranoScript. Each was tested on one or a few games only, so another game on the same engine may need work.

### Install

You need Windows 10 or 11 (64-bit) with .NET Framework 4.8. Python is included.

1. Unpack `tsumugi-v0.1.0.zip`.
2. Double-click `Tsumugi.exe`. It is not code-signed, so Windows may show "Windows protected your PC": choose More info, then Run anyway.
3. The browser opens Tsumugi. Follow `USAGE.md`. To stop it, click its tray icon and choose Quit.

### Known limits

- Windows only for the game tools. On macOS and Linux the UI and the pipeline run, but extract, install and launch do not.
- Japanese to English only. Text in images and in `.tjs` code is not translated.
- Machine translation makes mistakes. Clear Triage, read a sample and play-test before you share a patch.
- Fluency can change meaning, so keep Review on whenever Fluency is on.
- Your scripts are sent to the runners you configure. A provider may refuse adult content or act on an account that sends it; check its terms first.
- The server listens on the local network over plain HTTP behind an access token. Do not expose it to the internet.
- A SiglusEngine game must show its text in the message window; its speech-bubble mode cannot show English.
- Artemis games that keep their story in `scenario/*.lua` and the KrkrPatch loader have had little testing in a real game.
- The full list is in [docs/known-limits.md](https://github.com/reAlpha39/tsumugi/blob/main/docs/known-limits.md).

### License

Tsumugi is released under the GNU GPL, version 3 or later. The zip includes third-party programs under their own licenses. See `README.md` and `tools/README.md`.
