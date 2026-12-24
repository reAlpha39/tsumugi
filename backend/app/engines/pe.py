"""Bounds-checked reads of a PE executable's sections and resources.

The bytes come from a user's game folder: a malformed file gives None, never an exception.
"""

from __future__ import annotations

from collections.abc import Iterator

_PE32 = 0x10B
_PE32_PLUS = 0x20B


def u16(data: bytes, pos: int) -> int:
    return int.from_bytes(data[pos:pos + 2], "little")


def u32(data: bytes, pos: int) -> int:
    return int.from_bytes(data[pos:pos + 4], "little")


def pe_info(exe: bytes) -> tuple[int, list[tuple[int, int, int, int]], int] | None:
    """`(image_base, sections, resource_rva)` for a PE32/PE32+ image, or None.

    Each section is `(virtual_address, virtual_size, raw_size, raw_offset)`. A resource RVA is
    validated by `rva_to_offset` when it is used.
    """
    if len(exe) < 0x40 or exe[0:2] != b"MZ":
        return None
    pe = u32(exe, 0x3C)
    if pe + 24 > len(exe) or exe[pe:pe + 4] != b"PE\x00\x00":
        return None
    coff = pe + 4
    count = u16(exe, coff + 2)
    opt_size = u16(exe, coff + 16)
    opt = coff + 20
    if opt + opt_size > len(exe):
        return None
    magic = u16(exe, opt)
    if magic == _PE32:
        image_base, directories = u32(exe, opt + 28), opt + 96
    elif magic == _PE32_PLUS:
        image_base, directories = int.from_bytes(exe[opt + 24:opt + 32], "little"), opt + 112
    else:
        return None
    n_directories = u32(exe, opt + (92 if magic == _PE32 else 108))
    if n_directories < 3:
        return None
    rsrc_rva = u32(exe, directories + 2 * 8)
    sections_start = opt + opt_size
    sections: list[tuple[int, int, int, int]] = []
    for i in range(count):
        pos = sections_start + i * 40
        if pos + 40 > len(exe):
            return None
        sections.append((u32(exe, pos + 12), u32(exe, pos + 8), u32(exe, pos + 16), u32(exe, pos + 20)))
    return image_base, sections, rsrc_rva


def rva_to_offset(exe: bytes, sections: list[tuple[int, int, int, int]], rva: int) -> int | None:
    for vaddr, vsize, rsize, raw in sections:
        if vaddr <= rva < vaddr + max(vsize, rsize) and raw:
            offset = raw + (rva - vaddr)
            if offset < len(exe):
                return offset
    return None


def section_bytes(exe: bytes, sections: list[tuple[int, int, int, int]], name: str) -> bytes | None:
    """A named section's raw bytes, or None. Section names never need the full image."""
    pe = u32(exe, 0x3C)
    coff = pe + 4
    count = u16(exe, coff + 2)
    opt_size = u16(exe, coff + 16)
    start = coff + 20 + opt_size
    for i in range(count):
        pos = start + i * 40
        if pos + 40 > len(exe):
            return None
        raw_name = exe[pos:pos + 8].rstrip(b"\x00").decode("ascii", errors="replace")
        if raw_name == name:
            raw = u32(exe, pos + 20)
            size = u32(exe, pos + 16)
            if raw and raw + size <= len(exe):
                return exe[raw:raw + size]
    return None


def read_resource(exe: bytes, type_name: str, name: str | None = None) -> bytes | None:
    """The `type_name/name/<language>` resource payload (the type's first name when `name` is None), or None.

    Both names are compared without case.
    """
    info = pe_info(exe)
    if info is None:
        return None
    _image_base, sections, rsrc_rva = info
    base = rva_to_offset(exe, sections, rsrc_rva)
    if base is None:
        return None

    def children(directory: int) -> list[tuple[str | int, bool, int]] | None:
        if directory + 16 > len(exe):
            return None
        named, ids = u16(exe, directory + 12), u16(exe, directory + 14)
        found: list[tuple[str | int, bool, int]] = []
        for i in range(named + ids):
            pos = directory + 16 + i * 8
            if pos + 8 > len(exe):
                return None
            name_field, offset_field = u32(exe, pos), u32(exe, pos + 4)
            if name_field & 0x80000000:
                name_at = base + (name_field & 0x7FFFFFFF)
                if name_at + 2 > len(exe):
                    return None
                length = u16(exe, name_at)
                text = exe[name_at + 2:name_at + 2 + length * 2]
                name: str | int = text.decode("utf-16-le", errors="replace")
            else:
                name = name_field
            found.append((name, bool(offset_field & 0x80000000), base + (offset_field & 0x7FFFFFFF)))
        return found

    def subdirectory(directory: int, wanted: str | None) -> int | None:
        for found, is_dir, child in children(directory) or []:
            if is_dir and (wanted is None or (isinstance(found, str) and found.upper() == wanted.upper())):
                return child
        return None

    of_type = subdirectory(base, type_name)
    if of_type is None:
        return None
    of_name = subdirectory(of_type, name)
    if of_name is None:
        return None
    for _language, is_dir, data_entry in (children(of_name) or []):
        if is_dir or data_entry + 16 > len(exe):
            continue
        data_rva, data_size = u32(exe, data_entry), u32(exe, data_entry + 4)
        offset = rva_to_offset(exe, sections, data_rva)
        if offset is not None and offset + data_size <= len(exe):
            return exe[offset:offset + data_size]
    return None


def embedded_images(exe: bytes) -> Iterator[bytes]:
    """`exe` from each `MZ` whose header offset points at a `PE` signature inside the file: itself first, then any exe
    stored inside it."""
    pos = exe.find(b"MZ")
    while pos >= 0:
        if pos + 0x40 <= len(exe):
            header = pos + u32(exe, pos + 0x3C)
            if exe[header:header + 4] == b"PE\x00\x00":
                yield exe[pos:]
        pos = exe.find(b"MZ", pos + 2)
