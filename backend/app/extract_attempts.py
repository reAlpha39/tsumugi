"""The extract chain: our own reader for a game whose exe holds the key, then GARbro, then msg-tool and Cxdec_Tools
(recover, dump) on the data archives and on each other archive that hides its names, then xp3-brute.
Stops at the first attempt whose files pass `check_scripts`; only then do they reach dump\\."""

import math
import os
import shutil
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from app import cxdec_extract as cx
from app import garbro, msg_tool, script_check, xp3brute
from app.core.config import Settings
from app.core.tools import ToolMissing
from app.dumping import count_scripts, dump_dir
from app.engines.kirikiri.adapter import _SCRAMBLED, _hides_names, _is_text, names_hidden
from app.engines.kirikiri.cx import EXE_LIMIT, CxCipher, CxUnsupported, find_key
from app.engines.kirikiri.psb import MAGICS
from app.engines.kirikiri.xp3_reader import Xp3Entry, Xp3FormatError, read_entry, read_index
from app.extract_checks import (
    SCAN_LIMIT, _is_link, name_unnamed_scenes, remove_leftover, scan_unnamed, unnamed_scenes_with_text,
)
from app.projects import ProjectContext

SKIP_PREFIXES = ("bgimage", "fgimage", "voice", "bgm", "sound", "se", "image", "evimage", "unencrypted", "patch")
SPACE_FACTOR = 2.2
FINAL_FAILURE = "No bundled tool could extract the scripts. Try Let an agent extract or Dump by playing."
# An attempt's `ended` that stops the chain, and the job status it gives.
TERMINAL = {"cancelled": "cancelled", "timed_out": "failed", "deadline": "failed"}
UNAVAILABLE = "unavailable"  # an `ended` of msg-tool: it cannot run or it hangs, so this job does not try it again


@dataclass(frozen=True)
class Attempt:
    """ended: None (the tool ran; check `files`), "failed" or UNAVAILABLE (it failed and said why), or a terminal outcome."""
    label: str
    files: list[Path]
    ended: str | None
    left: int = 0  # `.ks` files left out because `.scn` was found
    tail: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Run:
    ctx: ProjectContext
    settings: Settings
    job_id: int
    deadline: float
    work: Path

    def log(self, kind: str, message: str, data: dict | None = None) -> None:
        cx._log(self.ctx, self.job_id, kind, message, data)

    def tool(self, command: list[str], label: str, cwd: Path | None = None, fails=cx.nonzero_exit,
             listing: bool = False, timeout_s: float | None = None, quiet: bool = False) -> "cx.ToolRun":
        return cx._run_tool(self.ctx, self.job_id, command, label=label, cwd=cwd, deadline=self.deadline,
                            fails=fails, listing=listing, timeout_s=timeout_s, quiet=quiet)


def other_hidden_archives(settings: Settings, game_path: Path) -> list[Path]:
    """Archives whose entry names are hidden, not `data*` and not media, smallest first."""
    found = []
    for path in game_path.iterdir():
        name = path.name.lower()
        if not path.is_file() or not name.endswith(".xp3") or name.startswith("data"):
            continue
        if path.stem.lower().startswith(SKIP_PREFIXES):
            continue
        try:
            if _hides_names(read_index(path)):
                found.append(path)
        except Xp3FormatError:
            continue
    return sorted(found, key=lambda p: (p.stat().st_size, p.name.lower()))


def _names(archives: list[Path]) -> str:
    return ", ".join(a.name for a in archives)


def _has_link(folder: Path) -> Path | None:
    if _is_link(folder):
        return folder
    for root, dirs, files in os.walk(folder, followlinks=False):
        for name in (*dirs, *files):
            if _is_link(Path(root) / name):
                return Path(root) / name
    return None


def _failed(r: Run, label: str, message: str, done: "cx.ToolRun | None" = None, ended: str = "failed") -> Attempt:
    tail = done.tail if done else []
    r.log("failed", message, {"detail": "\n".join(tail)} if tail else None)
    return Attempt(label, [], ended, tail=tail)


def attempt_own_reader(r: Run, exe: Path, archives: list[Path]) -> Attempt:
    """Reads the archives where they are with the key in the exe (`engines/kirikiri/cx.py`), and starts no tool.
    A game without that key goes on without a log line."""
    label = "Our own reader"
    try:
        key = find_key(exe.read_bytes()) if exe.is_file() and exe.stat().st_size <= EXE_LIMIT else None
        if key is None:
            return Attempt(label, [], "failed")
        r.log("info", f"{exe.name} holds the key of its archives; reading {_names(archives)} with our own reader")
        cipher = CxCipher(key)
        for archive in archives:
            if problem := _decode_scripts(r, cipher, archive, r.work / "own" / archive.name):
                return Attempt(label, [], problem) if problem in TERMINAL else _failed(r, label, f"{label}{problem}")
    except CxUnsupported as e:
        return _failed(r, label, f"{label}: {e}")
    except OSError as e:
        return _failed(r, label, f"{label} could not run: {e}")
    taken, _, left = cx._select_scripts(r.work / "own", archives)
    return Attempt(label, list(taken.values()), None, left)


def _decode_scripts(r: Run, cipher: CxCipher, archive: Path, out: Path) -> str | None:
    """Writes the archive's scripts to `out`. Returns "cancelled", or why it stopped: every script must match its checksum."""
    try:
        entries = read_index(archive)
        if _hides_names(entries):
            return f": {archive.name} hides its file names"
        scripts = [e for e in entries if e.name.lower().endswith((".ks", ".scn"))]
        if unsafe := garbro.unsafe_names(e.name for e in scripts):
            return f": unsafe entry name {unsafe[0]}"
        for entry in scripts:
            if cx._status(r.ctx, r.job_id) == "cancelled":
                return "cancelled"
            data = cipher.decode(read_entry(archive, entry), entry.checksum or 0)
            if zlib.adler32(data) != entry.checksum:  # also when the archive stores none
                return f": {entry.name} in {archive.name} does not match its checksum"
            target = out / entry.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    except Xp3FormatError as e:
        return f" could not read {archive.name}: {e}"
    return None


def attempt_garbro(r: Run, archives: list[Path]) -> Attempt:
    label = "GARbro"
    r.log("info", f"Trying GARbro on {_names(archives)}")
    listings = {}
    listing_cwd = r.work / "garbro"
    listing_cwd.mkdir(parents=True, exist_ok=True)  # GARbro's cwd is always under cxdec-work
    for archive in archives:
        done = r.tool(garbro.list_command(r.settings, archive), label, cwd=listing_cwd, fails=cx.garbro_fails, listing=True)
        if done.outcome == "failed":
            return _failed(r, label, f"GARbro could not read {archive.name} (unknown format)", done)
        if done.outcome:
            return Attempt(label, [], done.outcome)
        listings[archive] = garbro.parse_listing(done.lines)
        r.log("info", f"GARbro listed {len(listings[archive])} entries in {archive.name}")
        if names_hidden(listings[archive]):  # its scenes would be missed while another archive's pass as the game
            return _failed(r, label, f"GARbro reads {archive.name} without its real names")
    picked = garbro.pick_scripts([n for names in listings.values() for n in names])
    if unsafe := garbro.unsafe_names(picked):
        return _failed(r, label, f"GARbro: unsafe entry name {unsafe[0]}")
    scripts = set(picked)
    wanted = {archive: [n for n in names if n in scripts] for archive, names in listings.items()}
    for archive, names in wanted.items():
        folder = r.work / "garbro" / archive.name
        folder.mkdir(parents=True, exist_ok=True)
        for command in garbro.extract_commands(r.settings, archive, names):
            done = r.tool(command, label, cwd=folder, fails=garbro.extract_failed)
            if done.outcome == "failed":
                return _failed(r, label, f"GARbro could not extract from {archive.name}", done)
            if done.outcome:
                return Attempt(label, [], done.outcome)
    if link := _has_link(r.work / "garbro"):
        return _failed(r, label, f"GARbro: its output holds a link: {link.name}")
    for archive, names in wanted.items():
        if missing := garbro.not_written(r.work / "garbro" / archive.name, names):
            return _failed(r, label, f"GARbro did not write {len(missing)} of {len(names)} scripts from {archive.name}, "
                                     f"for example {missing[0]}")
    taken, _, _ = cx._select_scripts(r.work / "garbro", archives)
    return Attempt(label, list(taken.values()), None)


def attempt_msg_tool(r: Run, archives: list[Path]) -> Attempt:
    """Unpacks the archives where they are: it takes the key from the exe beside them and writes only to the work folder."""
    label = "msg-tool"
    r.log("info", f"Trying {label} on {_names(archives)}")
    out = r.work / "msg"
    out.mkdir(parents=True)
    for archive in archives:
        try:
            command = msg_tool.unpack_command(r.settings, archive, out / archive.name, *msg_tool.KIRIKIRI_FLAGS)
            done = r.tool(command, label, cwd=out, fails=msg_tool.failed, timeout_s=msg_tool.LIMIT_S, quiet=True)
        except ToolMissing:
            return _failed(r, label, f"{msg_tool.MISSING}, so its step is skipped (see tools/README.md)", ended=UNAVAILABLE)
        except cx._ToolStillRunning:
            raise
        except OSError as e:
            return _failed(r, label, f"msg-tool could not run: {e}", ended=UNAVAILABLE)
        if done.outcome == "timed_out":  # already logged; the job's time is for the tools after it
            return Attempt(label, [], UNAVAILABLE)
        if done.outcome == "failed":
            last = done.lines[-1] if done.lines else "no output"
            return _failed(r, label, f"msg-tool could not unpack {archive.name}: {last}", done)
        if done.outcome:
            return Attempt(label, [], done.outcome)
        r.log("info", f"msg-tool on {archive.name}: {done.lines[-1]}")
        files = sum(1 for p in (out / archive.name).rglob("*") if p.is_file())
        if missing := msg_tool.not_there(done.lines, archive, files):
            r.log("guard", missing)
    return _msg_tool_scenes(r, label, out, archives)


def _msg_tool_scenes(r: Run, label: str, out: Path, archives: list[Path]) -> Attempt:
    """Names what msg-tool left under hashes. It passes only with every scene named: Cxdec_Tools may know more names."""
    if named := msg_tool.name_hashed_files(r.settings, out) + name_unnamed_scenes(out):
        r.log("info", f"Named {named} files that msg-tool left under a hash")
    with_text, unreadable = unnamed_scenes_with_text(out)
    if with_text:
        return _failed(r, label, f"msg-tool left {with_text} scenes with text without a name")
    taken, kind, left = cx._select_scripts(out, archives)
    if kind != ".scn":  # `.ks` alone: a few known menu names would import as the whole game
        return _failed(r, label, "msg-tool found no .scn with a real name")
    if unreadable:
        r.log("guard", f"{unreadable} files without a name could not be read; any of them may be a scene",
              {"unnamed_scenes": unreadable})
    return Attempt(label, list(taken.values()), None, left)


def attempt_cxdec(r: Run, mode: str, game_exe: Path, archives: list[Path]) -> Attempt:
    """recover copies the exe and archives; dump runs on that same copy."""
    label = f"Cxdec_Tools {mode}"
    r.log("info", f"Trying {label} on {_names(archives)}")
    if mode == "recover" and not cx._copy_inputs(r.ctx, r.job_id, game_exe, archives, r.work / "in"):
        return Attempt(label, [], "cancelled")
    out = r.work / "out"
    out.mkdir()
    fails = cx.cxdec_fails if mode == "recover" else cx.nonzero_exit
    done = r.tool(cx.tool_command(r.settings, r.work, mode), "Cxdec_Tools", fails=fails)
    if mode == "recover":
        if named := name_unnamed_scenes(out):
            r.log("info", f"Named {named} PSB scenes from their internal scene names")
        _report_unnamed(r, out)  # whatever way the tool ended, before the folder is removed
    if done.outcome == "failed":
        return _failed(r, label, cx.cxdec_failure_message(done.tail), done)
    if done.outcome:
        return Attempt(label, [], done.outcome, tail=done.tail)
    if mode == "dump":
        return _dump_report(r, label, out, done)
    taken, _, left = cx._select_scripts(out, archives)
    return Attempt(label, list(taken.values()), None, left, done.tail)


def _modules(game_path: Path) -> list[Path]:
    result = []
    for folder in (game_path, game_path / "plugin"):
        if _is_link(folder) or not folder.is_dir():
            continue
        result.extend(p for p in folder.iterdir() if not _is_link(p) and p.is_file()
                      and p.suffix.lower() in {".dll", ".tpm"})
    return result


def copy_modules(r: Run, game_path: Path, into: Path) -> bool:
    for source in _modules(game_path):
        dest = into / source.relative_to(game_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with source.open("rb") as src, dest.open("wb") as dst:
            while True:
                if cx._status(r.ctx, r.job_id) == "cancelled":
                    return False
                chunk = src.read(cx.COPY_CHUNK)
                if not chunk:
                    break
                dst.write(chunk)
    return cx._status(r.ctx, r.job_id) != "cancelled"


_XOR_TABLES = [bytes(b ^ key for b in range(256)) for key in range(256)]


def _reads(name: str, data: bytes) -> bool:
    if name.lower().endswith(".scn"):
        return data.startswith(MAGICS)
    return data.startswith(_SCRAMBLED) or _is_text(data)


def _xor_key(name: str, data: bytes, keys: range) -> int | None:
    """The one-byte XOR key (0: none) under which a script reads, or None. Some games' filters XOR every byte with
    one constant (Daunya-san: 0x76), which the emulation search does not reach within the job's 30 minutes."""
    return next((key for key in keys if _reads(name, data.translate(_XOR_TABLES[key]))), None)


def _extract_unencrypted_scripts(r: Run, archive: Path, out: Path) -> int:
    """Extracts `.ks`/`.scn` directly if the index is plain and every script reads under one XOR key. A plain
    (key 0) `data*` archive GARbro could not read is left to the emulation, as before the XOR keys."""
    keys = range(1, 256) if archive.name.lower().startswith("data") else range(256)
    try:
        entries = read_index(archive)
    except Xp3FormatError:
        return 0
    if _hides_names(entries):
        return 0
    scripts: list[Xp3Entry] = [e for e in entries if e.name.lower().endswith((".ks", ".scn"))]
    if not scripts or garbro.unsafe_names(e.name for e in scripts):
        return 0
    try:
        key = _xor_key(scripts[0].name, read_entry(archive, scripts[0]), keys)
        if key is None:
            return 0
        files = {e.name: read_entry(archive, e).translate(_XOR_TABLES[key]) for e in scripts}
    except Xp3FormatError:
        return 0
    if not all(_reads(name, data) for name, data in files.items()):
        return 0
    for name, data in files.items():
        target = (out / name).resolve()
        if not target.is_relative_to(out.resolve()):
            return 0
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if key:
        r.log("info", f"Scripts in {archive.name} are XORed with 0x{key:02x}")
    return len(scripts)


def attempt_xp3brute(r: Run, game_path: Path, game_exe: Path, archives: list[Path]) -> Attempt:
    label = "xp3-brute"
    r.log("info", f"Trying {label} on {_names(archives)}")
    into = r.work / "in"
    if not cx._copy_inputs(r.ctx, r.job_id, game_exe, archives, into):
        return Attempt(label, [], "cancelled")
    if not copy_modules(r, game_path, into):
        return Attempt(label, [], "cancelled")
    solved = {a: _extract_unencrypted_scripts(r, into / a.name, r.work / "out" / a.name) for a in archives}
    if unpacked := [a for a, count in solved.items() if count]:
        total = sum(solved.values())
        r.log("info", f"xp3-brute solved {total} of {total} entries in {_names(unpacked)}")
        taken, _, left = cx._select_scripts(r.work / "out", archives)
        return Attempt(label, list(taken.values()), None, left)
    for archive in archives:
        out = r.work / "out" / archive.name
        out.mkdir(parents=True, exist_ok=True)
        try:
            command = xp3brute.unpack_command(r.settings, into / archive.name, out, into / game_exe.name, into)
        except ToolMissing:
            return _failed(r, label, "xp3-brute is not installed, so its step is skipped (optional: see tools/README.md)")
        done = r.tool(command, label, cwd=r.work, fails=xp3brute.fails,
                      timeout_s=max(1, r.deadline - time.monotonic()))
        summary = xp3brute.parse_summary(done.lines)
        if summary:
            total, solved, unresolved = summary
            r.log("info", f"xp3-brute solved {solved} of {total} entries in {archive.name}")
            if unresolved:
                r.log("info", f"xp3-brute left {unresolved} of {total} entries unresolved in {archive.name}")
        if done.outcome == "failed":
            return _failed(r, label, f"xp3-brute could not extract from {archive.name}", done)
        if done.outcome:
            return Attempt(label, [], done.outcome, tail=done.tail)
    taken, _, left = cx._select_scripts(r.work / "out", archives)
    return Attempt(label, list(taken.values()), None, left)


def _report_unnamed(r: Run, out: Path) -> None:
    count, capped = scan_unnamed(out)
    if count:
        more = f" (stopped counting at {SCAN_LIMIT:,} files)" if capped else ""
        r.log("guard", f"{count} possible scenes were left without a name in cxdec-work{more}", {"unnamed_scenes": count})


def _dump_report(r: Run, label: str, out: Path, done: "cx.ToolRun") -> Attempt:
    """A dump has no names, so it never passes; it only says whether the key works."""
    count, capped = scan_unnamed(out)
    if count:
        more = f" (stopped counting at {SCAN_LIMIT:,} files)" if capped else ""
        r.log("guard", f"{label}: the key works; {count} possible scenes without names{more}", {"unnamed_scenes": count})
    else:
        r.log("info", f"{label} found nothing")
    return Attempt(label, [], "failed", tail=done.tail)


def _take(r: Run, attempt: Attempt) -> str:
    """Copies a passing attempt's files flat into dump\\ (not cleared); returns the chain's outcome."""
    if cx._status(r.ctx, r.job_id) == "cancelled":
        return "cancelled"
    dump = dump_dir(r.ctx)
    if existing := count_scripts(dump):
        r.log("info", f"{existing} script{'s were' if existing != 1 else ' was'} already in dump\\")
    files = {p.name: p for p in attempt.files}
    cx._copy_flat(files, dump)
    kind = attempt.files[0].suffix.lower()
    message = f"{len(files)} {kind} taken"
    if attempt.left:
        message += f"; {attempt.left} .ks left out (a game with .scn keeps its story there)"
    r.log("info", message)
    return "import"


def _step(r: Run, attempt: Attempt) -> str | None:
    """None: this attempt failed, go on. Otherwise the chain's outcome: "import" or a job status."""
    ended, check = attempt.ended, None
    if ended is None:
        check = script_check.check_scripts(r.settings, attempt.files, r.work, r.tool)
        ended = check.stopped
    if ended in TERMINAL:
        if ended == "deadline":
            r.log("failed", cx.TIMEOUT_MESSAGE)
        return TERMINAL[ended]
    if ended in ("failed", UNAVAILABLE):
        return None
    if check.passed:
        r.log("info", f"{attempt.label} passed: {len(attempt.files)} {attempt.files[0].suffix.lower()}")
        return _take(r, attempt)
    detail = {"detail": "\n".join(attempt.tail)} if attempt.tail else None
    r.log("failed", f"{attempt.label}: {check.reason}", detail)
    return None


def _space_problem(r: Run, archives: list[Path]) -> str | None:
    required = sum(p.stat().st_size for p in archives) * SPACE_FACTOR
    free = shutil.disk_usage(r.ctx.dir).free
    mb = 1024 * 1024
    if free < required:
        return f"need {math.ceil(required / mb)} MB free; {free // mb} MB available"
    return None


def _remove(r: Run, name: str) -> bool:
    """Removes one folder of the work folder without following links; False (logged) if it stays."""
    event = remove_leftover(r.work, name)
    if event and event[2].get("left"):
        r.log(*event)
        return False
    return True


def other_script_archives(game_path: Path) -> list[Path]:
    """Visible-name archives that list `.ks` or `.scn` entries, not `data*` and not media, in load order."""
    found = []
    for path in game_path.iterdir():
        name = path.name.lower()
        if not path.is_file() or not name.endswith(".xp3") or name.startswith("data"):
            continue
        if path.stem.lower().startswith(SKIP_PREFIXES):
            continue
        try:
            entries = read_index(path)
            if not _hides_names(entries) and any(e.name.lower().endswith((".ks", ".scn")) for e in entries):
                found.append(path)
        except Xp3FormatError:
            continue
    return sorted(found, key=cx.archive_order)


def run_chain(ctx: ProjectContext, settings: Settings, job_id: int, deadline: float, game_path: Path, game_exe: str) -> str:
    """Returns "import" (dump\\ holds the passing files), "cancelled", "failed" or "done_with_errors"."""
    r = Run(ctx, settings, job_id, deadline, ctx.dir / "cxdec-work")
    data = cx.data_archives(game_path)
    visible = [*data, *other_script_archives(game_path)]
    exe = game_path / game_exe
    if end := _step(r, attempt_own_reader(r, exe, visible)):
        return end
    if not _remove(r, "own"):
        return "failed"
    if end := _step(r, attempt_garbro(r, visible)):
        return end
    if not _remove(r, "garbro"):
        return "failed"
    if problem := _space_problem(r, data):
        r.log("failed", problem)
        return "done_with_errors"

    def groups():
        yield data
        yield from ([a] for a in other_hidden_archives(settings, game_path))

    has_msg_tool = True
    for n, archives in enumerate(groups()):
        if n and (left := cx._cleanup(ctx, job_id)):
            r.log("failed", left[1])
            return "failed"
        if has_msg_tool:
            attempt = attempt_msg_tool(r, archives)
            if end := _step(r, attempt):
                return end
            has_msg_tool = attempt.ended != UNAVAILABLE
            _remove(r, "msg")  # if it stays, that is logged and costs only space
        for mode in ("recover", "dump"):
            if mode == "dump" and not _remove(r, "out"):
                return "failed"
            if end := _step(r, attempt_cxdec(r, mode, exe, archives)):
                return end
    if not _remove(r, "in") or not _remove(r, "out"):
        return "failed"
    if problem := _space_problem(r, [*visible, *_modules(game_path)]):
        r.log("failed", problem)
        return "done_with_errors"
    if end := _step(r, attempt_xp3brute(r, game_path, exe, visible)):
        return end
    r.log("failed", FINAL_FAILURE)
    return "done_with_errors"
