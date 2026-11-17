"""Pure-Python reader and writer for the YaneSDK `DAT/hibiki` container the
`CucumberEngine` games ship.

A game `.exe` keeps its per-title payload key and the real tables of contents in
its PE `.rsrc` tree under `ARC/IDI_ARC`: an ordinary `.dat` holding `init.txt` and
one `<stem>.lst` per base archive. `IDI_ARC`'s own payloads and every `.dat`
entry's first `min(size, key_len)` bytes are XORed with that key. Base archives
(`system.dat`, ...) carry a dummy inline header and are read through their `.lst`;
patch archives (`add0.dat`, `append01.dat`, ...) carry their real TOC inline.

The TOC layout is `[u16 count ^ 0x8080]` followed by `count` 266-byte records, each
record's 266 bytes XORed with `0x80`: a 256-byte NUL-padded CP932 name, `u16
flags` (`0xFFFF`), `u32 size`, `u32 offset`.

Files come from a user's game folder, so every count and bound is checked before
use; `HibikiFormatError` says what was wrong instead of a bare `struct.error`.
"""

from __future__ import annotations

import re
import struct
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

_HEADER = struct.Struct("<H")
_RECORD_SIZE = 266  # 256 name + 2 flags + 4 size + 4 offset
_NAME_SIZE = 256
_XOR = 0x80
_COUNT_XOR = 0x8080
_FLAGS = 0xFFFF
_PE32 = 0x10B
_PE32_PLUS = 0x20B

_ADDARC = re.compile(r"@addarc\s+path\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|(\S+))", re.IGNORECASE)
_ADDPATCH = re.compile(r"@add_patch\s+name\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|(\S+))", re.IGNORECASE)


class HibikiFormatError(ValueError):
    """A hibiki `.dat`/`.lst` buffer or a game executable is not readable as one."""


@dataclass(frozen=True)
class DatEntry:
    name: str
    flags: int
    size: int
    offset: int


@dataclass(frozen=True)
class ExeBundle:
    exe_path: Path
    key: bytes
    init_text: str | None
    lsts: dict[str, list[DatEntry]]
    key_method: str = ""  # "text_loop" or "lst_fallback"; empty for an `ExeBundle` built by hand


def _u16(data: bytes, pos: int) -> int:
    return int.from_bytes(data[pos:pos + 2], "little")


def _u32(data: bytes, pos: int) -> int:
    return int.from_bytes(data[pos:pos + 4], "little")


def _encode_name(name: str) -> bytes:
    try:
        raw = name.encode("cp932")
    except UnicodeEncodeError as e:
        raise HibikiFormatError(f"{name!r}: an entry name must be cp932-encodable") from e
    if len(raw) > _NAME_SIZE - 1:
        raise HibikiFormatError(f"{name!r}: an entry name must be at most 255 bytes, this one is {len(raw)}")
    return raw


def parse_toc(raw: bytes) -> list[DatEntry]:
    """The entries a `.dat` inline header or a `.lst` buffer declares. Offsets are not checked against `raw`: a
    `.lst` describes a separate `.dat` file."""
    if len(raw) < _HEADER.size:
        raise HibikiFormatError("too small to hold a table of contents")
    count = _u16(raw, 0) ^ _COUNT_XOR
    needed = _HEADER.size + count * _RECORD_SIZE
    if len(raw) < needed:
        raise HibikiFormatError(f"the table of contents needs {needed} bytes, the buffer has {len(raw)}")
    entries: list[DatEntry] = []
    for i in range(count):
        pos = _HEADER.size + i * _RECORD_SIZE
        record = bytes(b ^ _XOR for b in raw[pos:pos + _RECORD_SIZE])
        end = record.find(b"\x00", 0, _NAME_SIZE)
        if end < 0:
            end = _NAME_SIZE
        try:
            name = record[:end].decode("cp932")
        except UnicodeDecodeError as e:
            raise HibikiFormatError(f"entry {i}'s name is not CP932") from e
        entries.append(DatEntry(name, _u16(record, 256), _u32(record, 258), _u32(record, 262)))
    return entries


def encode_toc(entries: Iterable[DatEntry]) -> bytes:
    """The `count` header and `0x80`-XORed records for `entries`; `build_dat` appends the payloads separately."""
    items = list(entries)
    out = bytearray((len(items) ^ _COUNT_XOR).to_bytes(2, "little"))
    for entry in items:
        record = bytearray(_RECORD_SIZE)
        raw = _encode_name(entry.name)
        record[:len(raw)] = raw
        record[256:258] = entry.flags.to_bytes(2, "little")
        record[258:262] = entry.size.to_bytes(4, "little")
        record[262:266] = entry.offset.to_bytes(4, "little")
        out += bytes(b ^ _XOR for b in record)
    return bytes(out)


def xor_payload(data: bytes, key: bytes) -> bytes:
    """XOR the leading `min(len(data), len(key))` bytes with `key`; the rest is stored plainly."""
    n = min(len(data), len(key))
    return bytes(data[i] ^ key[i] for i in range(n)) + data[n:]


def build_dat(entries: list[tuple[str, bytes]], key: bytes) -> bytes:
    """A fresh `.dat`: `count ^ 0x8080`, one `0x80`-XORed `flags = 0xFFFF` record per entry, then payloads."""
    base = _HEADER.size + len(entries) * _RECORD_SIZE
    records: list[DatEntry] = []
    offset = base
    for name, payload in entries:
        records.append(DatEntry(name, _FLAGS, len(payload), offset))
        offset += len(payload)
    out = bytearray(encode_toc(records))
    for _, payload in entries:
        out += xor_payload(payload, key)
    return bytes(out)


# --- PE resources ----------------------------------------------------------------------


def _pe_info(exe: bytes) -> tuple[int, list[tuple[int, int, int, int]], int] | None:
    """`(image_base, sections, resource_rva)` for a PE32/PE32+ image, or None.

    Each section is `(virtual_address, virtual_size, raw_size, raw_offset)`. A resource RVA is
    validated by `_rva_to_offset` when it is used.
    """
    if len(exe) < 0x40 or exe[0:2] != b"MZ":
        return None
    pe = _u32(exe, 0x3C)
    if pe + 24 > len(exe) or exe[pe:pe + 4] != b"PE\x00\x00":
        return None
    coff = pe + 4
    count = _u16(exe, coff + 2)
    opt_size = _u16(exe, coff + 16)
    opt = coff + 20
    if opt + opt_size > len(exe):
        return None
    magic = _u16(exe, opt)
    if magic == _PE32:
        image_base, directories = _u32(exe, opt + 28), opt + 96
    elif magic == _PE32_PLUS:
        image_base, directories = int.from_bytes(exe[opt + 24:opt + 32], "little"), opt + 112
    else:
        return None
    n_directories = _u32(exe, opt + (92 if magic == _PE32 else 108))
    if n_directories < 3:
        return None
    rsrc_rva = _u32(exe, directories + 2 * 8)
    sections_start = opt + opt_size
    sections: list[tuple[int, int, int, int]] = []
    for i in range(count):
        pos = sections_start + i * 40
        if pos + 40 > len(exe):
            return None
        sections.append((_u32(exe, pos + 12), _u32(exe, pos + 8), _u32(exe, pos + 16), _u32(exe, pos + 20)))
    return image_base, sections, rsrc_rva


def _rva_to_offset(exe: bytes, sections: list[tuple[int, int, int, int]], rva: int) -> int | None:
    for vaddr, vsize, rsize, raw in sections:
        if vaddr <= rva < vaddr + max(vsize, rsize) and raw:
            offset = raw + (rva - vaddr)
            if offset < len(exe):
                return offset
    return None


def _section_bytes(exe: bytes, sections: list[tuple[int, int, int, int]], name: str) -> bytes | None:
    """A named section's raw bytes, or None. Section names never need the full image."""
    pe = _u32(exe, 0x3C)
    coff = pe + 4
    count = _u16(exe, coff + 2)
    opt_size = _u16(exe, coff + 16)
    start = coff + 20 + opt_size
    for i in range(count):
        pos = start + i * 40
        if pos + 40 > len(exe):
            return None
        raw_name = exe[pos:pos + 8].rstrip(b"\x00").decode("ascii", errors="replace")
        if raw_name == name:
            raw = _u32(exe, pos + 20)
            size = _u32(exe, pos + 16)
            if raw and raw + size <= len(exe):
                return exe[raw:raw + size]
    return None


def extract_rsrc_idi_arc(exe_bytes: bytes) -> bytes | None:
    """The `ARC/IDI_ARC/<language>` resource payload, or None when the bytes are not such a PE."""
    info = _pe_info(exe_bytes)
    if info is None:
        return None
    _image_base, sections, rsrc_rva = info
    base = _rva_to_offset(exe_bytes, sections, rsrc_rva)
    if base is None:
        return None

    def children(directory: int) -> list[tuple[str | int, bool, int]] | None:
        if directory + 16 > len(exe_bytes):
            return None
        named, ids = _u16(exe_bytes, directory + 12), _u16(exe_bytes, directory + 14)
        found: list[tuple[str | int, bool, int]] = []
        for i in range(named + ids):
            pos = directory + 16 + i * 8
            if pos + 8 > len(exe_bytes):
                return None
            name_field, offset_field = _u32(exe_bytes, pos), _u32(exe_bytes, pos + 4)
            if name_field & 0x80000000:
                name_at = base + (name_field & 0x7FFFFFFF)
                if name_at + 2 > len(exe_bytes):
                    return None
                length = _u16(exe_bytes, name_at)
                text = exe_bytes[name_at + 2:name_at + 2 + length * 2]
                name: str | int = text.decode("utf-16-le", errors="replace")
            else:
                name = name_field
            found.append((name, bool(offset_field & 0x80000000), base + (offset_field & 0x7FFFFFFF)))
        return found

    roots = children(base)
    if roots is None:
        return None
    arc = next((child for name, is_dir, child in roots if is_dir and isinstance(name, str) and name.upper() == "ARC"), None)
    if arc is None:
        return None
    names = children(arc)
    if names is None:
        return None
    idi = next((child for name, is_dir, child in names
                if is_dir and isinstance(name, str) and name.upper() == "IDI_ARC"), None)
    if idi is None:
        return None
    for _name, is_dir, data_entry in (children(idi) or []):
        if is_dir or data_entry + 16 > len(exe_bytes):
            continue
        data_rva, data_size = _u32(exe_bytes, data_entry), _u32(exe_bytes, data_entry + 4)
        offset = _rva_to_offset(exe_bytes, sections, data_rva)
        if offset is not None and offset + data_size <= len(exe_bytes):
            return exe_bytes[offset:offset + data_size]
    return None


# --- key recovery ----------------------------------------------------------------------


def _lst_decrypted(raw: bytes) -> bool:
    """True when `raw` is a decrypted `.lst`: a TOC whose every record carries the `0xFFFF` flags and a `0x80` NUL
    terminator in its 256-byte name field (a plaintext NUL, XORed with `0x80`). The bytes after that terminator are
    not checked: the writer leaves `0x80` there, but a real game's C `char[256]` buffer can hold leftover non-0x80
    bytes from a reused name (bride.exe's `alpha.lst` entry 16 does). A wrong key almost never yields that flags
    value on every record; checking it also pins the key length that the terminator-only check would leave free."""
    try:
        entries = parse_toc(raw)
    except HibikiFormatError:
        return False
    if not entries:
        return False
    pos = _HEADER.size
    for entry in entries:
        if entry.flags != _FLAGS:
            return False
        record = raw[pos:pos + _RECORD_SIZE]
        if len(record) < _RECORD_SIZE:
            return False
        if record.find(b"\x80", 0, _NAME_SIZE) <= 0:
            return False
        pos += _RECORD_SIZE
    return True


def _plausible_text(raw: bytes) -> bool:
    """True when `raw` decodes as CP932 text with no control bytes: what a half-decrypted `init.txt` is not."""
    try:
        text = raw.decode("cp932")
    except UnicodeDecodeError:
        return False
    return all(char in "\r\n\t" or ord(char) >= 0x20 for char in text)


def _key_decrypts(key: bytes, idi_arc: bytes) -> bool:
    """True when `key` decrypts every `*.lst` inside `IDI_ARC` into a valid TOC and leaves `init.txt` as clean
    text, having verified at least one such entry. An archive holding only `init.txt` (no `.lst`) still verifies;
    `_scan_lst_fallback` separately needs a `.lst` entry to derive its seed.

    The `init.txt` check is what pins the key's exact length in `_scan_lst_fallback`: one byte short leaves its
    tail half-decrypted, and one byte long XORs a stored-plaintext byte with unrelated data.
    """
    if not key:
        return False
    try:
        entries = parse_toc(idi_arc)
    except HibikiFormatError:
        return False
    checked = 0
    for entry in entries:
        if entry.offset + entry.size > len(idi_arc):
            return False
        payload = xor_payload(idi_arc[entry.offset:entry.offset + entry.size], key)
        if entry.name.lower() == "init.txt":
            if not payload or not _plausible_text(payload):
                return False
            checked += 1
        elif entry.name.lower().endswith(".lst"):
            if not _lst_decrypted(payload):
                return False
            checked += 1
    return checked > 0


def _read_va(exe: bytes, image_base: int, sections: list[tuple[int, int, int, int]], va: int, length: int) -> bytes | None:
    """`length` bytes at `va`, tried as an absolute address and as an RVA (some builds use one, some the other)."""
    for rva in (va - image_base, va):
        if rva < 0:
            continue
        offset = _rva_to_offset(exe, sections, rva)
        if offset is not None and offset + length <= len(exe):
            return exe[offset:offset + length]
    return None


def _cmp_imm32(text: bytes, pos: int) -> tuple[int, int] | None:
    """`(imm32, next_position)` for `3d imm32` / `81 /7 imm32`, else None."""
    if pos + 1 > len(text):
        return None
    if text[pos] == 0x3D and pos + 5 <= len(text):
        return _u32(text, pos + 1), pos + 5
    if text[pos] == 0x81 and pos + 6 <= len(text) and text[pos + 1] in range(0xF8, 0x100):
        return _u32(text, pos + 2), pos + 6
    return None


def _has_jump_after(text: bytes, pos: int, window: int = 24) -> bool:
    """`jb rel8` (`72`) or `jb rel32` (`0f 82`) shortly after a compare."""
    end = min(len(text), pos + window)
    i = pos
    while i < end:
        if text[i] == 0x72:
            return True
        if text[i] == 0x0F and i + 1 < end and text[i + 1] == 0x82:
            return True
        i += 1
    return False


def _scan_text_loop(exe: bytes, idi_arc: bytes) -> bytes | None:
    info = _pe_info(exe)
    if info is None:
        return None
    image_base, sections, _ = info
    text = _section_bytes(exe, sections, ".text")
    if not text:
        return None
    for i in range(len(text) - 16):
        if text[i] != 0x8A:
            continue
        modrm = text[i + 1]
        if modrm >> 6 != 2:  # mov <reg8>, [reg + disp32]
            continue
        source_reg = (modrm >> 3) & 7
        disp = _u32(text, i + 2)
        if not _has_xor_reg(text, i + 6, i + 40, source_reg):
            continue
        for j in range(i + 6, min(len(text), i + 6 + 64)):
            compared = _cmp_imm32(text, j)
            if compared is None:
                continue
            key_len, after = compared
            if not _has_jump_after(text, after):
                continue
            key = _read_va(exe, image_base, sections, disp, key_len)
            if key is not None and _key_decrypts(key, idi_arc):
                return key
            break
    return None


def _has_xor_reg(text: bytes, start: int, end: int, reg: int) -> bool:
    """`xor [..], r8` is `30` with a ModRM whose register field is the byte register the mov loaded."""
    for i in range(start, min(end, len(text))):
        if text[i] == 0x30 and i + 1 < len(text) and (text[i + 1] >> 3) & 7 == reg:
            return True
    return False


def _scan_lst_fallback(exe: bytes, idi_arc: bytes) -> bytes | None:
    """Recover the key from a `.lst` payload's `0x80` name padding, without the `.text` loop.

    A record's 266 bytes are XORed with `0x80` on write, so a decrypted `.lst` still carries `0x80` in every
    padding byte after the first entry's short name. Byte 64 onwards is therefore `0x80` in the decrypted
    record; XORing the ciphertext bytes there with `0x80` yields `key[64:258]`, which is then located verbatim
    in `.rdata`/`.data`. The key's length is the smallest blob at that spot that still decrypts every `.lst`.
    """
    try:
        entries = parse_toc(idi_arc)
    except HibikiFormatError:
        return None
    lst = next((e for e in entries if e.name.lower().endswith(".lst")), None)
    if lst is None or lst.offset + lst.size > len(idi_arc) or lst.size < 258:
        return None
    ciphertext = idi_arc[lst.offset:lst.offset + lst.size]
    seed = bytes(b ^ _XOR for b in ciphertext[64:258])
    info = _pe_info(exe)
    if info is None:
        return None
    _image_base, sections, _ = info
    for name in (".rdata", ".data"):
        data = _section_bytes(exe, sections, name)
        if not data:
            continue
        found = data.find(seed)
        while found >= 0:
            start = found - 64
            if start >= 0:
                # The smallest length that verifies is the true one: one byte short leaves the `0x80`
                # padding encrypted, and one byte long pulls in unrelated blob data.
                limit = min(len(data) - start, 4096)
                for length in range(1, limit + 1):
                    key = data[start:start + length]
                    if _key_decrypts(key, idi_arc):
                        return key
            found = data.find(seed, found + 1)
    return None


def recover_key(exe_bytes: bytes, idi_arc: bytes) -> bytes:
    """The payload XOR key, from the `.text` loop or, failing that, a `.lst`'s `0x80` padding."""
    return _recover_key_with_method(exe_bytes, idi_arc)[0]


def _recover_key_with_method(exe_bytes: bytes, idi_arc: bytes) -> tuple[bytes, str]:
    """The key and which scan found it (`text_loop` or `lst_fallback`), for the import log."""
    key = _scan_text_loop(exe_bytes, idi_arc)
    if key is not None:
        return key, "text_loop"
    key = _scan_lst_fallback(exe_bytes, idi_arc)
    if key is not None:
        return key, "lst_fallback"
    raise HibikiFormatError("could not recover the payload key from the executable")


def read_exe_bundle(exe_path: Path) -> ExeBundle:
    """`IDI_ARC`, the key, `init.txt` and every `.lst` read out of one game executable."""
    exe_bytes = Path(exe_path).read_bytes()
    idi_arc = extract_rsrc_idi_arc(exe_bytes)
    if idi_arc is None:
        raise HibikiFormatError(f"{exe_path}: no ARC/IDI_ARC resource in this executable")
    key, key_method = _recover_key_with_method(exe_bytes, idi_arc)
    init_text = None
    lsts: dict[str, list[DatEntry]] = {}
    for entry in parse_toc(idi_arc):
        payload = xor_payload(idi_arc[entry.offset:entry.offset + entry.size], key)
        low = entry.name.lower()
        if low == "init.txt":
            init_text = payload.decode("cp932", errors="replace")
        elif low.endswith(".lst"):
            lsts[Path(entry.name).stem.lower()] = parse_toc(payload)
    return ExeBundle(Path(exe_path), key, init_text, lsts, key_method)


# --- init.txt load order and patch slot ------------------------------------------------


def _strip_comment(line: str) -> str:
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(line):
        char = line[i]
        if quote is not None:
            out.append(char)
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
            out.append(char)
        elif char == ";" or (char == "/" and i + 1 < len(line) and line[i + 1] == "/"):
            break
        else:
            out.append(char)
        i += 1
    return "".join(out)


def _norm(rel: str) -> str:
    """A directive path as a POSIX relative path: `arc\\system.dat` and `arc//system.dat` both become
    `arc/system.dat`. A `..` component is refused: it would read outside the game folder."""
    parts = [part for part in rel.replace("\\", "/").split("/") if part not in ("", ".")]
    if ".." in parts:
        raise HibikiFormatError(f"{rel!r}: an init.txt path must not contain '..'")
    return "/".join(parts)


def _directives(init_text: str) -> list[tuple[str, str]]:
    """`(kind, normalised value)` in file order, with `;`/`//` comments dropped."""
    found: list[tuple[str, str]] = []
    for line in init_text.splitlines():
        stripped = _strip_comment(line)
        match = _ADDARC.search(stripped)
        if match:
            found.append(("addarc", _norm(match.group(1) or match.group(2) or match.group(3))))
            continue
        match = _ADDPATCH.search(stripped)
        if match:
            found.append(("addpatch", _norm(match.group(1) or match.group(2) or match.group(3))))
    return found


def _candidates(kind: str, value: str) -> list[str]:
    """The files a directive can name: itself for `@addarc`, `<value>0.dat`..`9.dat` for `@add_patch`."""
    return [value] if kind == "addarc" else [f"{value}{i}.dat" for i in range(10)]


def resolve_archives(game_path: Path, init_text: str | None) -> list[Path]:
    """The game's `.dat` archives that exist, in the load order `init.txt` declares (later overrides earlier)."""
    game_path = Path(game_path)
    if init_text is None:
        found = sorted((game_path / "arc").glob("*.dat")) + sorted(game_path.glob("*.dat"))
        return [path for path in found if path.is_file() and path.name.lower() != "unins000.dat"]
    archives: list[Path] = []
    seen: set[str] = set()
    for kind, value in _directives(init_text):
        for rel in _candidates(kind, value):
            if not rel or rel in seen:
                continue
            path = game_path / rel
            if path.is_file():
                seen.add(rel)
                archives.append(path)
    return archives


def _rel_of(game_path: Path, path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(Path(game_path).resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def read_archive_scripts(
    game_path: Path,
    bundle: ExeBundle,
    *,
    skip_paths: set[Path] | frozenset[Path] = frozenset(),
    archive_override: Mapping[Path, Path] | None = None,
) -> tuple[list[tuple[str, bytes, Path]], list[Path]]:
    """Every `.ks` across the game's archives, later archives overriding earlier ones case-insensitively.

    Returns `(winning [(name, decrypted_bytes, source_archive)], ks_archives)`. `skip_paths` ignores archives
    entirely (for example a patch slot we installed); `archive_override` reads a path in their place (for
    example a `.tsumugi-orig` backup).
    """
    game_path = Path(game_path)
    skip = set(skip_paths)
    override = dict(archive_override or {})
    winning: dict[str, tuple[str, bytes, Path]] = {}
    ks_archives: list[Path] = []
    for archive in resolve_archives(game_path, bundle.init_text):
        if archive in skip:
            continue
        read_path = override.get(archive, archive)
        if not read_path.is_file():
            continue
        data = read_path.read_bytes()
        entries = bundle.lsts.get(archive.stem.lower())
        if entries is None:
            try:
                entries = parse_toc(data)
            except HibikiFormatError:
                continue
        had_ks = False
        for entry in entries:
            if not entry.name.lower().endswith(".ks") or entry.offset + entry.size > len(data):
                continue
            payload = xor_payload(data[entry.offset:entry.offset + entry.size], bundle.key)
            winning[entry.name.lower()] = (entry.name, payload, archive)
            had_ks = True
        if had_ks:
            ks_archives.append(archive)
    return list(winning.values()), ks_archives


def choose_patch_slot(
    game_path: Path,
    init_text: str | None,
    ks_archives: list[Path],
    *,
    skip_paths: set[Path] | frozenset[Path] = frozenset(),
) -> str:
    """The relative POSIX path an installed patch should take: the last free `@addarc`/`@add_patch` slot the game
    loads after its last `.ks` archive, else the last `.ks` archive itself. A path in `skip_paths` counts as free
    (it is our own earlier new-slot patch).
    """
    game_path = Path(game_path)
    last = _rel_of(game_path, ks_archives[-1]) if ks_archives else None
    skip = {_rel_of(game_path, Path(path)) for path in skip_paths}
    if init_text is None:
        if last is None:
            raise HibikiFormatError("no .ks archive to replace and no init.txt to find a free slot in")
        return last

    directives = _directives(init_text)
    expanded = [_candidates(kind, value) for kind, value in directives]
    start = -1
    if last is not None:
        for i, candidates in enumerate(expanded):
            if last in candidates:
                start = i
    for candidates in reversed(expanded[max(start, 0):]):
        for rel in candidates:
            if rel in skip or not (game_path / rel).exists():
                return rel
    if last is None:
        raise HibikiFormatError("no free patch slot in init.txt and no .ks archive to replace")
    return last
