# Tsumugi

Tsumugi is a local tool that translates Japanese visual novels into English and ships the result as a drop-in game patch. It runs on Windows.

It is built around agents. Agents draft, review, check and fix the lines, and lines that come through clean are accepted and shipped without per-line approval. You handle the exceptions: you approve the setup once, clear the Triage queue, spot-check a sample, and play-test in the game.

For a walkthrough from a new project to a patch in the game, see [USAGE.md](USAGE.md).

## What it does

- **Extract:** pulls the scripts out of the game with bundled tools (or a runtime dump or an agent, for Kirikiri) and imports every line with its speaker. Re-extracting never loses translations.
- **Reference:** a style guide, characters and glossary per project, with optional VNDB import.
- **Translate:** a pipeline of agent stages (draft, review, fluency, QC, auto-fix, re-review, escalate), each on a runner you pick: the `agy` CLI, the Codex CLI or any OpenAI-compatible API. Clean lines are accepted automatically; the rest go to Triage.
- **Patch:** wraps text to the game's message box, builds a patch, installs it with a backup, uninstalls it and launches the game.
- **UI:** a browser UI on the LAN behind an access token, with a live run log, line editor with game-window preview, Light and Dark themes and a phone layout.

## Supported engines

| Engine | Scripts | Patch |
|---|---|---|
| Kirikiri / Kirikiri Z | `.ks`, `.scn` in `.xp3` | `.xp3` |
| BGI / Ethornell | compiled scripts in `BURIKO ARC20` archives | loose scripts |
| Yu-ris | `.ybn` in `.ypf` | `.ypf` |
| Artemis | `.ast` or `scenario/*.lua` in `.pfs` (pf6, pf8) | loose scripts |
| SiglusEngine | `Scene.pck` | repacked `Scene.pck` |
| AdvHD | `.ws2` in `.arc` | repacked `.arc` |
| Hibiki (`CucumberEngine`) | `.ks` in `.dat` | `.dat` |
| CatSystem2 | `.cst` in `.int` | one added `updateNN.int` |
| NScripter2 | `.txt`, loose or in `.ns2` | loose scripts and `system.lua` |
| TyranoScript | `.ks` in `app.asar` | repacked `app.asar` |

## Requirements

- Windows 10 or 11 (the bundled tools and the game launcher are Windows only)
- .NET Framework 4.7.2 or newer (for GARbro; current Windows 10 and 11 include it)
- At least one runner: `agy` or the Codex CLI, signed in, or an OpenAI-compatible API key
- Only for a source checkout: Python 3.12 or newer, Node.js and npm (a release zip has everything built in)

## Run it

**From a release:** download the zip from [Releases](https://github.com/reAlpha39/tsumugi/releases), unpack it and double-click `Tsumugi.exe`. The browser opens Tsumugi, and an icon appears near the clock (Windows may keep it behind the `^` arrow). Click the icon to open Tsumugi again, copy the link for another device, open the log or quit; closing the browser tab does not stop Tsumugi. The exe is not code-signed, so Windows may show "Windows protected your PC": choose More info, then Run anyway. If your antivirus removes the exe, `start.bat` starts the same thing in a terminal window, which stops Tsumugi when you close it.

**From source:** clone this repository and double-click `start.bat`. It sets up the backend, builds the frontend if it is missing or out of date, and starts the server. The first start needs an internet connection to install the packages. On macOS or Linux, run `./start.sh`; everything except the Windows game tools works there.

Start it from the desktop session, not over ssh, since it launches the game. To open Tsumugi on a phone or another computer in your network, use Copy link for another device in the icon's menu; `start.bat` and `start.sh` list the links in the terminal. Each link carries the access token, so share it only with people you trust. Windows Firewall may ask for access on the first start: allow private networks only. The server listens on the local network over plain HTTP: do not expose it to the internet.

To update, quit Tsumugi first: while the old version runs, starting the new one only opens the old one. Then `git pull` or unpack the new zip into a new folder, and start it again.

Settings live in `GT_CONFIG_DIR` (default `%APPDATA%\GameTranslator`) and projects in `GT_WORKSPACE` (default `%LOCALAPPDATA%\GameTranslator\workspace`), both outside the program folder, so an update keeps them.

## Develop

```
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt   # Windows: backend\.venv\Scripts\
cd frontend && npm ci
```

```
cd backend && .venv/bin/python -m pytest -n auto   # backend tests, in parallel
cd frontend && npm test                            # vitest
cd frontend && npm run build                       # tsc -b + vite build
cd frontend && npm run lint                        # oxlint
cd frontend && npm run e2e                         # Playwright smoke (builds first)
python backend/main.py --no-browser                # start the server
```

## Layout

```
backend/    FastAPI, SQLAlchemy, SQLite: engines, import, pipeline, runners, patching
frontend/   React, Vite, Tailwind, Lucide
tools/      bundled Windows tools (see tools/README.md)
packaging/  what release.sh needs to build the release zip
docs/       design specs and plans, test results, known limits
AGENTS.md   hand-off notes and the owner's working rules
```

## Bundled tools

Tsumugi ships third-party binaries, each under its own license:

| Tool | License |
|---|---|
| [KirikiriTools](https://github.com/arcusmaximus/KirikiriTools) (`Xp3Pack`, `KirikiriDescrambler`, `version.dll`) | MIT |
| Cxdec_Tools by bfloat16 | MIT |
| [GARbro-Mod](https://github.com/crskycode/GARbro) console, a fork of [GARbro](https://github.com/morkt/GARbro) | MIT; its libraries are listed in `tools/GARbro/LICENSES-libraries.txt` |
| [msg-tool](https://github.com/lifegpc/msg-tool), from [our fork](https://github.com/reAlpha39/msg-tool) | GPL-3.0 (source on the release page) |
| [KrkrPatch](https://github.com/crskycode/KrkrPatch) | GPL-3.0 (source included) |
| [xp3-brute](https://github.com/xmoezzz/xp3-brute), from [our fork](https://github.com/reAlpha39/xp3-brute) | GPL-2.0 (source on the release page); it includes [Unicorn](https://github.com/unicorn-engine/unicorn) |

A release zip also holds Python (PSF license) and the Python packages the backend uses, each with its license in `python\Lib\site-packages`. `Tsumugi.exe` starts through the launcher from [distlib](https://github.com/pypa/distlib) (PSF license), with Tsumugi's icon in place of its own (`packaging/exe_icon.py`).

Tsumugi's readers for BGI, AdvHD, Yu-ris, Artemis and Kirikiri `.scn` scripts follow `VNTextPatch` from [VNTranslationTools](https://github.com/arcusmaximus/VNTranslationTools) (MIT, `tools/LICENSE-VNTranslationTools.txt`); the program itself is not included.

Which tool runs when, versions, checksums, license files and our changes are in [tools/README.md](tools/README.md).

## License

Tsumugi's own code is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. It comes with no warranty. See [LICENSE](LICENSE).

The bundled tools are separate programs under the licenses listed above.

## Scope

Japanese to English, one game per project. No `.tjs` code strings and no image translation. Use it on games you own.
