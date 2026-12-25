"""Whether a game's exe checks its `app.asar`.

A maker can turn that check on inside the exe; stock Electron has it off. With it on, the exe holds a hash of the
archive's table and stops at once when they differ, so no patched archive can work.

The bytes come from a user's game folder: an exe that makes no sense has no check.
"""

from __future__ import annotations

from pathlib import Path

from app.engines.pe import read_resource

CHECKED = "this game's exe checks app.asar and would not start with a patched one, so Tsumugi cannot patch this game"

_SWITCHES = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX"  # then a version byte, a length byte and one character per switch
_CHECK = 4  # the place of the archive check in them


def checks_archive(folder: Path) -> bool:
    """Looks at every exe directly in `folder`: only Electron's own has the switches. A missing folder has none."""
    return any(_checks(path.read_bytes()) for path in folder.glob("*")
               if path.suffix.lower() == ".exe" and path.is_file())


def _checks(exe: bytes) -> bool:
    text = exe.find(_SWITCHES)
    if text < 0:
        return False
    at = text + len(_SWITCHES)
    version, length, switches = exe[at:at + 1], exe[at + 1:at + 2], exe[at + 2:at + 3 + _CHECK]
    if version != b"\1" or length <= bytes((_CHECK,)) or switches[_CHECK:] != b"1":
        return False
    # Electron before 30 does not check on Windows. A later one does not start without this resource.
    return read_resource(exe, "INTEGRITY", "ELECTRONASAR") is not None
