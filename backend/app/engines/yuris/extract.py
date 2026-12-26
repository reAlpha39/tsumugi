"""Yu-ris script extraction: the `.ypf` archives and each script in them, read with our own readers.

Nothing is written to disk; the caller decides where the result goes.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.engines.base import ImportFailed
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.yuris import script
from app.engines.yuris.adapter import (
    COMMAND_LIST, _basename, _command_names, _is_engine_file, _is_script, _scripts, archive_order,
)
from app.engines.yuris.ypf import NotYpfError, YpfFormatError, read_names, read_ypf

Log = Callable[[str], None]


@dataclass(frozen=True)
class Extracted:
    """What an extraction read. `scripts` and `entries` hold every story script that could be read, by entry
    name with its folder (`ysbin/yst00001.ybn`): the raw bytes, and its entries (`[]` for a script with no text).
    `command_list` is `ysc.ybn` at its own entry name. `archives` are the ones that held scripts, in read order, and
    `unreadable` the story scripts that could not be read, sorted, with their own bytes in `raw_unreadable`."""
    scripts: dict[str, bytes]
    entries: dict[str, list[dict]]
    command_list: tuple[str, bytes]
    archives: list[Path]
    unreadable: list[str]
    raw_unreadable: dict[str, bytes]


def _archive_scripts(game_path: Path, exclude_archives: frozenset[str], log: Log
                     ) -> tuple[dict[str, bytes], list[Path]]:
    """Every .ybn entry of every archive that holds one, later archives overriding earlier ones by basename.
    Archives are probed by their entry names, so the 1.6 GB `cg.ypf` is never read whole and the script
    archive is found whatever it is called. The archives read come back with the scripts: the build takes its
    version, key and entry metadata from them. A file that is no archive (a video named `op.ypf`) is skipped; a damaged
    archive is not, because it may hold scripts."""
    excluded = {_basename(name) for name in exclude_archives}  # a recorded slot is `pac/update1.ypf`
    archives = sorted((p for p in game_path.rglob("*.ypf") if p.name.lower() not in excluded), key=archive_order)
    chosen: dict[str, tuple[Path, str]] = {}
    read: list[Path] = []
    for archive in archives:
        try:
            names = read_names(archive)
        except NotYpfError:
            log(f"Skipped {archive.name}: it is not a YPF archive")
            continue
        except YpfFormatError as e:
            raise ImportFailed(archive.name, 0, f"cannot read archive: {e}") from e
        if story := [n for n in names if n.lower().startswith("scenario/") and n.lower().endswith(".txt")]:
            # such a game's `.ybn` files hold only menu text: an import of them would look finished without the story
            raise ImportFailed(archive.name, 0,
                               f"the story is in {len(story)} .txt files (scenario/), which Tsumugi cannot read")
        # read_names already turns the archive's `\` into `/`; normalise again so the check never depends on it
        rels = [_safe_relative(rel.replace("\\", "/")) for rel in names if _is_script(rel)]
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


def extract_scripts(game_path: Path, exclude_archives: frozenset[str], log: Log) -> Extracted:
    """Read the game's archives and every story script in them.

    A script that cannot be read is skipped and named in `unreadable` (logged with the reason), because one bad scene
    must not cost the whole run. Every script failing, a command list that cannot be read, and archive and name
    problems raise `ImportFailed`.
    """
    scripts, archives = _archive_scripts(game_path, exclude_archives, log)
    story = _scripts(scripts)
    if not story:
        raise ImportFailed("", 0, "no .ybn scripts found")
    command_rel = next((rel for rel in scripts
                        if _is_engine_file(rel) and Path(rel).stem.lower() == COMMAND_LIST), None)
    if command_rel is None:  # a script's commands are only numbers without it
        raise ImportFailed("", 0, f"no {COMMAND_LIST}.ybn to read the scripts with")
    names = _command_names(command_rel, scripts[command_rel])
    entries: dict[str, list[dict]] = {}
    unreadable: dict[str, str] = {}
    for rel in story:
        try:
            entries[rel] = script.as_json(script.entries(script.read(scripts[rel], names)))
        except script.ScriptError as e:
            unreadable[rel] = str(e)
            log(f"Could not read {rel}: {e}")
    if not entries:
        first, reason = next(iter(unreadable.items()))
        raise ImportFailed(first, 0, f"no script could be read: {reason}")
    return Extracted({rel: scripts[rel] for rel in entries}, entries, (command_rel, scripts[command_rel]), archives,
                     sorted(unreadable), {rel: scripts[rel] for rel in unreadable})
