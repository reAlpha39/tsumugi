"""Let an agent extract (spec 2.6): the agy CLI works out how to get this game's story scripts into
<workspace>/<slug>/dump/, as an `extract` job. The game folder is read-only for the agent by instruction only: the
app lists it before and after and reports any change. The app also logs the agent's downloads with their SHA-256,
shows its notes as the job's decision, and imports what it left in dump/."""

import logging
import queue
import subprocess
import threading
import time
from collections.abc import Iterable, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update

from app.msg_tool import MSG_TOOL
from app.xp3brute import XP3BRUTE
from app.agy_stream import describe
from app.assistant.scrub import scrub
from app.api.projects import _project_lock, import_error_body, run_import
from app.core import proc as procs  # not `proc`: that is what this module calls its subprocess
from app.core.agy import NO_AGY, resolve_agy
from app.core.config import RunnerConfig, Settings
from app.core.secrets import get_key
from app.db.models import Job, Project
from app.db.session import INTERRUPTED_STATUSES  # the statuses of a job that is still live
from app.dumping import count_scripts, dump_dir, seed_dump_from
from app.engines import extraction_refusal
from app.extract_checks import after_run_events
from app.engines.kirikiri.adapter import OVERRIDE_DIR, KirikiriAdapter, _sha256
from app.project_paths import full_extracted, stored_extracted
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id
from app.translation.events import record
from app.translation.runners import ApiRunner
from app.extract_agent.launch_lock import launch_lock
from app.extract_agent.paths import Roots
from app.extract_agent.tools import ToolContext
from app.translation.pipeline import _fails_job_on_error, _finish_job, _locked_job

STAGE = "extract"
EXTRACT_TIMEOUT_S = 1800
TIMED_OUT = f"The agent timed out after {EXTRACT_TIMEOUT_S // 60} minutes and was stopped."
POLL_S = 1.0  # how often the output is committed and the timeout and a Stop are checked
KILL_WAIT_S = 10  # how long the end of a run waits for agy to exit and for its last output
OUTPUT_MAX = 2000
NOTES_MAX = 4000
AGENT_DIR = "agent-extract"
DOWNLOADS = "downloads"
NOTES = "extract-notes.md"
PROMPT = "Follow INSTRUCTIONS.md in the current folder."

# Extends spec 2.6: the agent starts from tools known to fit instead of searching the web.
KNOWN_TOOLS = """\
| Tool | What it's good for | Notes |
| :--- | :--- | :--- |
| Cxdec_Tools (bundled) | Static unpack of Wamsoft Hxv4 archives, key from the game exe, real names where it can recover them | MIT. No game run. Tested on D.C.5 FL. Start here for archives marked "names hidden". |
| GARbro console (bundled) | Static unpack for the many schemes GARbro knows by game, picked from the exe in the game folder; reads the archive in place | MIT. Tested on JK Trouble (old CxEncryption). Cannot recover `Hxv4` names. |
| msg-tool (bundled) | Static unpack of a whole archive; knows other games than GARbro, some only by their title | [Our build](https://github.com/reAlpha39/msg-tool), GPL-3.0. Exits 0 even when it fails: read its last line. For archives with visible names; for hidden names Cxdec_Tools recovers more. |
| xp3-brute (optional) | Unpack using the game's own decryption module | The owner may have installed it. Run on a copy of the game files. |
| `version.dll` dump mode (KirikiriTools, bundled) | Runtime dump with real names | Only files the game opens (2.2). Proven on D.C.5. |
| [KrkrExtractForCxdecV2](https://github.com/YeLikesss/KrkrExtractForCxdecV2) (AGPL-3.0) | Whole-archive unpack for Wamsoft KrkrZ CxdecV2 / `Hxv4` games (2021.11+), plus runtime filename-hash logs | D.C.5's scheme. Its README: names can be incomplete, one archive at a time, tested on Windows 7 only, and the game's encryption authentication must be removed first. Untested here. Needs the game running and clicks in its dialogs, so it is out of scope here. |
| [KrkrDump](https://github.com/crskycode/KrkrDump) (GPL-3.0) | Runtime dump through a loader and a JSON config | Only files the game opens. |
| [KrkrzExtract](https://github.com/xmoezzz/KrkrzExtract) | Next-generation KrkrExtract | On D.C.5 it dumped only startup files (`krkrz_dump\\`, before this design). |
| [FreeMote](https://github.com/UlyssesWu/FreeMote) | PSB / `.scn` decompile and inspection | For checking `.scn` files, not extraction; the importer reads `.scn` itself. |"""

_INSTRUCTIONS = """\
# Get this game's story scripts out

Work out how to get this game's story scripts out, and do it. Do not play the game.

## Goal

- The story scripts (`.ks` or `.scn`), decrypted and under their real file names, in {dump}
- `{notes}` in this folder: what you tried, what worked and why, and anything left undone (for example "only Dump \
by playing can get the rest").

## The game

- Game folder: {game}
- Game executable: {exe}
- Engine: {engine}
- Archives, in load order, as the app read them ("names hidden": most entries have no file extension, so the index \
does not say which entries are the scripts):
{archives}

## Rules

- Your working folder is {agent_dir}.
- The game folder is read-only. Do not create, change or delete anything in it. The app lists it before and after \
your run and reports every difference.
- You may use {tools}, and tools you download yourself. Put every download in {downloads}.
- Do not change {tool_dirs}; copy what you need into your working folder. Write only in {agent_dir} and {dump}.
- Put the scripts directly in {dump}, one file per name; when archives share a name, keep the one from the later \
archive in the list above.
- Record every download in {notes}: URL, file name, SHA-256 and why.
- You have {minutes} minutes. Then the app stops you.

## Start here

The owner may have tried Extract with bundled tools already; if GARbro, msg-tool and Cxdec_Tools fail here too, try \
xp3-brute, then the known-tools table and the web.

1. For an archive whose names are visible, try GARbro first. Make a folder under the working folder, and run \
`"{garbro}" "<archive>"` to list it. Then, from that folder, run `"{garbro}" "<archive>" <entry> ...` with the script \
entries. GARbro writes into the current folder, so never run it from the game folder. `<archive>: unknown format` \
means GARbro does not know this game. Then run `"{msg_tool}" unpack --xp3-no-mdf-decompress --xp3-no-simple-crypt \
"<archive>" "{msgtool_out}\\<archive name>.x"` (skip it if that file does not exist): it unpacks the whole archive into \
`{msgtool_out}\\<archive name>`, without the `.x`. It failed if `Error:` is not 0 in its last line. If the game is in \
the list `"{msg_tool}" unpack --help` prints for `--xp3-game-title`, add that option and its value.
2. For an archive marked "names hidden", run Cxdec_Tools (the steps below).
3. Whichever tool extracted the files, check them before copying to {dump}: a `.scn` starts with `PSB` or `mdf`; \
a `.ks` reads as text, after KirikiriDescrambler on a copy if it starts with `FE FE`. \
If the check fails, record it in {notes} and try the next tool.

Cxdec_Tools steps:

C1. Make `{cxdec_in}` and copy the game exe and one archive into it. Try `data.xp3` (or the `data*.xp3` archives) \
first, one archive at a time; remove the previous copied archive before trying another. If none yields scripts, try \
the smallest other archive marked "names hidden", one at a time, stopping at the first that yields scripts. Image, \
voice and sound archives are not needed. Copy real files, \
not links or junctions. Never point the tool at the game folder: it reads the folder given and its output would hold \
every archive, potentially gigabytes.
C2. Run `"{cxdec}" recover xp3hnp "{cxdec_in}" "{cxdec_out}"`. `xp3hnp` is the hash domain (the default seed of \
these games). The last log line is `final summary ... restored_files=N unrestored_files=M`.
C3. Output is under `{cxdec_out}`, in `<archive name>/<path inside the archive>`. Named files keep their path \
(for example `data.xp3/scn/5fd_aik19610325b.ks.scn`); unnamed files have no extension.
C4. After the check in step 3 passes, copy story scripts flat into `{dump}`, one file per name, choosing by name and size. On D.C.5 FL (the only game \
tested), the story scripts are `.ks.scn` files under `scn/`; `main/*.ks` and other system scripts are not story.
C5. Check for scenes left unnamed: a file with no extension whose first four bytes are `PSB\\0` or `mdf\\0` is \
possibly a scene. Say how many in {notes}; if any, say that running the game (not offered yet) or Dump by playing \
can name them.
C6. Leave `cxdec-in`, `cxdec-out` and `msgtool-out` in place: the app counts what they hold and then removes them.

If `recover` fails (an error, `restored_files=0`, or no scripts), try `dump <input_dir> <output_dir>` on the same \
input; it has no names but shows whether the key works. Record both results and their last log lines in {notes}, \
then try xp3-brute.

4. If GARbro and Cxdec_Tools both fail, run xp3-brute (`{xp3brute}`) on a copy. If that file does not exist, skip this step and say so in {notes}. Make `{xp3brute_in}` and copy into it the game exe, every `*.dll` and `*.tpm` at the top of the game folder, the `plugin` folder's `*.dll` and `*.tpm` (keep the `plugin` folder), and one archive (`data.xp3` first). Run `"{xp3brute}" unpack "<copied archive>" "{xp3brute_out}\\<archive name>" --exe "<copied exe>" --filter-exe "{xp3brute_in}" --no-hx-name-bootstrap --no-progress`. It emulates the game's own decryption module; the last line reads `summary total=N solved=S unresolved=U`. (If an archive's segments are already unencrypted raw/zlib, `"{xp3brute}" extract-raw "<copied archive>" "{xp3brute_out}\\<archive name>"` unpacks them without emulation.) Then check the files as in step 3.

## When to stop early

Stop and finish once all of these hold:

- GARbro prints `<archive>: unknown format` for the archives that hold the scripts;
- msg-tool, on those of them with visible names, ends with an `Error:` that is not 0;
- Cxdec_Tools fails with `salt pointer pattern not found` (it does not know this game's encryption: not Hxv4), or \
restores no scripts;
- xp3-brute fails to get scripts out;
- no tool in the known-tools table below, and no ready-made tool you find on the web that names this game or its \
encryption, gets scripts out on its first try. Spend at most about 10 minutes on this.

Then do not write your own archive reader or decryptor, and do not go looking for a script language to write one \
in: rebuilding a game's encryption by hand does not finish in {minutes} minutes. Write {notes} with what each tool \
printed (its last log lines), which archives you tried, and that Dump by playing (or GARbro's window with the \
encryption chosen by hand) is the way left, then finish. A short failure with clear notes is the right result here.

## Known tools

Start from these instead of searching the web. Nothing here is bundled except where noted.

{known_tools}

The `version.dll` dump mode and KrkrDump need files written into the game folder and the game played, which the \
rules forbid. This app's Dump by playing does that, so do not use those two tools here; say in {notes} that they exist.

## Bundled tools: how to use

- `GARbro\\GARbro.Console.exe` (`{garbro}`): `"{garbro}" "<archive>"` lists an archive (lines read `<size> [<offset>] \
<name>`); `"{garbro}" "<archive>" <entry> ...` extracts those entries; `-x` extracts everything, so avoid it (it \
writes every image). Output goes into the current folder, so run it with the working directory in a folder under \
your working folder. An archive it cannot open prints `<archive>: unknown format` and still exits 0.
- `msg_tool.exe`: use `unpack` as in step 1. It writes every file of the archive, images too, so give it one archive \
at a time. Always name the output folder last: without one it writes beside the archive, into the game folder.
- `xp3brute.exe` (optional, may be missing): use `unpack` on copied game files as above.
- `cxdec-tools.exe`: use `recover` as above, or `dump <input_dir> <output_dir>` to unpack without name recovery.
- `KirikiriDescrambler.exe <file>`: descrambles a scrambled `.ks` or `.tjs` text file in place.
- `Xp3Pack.exe <folder>`: packs a folder into an `.xp3`. You do not need it; the patch step uses it.
- `version.dll`: the Dump by playing dump mode goes in the game folder, so do not use it.
"""

logger = logging.getLogger(__name__)


def run_api_agent(*args, **kwargs):
    from app.extract_agent.loop import run_api_agent as run
    return run(*args, **kwargs)


def agy_command(settings: Settings, ctx: ProjectContext, game_path: Path, model: str | None = None) -> list[str]:
    agy = resolve_agy(settings.agy_path)
    if not agy:  # start_extract checked it; it is gone since
        raise ValueError(NO_AGY)
    folders = [str(game_path), str(settings.tool_dir), str(dump_dir(ctx))]
    if settings.user_tools_dir:
        folders.append(settings.user_tools_dir)
    # Unattended, as the approved design has it: nobody is there to approve each step.
    flags = ["-p", PROMPT, "--output-format", "stream-json", "--dangerously-skip-permissions"]
    return [agy, *flags, *(arg for folder in folders for arg in ("--add-dir", folder)), *(["--model", model] if model else [])]


API_TOOLS = """
## API tools

Use copy_files to copy files, write_file to write the notes, and run(program={cxdec}, args=[...]) to run Cxdec_Tools.
Use run(program={xp3brute}, args=[...]) to run xp3-brute.
Use run(program={msg_tool}, args=["unpack", "--xp3-no-mdf-decompress", "--xp3-no-simple-crypt", archive, folder]) to run \
msg-tool.
Use run(program={garbro}, args=[archive, entry, ...], cwd=<a folder under the working folder>) to run GARbro.
run starts only programs under {tool_dirs}, and programs you downloaded into {downloads} (in Approval mode each new download asks the \
owner first). Nothing else on this computer runs: python, node, cmd.exe, powershell and other system programs are \
refused, so do not probe for them.
"""


def write_instructions(ctx: ProjectContext, settings: Settings, project: Project, api: bool = False) -> Path:
    """Makes the agent's folders and writes INSTRUCTIONS.md, everything the agent is told."""
    agent_dir, game_path = ctx.dir / AGENT_DIR, Path(project.game_path)
    (agent_dir / DOWNLOADS).mkdir(parents=True, exist_ok=True)
    dump_dir(ctx).mkdir(parents=True, exist_ok=True)
    archives = KirikiriAdapter(settings).describe_archives(game_path) or ["none"]
    tools = [f"the bundled tools in {settings.tool_dir}"]
    tool_dirs = [str(settings.tool_dir)]  # the app runs what is in them later, without asking
    if settings.user_tools_dir:
        tools.append(f"the tools the user put in {settings.user_tools_dir}")
        tool_dirs.append(settings.user_tools_dir)
    garbro = settings.tool_dir / "GARbro" / "GARbro.Console.exe"
    text = _INSTRUCTIONS.format(
        dump=dump_dir(ctx),
        notes=NOTES,
        game=game_path,
        exe=project.game_exe or "not set",
        engine=project.engine,
        archives="\n".join(f"  - {line}" for line in archives),
        agent_dir=agent_dir,
        tools=", ".join(tools),
        tool_dirs=" or ".join(tool_dirs),
        downloads=agent_dir / DOWNLOADS,
        minutes=EXTRACT_TIMEOUT_S // 60,
        known_tools=KNOWN_TOOLS,
        cxdec=settings.tool_dir / "Cxdec_Tools" / "cxdec-tools.exe",
        garbro=garbro,
        xp3brute=settings.tool_dir / XP3BRUTE,
        xp3brute_in=agent_dir / "xp3brute-in",
        xp3brute_out=agent_dir / "xp3brute-out",
        cxdec_in=agent_dir / "cxdec-in",
        cxdec_out=agent_dir / "cxdec-out",
        msg_tool=settings.tool_dir / MSG_TOOL,
        msgtool_out=agent_dir / "msgtool-out",
    )
    if api:
        text += API_TOOLS.format(
            cxdec=settings.tool_dir / "Cxdec_Tools" / "cxdec-tools.exe",
            garbro=garbro,
            msg_tool=settings.tool_dir / MSG_TOOL,
            xp3brute=settings.tool_dir / XP3BRUTE,
            tool_dirs=" or ".join(tool_dirs),
            downloads=agent_dir / DOWNLOADS,
        )
    path = agent_dir / "INSTRUCTIONS.md"
    path.write_text(text, encoding="utf-8")
    return path


def snapshot(game_path: Path) -> dict[str, tuple[int, int]]:
    """The guard's view of the game folder: relative path -> (size, mtime_ns) for each top-level file and everything
    under unencrypted/. Top-level folders count by name only ("name/"), so a new one shows without its contents."""
    found = {f"{p.name}/": (0, 0) for p in game_path.iterdir() if p.is_dir()}
    for path in [*game_path.iterdir(), *(game_path / OVERRIDE_DIR).rglob("*")]:
        if path.is_file():
            stat = path.stat()
            found[path.relative_to(game_path).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return found


def diff_snapshots(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> list[str]:
    added = [f"added {rel}" for rel in after.keys() - before.keys()]
    removed = [f"removed {rel}" for rel in before.keys() - after.keys()]
    changed = [f"changed {rel}" for rel in before.keys() & after.keys() if before[rel] != after[rel]]
    return sorted(added + removed + changed)


def resolve_extract_runner(settings: Settings, project: Project) -> RunnerConfig | None:
    name = (project.stage_runners or {}).get("extract")
    if not name:
        return None
    runner = next((runner for runner in settings.runners if runner.name == name), None)
    if runner is None:
        raise HTTPException(status_code=409, detail="the extract runner is not in Settings")
    if runner.batch:
        raise HTTPException(status_code=409, detail="a batch runner cannot extract")
    if runner.type == "codex":
        raise HTTPException(status_code=409, detail="a Codex runner cannot extract")
    return runner


def start_extract(ctx: ProjectContext, settings: Settings) -> int:
    """Queues the job and starts its run in a daemon thread. Like a run start, it refuses (409) while any job is
    queued, running or paused, and holds the project lock, so no import or other start lands in between."""
    with _project_lock(ctx), ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if refusal := extraction_refusal(project.engine):  # agent extraction is built for Kirikiri only
            raise HTTPException(status_code=409, detail=refusal)
        runner = resolve_extract_runner(settings, project)
        if (runner is None or runner.type == "agy") and not resolve_agy(settings.agy_path):
            raise ValueError(NO_AGY)
        check_inputs(Path(project.game_path), None, None)
        if project.dump_state is not None:  # the dump's files in the game folder would read as the agent's changes
            raise HTTPException(status_code=409, detail="finish the dump before letting an agent extract")
        if db.query(Job.id).filter(Job.status.in_(INTERRUPTED_STATUSES)).first() or active_extract_job_id(db) is not None:
            raise HTTPException(status_code=409, detail="a run is already active")
        job = Job(stage=STAGE, runner={"name": runner.name if runner else "agy", "type": runner.type if runner else "agy"},
                  scope={}, options={"extract": True, "runner_config": runner.model_dump() if runner else None,
                                     "mode": project.extract_mode or "approval"}, log=[])
        db.add(job)
        db.commit()
    threading.Thread(target=run_extract, args=(ctx, settings, job.id), daemon=True).start()
    return job.id


def run_extract(ctx: ProjectContext, settings: Settings, job_id: int) -> None:
    """The job's run. finished_at is its last write, and a Stop is never overwritten."""
    with _fails_job_on_error(ctx, job_id):
        with ctx.Session() as db:
            # Conditional, so a Stop sent before this thread started is kept, and agy never starts.
            started = update(Job).where(Job.id == job_id, Job.status == "queued")
            db.execute(started.values(status="running", started_at=datetime.now(UTC)))
            db.commit()
            project = db.get_one(Project, ctx.slug)
            job = db.get_one(Job, job_id)
            status, options = job.status, dict(job.options)
        runner = RunnerConfig.model_validate(options["runner_config"]) if options.get("runner_config") else None
        secrets = [settings.access_token] if runner and runner.type == "api" else []
        try:
            outcome = _run(ctx, settings, job_id, project, runner, options.get("mode", "approval"), secrets) if status == "running" else "cancelled"
        except Exception as exc:
            if secrets:
                raise RuntimeError(scrub(f"{type(exc).__name__}: {exc}", secrets)) from None
            raise
        # Stop uses the same lock: it either wins before import, or sees the finished job afterwards.
        with launch_lock:
            with ctx.Session() as db:
                status = db.get_one(Job, job_id).status
            if status == "cancelled":
                outcome = "cancelled"
            elif outcome is None:
                try:
                    outcome = _import_dump(ctx, settings, job_id, secrets)
                except Exception as exc:
                    if secrets:
                        raise RuntimeError(scrub(f"{type(exc).__name__}: {exc}", secrets)) from None
                    raise
            with ctx.Session() as db:
                job = _locked_job(db, job_id)
                _finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)


def _run(ctx: ProjectContext, settings: Settings, job_id: int, project: Project,
         runner: RunnerConfig | None, mode: str, secrets: list) -> str | None:
    """Runs the agent, reports what it left and, if it ended on its own, imports dump/ (spec 2.6 Afterwards).
    A stopped or timed-out agent may have left a half-written script, so its dump/ is not imported."""
    agent_dir, game_path = ctx.dir / AGENT_DIR, Path(project.game_path)
    api = runner is not None and runner.type == "api"
    instructions = write_instructions(ctx, settings, project, api=api)
    if (agent_dir / NOTES).is_file():  # an earlier run's notes stay, but are never shown as this run's
        (agent_dir / NOTES).replace(agent_dir / f"extract-notes.before-job-{job_id}.md")
    before = snapshot(game_path)
    downloaded_before = _downloads(agent_dir / DOWNLOADS)  # earlier runs' downloads stay; only this run's are logged
    if api:
        roots = Roots(agent_dir, dump_dir(ctx), game_path, settings.tool_dir,
                      Path(settings.user_tools_dir) if settings.user_tools_dir else None)
        tool_ctx = ToolContext(roots, {}, lambda kind, message, data=None: _log(ctx, job_id, kind, message, data))
        _log(ctx, job_id, "info", "Agent started")
        try:
            key = get_key(runner.name, runner.base_url)
            secrets.append(key)
            outcome = run_api_agent(ctx, job_id, ApiRunner(runner, key), instructions.read_text(encoding="utf-8"),
                                    tool_ctx, mode=mode,
                                    secrets=(settings.access_token, key), timeout_s=EXTRACT_TIMEOUT_S)
        except Exception as exc:
            _log(ctx, job_id, "failed", scrub(f"Extract agent failed: {type(exc).__name__}: {exc}",
                                               secrets))
            outcome = "failed"
    else:
        command = agy_command(settings, ctx, game_path, runner.model if runner else None)
        _log(ctx, job_id, "info", "Agent started", {"command": command})
        proc = subprocess.Popen(
            command, cwd=agent_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", **procs.NEW_GROUP,
        )
        outcome = _watch(ctx, job_id, proc)
    _report(ctx, job_id, game_path, before, downloaded_before, secrets)
    try:
        events = after_run_events(agent_dir, dump_dir(ctx), stopped=outcome is not None)
        with ctx.Session() as db:
            for kind, message, data in events:
                record(db, job_id, STAGE, kind, scrub(message, secrets), data=scrub(data, secrets))
            db.commit()
    except Exception as e:
        logger.error("extract checks failed: %s", scrub(str(e), secrets))
        with suppress(Exception):
            _log(ctx, job_id, "failed", scrub(f"Extract checks failed: {type(e).__name__}: {e}", secrets))
    return outcome


def _watch(ctx: ProjectContext, job_id: int, proc: subprocess.Popen) -> str | None:
    """_follow, but agy never outlives an error here (a locked database, a kill that did not take): it would run on
    with no deadline, and the failed job would let a second one start beside it."""
    with procs.tracked(proc):
        try:
            return _follow(ctx, job_id, proc)
        except BaseException:
            _stop_after_error(ctx, job_id, proc)
            raise


def _stop_after_error(ctx: ProjectContext, job_id: int, proc: subprocess.Popen) -> None:
    """Kills agy; a kill that fails is logged, and never takes the place of the error being raised."""
    try:
        procs.kill_tree(proc)
    except Exception as e:
        logger.exception("could not stop agy (pid %s) after an error", proc.pid)
        with suppress(Exception):  # the database may be what failed
            _log(ctx, job_id, "failed", f"Could not stop the agent: {type(e).__name__}: {e}")


def _follow(ctx: ProjectContext, job_id: int, proc: subprocess.Popen) -> str | None:
    """Commits agy's output as `output` events, one batch per poll, until agy exits; kills it on a Stop or the
    timeout. Returns "cancelled" or "failed" (timed out) when it was killed, None when it ended on its own."""
    pending: queue.SimpleQueue[tuple[str, str, dict | None]] = queue.SimpleQueue()
    reader = threading.Thread(target=_read, args=(proc.stdout, pending), daemon=True)
    reader.start()
    deadline, outcome = time.monotonic() + EXTRACT_TIMEOUT_S, None
    while outcome is None and proc.poll() is None:
        time.sleep(POLL_S)
        status = _flush(ctx, job_id, pending)
        if status == "cancelled" or time.monotonic() >= deadline:
            outcome = "cancelled" if status == "cancelled" else "failed"
            procs.kill_tree(proc)
    proc.wait(KILL_WAIT_S)
    reader.join(KILL_WAIT_S)  # its last lines; a tool still holding the output open is not waited for
    status = _flush(ctx, job_id, pending)
    if outcome == "failed":
        _log(ctx, job_id, "failed", TIMED_OUT)
    return "cancelled" if status == "cancelled" else outcome


def _read(stream: Iterable[str], pending: queue.SimpleQueue) -> None:
    for line in stream:
        if (line := line.rstrip()) and (described := describe(line)):
            kind, message, data = described
            pending.put((kind, message[:OUTPUT_MAX], data))


def _flush(ctx: ProjectContext, job_id: int, pending: queue.SimpleQueue) -> str:
    """Commits the lines read so far in one transaction; returns the job's status, read fresh."""
    with ctx.Session() as db:
        while not pending.empty():
            kind, message, data = pending.get()
            record(db, job_id, STAGE, kind, message, data=data)
        db.commit()
        return db.get_one(Job, job_id).status


def _downloads(folder: Path) -> dict[str, str]:
    """Each file in the downloads folder, by relative path, with its SHA-256."""
    return {p.relative_to(folder).as_posix(): _sha256(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def _report(
    ctx: ProjectContext,
    job_id: int,
    game_path: Path,
    before: dict[str, tuple[int, int]],
    downloaded_before: dict[str, str],
    secrets: tuple = (),
) -> None:
    """Logs what the run left: changes in the game folder, as a warning; each file this run downloaded (new, or
    changed since the run began) with its SHA-256, so the record does not rest on the agent's notes alone; and the
    notes, as the job's decision."""
    agent_dir = ctx.dir / AGENT_DIR
    changes = diff_snapshots(before, snapshot(game_path))
    after = _downloads(agent_dir / DOWNLOADS)
    downloads = {name: sha for name, sha in after.items() if downloaded_before.get(name) != sha}
    notes = agent_dir / NOTES
    text = notes.read_text(encoding="utf-8-sig", errors="replace")[:NOTES_MAX] if notes.is_file() else ""
    changes, downloads, text = scrub(changes, secrets), scrub(downloads, secrets), scrub(text, secrets)
    with ctx.Session() as db:
        if changes:
            message = f"The game folder changed during the run: {', '.join(changes)}"
            record(db, job_id, STAGE, "guard", message, data={"changes": changes})
        if downloads:
            listing = "; ".join(f"{name} (SHA-256 {sha})" for name, sha in downloads.items())
            record(db, job_id, STAGE, "info", f"Downloaded: {listing}", data={"downloads": downloads})
        if text:
            record(db, job_id, STAGE, "extracted", f"The agent's notes ({NOTES})", data={"note": text})
        else:
            record(db, job_id, STAGE, "extracted", f"The agent left no {NOTES}.")
        db.commit()


def _import_dump(
    ctx: ProjectContext, settings: Settings, job_id: int, secrets: tuple = (), unreadable: Sequence[str] = ()
) -> str:
    """With scripts in dump/, makes it the extracted folder and imports, as Finish dump does. Returns the outcome.
    `unreadable`: names the extraction could not read; they join the import's own in the logged summary."""
    folder = dump_dir(ctx)
    if not count_scripts(folder):
        _log(ctx, job_id, "failed", "No raw scripts were found.")
        return "done_with_errors"
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        seed_dump_from(full_extracted(ctx.dir, project.extracted_dir), folder)
        project.extracted_dir = stored_extracted(ctx.dir, folder)
        db.commit()
    try:  # as for a dump, scripts from an agent mean the game is protected
        summary = run_import(ctx, settings, True, except_job_id=job_id)
    except Exception as e:
        if (reason := _import_failure(e)) is None:
            raise
        _log(ctx, job_id, "failed", scrub(f"Import failed: {reason}", secrets))
        return "done_with_errors"
    summary = {**summary, "unreadable": list(dict.fromkeys([*summary.get("unreadable", []), *unreadable]))}
    if summary.get("parser_note"):
        _log(ctx, job_id, "info", summary["parser_note"])
    message = "Imported: {new} new, {kept} kept, {moved} moved, {orphaned} orphaned lines".format(**summary)
    if unreadable := summary.get("unreadable"):  # a skipped script is named here too, or a headless run is silent
        message += f", {len(unreadable)} {'script' if len(unreadable) == 1 else 'scripts'} could not be read"
    with ctx.Session() as db:
        job = db.get_one(Job, job_id)
        job.summary = {**(job.summary or {}), "import": import_result(summary)}
        record(db, job_id, STAGE, "info", message, data=summary)
        db.commit()
    return "done"


IMPORT_COUNTS = ("new", "kept", "moved", "orphaned")


def import_result(summary: dict) -> dict:
    """The part of an import summary the Logs page shows as an Extract run's result."""
    return {**{k: summary.get(k, 0) for k in IMPORT_COUNTS}, "unreadable": list(summary.get("unreadable") or [])}


def _import_failure(e: Exception) -> str | None:
    """Why the import refused or failed, for the log; None for an unexpected error."""
    if isinstance(e, HTTPException):  # the project is busy
        return str(e.detail)
    if (error := import_error_body(e)) is None:
        return None
    body = error[1]
    reason =body.get("message") or body.get("reason") or body["detail"]
    return f"{body['file']}: {reason}" if body.get("file") else reason


def _log(ctx: ProjectContext, job_id: int, kind: str, message: str, data: dict | None = None) -> None:
    with ctx.Session() as db:
        record(db, job_id, STAGE, kind, message, data=data)
        db.commit()
