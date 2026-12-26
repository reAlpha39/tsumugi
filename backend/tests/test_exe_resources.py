"""packaging/exe_resources.py: the icon, name and Windows settings that release.sh links into our two programs."""
import runpy
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
res_file = runpy.run_path(str(ROOT / "packaging" / "exe_resources.py"))["res_file"]
ICO = (ROOT / "backend" / "app" / "tray.ico").read_bytes()
ICON, GROUP, VERSION, MANIFEST = 3, 14, 16, 24


def _entries(res: bytes) -> dict[tuple[int, int], bytes]:
    """(type, id): data, read the way a linker does"""
    found, at = {}, 0
    while at < len(res):
        assert at % 4 == 0
        size, header, *names = struct.unpack_from("<II4H", res, at)
        assert names[0] == names[2] == 0xFFFF and header == 32
        found[names[1], names[3]] = res[at + header:at + header + size]
        at += header + size + -size % 4
    assert at == len(res)
    return found


def _version(data: bytes) -> tuple[tuple[int, ...], dict[str, str]]:
    """the numbers, and the texts by name"""
    def node(at: int) -> tuple[str, int, int, int]:
        length, value_length, _ = struct.unpack_from("<3H", data, at)
        end = data.index(b"\0\0\0", at + 6) + 1
        end += (end - at) % 2
        key = data[at + 6:end].decode("utf-16-le")
        value = end + 2
        return key, value + -value % 4, value_length, at + length

    def children(at: int, end: int) -> list[int]:
        found = []
        while at < end:
            found.append(at)
            at = node(at)[3]
            at += -at % 4
        return found

    key, fixed, size, end = node(0)
    assert key == "VS_VERSION_INFO" and end == len(data) and size == 52
    signature, _, high, low = struct.unpack_from("<4I", data, fixed)
    assert signature == 0xFEEF04BD
    strings, translation = children(fixed + size, end)
    [table] = children(node(strings)[1], node(strings)[3])
    language, first, _, last = node(table)
    [var] = children(node(translation)[1], node(translation)[3])
    assert "%04x%04x" % struct.unpack_from("<HH", data, node(var)[1]) == language
    texts = {}
    for at in children(first, last):
        key, value, length, _ = node(at)
        texts[key] = data[value:value + 2 * length].decode("utf-16-le").rstrip("\0")
    return (high >> 16, high & 0xFFFF, low >> 16, low & 0xFFFF), texts


@pytest.fixture(scope="module")
def entries() -> dict[tuple[int, int], bytes]:
    return _entries(res_file(ICO, "v1.2.3"))


def test_a_res_file_starts_with_its_empty_entry(entries):
    assert next(iter(entries.items())) == ((0, 0), b"")


def test_the_icon_group_names_every_picture(entries):
    [group] = [d for (kind, _), d in entries.items() if kind == GROUP]
    count = struct.unpack_from("<H", group, 4)[0]
    assert len(group) == 6 + 14 * count and count == struct.unpack_from("<H", ICO, 4)[0]
    for at in range(6, len(group), 14):
        width, *_, size, number = struct.unpack_from("<BBBBHHIH", group, at)
        picture = entries[ICON, number]
        assert len(picture) == size and picture in ICO
        assert struct.unpack_from(">I", picture, 16)[0] == (width or 256)


def test_windows_shows_the_name_tsumugi(entries):
    numbers, texts = _version(entries[VERSION, 1])
    assert numbers == (1, 2, 3, 0)
    assert texts["FileDescription"] == texts["ProductName"] == "Tsumugi"
    assert texts["FileVersion"] == texts["ProductVersion"] == "1.2.3"


@pytest.mark.parametrize("version, numbers, text", [
    ("v0.1.0", (0, 1, 0, 0), "0.1.0"), ("v2.0.0-rc.4", (2, 0, 0, 0), "2.0.0-rc.4"), ("test", (0, 0, 0, 0), "test")])
def test_any_version_name_works(version, numbers, text):
    found, texts = _version(_entries(res_file(ICO, version))[VERSION, 1])
    assert found == numbers and texts["FileVersion"] == text


def test_long_paths_stay_allowed_and_no_admin_rights_are_asked(entries):
    manifest = entries[MANIFEST, 1].decode()
    assert "longPathAware" in manifest and ">true<" in manifest and 'level="asInvoker"' in manifest
