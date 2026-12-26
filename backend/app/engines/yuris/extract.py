"""Yu-ris script extraction: the `.ypf` archives and each script in them, read with our own readers. An archive ours
cannot open goes to `unpack` (GARbro, then msg-tool).

The caller decides where the result goes.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.engines.base import ImportFailed
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.unpack import Unpack, all_failed, no_tools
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
    `unreadable` the story scripts that could not be read, sorted, with their own bytes in `raw_unreadable`. `by_tool`
    names the archives only another tool could open: Build cannot read those."""
    scripts: dict[str, bytes]
    entries: dict[str, list[dict]]
    command_list: tuple[str, bytes]
    archives: list[Path]
    unreadable: list[str]
    raw_unreadable: dict[str, bytes]
    by_tool: list[str] = field(default_factory=list)


def _is_story_text(name: str) -> bool:
    return name.lower().startswith("scenario/") and name.lower().endswith(".txt")


def _archive_scripts(game_path: Path, exclude_archives: frozenset[str], log: Log, unpack: Unpack
                     ) -> tuple[dict[str, bytes], list[Path], list[str]]:
    """Every .ybn entry of every archive that holds one, later archives overriding earlier ones by basename.
    Archives are probed by their entry names, so the 1.6 GB `cg.ypf` is never read whole and the script
    archive is found whatever it is called. The archives read come back with the scripts: the build takes its
    version, key and entry metadata from them. A file that is no archive (a video named `op.ypf`) is skipped; one that
    neither our reader nor `unpack` can open is not, because it may hold scripts. The last list names those `unpack`
    opened."""
    excluded = {_basename(name) for name in exclude_archives}  # a recorded slot is `pac/update1.ypf`
    archives = sorted((p for p in game_path.rglob("*.ypf") if p.name.lower() not in excluded), key=archive_order)
    chosen: dict[str, tuple[Path, str]] = {}
    read: list[Path] = []
    opened: dict[Path, dict[str, bytes]] = {}  # by `unpack`
    failures: list[ImportFailed] = []
    for archive in archives:
        try:
            names = read_names(archive)
        except NotYpfError:
            log(f"Skipped {archive.name}: it is not a YPF archive")
            continue
        except YpfFormatError as e:
            try:
                opened[archive] = unpack(archive, lambda n: _is_script(n) or _is_story_text(n), f"cannot read archive: {e}")
            except ImportFailed as failed:
                failures.append(failed)
                continue
            names = list(opened[archive])
        if story := [n for n in names if _is_story_text(n)]:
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
            held = opened.get(archive) or {e.name: e.payload for e in read_ypf(archive).entries}
        except YpfFormatError as e:
            try:
                held = opened[archive] = unpack(archive, set(rels).__contains__, f"cannot read its contents: {e}")
            except ImportFailed as failed:
                failures.append(failed)
                continue
        for rel in rels:
            if rel not in held:
                raise ImportFailed(rel, 0, f"cannot read from {archive.name}: {rel}")
            payloads[rel] = held[rel]
    if failures:
        raise all_failed(failures)
    scripts = {rel: payloads[rel] for rel in sorted(payloads)}
    return scripts, read, [archive.name for archive in read if archive in opened]


def extract_scripts(game_path: Path, exclude_archives: frozenset[str], log: Log, unpack: Unpack = no_tools) -> Extracted:
    """Read the game's archives and every story script in them.

    A script that cannot be read is skipped and named in `unreadable` (logged with the reason), because one bad scene
    must not cost the whole run. Every script failing, a command list that cannot be read, and archive and name
    problems raise `ImportFailed`.
    """
    scripts, archives, by_tool = _archive_scripts(game_path, exclude_archives, log, unpack)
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
                     sorted(unreadable), {rel: scripts[rel] for rel in unreadable}, by_tool)
