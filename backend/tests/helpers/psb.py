"""Build PSB files for tests, laid out as the games' own, and read them back whole."""

import struct
import zlib
from itertools import accumulate

from app.engines.kirikiri.psb import Node, Path, Psb


def build_psb(root: object, version: int = 3, resources: tuple[bytes, ...] = (), mdf: bool = False) -> bytes:
    """A PSB holding `root`: dict, list, str, int, None, and bytes for a resource that is also in `resources`."""
    names = sorted(set(_keys(root)), key=str.encode)
    strings: dict[str, int] = {}

    def value(v: object) -> bytes:
        if v is None:
            return b"\x01"
        if isinstance(v, int):
            return b"\x04" if v == 0 else b"\x08" + v.to_bytes(4, "little", signed=True)
        if isinstance(v, str):
            index = strings.setdefault(v, len(strings))
            size = max(1, (index.bit_length() + 7) // 8)
            return bytes([0x14 + size]) + index.to_bytes(size, "little")
        if isinstance(v, bytes):
            return b"\x19" + bytes([resources.index(v)])
        if isinstance(v, list):
            return b"\x20" + children(v)
        items = sorted((names.index(k), x) for k, x in v.items())
        return b"\x21" + _array([i for i, _ in items]) + children([x for _, x in items])

    def children(values: list) -> bytes:
        body, at, offsets = bytearray(), {}, []
        for v in values:
            data = value(v)
            if data not in at:
                at[data] = len(body)
                body += data
            offsets.append(at[data])
        return _array(offsets) + bytes(body)

    table, entries = _names_table(names), value(root)
    texts = [s.encode() + b"\0" for s in strings]
    head = 44 if version > 2 else 40
    parts = [table, entries, _array(_starts(texts)), b"".join(texts), _array(_starts(resources))]
    parts += [_array([len(r) for r in resources]), b"".join(resources)]
    o_names, o_entries, o_stroff, o_strdata, o_coff, o_clen, o_cdata = accumulate(map(len, parts[:-1]), initial=head)
    sections = struct.pack("<8I", head, o_names, o_stroff, o_strdata, o_coff, o_clen, o_cdata, o_entries)
    checksum = struct.pack("<I", zlib.adler32(sections)) if version > 2 else b""
    data = struct.pack("<4sHH", b"PSB\0", version, 0) + sections + checksum + b"".join(parts)
    return b"mdf\0" + struct.pack("<I", len(data)) + zlib.compress(data) if mdf else data


def value(psb: Psb, path: Path) -> Node:
    """The node at a path, through items and fields."""
    node = psb.root
    for step in path:
        node = psb.fields(node)[step] if isinstance(step, str) else psb.items(node)[step]
    return node


def everything(psb: Psb, node: Node | None = None) -> object:
    """The tree as Python lists, dicts and strings; None for every other type."""
    node = psb.root if node is None else node
    if (items := psb.items(node)) is not None:
        return [everything(psb, child) for child in items]
    if (fields := psb.fields(node)) is not None:
        return {name: everything(psb, child) for name, child in fields.items()}
    return psb.text(node)


def _keys(v: object):
    if isinstance(v, dict):
        for key, child in v.items():
            yield key
            yield from _keys(child)
    elif isinstance(v, list):
        for child in v:
            yield from _keys(child)


def _starts(parts) -> list[int]:
    return list(accumulate(map(len, parts), initial=0))[:-1]


def _array(values: list[int]) -> bytes:
    count_size = max(1, (len(values).bit_length() + 7) // 8)
    width = max(1, (max(values, default=0).bit_length() + 7) // 8)
    body = b"".join(v.to_bytes(width, "little") for v in values)
    return bytes([0x0C + count_size]) + len(values).to_bytes(count_size, "little") + bytes([0x0C + width]) + body


def _names_table(names: list[str]) -> bytes:
    """The three arrays: a character's node is its parent's base plus its byte, a name ends in a 0 byte."""
    tree: dict = {}
    for name in names:
        at = tree
        for byte in name.encode() + b"\0":
            at = at.setdefault(byte, {})
    base, parent, ends, used = {0: 0}, {0: 0}, {}, {0}

    def place(node: int, children: dict, path: bytes) -> None:
        if not children:
            return
        start = next(b for b in range(1, 1 << 16) if not any(b + byte in used for byte in children))
        base[node] = start
        used.update(start + byte for byte in children)
        for byte, below in children.items():
            parent[start + byte] = node
            if byte == 0:
                ends[path] = start
            else:
                place(start + byte, below, path + bytes([byte]))

    place(0, tree, b"")
    size = max(used) + 1
    tables = _array([base.get(i, 0) for i in range(size)]) + _array([parent.get(i, 0) for i in range(size)])
    return tables + _array([ends[name.encode()] for name in names])
