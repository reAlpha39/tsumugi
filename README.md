# Tsumugi

Translates Japanese visual novels into English and turns the result into a patch for the game. Runs on your own Windows PC and opens in your browser.

AI agents translate, review and fix the lines. Lines that come through clean are accepted automatically. You approve the setup once, look at the lines the agents could not settle, and play-test.

## How it works

1. **Extract:** reads the scripts out of the game.
2. **Reference:** agents propose a style guide, characters and a glossary. You accept, edit or reject them.
3. **Pipeline:** agents translate, review and fix every line.
4. **Triage:** you decide on the lines that need a person.
5. **Patch:** builds the patch and installs it. Uninstall puts the original files back.

[USAGE.md](USAGE.md) walks through each step.

## What you need

- Windows 10 or 11
- .NET Framework 4.8 or newer (included in current Windows)
- At least one AI runner: the `agy` CLI or the Codex CLI, signed in, or the API key of any OpenAI-compatible service. The game's text is sent to the runners you pick.

## Install

1. Download the zip from [Releases](https://github.com/reAlpha39/tsumugi/releases) and unpack it.
2. Double-click `Tsumugi.exe`. If Windows shows "Windows protected your PC", choose More info, then Run anyway: the exe is not code-signed.
3. Tsumugi opens in your browser.

Closing the browser tab does not stop Tsumugi. Use its tray icon to open it again or quit.

If your antivirus removes `Tsumugi.exe`, use `start.bat` instead. If it removes `python\TsumugiServer.exe` too, install Python 3.12 or newer first.

**To update:** quit Tsumugi, unpack the new zip into a new folder and start it. Your projects and settings are kept in:

- Settings: `%APPDATA%\Tsumugi` (change it with `GT_CONFIG_DIR`)
- Projects: `%LOCALAPPDATA%\Tsumugi\workspace` (change it with `GT_WORKSPACE`)

Up to v0.1.0 both folders were named `GameTranslator`. The first start of a newer version renames them, and an older version no longer finds your projects after that.

## Use it from a phone or another computer

Click the tray icon, choose Copy link for another device, and open the link on a device in the same network. If Windows Firewall asks, allow private networks only.

The link holds your access token, so share it only with people you trust. The connection is not encrypted: never expose Tsumugi to the internet.

## Supported engines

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

## Limits

- Japanese to English only, one game per project.
- Text in images and in `.tjs` code is not translated.
- Use it on games you own.

## Run from source

You need Python 3.12 or newer, Node.js and npm.

- **Windows:** clone the repository and double-click `start.bat`.
- **macOS or Linux:** run `./start.sh`. Everything works except the Windows game tools.

To update, stop Tsumugi, run `git pull` and start it again.

## Develop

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

Release: give the version a section in `CHANGELOG.md`, then push its tag. GitHub builds the zip and puts it in a draft release, which you publish by hand.

```
git tag v0.2.0 && git push origin v0.2.0
```

Folders:

```
backend/    FastAPI, SQLAlchemy, SQLite: engines, import, pipeline, runners, patching
frontend/   React, Vite, Tailwind, Lucide
tools/      bundled Windows tools
packaging/  what release.sh and the release workflow need to build the release zip
docs/       design specs and plans, test results, known limits
AGENTS.md   hand-off notes and the owner's working rules
```

## License

Tsumugi is free software under the GNU General Public License, version 3 or any later version. It comes with no warranty. See [LICENSE](LICENSE).

It ships with third-party tools, each under its own license. [tools/README.md](tools/README.md) lists them.
