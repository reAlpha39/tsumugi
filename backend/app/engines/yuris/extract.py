"""Yu-ris script extraction: the `.ypf` archives read with our own reader, then one VNTextPatch call per script.

`VNTextPatch`'s `YurisScenarioScript.Load` reads `<folder>/ysc.ybn` from the script's own folder and fails without
it, so every script is extracted from a folder that holds a copy. One call per script, because a batch reports a
single `Total lines` and a scene with no text cannot then be told from an unreadable one.

Every subprocess goes through the `run` callback, which the caller supplies: the extraction job passes a stop-aware
runner (Stop kills the tool), and `subprocess_run` is the plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
Nothing is written to disk but a scratch folder under `work`; the caller decides where the result goes.
"""

import json
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.core.tools import tool_path
from app.engines.base import ImportFailed
from app.engines.bgi.extract import subprocess_run
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.kirikiri.scn import VNTEXTPATCH
from app.engines.yuris.adapter import (
    COMMAND_LIST,
    _basename,
    _is_engine_file,
    _is_script,
    _scripts,
    _tool_message,
    archive_order,
)
from app.engines.yuris.ypf import YpfFormatError, read_names, read_ypf

TOTAL_LINES = "Total lines:"  # what VNTextPatch prints for a script it parsed; a failure prints an error instead

# `run(command, cwd)` returns (exit code, output lines). The caller wires this to its stop-aware runner.
Run = Callable[[list[str], Path], "tuple[int, list[str]]"]
Log = Callable[[str], None]


@dataclass(frozen=True)
class Extracted:
    """What an extraction read. `scripts` and `entries` hold every story script VNTextPatch could parse, by entry
    name with its folder (`ysbin/yst00001.ybn`): the raw bytes, and its entries (`[]` for a script with no text).
    `command_list` is `ysc.ybn` at its own entry name. `archives` are the ones that held scripts, in read order, and
    `unreadable` the story scripts the tool could not parse, sorted."""
    scripts: dict[str, bytes]
    entries: dict[str, list[dict]]
    command_list: tuple[str, bytes]
    archives: list[Path]
    unreadable: list[str]


def _archive_scripts(game_path: Path, exclude_archives: frozenset[str], log: Log
                     ) -> tuple[dict[str, bytes], list[Path]]:
    """Every .ybn entry of every archive that holds one, later archives overriding earlier ones by basename.
    Archives are probed by their entry names, so the 1.6 GB `cg.ypf` is never read whole and the script
    archive is found whatever it is called. The archives read come back with the scripts: the build takes its
    version, key and entry metadata from them."""
    excluded = {_basename(name) for name in exclude_archives}  # a recorded slot is `pac/update1.ypf`
    archives = sorted((p for p in game_path.rglob("*.ypf") if p.name.lower() not in excluded), key=archive_order)
    chosen: dict[str, tuple[Path, str]] = {}
    read: list[Path] = []
    for archive in archives:
        try:
            # read_names already turns the archive's `\` into `/`; normalise again so the check never depends on it
            rels = [_safe_relative(rel.replace("\\", "/")) for rel in read_names(archive) if _is_script(rel)]
        except YpfFormatError as e:
            raise ImportFailed(archive.name, 0, f"cannot read archive: {e}") from e
        if rels:
            read.append(archive)
            log(f"Read {len(_scripts(rels))} scripts from {archive.name}")
        for rel in rels:
            key = _basename(rel)
            if chosen.get(key, (None,))[0] == archive:  # extracted by basename
                raise ImportFailed(rel, 0, f"duplicate script name: {key}")
            chosen[key] = (archive, rel)
    by_archive: dict[Path, list[str]] = {}
    for archive, rel in chosen.values():
        by_archive.setdefault(archive, []).append(rel)
    payloads: dict[str, bytes] = {}
    for archive, rels in by_archive.items():  # one read per archive, not one per script
        try:
            held = {e.name: e.payload for e in read_ypf(archive).entries}
        except YpfFormatError as e:
            raise ImportFailed(rels[0], 0, f"cannot read from {archive.name}: {e}") from e
        for rel in rels:
            if rel not in held:
                raise ImportFailed(rel, 0, f"cannot read from {archive.name}: {rel}")
            payloads[rel] = held[rel]
    scripts = {rel: payloads[rel] for rel in sorted(payloads)}
    return scripts, read


def _read_one(settings: Settings, rel: str, data: bytes, command_data: bytes, work: Path, run: Run
              ) -> tuple[list[dict] | None, str]:
    """`extractlocal` on exactly one script, in a folder that holds `ysc.ybn`: its entries (`[]` when it parsed with
    no text), or None with the tool's own message. The tool exits 0 even when it cannot read a script (a missing or
    truncated `ysc.ybn`), writing no JSON, so its output is the only sign it parsed one."""
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        script_dir, json_dir = Path(tmp, "script"), Path(tmp, "json")
        script_dir.mkdir()
        json_dir.mkdir()  # VNTextPatch fails if its output folder is missing
        target = (script_dir / _basename(rel)).resolve()
        if not target.is_relative_to(script_dir.resolve()):
            raise ImportFailed(rel, 0, "unsafe entry name")
        target.write_bytes(data)
        (script_dir / f"{COMMAND_LIST}.ybn").write_bytes(command_data)
        command = [str(tool_path(settings, VNTEXTPATCH)), "extractlocal", str(script_dir), str(json_dir)]
        returncode, lines = run(command, Path(tmp))
        output = "\n".join(lines)
        names = {_basename(rel), f"{COMMAND_LIST}.ybn"}
        if returncode != 0 or TOTAL_LINES not in output:
            return None, _tool_message(output, names)
        path = json_dir / f"{Path(rel).stem}.json"
        if not path.is_file():
            return [], ""
        try:
            entries = json.loads(path.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            return None, "VNTextPatch wrote a JSON that cannot be read"  # one bad sidecar must not end the run
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            return None, "VNTextPatch wrote a JSON that is not a list of entries"
        return entries, ""


def extract_scripts(settings: Settings, game_path: Path, exclude_archives: frozenset[str], work: Path, log: Log,
                    run: Run = subprocess_run) -> Extracted:
    """Read the game's archives and extract every story script, one tool call each.

    A script the tool could not read is skipped and named in `unreadable` (logged with the tool's message), because
    one bad scene must not cost the whole run. Every script failing means the command list itself could not be read,
    so that is an `ImportFailed` rather than an extraction of nothing. Archive and name problems raise it too.
    """
    scripts, archives = _archive_scripts(game_path, exclude_archives, log)
    story = _scripts(scripts)
    if not story:
        raise ImportFailed("", 0, "no .ybn scripts found")
    command_rel = next((rel for rel in scripts
                        if _is_engine_file(rel) and Path(rel).stem.lower() == COMMAND_LIST), None)
    if command_rel is None:  # VNTextPatch reads every scenario through it
        raise ImportFailed("", 0, f"no {COMMAND_LIST}.ybn to read the scripts with")
    work.mkdir(parents=True, exist_ok=True)
    entries: dict[str, list[dict]] = {}
    unreadable: dict[str, str] = {}
    for rel in story:
        found, message = _read_one(settings, rel, scripts[rel], scripts[command_rel], work, run)
        if found is None:
            unreadable[rel] = message
            log(f"VNTextPatch could not read {rel}: {message}")
        else:
            entries[rel] = found
    if unreadable and len(unreadable) == len(story):  # the command list is the one thing every script reads
        first = next(iter(unreadable))
        raise ImportFailed(first, 0, f"no script could be read, so {command_rel} is unreadable: {unreadable[first]}")
    return Extracted({rel: scripts[rel] for rel in entries}, entries, (command_rel, scripts[command_rel]), archives,
                     sorted(unreadable))
