"""packaging/exe_icon.py: puts Tsumugi's icon into the launcher that Tsumugi.exe is made of."""
import runpy
import struct
from importlib.util import find_spec
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
module = runpy.run_path(str(ROOT / "packaging" / "exe_icon.py"))
with_icon, resources = module["with_icon"], module["resources"]
ICO = (ROOT / "backend" / "app" / "tray.ico").read_bytes()


@pytest.fixture(scope="module")
def launcher() -> bytes:
    pip = find_spec("pip")  # it carries its own copy of distlib
    path = pip and Path(pip.origin).parent / "_vendor" / "distlib" / "w64.exe"
    if not path or not path.exists():
        pytest.skip("this Python has no pip with distlib's launchers")
    return path.read_bytes()


def _icon(exe: bytes) -> dict[int, bytes]:
    """width: picture, read the way Windows does: from the group to the pictures it names"""
    data = {(r.type, r.id): exe[r.at:r.at + r.size] for r in resources(exe)}
    [group] = [d for (kind, _), d in data.items() if kind == 14]
    assert len(group) == 6 + 14 * struct.unpack_from("<H", group, 4)[0]
    entries = [struct.unpack_from("<BBBBHHIH", group, at) for at in range(6, len(group), 14)]
    assert all(size == len(data[3, number]) for *_, size, number in entries)
    return {width or 256: data[3, number] for width, *_, number in entries}


def test_the_exe_shows_our_icon(launcher):
    ours = with_icon(launcher, ICO)

    pictures = _icon(ours)
    assert set(pictures) == {16, 24, 32, 48, 64, 256}
    assert all(p.startswith(b"\x89PNG") and p in ICO and struct.unpack_from(">I", p, 16)[0] == width
               for width, p in pictures.items())


def test_only_resources_change_and_nothing_moves(launcher):
    ours = with_icon(launcher, ICO)
    first, last = launcher.index(b".rsrc"), launcher.index(b".reloc")
    start, end = (struct.unpack_from("<I", launcher, at + 20)[0] for at in (first, last))
    assert len(ours) == len(launcher)
    assert ours[:start] == launcher[:start] and ours[end:] == launcher[end:]
    assert [(r.type, r.id, r.at) for r in resources(ours)] == [(r.type, r.id, r.at) for r in resources(launcher)]


def test_an_icon_that_does_not_fit_stops_the_build(launcher):
    count = struct.unpack_from("<H", ICO, 4)[0]
    heavy = bytearray(ICO)
    for at in range(6, 6 + 16 * count, 16):
        if heavy[at] == 16:
            struct.pack_into("<I", heavy, at + 8, 5000)
    with pytest.raises(SystemExit, match="16"):
        with_icon(launcher, bytes(heavy))
