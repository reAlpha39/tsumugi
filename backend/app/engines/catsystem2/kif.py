"""CatSystem2's `.int` archive (`KIF`): read, build, and find a game's key in its exe.

Layout: `KIF\\0`, a uint32 entry count, then 72-byte entries (`name[64]`, uint32 offset, uint32 length), then the
payloads. The `__key__.dat` entry is plain and its length field is the key seed. Every other name is a letter shift
under the table seed, and every offset/length pair and payload is Blowfish under the key seed. The bytes come from a
user's game folder: a malformed file gives `KifError`.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from app.engines.catsystem2.blowfish import Blowfish
from app.engines.pe import embedded_images, read_resource

OUR_KEY_SEED = 0x54534D47  # marks an archive as one we built
KEY_ENTRY = "__key__.dat"

_MAGIC = b"KIF\0"
_HEADER = struct.Struct("<4sI")
_ENTRY = struct.Struct("<64sII")
_PAIR = struct.Struct("<II")
_NAME_BYTES = 64
_MASK = 0xFFFFFFFF
_EXE_KEY_XOR = 0xCD
_LETTERS = b"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_REVERSED = _LETTERS[::-1]


class KifError(ValueError):
    pass


@dataclass(frozen=True)
class Entry:
    name: str
    offset: int
    length: int


@dataclass(frozen=True)
class Archive:
    path: Path
    key_seed: int
    entries: tuple[Entry, ...]  # without `__key__.dat`
    _cipher: Blowfish = field(repr=False, compare=False)

    def read(self, entry: Entry) -> bytes:
        with self.path.open("rb") as file:
            file.seek(entry.offset)
            data = file.read(entry.length)
        if len(data) != entry.length:
            raise KifError(f"{self.path.name}: {entry.name} is outside the file")
        return self._cipher.decrypt(data)


def toc_seed(passphrase: bytes) -> int:
    """The table-of-contents seed: a CRC-like hash of the decrypted `V_CODE2` string."""
    seed = _MASK
    for byte in passphrase:
        seed ^= byte << 24
        for _ in range(8):
            seed = ((seed << 1) ^ 0x04C11DB7 if seed >> 31 else seed << 1) & _MASK
        seed = ~seed & _MASK
    return seed


def _first_mt(seed: int) -> int:
    """The first output of the 1998 Mersenne Twister: 69069 seeding, not `init_genrand`."""
    state = []
    seed &= _MASK
    for _ in range(398):
        high = seed & 0xFFFF0000
        seed = (69069 * seed + 1) & _MASK
        state.append(high | seed >> 16)
        seed = (69069 * seed + 1) & _MASK
    y = (state[0] & 0x80000000) | (state[1] & 0x7FFFFFFF)
    y = state[397] ^ (y >> 1) ^ (0x9908B0DF if y & 1 else 0)
    y ^= y >> 11
    y ^= y << 7 & 0x9D2C5680
    y ^= y << 15 & 0xEFC60000
    return (y ^ y >> 18) & _MASK


def _shift_name(raw: bytes, seed: int, *, encode: bool) -> bytes:
    """Rotate each ASCII letter between the two alphabets by the entry's shift and its position."""
    shift = sum(_first_mt(seed).to_bytes(4, "little")) & 255
    source, target, sign = (_LETTERS, _REVERSED, 1) if encode else (_REVERSED, _LETTERS, -1)
    out = bytearray(raw)
    for position, byte in enumerate(raw):
        index = source.find(byte)
        if index >= 0:
            out[position] = target[(index + sign * (shift + position)) % len(_LETTERS)]
    return bytes(out)


def _payload_cipher(key_seed: int) -> Blowfish:
    return Blowfish(struct.pack("<I", _first_mt(key_seed)))


def _read_table(path: Path) -> tuple[list[tuple[bytes, int, int]], int]:
    """The raw `(name, offset, length)` rows and the file's size. Payloads are not read."""
    size = path.stat().st_size
    with path.open("rb") as file:
        head = file.read(_HEADER.size)
        if len(head) != _HEADER.size or head[:4] != _MAGIC:
            raise KifError(f"{path.name} is not a CatSystem2 archive")
        count = _HEADER.unpack(head)[1]
        table_bytes = count * _ENTRY.size
        table = file.read(table_bytes) if table_bytes <= size - _HEADER.size else b""
    if len(table) != table_bytes:
        raise KifError(f"{path.name}: the entry table is cut off")
    return [(name.split(b"\0")[0], offset, length) for name, offset, length in _ENTRY.iter_unpack(table)], size


def _key_seed(rows: list[tuple[bytes, int, int]]) -> int | None:
    return next((length for name, _, length in rows if name == KEY_ENTRY.encode()), None)


def key_seed_of(path: Path) -> int | None:
    """The seed in the archive's `__key__.dat` row, which needs no game key; None when it has no such row."""
    return _key_seed(_read_table(path)[0])


def open_archive(path: Path, seed: int) -> Archive:
    rows, size = _read_table(path)
    key_seed = _key_seed(rows)
    if key_seed is None:
        raise KifError(f"{path.name} has no key entry")
    cipher = _payload_cipher(key_seed)
    entries = []
    for i, (raw, offset, length) in enumerate(rows):
        if raw == KEY_ENTRY.encode():
            continue
        offset, length = _PAIR.unpack(cipher.decrypt(_PAIR.pack((offset + i) & _MASK, length)))
        try:
            name = _shift_name(raw, seed + i, encode=False).decode("cp932")
        except UnicodeDecodeError:
            raise KifError(f"{path.name}: entry {i} has a name that is not cp932") from None
        if offset + length > size:
            raise KifError(f"{path.name}: {name} is outside the file")
        entries.append(Entry(name, offset, length))
    return Archive(path, key_seed, tuple(entries), cipher)


def build_archive(files: Sequence[tuple[str, bytes]], seed: int, key_seed: int = OUR_KEY_SEED) -> bytes:
    cipher = _payload_cipher(key_seed)
    offset = _HEADER.size + _ENTRY.size * (len(files) + 1)
    table = [_HEADER.pack(_MAGIC, len(files) + 1), _ENTRY.pack(KEY_ENTRY.encode(), 0, key_seed)]
    payloads = []
    for i, (name, data) in enumerate(files, start=1):
        raw = name.encode("cp932")
        if len(raw) >= _NAME_BYTES:
            raise KifError(f"the name {name} is too long for an archive")
        first, second = _PAIR.unpack(cipher.encrypt(_PAIR.pack(offset, len(data))))
        table.append(_ENTRY.pack(_shift_name(raw, seed + i, encode=True), (first - i) & _MASK, second))
        payloads.append(cipher.encrypt(data))
        offset += len(data)
    return b"".join(table + payloads)


def _exe_seed(image: bytes) -> int | None:
    key_code = read_resource(image, "KEY_CODE")
    sealed = read_resource(image, "V_CODE2")
    if not key_code or sealed is None:
        return None
    key = bytes(byte ^ _EXE_KEY_XOR for byte in key_code)
    return toc_seed(Blowfish(key).decrypt(sealed).split(b"\0")[0])


def _opens(scene: Path, seed: int) -> bool:
    """Whether `seed` reads the scene archive's names: a wrong one scrambles the `.cst` endings.

    The names stay bytes: under a wrong seed a multibyte name can stop being cp932, and that only means try the next key.
    """
    names = [
        _shift_name(raw, seed + i, encode=False)
        for i, (raw, _, _) in enumerate(_read_table(scene)[0])
        if raw != KEY_ENTRY.encode()
    ]
    return 2 * sum(name.lower().endswith(b".cst") for name in names) > len(names)


def find_seed(game_path: Path, scene: Path) -> tuple[int, str]:
    """The table seed that opens `scene`, and the name of the root exe that holds its key."""
    exes = sorted((p for p in game_path.iterdir() if p.suffix.lower() == ".exe" and p.is_file()), key=lambda p: p.name)
    for exe in exes:
        for image in embedded_images(exe.read_bytes()):
            seed = _exe_seed(image)
            if seed is not None and _opens(scene, seed):
                return seed, exe.name
    raise KifError("no exe in the game folder holds this game's archive key")
