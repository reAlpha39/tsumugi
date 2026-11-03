"""A dummy Siglus game folder: the two files detection reads, an exe and a `Scene.pck`."""

from pathlib import Path


def siglus_game(folder: Path, *, exe: str = "SiglusEngine.exe", sub: str = "") -> Path:
    """Writes `exe` and `Scene.pck` under `folder/sub` and returns `folder`."""
    target = folder / sub if sub else folder
    target.mkdir(parents=True, exist_ok=True)
    (target / exe).write_bytes(b"MZ")
    (target / "Scene.pck").write_bytes(b"PCK")
    return folder
