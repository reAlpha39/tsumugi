# Changelog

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

Kirikiri / Kirikiri Z, BGI / Ethornell, Yu-ris, Artemis, SiglusEngine, AdvHD and Hibiki. Each was tested on a few games only, so another game on the same engine may need work.

### Install

You need Windows 10 or 11 (64-bit) with .NET Framework 4.8. Python is included.

1. Unpack `tsumugi-v0.1.0.zip`.
2. Double-click `Tsumugi.exe`. It is not code-signed, so Windows may show "Windows protected your PC": choose More info, then Run anyway.
3. The browser opens Tsumugi. Follow `USAGE.md`. Closing the Tsumugi window stops it.

### Known limits

- Windows only for the game tools. On macOS and Linux the UI and the pipeline run, but extract, install and launch do not.
- Japanese to English only. Text in images and in `.tjs` code is not translated.
- Machine translation makes mistakes. Clear Triage, read a sample and play-test before you share a patch.
- Fluency can change meaning, so keep Review on whenever Fluency is on.
- Your scripts are sent to the runners you configure. A provider may refuse adult content or act on an account that sends it; check its terms first.
- The server listens on the local network over plain HTTP behind an access token. Do not expose it to the internet.
- A SiglusEngine game must show its text in the message window; its speech-bubble mode cannot show English.
- Artemis games that keep their story in `scenario/*.lua` and the KrkrPatch loader have had little testing in a real game.
- A few Kirikiri games can only be unpacked with xp3-brute, an optional download: unpack `xp3brute-…-windows-x64.zip` from [its release page](https://github.com/reAlpha39/xp3-brute/releases/latest) into the `tools` folder.
- The full list is in [docs/known-limits.md](https://github.com/reAlpha39/tsumugi/blob/main/docs/known-limits.md).

### License

Tsumugi is released under the GNU GPL, version 3 or later. The zip includes third-party programs under their own licenses, one of them non-commercial (FreeMote, CC BY-NC-SA 4.0). See `README.md` and `tools/README.md`.
