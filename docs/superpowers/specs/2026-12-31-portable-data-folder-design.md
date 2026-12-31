# One portable data folder

Status: direction approved by the owner on 2026-12-31 (data beside the exe, in the way LunaTranslator does it). This text is the draft for review.

Replaces the folder rename of commit `1044f35b` on this branch (`app/core/old_folders.py`). The "Tsumugi" titles of that commit stay.

## Why

The owner wants project data that is easy to back up, that can be carried to another place, and a folder that does not look cluttered. Today settings lie in `%APPDATA%\GameTranslator` and projects in `%LOCALAPPDATA%\GameTranslator\workspace`, two hidden folders. The release zip has 11 entries at its top level. Moving the projects breaks those that store a full path to their scripts: 37 of the 54 on the owner's server (34 to their own `dump`, 3 to the `dump` of another project).

## The folders

The release zip:

```
Tsumugi\
  Tsumugi.exe
  README.md
  data\            made at the first start, never in the zip
    settings.json, tsumugi.log, tsumugi.lock, live_pids.json
    projects\<slug>\project.db, dump\, source\, build\, ...
  app\
    python\ backend\ frontend\ tools\ start.bat start.sh USAGE.md CHANGELOG.md LICENSE
```

**Where data lies**, first match wins (`config_dir()`):

1. `GT_CONFIG_DIR`.
2. Release zip: `data` beside `Tsumugi.exe`. A release is known by its `python` folder in `app`, which a git checkout does not have. `TsumugiServer.exe` is not the sign, because an antivirus may remove it, and `app\start.bat` must then still find the same data.
3. Git checkout: `%LOCALAPPDATA%\Tsumugi` (macOS and Linux: `~/.local/share/Tsumugi`). Not inside the checkout: `git clean -fdx` would delete it, each worktree would have its own, and the repo is public while `settings.json` holds the access token.

**Where projects lie** (`default_workspace()`): `GT_WORKSPACE`, else `projects` in the data folder.

The owner's server runs from a git checkout, so it gets the user variable `GT_CONFIG_DIR=D:\Tsumugi\data`.

## Nothing inside the data folder is stored as a full path

- **`workspace_root`** is written to `settings.json` only when it is not the default. A folder the user chose in Settings stays a full path.
- **`Project.extracted_dir`** is stored relative to the project's folder when it lies in the same workspace: `dump`, or `..\dc5fl\dump` for another project's. Anything outside stays a full path. Every reader goes through one function, `extracted_path(ctx, project)`; the API still answers and takes full paths, so the frontend does not change.
- `open_db` rewrites a full path that lies in the workspace once, beside its other upgrades. That covers a workspace the user chose, which the copy below does not touch.
- `game_path` stays a full path: the game is not part of the data.
- Paths in old job logs stay. They are only shown.

## The first start copies the old data

`copy_old_data()` runs before the settings are read and before the log is opened: in `packaging/launcher.py` for `Tsumugi.exe`, in `main.py` for `start.bat`.

**When:** the data folder has no `settings.json`, the old settings folder has one, it holds no `copied-to.txt`, and `GT_WORKSPACE` is not set. (The backend tests and e2e set both variables, so they can never copy a real workspace.)

**Steps:**

1. Take `tsumugi.lock` in the new data folder (Windows). When another start holds it, say that the copy is under way and end.
2. When something answers on the port in the old settings, stop: a server that still runs would write into databases while they are copied.
3. Say what happens and how large it is: a message box from `Tsumugi.exe`, which has no window, and a line in the terminal otherwise.
4. Copy the old workspace to `projects.partial`, when the old settings point at the old default place. A workspace the user chose is left where it is.
5. In each copied `project.db`, by plain `sqlite3`: make `extracted_dir` relative when it lies in the old workspace, and run `PRAGMA quick_check`.
6. Rename `projects.partial` to `projects`.
7. Write `settings.json` last, without `workspace_root` when it was the old default. Until it exists the copy is not done, and the next start begins again: a leftover `projects.partial` is deleted, a finished `projects` is kept.
8. Write `copied-to.txt` with the new path into the old settings folder.

**The old folders are never changed or deleted**, apart from that one file. An older build keeps working on its own data. `copied-to.txt` stops a second copy: without it, a later version unpacked into a new folder would bring back the projects as they were on the day of the first copy, and look right.

**When a step fails** (disk full, a file that cannot be read, a damaged database), `projects.partial` is deleted and the start ends with a message that names the reason and says that nothing was changed. It never goes on with an empty app and a new token.

## Several copies on one computer

Each copy now has its own settings and so its own access token. A start that finds a Tsumugi on its port opens it in the browser today; with another copy's token the page would refuse the login. So `joined_running` first tries its own token on `POST /api/session`:

- 204: it is the same data. Open it, as today.
- Anything else: end with "Another copy of Tsumugi uses port N. Quit it and start again."

API keys stay in Windows Credential Manager under the service name `GameTranslator`, and copies on one computer share them, as today.

## A folder that cannot be written

Before anything else, a start makes the data folder and a file in it. When Windows refuses, for example under `C:\Program Files`, it ends with "Tsumugi cannot write to <folder>. Move the Tsumugi folder to another place, such as your Documents or another drive."

## Saving `settings.json`

Written to `settings.json.tmp` and then put in place with `os.replace`, so a crash in the middle of a save cannot leave an empty file. An empty file would mean a new token and lost runner settings.

## The zip and the launcher

- `release.sh` puts everything but `Tsumugi.exe` and `README.md` into `app`, names the top folder `Tsumugi` instead of `tsumugi-<version>`, and points the links of the top `README.md` into `app`. The zip keeps its name.
- `packaging/host.rs` loads `app\python\python313.dll` and runs `app\python\launcher.py`. `launcher.py` starts `app\python\TsumugiServer.exe app\backend\main.py`. The `._pth` file is relative to `python` and does not change.

**Update, as the README says it:** quit Tsumugi, delete the `app` folder, unpack the new zip over the old folder. `data` is not in the zip, so it stays.

**Backup, as the README says it:** quit Tsumugi and copy `data`. Not while it runs: the databases are open.

## Limits to write down

- **Another computer:** API keys are entered again. A project whose game lies elsewhere needs its game folder set again, and Tsumugi refuses that while the project's patch is installed (12 of the owner's projects). Uninstall first, or keep the same game path.
- `data` holds the access token. A backup is private.
- An older build does not see what is done after the copy, and the other way round.
- The old folders take space until the user deletes them (2.4 GB on the owner's server).
- Unpacking over the old folder without deleting `app` leaves old program files behind.

## Not built

- **Deleting stale program files at a start.** It was in the outline given to the owner. It would need a list of shipped files and code that deletes everything else in `app`, where a user may have put tools of their own. Deleting `app` by hand does the same.
- A self-updater, a Backup button, a `--userconfig` option (`GT_CONFIG_DIR` does it), a move of a workspace the user chose.

## Tests

- **Folders:** each rule of `config_dir()`; a release without `TsumugiServer.exe`; `workspace_root` saved only when it is not the default.
- **Moved data:** a data folder with a project whose scripts are its own and one whose scripts are another project's is moved, and both import again. A project folder on its own is moved into another data folder and imports again.
- **`extracted_dir`:** upgraded by `open_db`; outside paths untouched; the API answers a full path; delete, change of game folder, dump and extract jobs work with it.
- **Copy:** token, runners and projects arrive and the old folders are byte for byte the same; a workspace the user chose; a port in use; a full disk; a damaged database; a stop after each step, then a new start; a second start while the copy runs; no second copy after `copied-to.txt`; nothing with `GT_WORKSPACE` set.
- **Second copy:** same token opens, another token ends with the message.
- **Windows, by hand, in throwaway folders and on another port:** the real zip from `release.sh`: first start with old data, Quit, move the whole folder, start again, unpack a second zip over it, a start from `C:\Program Files`, `app\start.bat` with `TsumugiServer.exe` removed.
