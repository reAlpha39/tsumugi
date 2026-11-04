"""Artemis script extraction: the `.ast` and `scenario/*.lua` entries of the game's `.pfs` archives.

GARbro lists and extracts an archive's entries; only `.ast` and `scenario/*.lua` are read, and `system\\*.asb`, the
media entries and `system\\*.lua` are never written. There is no decompress-and-sniff probe as BGI needs: a `.pfs` is
a script archive when its listing holds `.ast` or `scenario/*.lua` entries, and the archive name alone says nothing.

An `.ast` is read one script per VNTextPatch call. A `.lua` is parsed in-process (`lua_scenario`), so the Lua path runs
no subprocess for text and a Stop has nothing to kill there.

`extractlocal` is all-or-nothing: one script it cannot read aborts the call and writes no JSON for any file in it
(measured: `toshi_19.ast` on Toshiue Kanojo 2). So it is always called on exactly one file.

Every subprocess goes through the `run` callback, which the caller supplies. That keeps this module testable with
fakes: the extraction job passes a stop-aware runner (Stop and the job deadline kill the tool), and `subprocess_run`
is the plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
"""

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app import garbro
from app.core.config import Settings
from app.core.tools import tool_path
from app.engines.artemis import lua_scenario
from app.engines.artemis.adapter import is_ast, pfs_archives, read_entries
from app.engines.base import ImportFailed
from app.engines.bgi.adapter import named
from app.engines.bgi.extract import Run, _extract, _list, _local, subprocess_run
from app.engines.kirikiri.scn import VNTEXTPATCH

# `subprocess_run` is re-exported on purpose: the export's read-back looks it up on this module at call time, so a
# test can replace it here.
TOTAL_LINES = "Total lines:"  # what VNTextPatch prints for a script it parsed; a failure prints an error instead
ENGINE_SCRIPTS = ".asb"  # `system\\ui.asb` and friends: engine and menu bytecode, never story text

Log = Callable[[str], None]


@dataclass(frozen=True)
class Extracted:
    """What an extraction read, by `/`-separated rel with its folder (`script/scene_a.ast`): every readable script's
    bytes, its entries (`[]` for a stub with no text), and what could not be read — script rels and archive names,
    sorted."""
    scripts: dict[str, bytes]
    entries: dict[str, list[dict]]
    unreadable: list[str]


def read_one(settings: Settings, rel: str, data: bytes, work: Path, run: Run) -> tuple[list[dict] | None, str]:
    """`extractlocal` on exactly one script, in its own folder.

    The entries (`[]` when it read the script and found no strings), or None with the reason. The tool exits 0 even
    when it cannot read a script, writing no JSON, so its output is the only sign it parsed one: `Total lines` with
    no JSON is a stub, and anything else is a failure.
    """
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp)
        script_dir, json_dir = folder / "script", folder / "json"
        script_dir.mkdir()
        json_dir.mkdir()  # VNTextPatch fails if its output folder is missing
        (script_dir / Path(rel).name).write_bytes(data)  # extractlocal only reads the extensions it knows
        command = [str(tool_path(settings, VNTEXTPATCH)), "extractlocal", str(script_dir), str(json_dir)]
        returncode, lines = run(command, folder)
        path = json_dir / f"{Path(rel).stem}.json"
        if path.is_file():
            entries = read_entries(path)
            return (entries, "") if entries is not None else (None, "VNTextPatch wrote a JSON that cannot be read")
        if returncode != 0 or not any(TOTAL_LINES in line for line in lines):
            return None, _message(lines)
        return [], ""


def _message(lines: list[str]) -> str:
    """The tool's own last word: its output lists the files it looked at before saying what went wrong."""
    said = [line.strip() for line in lines if line.strip()]
    return said[-1] if said else "VNTextPatch could not read it"


def extract_scripts(
    settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run
) -> Extracted:
    """Every readable `.ast` and `scenario/*.lua` script of the game's `.pfs` archives, and what could not be read.

    A script neither the tool nor the Lua reader could read is skipped and named in `unreadable`, because one bad
    scene must not cost the whole run. Nothing readable at all is an `ImportFailed`: a game whose scripts are all
    unreadable must say so rather than import an empty project.
    """
    work.mkdir(parents=True, exist_ok=True)
    taken: dict[str, bytes] = {}  # lower-cased rel -> the bytes that won it
    rels: dict[str, str] = {}  # lower-cased rel -> the rel as the winning entry spells it
    failed: list[str] = []  # an archive that would not list or come out, or a name GARbro would not write
    unreadable: list[str] = []  # a rel VNTextPatch or the Lua reader refused (nothing supersedes it: the loop is done)
    not_scripts: list[str] = []  # a `.lua` that is not a scenario table; named only when nothing at all was read
    for archive in pfs_archives(game_path):
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            folder = Path(tmp)
            names = _list(settings, archive, folder, run)
            if names is None:
                log(f"Could not list {archive.name}; its scripts are reported unread")
                failed.append(archive.name)
                continue
            ast = [name for name in names if is_ast(name)]
            # by name only: `scenario/label.lua` passes here and is refused below, once its bytes are at hand
            lua = [name for name in names if lua_scenario.is_scenario(name)]
            wanted = [*ast, *lua]
            if not wanted:
                log(f"Skipped {archive.name}: no story scripts")
                continue
            engine = sum(1 for name in names if name.lower().endswith(ENGINE_SCRIPTS))
            if engine:
                log(f"Skipped {engine} engine scripts (.asb) in {archive.name}")
            if unsafe := garbro.unsafe_names(wanted):
                log(f"Skipped {archive.name}: unsafe entry name {unsafe[0]}")
                failed.extend(unsafe)
                continue
            if not _extract(settings, archive, wanted, folder, run):
                log(f"Could not extract {archive.name}; its {len(wanted)} scripts are reported unread")
                failed.extend(name.replace("\\", "/") for name in wanted)
                continue
            count = 0
            for name in wanted:
                rel = name.replace("\\", "/")
                path = folder / _local(name)
                if path.is_symlink():
                    log(f"Skipped {archive.name}/{name}: it is a link")
                    failed.append(rel)
                    continue
                if not path.is_file():  # listed, exit 0, nothing written: report it rather than lose it
                    log(f"Skipped {archive.name}/{name}: GARbro wrote no file for it")
                    failed.append(rel)
                    continue
                key = rel.lower()
                if key in taken:  # names differing only in case are the same file on Windows
                    log(f"{rel} in {archive.name} replaces {rels[key]} from an earlier archive")
                taken[key] = path.read_bytes()  # the later archive wins
                rels[key] = rel
                count += 1
            log(f"Extracted {count} scripts from {archive.name}")

    # A name that failed is reported only when no later archive supplied the rel: the owner must not be told a scene
    # failed while it is in the project. BGI guards this the same way (`bgi/extract.py`, `name not in taken`).
    reported = [name for name in dict.fromkeys(failed) if _key(name) not in taken]
    if not taken:
        if reported:  # an archive that would not list or come out must be named, not called empty
            raise ImportFailed("", 0, f"could not read any story script: {named(sorted(set(reported)))}")
        raise ImportFailed("", 0, "no story scripts (.ast or scenario/*.lua) in the game's .pfs archives")
    scripts: dict[str, bytes] = {}
    entries: dict[str, list[dict]] = {}
    for key in sorted(taken):
        rel = rels[key]
        if rel.lower().endswith(".lua"):
            reader = "The Lua reader"
            if not lua_scenario.is_scenario(rel, taken[key]):  # `scenario/label.lua` is a label index, not a script
                log(f"Skipped {rel}: not a scenario table")
                not_scripts.append(rel)
                continue
            entries_or_none, message = lua_scenario.read_entries(taken[key]), "not a scenario this reader understands"
        else:
            reader = "VNTextPatch"
            entries_or_none, message = read_one(settings, rel, taken[key], work, run)
        if entries_or_none is None:
            unreadable.append(rel)
            log(f"{reader} could not read {rel}: {message}")
            continue
        scripts[rel] = taken[key]
        entries[rel] = entries_or_none
    unreadable.extend(reported)
    if not scripts:  # nothing readable at all: say so rather than import an empty project
        raise ImportFailed("", 0, f"could not read any story script: {named(sorted(set(unreadable) or not_scripts))}")
    return Extracted(scripts, entries, sorted(set(unreadable)))


def _key(name: str) -> str:
    """An entry name as `taken` keys it: `/`-separated and lower-cased, since Windows names differ only in case."""
    return name.replace("\\", "/").lower()
