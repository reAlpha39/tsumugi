# Tsumugi

Tsumugi is a local tool that translates Japanese visual novels into English and ships the result as a drop-in game patch. It targets the Kirikiri engine and runs on Windows.

It is built around agents. An agent drafts the lines, and lines that come through clean are accepted and shipped without per-line approval. You handle the exceptions: you approve the setup once, clear the "Needs you" queue, spot-check a sample, and play-test in the game.

Status: in active development, used end to end on one game (D.C.5). The draft stage, history, characters and glossary work today. The review, fluency, QC and auto-fix stages are planned; the order is in `docs/superpowers/plans/2026-10-23-master-plan.md`.

## What it does today

- Imports Kirikiri scripts into a database with speaker and order intact. Plain `.ks` scripts go through a built-in parser. Protected Kirikiri Z games (`.scn` scenes) are reached by a runtime dump and read with VNTextPatch.
- Keeps a character list and glossary, with optional import from VNDB, and names speakers automatically.
- Drafts translations through a configurable runner (an `agy` agent CLI today), in chunks, with retries and a failure ladder for blocked or stalled prompts. A live log shows each decision, and Pause and Stop work on a running job.
- Never overwrites a line a human reviewed or approved, and never loses translations when scripts are re-extracted.
- Records the history of every line (stage, author, time, note, word diff), so auto-accepted lines can be audited.
- Wraps text to the game's message box and builds an unencrypted `.xp3` patch that loads without touching the original files. It can install the patch, uninstall it and launch the game.
- Has Light and Dark themes, a Logs page for past runs, and a LAN-reachable UI behind an access token.

## Requirements

- Windows 10 or 11 (the bundled tools and the game launcher are Windows only)
- Python 3.12 or newer
- Node.js and npm (the frontend is built on first start)
- .NET Framework 4.8 (for VNTextPatch)
- An agent runner for drafting. The one in use is `agy`, signed in.

## Run it

Double-click `start.bat` from the desktop session. It creates the virtualenv, installs the backend requirements, builds the frontend if needed and starts the server. The console prints a local URL and LAN URLs, each with an access token. Open one in a browser; it sets a session cookie.

On macOS or Linux, run `./start.sh` instead. It does the same steps and passes its arguments to the server, so `./start.sh --no-browser` works. Only the Windows tools (Install, Uninstall, Launch, dump and extract) are unavailable there.

Start the server from the desktop session, not over ssh, because it launches the game. After a `git pull`, restart it. Windows Firewall may ask for access: allow Private networks only.

Install, Uninstall, Launch, dump and extract only work from the host machine.

Configuration lives in `GT_CONFIG_DIR` (default `%APPDATA%\GameTranslator`) and projects in `GT_WORKSPACE`.

## Develop

```
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt   # Windows: backend\.venv\Scripts\
cd frontend && npm ci
```

```
cd backend && .venv/bin/python -m pytest      # backend tests
cd frontend && npm test                       # vitest
cd frontend && npm run build                  # tsc -b + vite build
cd frontend && npm run lint                   # oxlint
cd frontend && npm run e2e                    # Playwright smoke (builds first)
python backend/main.py --no-browser           # start the server
```

## Layout

```
backend/    FastAPI, SQLAlchemy, SQLite: import, pipeline, runners, patching
frontend/   React, Vite, Tailwind, Lucide
tools/      bundled Windows tools (see tools/README.md)
docs/       design specs and plans, one pair per finished part
AGENTS.md   hand-off notes and the owner's working rules
```

## Docs

- `docs/superpowers/specs/2026-10-21-game-translator-design.md`: the v1 design
- `docs/superpowers/plans/2026-10-23-master-plan.md`: order and status of every part
- `AGENTS.md`: current state, test commands, standing rules, known limits

## Bundled tools

Tsumugi ships binaries from [KirikiriTools](https://github.com/arcusmaximus/KirikiriTools) (`Xp3Pack`, `KirikiriDescrambler`, `version.dll`) and [VNTranslationTools](https://github.com/arcusmaximus/VNTranslationTools) (`VNTextPatch`). Both are MIT licensed. The versions, checksums and licenses are in `tools/`.

## Scope

Kirikiri only, one game at a time, no encrypted-archive cracking, no `.tjs` code strings, no image translation. Use it on games you own.
