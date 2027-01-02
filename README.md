# Tsumugi

Translates Japanese visual novels into English and builds a patch for your game. You use it in your browser.

AI agents translate, review and polish the whole script. You look at the few lines they are unsure about, then play.

![The Pipeline page during a run: a live log shows each line the agents rewrote or flagged, and why](docs/images/pipeline.png)

## How it works

**1. Add your game.** Point Tsumugi at the game folder. It finds the engine and reads the scripts.

**2. Set up names and style.** Agents suggest the characters, a glossary and a style guide, so names stay the same through the whole game. You accept, edit or reject each suggestion.

![The Characters page: a character's English name, speaking style and lines](docs/images/characters.png)

**3. Run the translation.** Agents translate, review and fix every line, and write down why they changed something. Tsumugi accepts lines without problems automatically. You can pause, stop and continue at any time.

**4. Check the unsure lines.** These wait for you in Triage, each with its scene and the reason it is there.

![The Triage page: a line the reviewer flagged, with the reason, the scene around it and a box to edit the English](docs/images/triage.png)

**5. Install the patch and play.** Tsumugi builds the patch and puts it into the game. Uninstall brings the original files back.

Overview shows how far each route is and what is waiting for you.

![The Overview page: a map of the game's routes with the progress of each](docs/images/overview.png)

## What you need

- Windows 10 or 11, with .NET Framework 4.8 or newer (current Windows already has it)
- A Japanese visual novel made with one of the [supported engines](#supported-engines)
- Access to an AI, through one of these:
  - the **Codex** command-line tool (`codex`), signed in
  - the **AGY** command-line tool (`agy`), signed in
  - an **API key** for any OpenAI-compatible service

The game's text is sent to the AI you pick, and its provider may charge you or count it against your plan.

## Install

1. Download the zip from [Releases](https://github.com/reAlpha39/tsumugi/releases) and unpack it.
2. Double-click `Tsumugi.exe`.
3. Tsumugi opens in your browser.

Closing the browser tab does not stop Tsumugi. Use its tray icon, near the clock, to open it again or quit.

If Windows shows "Windows protected your PC", choose **More info**, then **Run anyway**. It warns you because the program is not code-signed.

## Your first translation

1. On the Projects page, click **New project**, choose the game folder and follow the steps to get its scripts.
2. Open **Settings > Runners** and add your AI. Tsumugi calls it a runner. For Codex or AGY, also set the tool's path in **Settings > Host and access**.
3. In **Settings > Pipeline**, pick that runner for Draft, and for Review if you want a second look at every line.
4. Open **Reference**, click **Run Reference**, and go through the suggestions.
5. Open **Pipeline** and click **Run pipeline**. To try a small part first, group the scripts into routes under **Reference > Routes** and run one route.
6. Clear **Triage**, then open **Patch**: Build, Install, Launch.

The [user guide](USAGE.md) explains every step and setting.

## Supported engines

Tsumugi finds the engine when you add the game. To check before that, look for these files in the game folder or a folder inside it. They are only a hint, because other engines use some of the same file names.

| Engine | Files |
|---|---|
| Kirikiri / Kirikiri Z | `.xp3` |
| BGI / Ethornell | `.arc` |
| Yu-ris | `.ypf` |
| Artemis | `.pfs` |
| SiglusEngine | `Scene.pck` |
| AdvHD | `.arc` |
| Hibiki (`CucumberEngine`) | `.dat` |
| CatSystem2 | `scene.int` |
| NScripter2 | `.ns2`, or `root.lua` and `system.lua` |
| TyranoScript | `resources\app.asar` |

Some games protect their files in a way Tsumugi cannot open. [Engine details](#engine-formats) lists what it reads and builds for each engine.

## Good to know

- It translates from Japanese to English only, one game per project.
- Text inside pictures stays Japanese, and so does text in a Kirikiri game's `.tjs` code.
- Use it on games you own.

## Use it from your phone

Click the tray icon, choose **Copy link for another device**, and open the link on a phone or computer in the same network. If Windows Firewall asks, allow private networks only.

The link works like a password, so share it only with people you trust. The connection is not encrypted, so never open Tsumugi to the internet.

## For developers

### Run from source

You need Python 3.12 or newer, Node.js and npm.

- **Windows:** clone the repository and double-click `start.bat`.
- **macOS or Linux:** run `./start.sh`. Everything works except the Windows game tools.

To update, stop Tsumugi, run `git pull` and start it again.

A start from a git checkout keeps its data in `%LOCALAPPDATA%\Tsumugi`. `GT_CONFIG_DIR` sets another data folder and `GT_WORKSPACE` another folder for the projects.

### Set up and test

Set up:

```
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt   # Windows: backend\.venv\Scripts\
cd frontend && npm ci
```

Run and test:

```
python backend/main.py --no-browser                # start the server
cd backend && .venv/bin/python -m pytest -n auto   # backend tests, in parallel
cd frontend && npm test                            # vitest
cd frontend && npm run build                       # tsc -b + vite build
cd frontend && npm run lint                        # oxlint
cd frontend && npm run e2e                         # Playwright smoke (builds first)
```

### Folders

```
backend/    FastAPI, SQLAlchemy, SQLite: engines, import, pipeline, runners, patching
frontend/   React, Vite, Tailwind, Lucide
tools/      bundled Windows tools
packaging/  what release.sh and the release workflow need to build the release zip
docs/       design specs and plans, test results, known limits
AGENTS.md   hand-off notes and the owner's working rules
```

### Engine formats

| Engine | Reads | Patch |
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

## License

Tsumugi is free software under the GNU General Public License, version 3 or any later version. It comes with no warranty. See [LICENSE](LICENSE).

It ships with third-party tools, each under its own license. [tools/README.md](tools/README.md) lists them.
