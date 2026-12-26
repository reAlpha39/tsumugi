"""The PSB container of a `.scn` scene: read values on demand, and write new texts without touching the rest.

A value is only decoded when asked for, because decoding a whole scene is about 20 times slower. Writing rebuilds
the lists and dictionaries on the way to a changed text and copies every other byte, so nothing we do not
understand can be lost.
"""

import functools
import struct
import zlib
from collections.abc import Callable, Mapping
from typing import NamedTuple

MAGICS = (b"PSB\0", b"mdf\0")
Path = tuple[str | int, ...]  # ("scenes", 0, "texts", 3, 1)
HEADER_LENGTHS = {2: 40, 3: 44}  # per version; version 3 adds a checksum
NULL, LIST, DICT = 0x01, 0x20, 0x21
DAMAGED = "its data is damaged"
MAX_UNPACKED = 256 * 1024**2  # the largest of 1,322 real scenes is 3.6 MB; 1 MB of mdf can claim to hold 1 GB
UNHOLDABLE = "a text holds a character a .scn cannot hold"  # the new text's fault, not the file's


class PsbError(ValueError):
    """The file cannot be read or written; the text is the reason shown to the owner."""


class Node(NamedTuple):
    at: int  # the value's first byte
    end: int  # where the next value may start


def _guarded[**P, R](method: Callable[P, R]) -> Callable[P, R]:
    """Whatever bad bytes make Python raise comes out as PsbError."""

    @functools.wraps(method)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return method(*args, **kwargs)
        except PsbError:
            raise
        except (IndexError, ValueError, struct.error, zlib.error) as error:
            raise PsbError(DAMAGED) from error

    return wrapper


class Psb:
    """A plain PSB in `data` (an mdf is unpacked), with `root` as its top value."""

    @_guarded
    def __init__(self, data: bytes) -> None:
        self.data = data = _unpacked(bytes(data))
        if data[:4] != b"PSB\0":
            raise PsbError("not a PSB file")
        self.version = int.from_bytes(data[4:6], "little")
        if len(data) >= 6 and self.version not in HEADER_LENGTHS:
            raise PsbError(f"PSB version {self.version} is not supported")
        header = _header(data, self.version)
        self._header_length, names, self._str_offsets_at, self._strings_at = header[:4]
        self._resources_at, lengths_at, resource_data_at, self._entries_at = header[4:]
        self._names = _names(data, names, self._entries_at)
        self._str_offsets, _ = _uints(data, self._str_offsets_at, self._strings_at)
        if any(offset >= self._resources_at - self._strings_at for offset in self._str_offsets):
            raise PsbError(DAMAGED)
        offsets, _ = _uints(data, self._resources_at, lengths_at)
        lengths, _ = _uints(data, lengths_at, resource_data_at)
        room = len(data) - resource_data_at
        if len(offsets) != len(lengths) or any(o + n > room for o, n in zip(offsets, lengths)):
            raise PsbError(DAMAGED)
        self.root = Node(self._entries_at, self._str_offsets_at)

    @_guarded
    def items(self, node: Node) -> list[Node] | None:
        """A list's values; None for any other type."""
        if self.data[node.at] != LIST:
            return None
        return self._children(node, node.at + 1)

    @_guarded
    def fields(self, node: Node) -> dict[str, Node] | None:
        """A dictionary's values by name; None for any other type."""
        if self.data[node.at] != DICT:
            return None
        keys, offsets_at = _uints(self.data, node.at + 1, node.end)
        children = self._children(node, offsets_at)
        fields = {self._names[key]: child for key, child in zip(keys, children)}
        if not len(keys) == len(children) == len(fields):
            raise PsbError(DAMAGED)
        return fields

    @_guarded
    def text(self, node: Node) -> str | None:
        """The string a value refers to; None for any other type."""
        size = self.data[node.at] - 0x14
        if not 1 <= size <= 4:
            return None
        if node.at + 1 + size > node.end:
            raise PsbError(DAMAGED)
        index = int.from_bytes(self.data[node.at + 1 : node.at + 1 + size], "little")
        return self._string(index).decode("utf-8")

    @_guarded
    def write(self, edits: Mapping[Path, str]) -> bytes:
        """This file as a plain PSB with the text at each path replaced. A new text goes at the end of the strings."""
        data = self.data
        known: dict[bytes, int] = {}
        for index in range(len(self._str_offsets)):
            known.setdefault(self._string(index), index)
        offsets = list(self._str_offsets)
        old_strings = data[self._strings_at : self._resources_at]
        added = bytearray()

        def reference(text: str) -> bytes:
            try:
                raw = text.encode("utf-8")
            except UnicodeEncodeError as error:  # a lone surrogate
                raise PsbError(UNHOLDABLE) from error
            if 0 in raw:  # would end the string early
                raise PsbError(UNHOLDABLE)
            if raw not in known:
                known[raw] = len(offsets)
                offsets.append(len(old_strings) + len(added))
                added.extend(raw + b"\0")
            index = known[raw]
            size = max(1, (index.bit_length() + 7) // 8)
            return bytes([0x14 + size]) + index.to_bytes(size, "little")

        entries = self._rebuild(self.root, edits, reference) if edits else data[self.root.at : self.root.end]
        if not added and entries == data[self.root.at : self.root.end]:
            return data
        table = _array(offsets)
        str_offsets_at = self._entries_at + len(entries)
        strings_at = str_offsets_at + len(table)
        end = strings_at + len(old_strings) + len(added)
        padding = bytes((self._resources_at - end) % 16)  # resources move by a multiple of 16, so stay aligned
        moved = end + len(padding) - self._resources_at
        header = list(struct.unpack_from("<8I", data, 8))
        header[2:4] = str_offsets_at, strings_at
        header[4:7] = (at + moved for at in header[4:7])
        sections = struct.pack("<8I", *header)
        checksum = struct.pack("<I", zlib.adler32(sections)) if self.version > 2 else b""
        return b"".join(
            (data[:8], sections, checksum, data[self._header_length : self._entries_at], entries, table,
             old_strings, added, padding, data[self._resources_at :])
        )

    @_guarded
    def changed_paths(self, other: "Psb") -> set[Path]:
        """Every path whose value differs in `other`, which must keep the names, old strings and resources."""
        names = slice(self._header_length, self._entries_at)
        old_length = self._resources_at - self._strings_at
        if (
            self.data[names] != other.data[other._header_length : other._entries_at]
            or other._str_offsets[: len(self._str_offsets)] != self._str_offsets
            or other.data[other._strings_at :][:old_length] != self.data[self._strings_at : self._resources_at]
            or other.data[other._resources_at :] != self.data[self._resources_at :]
        ):
            raise PsbError("its names, old strings or resources differ")
        changed: set[Path] = set()
        pending: list[tuple[Path, Node, Node]] = [((), self.root, other.root)]
        while pending:
            path, mine, theirs = pending.pop()
            if self.data[mine.at : mine.end] == other.data[theirs.at : theirs.end]:
                continue  # equal bytes mean equal values, as the strings they refer to are the same
            old, new = self._contents(mine), other._contents(theirs)
            if old is None or new is None or self.data[mine.at] != other.data[theirs.at] or old.keys() != new.keys():
                changed.add(path)
                continue
            pending.extend((path + (key,), old[key], new[key]) for key in old)
        return changed

    def _string(self, index: int) -> bytes:
        start = self._strings_at + self._str_offsets[index]
        return self.data[start : self.data.index(0, start, self._resources_at)]

    def _children(self, node: Node, offsets_at: int) -> list[Node]:
        """The values of a list or dictionary; each ends where the next different one starts."""
        offsets, base = _uints(self.data, offsets_at, node.end)
        starts = sorted({base + offset for offset in offsets})
        if starts and starts[-1] >= node.end:
            raise PsbError(DAMAGED)
        ends = dict(zip(starts, starts[1:] + [node.end]))
        return [Node(base + offset, ends[base + offset]) for offset in offsets]

    def _contents(self, node: Node) -> dict[str | int, Node] | None:
        items = self.items(node)
        return self.fields(node) if items is None else dict(enumerate(items))

    def _rebuild(self, node: Node, edits: Mapping[Path, str], reference: Callable[[str], bytes]) -> bytes:
        """The bytes of `node` with `edits`, paths from here, applied; its own bytes when nothing changes."""
        original = self.data[node.at : node.end]
        if () in edits:
            if len(edits) > 1 or not (self.data[node.at] == NULL or self.text(node) is not None):
                raise PsbError("no text can go there")
            return original if self.text(node) == edits[()] else reference(edits[()])
        below: dict[str | int, dict[Path, str]] = {}
        for path, text in edits.items():
            below.setdefault(path[0], {})[path[1:]] = text
        contents = self._contents(node)
        if contents is None or not below.keys() <= contents.keys():
            raise PsbError("no text can go there")
        parts = [self.data[child.at : child.end] for child in contents.values()]
        rebuilt = [
            self._rebuild(child, below[key], reference) if key in below else part
            for (key, child), part in zip(contents.items(), parts)
        ]
        if rebuilt == parts:
            return original
        body, at, offsets = bytearray(), {}, []
        for part in rebuilt:  # equal values share their bytes, as in the games' own files
            if part not in at:
                at[part] = len(body)
                body += part
            offsets.append(at[part])
        head_end = node.at + 1
        if self.data[node.at] == DICT:
            head_end = _uints(self.data, head_end, node.end)[1]
        return self.data[node.at : head_end] + _array(offsets) + bytes(body)


def _unpacked(data: bytes) -> bytes:
    """An mdf is a zlib-compressed PSB behind its unpacked size; anything else comes back as it is."""
    if data[:4] != b"mdf\0":
        return data
    try:
        size = struct.unpack_from("<I", data, 4)[0]
        if size > MAX_UNPACKED:
            raise PsbError("it is too large for a scene")
        stream = zlib.decompressobj()
        raw = stream.decompress(data[8:], size + 1)  # never more than one byte past the claim
    except (struct.error, zlib.error) as error:
        raise PsbError("the compressed data is damaged") from error
    if len(raw) != size or not stream.eof:
        raise PsbError("the compressed data is damaged")
    return raw


def _header(data: bytes, version: int) -> tuple[int, ...]:
    """Header length, names, string offsets, strings, resource offsets, lengths and data, entries.

    The sections must come in the order every game file has, so that a cut or scrambled file is refused.
    """
    reason = "its header does not fit the file"
    if len(data) < HEADER_LENGTHS.get(version, 40):
        raise PsbError(reason)
    header = struct.unpack_from("<8I", data, 8)
    length, names, str_offsets, strings, resources, lengths, resource_data, entries = header
    in_order = names < entries < str_offsets < strings <= resources < lengths < resource_data <= len(data)
    if length != HEADER_LENGTHS[version] or names != length or not in_order:
        raise PsbError(reason)
    return header


def _uints(data: bytes, at: int, limit: int) -> tuple[list[int], int]:
    """The integer array at `at`, which must end by `limit`, and where it ends."""
    count_size = data[at] - 0x0C
    if not 1 <= count_size <= 8:
        raise PsbError(DAMAGED)
    width_at = at + 1 + count_size
    count = int.from_bytes(data[at + 1 : width_at], "little")
    width = data[width_at] - 0x0C
    if not (1 <= width <= 8 or width == count == 0):  # an empty array may be written with width 0
        raise PsbError(DAMAGED)
    start = width_at + 1
    end = start + count * width
    if end > limit:
        raise PsbError(DAMAGED)
    return [int.from_bytes(data[i : i + width], "little") for i in range(start, end, width or 1)], end


def _array(values: list[int]) -> bytes:
    count_size = max(1, (len(values).bit_length() + 7) // 8)
    width = max(1, (max(values, default=0).bit_length() + 7) // 8)
    body = b"".join(value.to_bytes(width, "little") for value in values)
    return bytes([0x0C + count_size]) + len(values).to_bytes(count_size, "little") + bytes([0x0C + width]) + body


def _names(data: bytes, at: int, limit: int) -> list[str]:
    """The names dictionaries are keyed by, from their three arrays: bases, parents, and each name's last node."""
    bases, at = _uints(data, at, limit)
    parents, at = _uints(data, at, limit)
    ends, _ = _uints(data, at, limit)
    names = []
    for end in ends:
        raw, node = bytearray(), parents[end]
        while node:
            if len(raw) > len(parents):  # longer than the table: the parents go round in a circle
                raise PsbError(DAMAGED)
            parent = parents[node]
            raw.append(node - bases[parent])
            node = parent
        names.append(bytes(reversed(raw)).decode("utf-8"))
    return names
