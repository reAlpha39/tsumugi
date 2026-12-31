# One portable data folder

Status: direction approved by the owner on 2026-12-31 (data beside the exe, in the way LunaTranslator does it). Reviewed by a fresh Opus reviewer the same day ("ready after changes"); this text holds the changes, and the last section lists them.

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
    settings.json, tsumugi.log, tsumugi.lock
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
- **`Project.extracted_dir`** is stored relative to the project's folder when it lies in the same workspace, with `/`: `dump`, or `../dc5fl/dump` for another project's. Anything outside stays a full path. Two functions in `app/projects.py` do it: one gives the full path of a stored value, one the value to store.
  - Writers: `create_project`, `dumping.finish_dump`, the import after an extract job (`extracting.py`), `update_game`.
  - Readers: the same dump and extract code, `delete_project`'s overlap check, `run_import`, `update_game`, and `project_out`. The API answers and takes full paths as before, so the frontend does not change.
- `open_db` rewrites a full path that lies in the workspace, beside its other upgrades. That covers a workspace the user chose, which the copy below does not touch.
- `game_path` stays a full path: the game is not part of the data. So do the archives a Yu-ris project was extracted from (`source/archives.json`), which lie in the game folder.
- Paths in old job logs stay. They are only shown.

`live_pids.json` leaves the data folder for the computer's temp folder, under a name made from the data folder's path. The next start kills the processes it lists, and after a move to another computer those numbers belong to other programs.

## One start, one lock

`main.py` has two ways to start, `--tray` (from `Tsumugi.exe`) and the terminal (from `start.bat`). Both now do the same first steps:

1. Make the data folder and take `tsumugi.lock` in it. When Windows refuses to write there, for example under `C:\Program Files`, end with "Tsumugi cannot write to <folder>. Move the Tsumugi folder to another place, such as C:\Tsumugi or another drive."
2. **The lock is held by another start:** it is the same data. Open the page of that server, or wait up to 15 s for one that still starts or closes, as the tray start does today.
3. **The lock is ours:** copy the old data if it is there (next section), then read the settings. When something answers on the port now, it has other data, or it is an older build: end with "Port N is used by another program or another copy of Tsumugi. Close it and start again." A matching token would prove nothing, because the copy takes the token along.

The process holds the lock until it ends. `tray.hold_lock` gets a `fcntl` branch, so macOS and Linux behave the same and the tests run the real lock.

## The first start copies the old data

`app/core/old_data.py`, called in step 3 above, in the server process. The launcher needs no part in it, because the data folder itself is never renamed.

**When:** the data folder has neither `settings.json` nor `projects`, and the old settings folder has a `settings.json`. Nothing happens when both `GT_CONFIG_DIR` and `GT_WORKSPACE` are set, which the backend tests and e2e do, so they can never copy a real workspace. With `GT_WORKSPACE` alone, the settings are copied and the projects are not.

**Already copied elsewhere:** the old settings folder holds a `copied-to.txt` that names another data folder. Then an empty app would look like lost projects, and a second copy would bring back the projects of the first day and look right. So it says "Your settings and projects were already copied to <folder>" and asks whether to start empty here. No, which is preselected, ends the start. The text also says to move that folder here to go on with it, or to delete `copied-to.txt` to copy the old data once more. `Tsumugi.exe` asks in a window, `start.bat` in its terminal, and no terminal counts as No.

**Steps:**

1. Take `tsumugi.lock` in the old settings folder, which the tray start of v0.1.0 holds while it runs. When it is held, or something answers on the port in the old settings, end with "An older Tsumugi still runs. Quit it and start again." An old server would write into databases while they are copied.
2. Say what is copied, where to, and that it can take some minutes: a message box from `Tsumugi.exe`, which has no window, and a line in the terminal otherwise.
3. When the old settings point at the old default workspace, and it exists: delete a leftover `projects.partial` and copy the whole workspace to it. The `project.db-wal` files belong to it: both ways to quit leave the last changes in them.
4. In each copied `project.db`, by plain `sqlite3`, make `extracted_dir` relative when it lies in the old workspace. A database that cannot be read was damaged before; it is copied as it is and named in the log.
5. Write `settings.json.tmp`, without `workspace_root` when it was the old default, and `copied-to.txt` in the old settings folder.
6. Check the port again, then rename `projects.partial` to `projects` and `settings.json.tmp` to `settings.json`. Windows refuses to rename a folder while a virus scanner has one of its new files open, so the first rename is tried again for some seconds.

**A stop in the middle:** before the two renames, the next start copies again, since `copied-to.txt` then names its own folder. Between them, `projects` and `settings.json.tmp` exist without `settings.json`, and the next start does the last rename.

**When a step fails** (disk full, a file that cannot be read), `projects.partial` is deleted, read-only files too, and the start ends with a message that names the reason and says that the old data is unchanged. It never goes on with an empty app.

**The old folders are never changed or deleted**, apart from `copied-to.txt` and an empty `tsumugi.lock`. An older build keeps working on its own data.

## Saving `settings.json`

Written to `settings.json.tmp`, flushed to the disk, and then put in place with `os.replace`. Today a crash in the middle of a save can leave half a file, and the server then does not start.

## The zip and the launcher

- `release.sh` puts everything but `Tsumugi.exe` and `README.md` into `app`, names the top folder `Tsumugi` instead of `tsumugi-<version>`, and points the links of the top `README.md` and of `USAGE.md` to the new places. The zip keeps its name.
- `packaging/host.rs` loads `app\python\python313.dll` and runs `app\python\launcher.py`. Its error text said to unpack into a new folder; it now says to put the zip's `app` folder beside the exe. `launcher.py` starts `app\python\TsumugiServer.exe app\backend\main.py`. The `._pth` file is relative to `python` and does not change.

**Update, as the README says it:** quit Tsumugi, unpack the new zip somewhere else, delete the old `app`, move the new `app`, `Tsumugi.exe` and `README.md` in. Not "unpack over the folder": the zip holds a `Tsumugi` folder, so that can make `Tsumugi\Tsumugi`, which starts empty.

**Backup, as the README says it:** quit Tsumugi and copy `data`. Not while it runs: the databases are open. Projects in a workspace chosen in Settings are not in `data`, so that folder is copied too.

## Limits to write down

- **Another computer:** API keys are entered again. A project whose game lies elsewhere needs its game folder set again, and Tsumugi refuses that while the project's patch is installed (12 of the owner's projects). Uninstall first, or keep the same game path. A Yu-ris project then also needs Extract with bundled tools again.
- `data` holds the access token. A backup is private, and a folder that a cloud service syncs is a bad place for it.
- An older build does not see what is done after the copy, and the other way round. A workspace the user chose is shared by both, and an older build no longer finds the extracted scripts of its projects.
- API keys are kept per computer, not per copy: removing a runner in one copy removes its key for the others.
- A server started by an older `start.bat` that listens on another port than its settings name, or not on 127.0.0.1, is not noticed. Quit it before the first start.
- The old folders take space until the user deletes them (2.4 GB on the owner's server).
- An update put over the old `app` without deleting it leaves old program files behind.
- A file whose new path passes 259 characters ends the first start with a message that asks for a shorter place.

## Not built

- **Deleting stale program files at a start.** It was in the outline given to the owner. It would need a list of shipped files and code that deletes everything else in `app`, where a user may have put tools of their own. Deleting `app` by hand does the same.
- A self-updater, a Backup button, a `--userconfig` option (`GT_CONFIG_DIR` does it), a move of a workspace the user chose.

## Tests

- **Folders:** each rule of `config_dir()`; a release without `TsumugiServer.exe`; `workspace_root` saved only when it is not the default.
- **Moved data:** a data folder with a project whose scripts are its own and one whose scripts are another project's is moved, and both still find them.
- **`extracted_dir`:** upgraded by `open_db`; outside paths untouched; the API answers a full path; the stored value after Finish dump, an extract job and a change of the game folder; delete.
- **Start:** the lock held by a running server opens its page; the lock free and a Tsumugi on the port, also an old build with the same token, ends the start; a folder that cannot be written.
- **Copy:** token, runners and projects arrive and the old folders stay the same; rows that are only in `-wal`; a workspace the user chose; no old workspace; `GT_WORKSPACE` alone and both variables; a port in use; the old lock held; a full disk; a damaged database; a rename refused for a moment; a read-only file in a leftover; a stop before, between and after the renames; `copied-to.txt` naming another folder, answered with yes and no.
- **Windows, by hand:** the real zip from `release.sh`, with `GT_CONFIG_DIR` cleared, `APPDATA` and `LOCALAPPDATA` in a throwaway folder and another port in the old settings, so that no real data is touched and no real `copied-to.txt` is written: first start with old data up to the running server, Quit, move the whole folder, start again, unpack a second zip over it, `app\start.bat` with `TsumugiServer.exe` removed.

## What the review changed

| Finding | Change |
|---|---|
| An unpacked second copy started empty without a word | It asks, and No is preselected |
| A token check would open an old build as if it were the same data | The lock decides; both ways to start hold it |
| "Stop" could be built as "skip the copy"; a tray server on another port was missed | It ends the start; the old lock is taken too; the port is checked twice |
| A crash near the end could keep old projects or lose the marker | Everything is written first, then two renames |
| The launcher would hold the lock the server needs | The copy runs in the server process |
| Damaged databases or a missing workspace stopped every start | Copied as they are; skipped |
| `GT_WORKSPACE` alone lost the settings | Settings are copied |
| `-wal`, refused renames, read-only files | Named, retried, handled |
| Backup text missed a chosen workspace; Yu-ris keeps game paths | README and limits |
| Process numbers could kill other programs after a move | `live_pids.json` leaves the data folder |

Left out, as the review suggested: the token check, a separate write test and `PRAGMA quick_check`, which reports a database without its `-wal` rows as sound.
