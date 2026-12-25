"""The one VNTextPatch AdvHD script reader a game is read and written with.

The fork's `AdvHdReader` setting pins a reader, and unpinned it prints one line per script it read, naming every reader
that reached the end of it. This module parses that line and pins a reader in a copy of the tool folder; the bundled
config is never edited. `choose_reader` picks the reader our own `ws2` reads a game with. Nothing of kirikiri is
imported, so `ks_parser` may import this module.
"""

import re
import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.engines.advhd import ws2

READERS = ("cp932-1", "cp932-2", "cp932-3", "utf16-1", "utf16-2", "utf16-3")
CONFIG_KEY = "AdvHdReader"
READERS_PREFIX = "AdvHdReaders:"
_TOOL_FOLDER = "VNTextPatch"
_CONFIG_FILE = "VNTextPatch.exe.config"

# The file name is in the console code page, so it may be garbled: anchor on the last ` used=`, never on the name.
_LINE = re.compile(r"^AdvHdReaders: .+ used=(\S+) accepted=(\S*)$")
_SETTING = re.compile(rf'(key="{CONFIG_KEY}"\s+value=")[^"\r\n]*(")')


@dataclass(frozen=True)
class Readers:
    used: str
    accepted: tuple[str, ...]


def is_readers_line(line: str) -> bool:
    return line.strip().startswith(READERS_PREFIX)


def parse_readers(output: str) -> Readers | None:
    """The one readers line of `output`; None when there is none, there are two, or the line breaks the format."""
    found = [m for m in map(_LINE.match, (line.strip() for line in output.splitlines())) if m]
    if len(found) != 1:
        return None
    used, accepted = found[0].group(1), tuple(found[0].group(2).split(","))
    ranks = [READERS.index(r) if r in READERS else -1 for r in accepted]
    if -1 in ranks or ranks != sorted(set(ranks)) or used != accepted[0]:
        return None
    return Readers(used, accepted)


def choose_reader(scripts: Mapping[str, bytes], stored: str | None) -> str:
    """The reader that reads the most of `scripts` with text. On a tie the `stored` one wins, then the one that reads
    the most scripts at all, then the first in `READERS`. A `.ws2` does not say which it needs."""

    def score(reader: str) -> tuple[int, bool, int]:
        with_text = readable = 0
        for data in scripts.values():
            try:
                script = ws2.read(data, reader)
            except ws2.Ws2Error:
                continue
            readable += 1
            with_text += bool(script.entries)
        return with_text, reader == stored, readable

    return max(READERS, key=score)  # `max` keeps the first of equal scores


def set_reader(config: Path, reader: str) -> None:
    """Pins `reader` in that `exe.config`. Only ever called on a copy."""
    if reader not in READERS:
        raise ValueError(f"unknown AdvHD reader: {reader!r}")
    text = config.read_text(encoding="utf-8-sig")
    if not _SETTING.search(text):  # an old bundled config: say so rather than read with no pin
        raise RuntimeError(f"{config.name} has no {CONFIG_KEY} setting")
    config.write_text(_SETTING.sub(rf"\g<1>{reader}\g<2>", text), encoding="utf-8")


def pinned_settings(settings: Settings, reader: str, parent: Path) -> tuple[Settings, Path]:
    """Settings whose `tool_dir` holds a copy of only the VNTextPatch folder with `reader` pinned, and the folder to
    delete afterwards (under `parent`, so a job's work folder owns it)."""
    stage = Path(tempfile.mkdtemp(dir=parent))
    try:
        copy = stage / "tools" / _TOOL_FOLDER
        shutil.copytree(settings.tool_dir / _TOOL_FOLDER, copy)
        set_reader(copy / _CONFIG_FILE, reader)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return settings.model_copy(update={"tool_dir": stage / "tools"}), stage
