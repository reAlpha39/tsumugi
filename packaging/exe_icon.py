"""Puts Tsumugi's icon into distlib's launcher: python3 exe_icon.py <launcher> <icon.ico> <result>.

It replaces the launcher's own in place, so nothing in the exe moves and no Windows tool is needed.
"""
import struct
import sys
from pathlib import Path
from typing import NamedTuple

WIDTHS = (256, 64, 48, 32, 24, 16)  # the launcher has 7 slots, the smallest too small for any picture of ours
ICON, GROUP = 3, 14  # RT_ICON, RT_GROUP_ICON


class Resource(NamedTuple):
    type: int
    id: int
    entry: int  # where its IMAGE_RESOURCE_DATA_ENTRY is: address, size
    at: int
    size: int


def resources(exe: bytes) -> list[Resource]:
    pe = struct.unpack_from("<I", exe, 0x3C)[0]
    count, optional = struct.unpack_from("<H", exe, pe + 6)[0], struct.unpack_from("<H", exe, pe + 20)[0]
    sections = [struct.unpack_from("<8s4I", exe, pe + 24 + optional + 40 * i) for i in range(count)]
    address, start = next((s[2], s[4]) for s in sections if s[0].rstrip(b"\0") == b".rsrc")

    def walk(directory: int, path: tuple[int, ...]) -> list[Resource]:
        named, numbered = struct.unpack_from("<HH", exe, directory + 12)
        found = []
        for i in range(named + numbered):
            key, offset = struct.unpack_from("<II", exe, directory + 16 + 8 * i)
            if offset & 0x80000000:
                found += walk(start + (offset & 0x7FFFFFFF), (*path, key))
            else:
                where, size = struct.unpack_from("<II", exe, start + offset)
                found.append(Resource(path[0], path[1], start + offset, where - address + start, size))
        return found

    return walk(start, ())


def with_icon(launcher: bytes, ico: bytes) -> bytes:
    exe = bytearray(launcher)

    def put(slot: Resource, data: bytes, what: str) -> None:
        if len(data) > slot.size:
            sys.exit(f"{what} needs {len(data)} bytes, and the launcher has {slot.size}.")
        exe[slot.at:slot.at + slot.size] = data.ljust(slot.size, b"\0")
        struct.pack_into("<I", exe, slot.entry + 4, len(data))

    found = resources(launcher)
    slots = sorted((r for r in found if r.type == ICON), key=lambda r: r.size, reverse=True)
    pictures = {}
    for i in range(struct.unpack_from("<H", ico, 4)[0]):
        about, size, at = struct.unpack_from("<8sII", ico, 6 + 16 * i)
        pictures[about[0] or 256] = about, ico[at:at + size]
    group = struct.pack("<HHH", 0, 1, len(WIDTHS))
    for width, slot in zip(WIDTHS, slots):
        about, picture = pictures[width]
        put(slot, picture, f"The icon's {width} pixel picture")
        group += about + struct.pack("<IH", len(picture), slot.id)
    put(next(r for r in found if r.type == GROUP), group, "The icon")
    return bytes(exe)


if __name__ == "__main__":
    launcher, icon, result = map(Path, sys.argv[1:])
    result.write_bytes(with_icon(launcher.read_bytes(), icon.read_bytes()))
