"""Shared by the Artemis tests: a game folder the adapter detects, built from a magic and a name, not a real game."""

from pathlib import Path

EXE = b"MZ"


def artemis_game(folder: Path, *, archive: str = "game.pfs", magic: bytes = b"pf8", sub: str = "") -> Path:
    """A folder holding `game.exe` and `sub/archive` starting with `magic`; returns `folder`."""
    (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / "game.exe").write_bytes(EXE)
    (folder / sub / archive).write_bytes(magic + b"\x00" * 8)
    return folder
