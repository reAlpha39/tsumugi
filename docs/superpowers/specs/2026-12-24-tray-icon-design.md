# Tray icon instead of the terminal window

Owner, 2026-12-24: `Tsumugi.exe` should not open a terminal. Chosen: an icon near the Windows clock.

## What changes

- `Tsumugi.exe` opens the browser and shows an icon near the clock, and no window. A left or right click on the icon
  opens a menu: Open Tsumugi, Copy link for another device, Open log, Quit.
- `start.bat`, `start.sh` and a source checkout keep the terminal. Nothing changes on macOS and Linux.

## How

1. `Tsumugi.exe` is distlib's windowless launcher (`w64.exe` instead of `t64.exe`). It runs `packaging/launcher.py` with
   `pythonw.exe`, which is already in the zip. `packaging/exe_icon.py` replaces the launcher's icon (a rocket
   with the Python logo) with ours, in place, so nothing in the exe moves.
2. The launcher starts `python.exe backend/main.py --tray` with `CREATE_NO_WINDOW` and waits for it. The server then has a
   console that nobody sees, and every tool it starts shares that console, so none opens a window of its own. It has to be
   `python.exe`: `siglus/tool.py` starts its tool with `sys.executable`.
3. `main.py --tray` runs uvicorn on the main thread and the icon (`app/tray.py`, `ctypes`, no new package) on another.
4. The module and the icon file live under `backend/app/`, because `release.sh` copies only that folder and three files.

Changed 2026-12-27: the zip has no `python.exe` or `pythonw.exe`. `packaging/host.rs` (Rust) builds `Tsumugi.exe`, which
runs the launcher script, and `python\TsumugiServer.exe`, which takes `python.exe`'s place in point 2. Windows then shows
the name Tsumugi. `packaging/exe_resources.py` writes their icon, name and manifest.

## Rules

- **Log:** `tsumugi.log` in the config folder, appended, moved to `tsumugi.old.log` past 1 MB. It never holds the access
  token: `--tray` prints no link and turns uvicorn's access log off. Its text is UTF-8, set on the two streams only,
  because Python's UTF-8 mode would also change how the output of the tools is read. The server opens the file itself for
  its own output, since an inherited handle does not append safely while a second start writes.
- **Start:** the icon and the browser come once the server answers, so a failed start shows neither.
- **Failure:** when the server ends with an error, the launcher shows the end of what it wrote since this start (at most
  1,500 characters), except while Windows is shutting down.
- **Copy link:** the address this computer reaches its network by, or the one address the server is bound to, with the
  token as it is at the click. Off when the server only listens on this computer.
- **Quit asks first** when a job is queued, running, paused or stopping in an open project, or while a request that
  changes something (any method but GET and HEAD, so Build and Install too) is open. An open page or job stream does not
  count. The answer it starts on is No, and clicks on the icon do nothing while it asks.
- **Quit ends the process:** open requests get 3 seconds, then the icon goes and the tools are killed. The server does
  not end while a request such as a Build works, so a timer kills the tools 4 seconds after the click too. It does not leave
  through Python's normal exit, which would wait for every running model call. A separate timer ends the process
  15 seconds after the click whatever still hangs, a kill included. Every Quit exits with 0, so no error box follows.
  A job it stops is marked on the next start, as after closing the terminal.
- **Killing the tools:** `kill_live` first, then every other process on the hidden console, again until none is left.
  `kill_live` alone misses the tools that Build and the BGI extraction start (`core/tools.py`, `bgi/extract.py`); closing
  the terminal used to end those. A launched game has no console, so it keeps running.
- **Signing out or shutting down:** the hidden window gets `WM_ENDSESSION` and calls `kill_live`. Without it
  `live_pids.json` would survive the restart, and the next start would kill whatever has those numbers by then.
- **Second start:** the server holds a lock on `tsumugi.lock` in the config folder until its process ends, taken before
  the settings are read and before leftover tools are killed. A start that finds it held waits up to 15 seconds: when the
  port answers it opens the browser, when the lock frees it starts, and after that it says "Tsumugi is still starting or
  closing. Try again in a moment."
- **Explorer restart:** the icon comes back. The window behind it is a normal hidden one, since a message-only window
  does not get that notice.

## Docs

`README.md` ("Run it"), `CHANGELOG.md` and the release notes: the icon may sit behind the `^` arrow, the copied link holds
the access token, the firewall hint that only the terminal showed, and Quit before starting an updated copy, because a
second start opens the version that still runs. `docs/known-limits.md`: the cut-off `patch.xp3` below.

## Not included

- An own icon for the exe file, starting with Windows, and a notification on the first start.
- Stopping an Install cleanly. Archives and loose files are swapped in one step each, but a Kirikiri `patch.xp3` is
  copied in place. An Install still copying after the 15 seconds leaves a cut-off `patch.xp3` that Tsumugi does not take
  for its own, so it has to be deleted by hand. Closing the terminal does the same today, without asking or waiting.

## Checked before building (2026-12-24, owner's Windows box)

A small exe built the same way ran `cmd` and `powershell` calls, one of them nested: no console window in 236 looks over
2.5 seconds. The same calls without `CREATE_NO_WINDOW` showed a Windows Terminal window. On the hidden console, five
processes were gone 0.05 seconds after the kill and a windowed program kept running. A second process was refused the
lock while the first ran, and got it once the first had ended.

## Field check (owner's Windows box)

On a copy with its own settings and port. The clipboard is put back afterwards, and the owner is told before a browser
tab or the log opens on their screen.

1. The four menu actions.
2. Quit when idle, with a job stream open, during an extraction, during a Build, and during a model call that takes a
   minute (a local script as the API runner): the port closed, no child left, gone within 15 seconds, no error box, and
   Resume offered on the next start.
3. No window appears during an extraction of `rearo`, and its 248 scripts are still identical.
4. The tools that now get no input: an extraction and a Build of a BGI game and of the anemoi trial, and one harmless
   `agy` call.
5. A second start, two starts at once, a start right after Quit, and a port held by another program.
6. The icon comes back after a posted `TaskbarCreated` (Explorer itself is not restarted).
7. No token in the log, and Windows Defender finds nothing in the new exe.

The owner then tries the icon by hand, and Launch on a real game.
