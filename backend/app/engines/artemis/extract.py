"""Artemis script extraction: the `.ast` and `scenario/*.lua` entries of the game's `.pfs` archives.

GARbro lists and extracts an archive's entries; only `.ast` and `scenario/*.lua` are read, and `system\\*.asb`, the
media entries and `system\\*.lua` are never written. There is no decompress-and-sniff probe as BGI needs: a `.pfs` is
a script archive when its listing holds `.ast` or `scenario/*.lua` entries, and the archive name alone says nothing.

An `.ast` (`ast_script`) and a `.lua` (`lua_scenario`) are both read in-process, so GARbro and msg-tool (which unpacks an
archive GARbro cannot read in full) are the only tools a Stop has to kill.

Every subprocess goes through the `run` callback, which the caller supplies. That keeps this module testable with
fakes: the extraction job passes a stop-aware runner (Stop and the job deadline kill the tool), and `subprocess_run`
is the plain default, where a hung tool ends at `TOOL_TIMEOUT_S`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app import garbro
from app.core.config import Settings
from app.engines.artemis import lua_scenario
from app.engines.artemis.adapter import is_ast, pfs_archives
from app.engines.artemis.ast_script import AstError, parse
from app.engines.base import ImportFailed
from app.engines.bgi.adapter import named
from app.engines.bgi.extract import Run, Taken, _extract, _list, _local, subprocess_run, take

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


def _read_script(rel: str, data: bytes, log: Log) -> tuple[list[dict] | None, bool, int]:
    """One script's entries (None when its reader refused it), whether it is in the older `.ast` layout, and how
    many of its `text` and `select` parts gave no entry."""
    if rel.lower().endswith(".lua"):
        found = lua_scenario.read_entries(data)
        if found is None:
            log(f"The Lua reader could not read {rel}: not a scenario this reader understands")
        return found, False, 0
    try:
        script = parse(data)
    except AstError as e:
        log(f"Could not read {rel}: {e}")
        return None, False, 0
    return script.entries(), script.older_layout, script.unread


def _wanted(names: list[str]) -> list[str]:
    """By name only: `scenario/label.lua` passes here and is refused later, once its bytes are at hand."""
    return [*(n for n in names if is_ast(n)), *(n for n in names if lua_scenario.is_scenario(n))]


def _by_garbro(settings: Settings, archive: Path, folder: Path, log: Log, run: Run) -> Taken:
    names = _list(settings, archive, folder, run)
    if names is None:
        log(f"Could not list {archive.name}; its scripts are reported unread")
        return Taken({}, [archive.name], incomplete=True)
    wanted = _wanted(names)
    if not wanted:
        log(f"Skipped {archive.name}: no story scripts")
        return Taken({}, [])
    engine = sum(1 for name in names if name.lower().endswith(ENGINE_SCRIPTS))
    if engine:
        log(f"Skipped {engine} engine scripts (.asb) in {archive.name}")
    if unsafe := garbro.unsafe_names(wanted):
        log(f"Skipped {archive.name}: unsafe entry name {unsafe[0]}")
        return Taken({}, unsafe)
    extracted = _extract(settings, archive, wanted, folder, run)
    if extracted is False:
        log(f"Could not extract {archive.name}; its {len(wanted)} scripts are reported unread")
        return Taken({}, [name.replace("\\", "/") for name in wanted], incomplete=True)
    scripts, failed, incomplete = {}, [], extracted is None
    for name in wanted:
        rel, path = name.replace("\\", "/"), folder / _local(name)
        if path.is_symlink():
            log(f"Skipped {archive.name}/{name}: it is a link")
            failed.append(rel)
        elif not path.is_file():  # listed, exit 0, nothing written: report it rather than lose it
            log(f"Skipped {archive.name}/{name}: GARbro wrote no file for it")
            failed.append(rel)
            incomplete = True
        else:
            scripts[rel] = path.read_bytes()
    log(f"Extracted {len(scripts)} scripts from {archive.name}")
    return Taken(scripts, failed, incomplete)


def _by_msg_tool(archive: Path, folder: Path, names: list[str], log: Log) -> Taken:
    scripts = {name: (folder / name).read_bytes() for name in _wanted(names)}
    log(f"Extracted {len(scripts)} scripts from {archive.name}" if scripts else f"Skipped {archive.name}: no story scripts")
    return Taken(scripts, [])


def extract_scripts(
    settings: Settings, game_path: Path, work: Path, log: Log, run: Run = subprocess_run
) -> Extracted:
    """Every readable `.ast` and `scenario/*.lua` script of the game's `.pfs` archives, and what could not be read.

    A script its reader could not read is skipped and named in `unreadable`, because one bad
    scene must not cost the whole run. Nothing readable at all is an `ImportFailed`: a game whose scripts are all
    unreadable must say so rather than import an empty project.
    """
    work.mkdir(parents=True, exist_ok=True)
    taken: dict[str, bytes] = {}  # lower-cased rel -> the bytes that won it
    rels: dict[str, str] = {}  # lower-cased rel -> the rel as the winning entry spells it
    failed: list[str] = []  # an archive that would not list or come out, or a name GARbro would not write
    unreadable: list[str] = []  # a rel its reader refused (nothing supersedes it: the loop is done)
    not_scripts: list[str] = []  # a `.lua` that is not a scenario table; named only when nothing at all was read
    for archive in pfs_archives(game_path):
        got = take(settings, archive, work, log, run, _by_garbro, _by_msg_tool)
        failed.extend(got.failed)
        for rel, data in got.scripts.items():
            key = rel.lower()
            if key in taken:  # names differing only in case are the same file on Windows
                log(f"{rel} in {archive.name} replaces {rels[key]} from an earlier archive")
            taken[key] = data  # the later archive wins
            rels[key] = rel

    # A name that failed is reported only when no later archive supplied the rel: the owner must not be told a scene
    # failed while it is in the project. BGI guards this the same way (`bgi/extract.py`, `name not in taken`).
    reported = [name for name in dict.fromkeys(failed) if _key(name) not in taken]
    if not taken:
        if reported:  # an archive that would not list or come out must be named, not called empty
            raise ImportFailed("", 0, f"could not read any story script: {named(sorted(set(reported)))}")
        raise ImportFailed("", 0, "no story scripts (.ast or scenario/*.lua) in the game's .pfs archives")
    scripts: dict[str, bytes] = {}
    entries: dict[str, list[dict]] = {}
    older: list[str] = []  # read, but in a layout without entries we can take
    unread: dict[str, int] = {}  # rel -> its parts that gave no entry
    for key in sorted(taken):
        rel = rels[key]
        if rel.lower().endswith(".lua") and not lua_scenario.is_scenario(rel, taken[key]):
            log(f"Skipped {rel}: not a scenario table")  # `scenario/label.lua` is a label index, not a script
            not_scripts.append(rel)
            continue
        found, older_layout, skipped = _read_script(rel, taken[key], log)
        if skipped:
            unread[rel] = skipped
        if older_layout:
            older.append(rel)
        if found is None:
            unreadable.append(rel)
            continue
        scripts[rel] = taken[key]
        entries[rel] = found
    if older:
        log(f"{len(older)} scripts are in an older layout without astver, which Tsumugi does not read: {named(older)}")
    if unread:
        count, where = sum(unread.values()), named(list(unread))
        log(f"{count} blocks in {len(unread)} scripts hold text or choices in a form Tsumugi does not read: {where}")
    unreadable.extend(reported)
    if not scripts:  # nothing readable at all: say so rather than import an empty project
        raise ImportFailed("", 0, f"could not read any story script: {named(sorted(set(unreadable) or not_scripts))}")
    return Extracted(scripts, entries, sorted(set(unreadable)))


def _key(name: str) -> str:
    """An entry name as `taken` keys it: `/`-separated and lower-cased, since Windows names differ only in case."""
    return name.replace("\\", "/").lower()
