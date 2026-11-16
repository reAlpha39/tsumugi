# Tsumugi

Tsumugi is a local tool that translates Japanese visual novels into English and ships the result as a drop-in game patch. It runs on Windows.

It is built around agents. Agents draft, review, check and fix the lines, and lines that come through clean are accepted and shipped without per-line approval. You handle the exceptions: you approve the setup once, clear the Triage queue, spot-check a sample, and play-test in the game.

For a walkthrough from a new project to a patch in the game, see [USAGE.md](USAGE.md).

## What it does

- **Extract:** pulls the scripts out of the game with bundled tools (or a runtime dump or an agent, for Kirikiri) and imports every line with its speaker. Re-extracting never loses translations.
- **Reference:** a style guide, characters and glossary per project, with optional VNDB import.
- **Translate:** a pipeline of agent stages (draft, review, fluency, QC, auto-fix, re-review, escalate), each on a runner you pick: the `agy` CLI or any OpenAI-compatible API. Clean lines are accepted automatically; the rest go to Triage.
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

## Requirements

- Windows 10 or 11 (the bundled tools and the game launcher are Windows only)
- Python 3.12 or newer
- Node.js and npm (the frontend is built on first start)
- .NET Framework 4.8 (for VNTextPatch and GARbro)
- At least one runner: `agy`, signed in, or an OpenAI-compatible API key

## Run it

On Windows, double-click `start.bat` (from the desktop session, not over ssh, since it launches the game). On macOS or Linux, run `./start.sh`; everything except the Windows game tools works there.

The script sets up the backend, builds the frontend and starts the server. Open one of the URLs it prints; each carries the access token. Restart the server after a `git pull`.

Settings live in `GT_CONFIG_DIR` (default `%APPDATA%\GameTranslator`) and projects in `GT_WORKSPACE`.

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
docs/       design specs and plans, test results, known limits
AGENTS.md   hand-off notes and the owner's working rules
```


## Bundled tools

Tsumugi ships binaries from [KirikiriTools](https://github.com/arcusmaximus/KirikiriTools) (`Xp3Pack`, `KirikiriDescrambler`, `version.dll`), [VNTranslationTools](https://github.com/arcusmaximus/VNTranslationTools) (`VNTextPatch`, with our changes for BGI and AdvHD), [Cxdec_Tools](https://github.com/1F1E33-float32/Cxdec_Tools), the [GARbro](https://github.com/morkt/GARbro) console and [xp3-brute](https://github.com/xmoezzz/xp3-brute). All are MIT licensed; `xp3brute.exe` statically links [Unicorn](https://github.com/unicorn-engine/unicorn) (GPL-2.0). SiglusEngine support uses the `siglus-ssu` Python package. Versions, checksums, licenses and our changes are in `tools/README.md`.

## Scope

Japanese to English, one game per project. No `.tjs` code strings and no image translation. Use it on games you own.
