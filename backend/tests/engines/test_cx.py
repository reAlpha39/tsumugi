"""The older Kirikiri protection, with the key in the game's exe (spec 2026-12-28)."""
import hashlib
import os
import struct
import zlib
from pathlib import Path

import pytest

from app.engines.kirikiri import cx
from app.engines.kirikiri.cx import CxCipher, CxUnsupported, find_key
from app.engines.kirikiri.xp3_reader import read_entry, read_index
from tests.helpers.cx import TABLE, key_record, packed_exe

GAMES = [Path(p) for p in os.environ.get("KIRIKIRI_PACKED_REAL_GAME", "").split(";") if p]


def test_the_key_is_read_from_the_packed_dll():
    key = find_key(packed_exe(key_record()))
    # The DLL stores the random value per branch; the cipher needs the branch per random value.
    assert (key.even, key.odd, key.prolog) == ((1, 4, 5, 6, 7, 3, 0, 2), (4, 3, 2, 5, 0, 1), (2, 1, 0))
    assert (key.mask, key.offset) == (0x1D4, 0x2A)
    assert key.table == struct.unpack("<1024I", TABLE)


def test_a_marker_without_a_dll_does_not_hide_the_real_one():
    assert find_key(packed_exe(key_record(), before=b"internal module\0" + b"\x78\x9cnot zlib" + bytes(300)))


@pytest.mark.parametrize("exe", [
    b"", b"MZ" + bytes(2000),
    packed_exe(b"a DLL without the record"),
    b"internal module\0" + bytes(16) + zlib.compress(key_record())[:200],  # cut off
    key_record(),  # not packed: not what the games do
])
def test_an_exe_without_the_record_has_no_key(exe):
    assert find_key(exe) is None


@pytest.mark.parametrize(("record", "why"), [
    (key_record(generator=1), "generator"),
    (key_record(even=bytes(8)), "order"),
    (key_record(prolog=bytes([1, 2, 3])), "order"),
    (key_record(table=TABLE[:-4]), "size"),
    (key_record()[:-1000], "size"),
    (key_record().replace(b"TABLE\0", b"TABLA\0"), "size"),
    (key_record().replace(b"PARAMS\0\x16", b"PARAMS\0\x17"), "size"),
])
def test_a_record_we_cannot_use_says_why(record, why):
    with pytest.raises(CxUnsupported, match=why):
        find_key(b"internal module\0" + zlib.compress(b"MZ" + record))


def test_a_huge_packed_dll_is_not_unpacked_in_full(monkeypatch):
    monkeypatch.setattr(cx, "MODULE_LIMIT", 100)
    assert find_key(packed_exe(key_record())) is None


@pytest.mark.parametrize(("node", "expected"), [
    (("arg",), 0x80000006),
    (("const", 9), 9),
    (("table", ("const", 1024 + 3)), struct.unpack_from("<I", TABLE, 12)[0]),  # the low 10 bits pick the entry
    (("not", ("arg",)), 0x7FFFFFF9),
    (("dec", ("const", 0)), 0xFFFFFFFF),
    (("neg", ("const", 1)), 0xFFFFFFFF),
    (("inc", ("const", 0xFFFFFFFF)), 0),
    (("swap", ("const", 0b0110)), 0b1001),
    (("xor", ("const", 0b1100), 0b1010), 0b0110),
    (("add", ("const", 0xFFFFFFFF), 2), 1),
    (("add", ("const", 1), -2), 0xFFFFFFFF),
    (("shr", ("arg",), ("const", 0x11)), 0x40000003),  # x86 code masks the count with 15
    (("shl", ("arg",), ("const", 0x11)), 12),
    (("sum", ("const", 0xFFFFFFFF), ("const", 3)), 2),
    (("rsub", ("const", 5), ("const", 3)), 0xFFFFFFFE),
    (("mul", ("const", 0x10000), ("const", 0x10001)), 0x10000),
    (("sub", ("const", 3), ("const", 5)), 0xFFFFFFFE),
])
def test_each_step_of_a_program_works_on_32_bits(node, expected):
    assert CxCipher(find_key(packed_exe(key_record()))).evaluate(node, 0x80000006) == expected


@pytest.fixture
def cipher():
    return CxCipher(find_key(packed_exe(key_record())))


@pytest.mark.parametrize("size", [0, 1, 0x2A, 600, 70_000])
def test_decoding_twice_gives_the_file_back(cipher, size):
    data = bytes(i * 7 & 255 for i in range(size))
    for checksum in (1, 0x12345678, 0xFFFFFFFF, zlib.adler32(data)):
        scrambled = cipher.decode(data, checksum)
        assert len(scrambled) == size and cipher.decode(scrambled, checksum) == data
        assert not size or scrambled != data


def test_the_decoding_is_the_one_that_opened_the_real_games(cipher):
    """Taken from this code on 2026-12-28, after it had read every script of both D.C.4 games. A change here means that
    those games no longer open, so check them (KIRIKIRI_PACKED_REAL_GAME) and not only this value."""
    data = bytes(i * 7 + (i >> 8) & 255 for i in range(66_000))
    digest = hashlib.sha256()
    for n in range(1, 129):
        digest.update(cipher.decode(data, n * 0x9E3779B1 & 0xFFFFFFFF))
    assert digest.hexdigest() == "371c01876a022dc32062595882a849fe57ba884acb19606caf955a4e6272c7b4"


def test_the_byte_changes_at_the_boundary_of_the_file(cipher):
    checksum = 0x9ABC0154  # (0x154 & 0x1d4) + 0x2a = 0x17e
    first, second = (cipher.parts(k) for k in (checksum, checksum ^ checksum >> 16))
    out = cipher.decode(bytes(0x400), checksum)
    odd = {first.at1, first.at2, second.at1, second.at2}
    assert {b for i, b in enumerate(out[:0x17E]) if i not in odd} == {first.byte}
    assert {b for i, b in enumerate(out[0x17E:], 0x17E) if i not in odd} == {second.byte}
    assert first.byte != second.byte


def test_the_two_odd_bytes_are_changed_once_more(cipher):
    part = next(p for p in map(cipher.parts, range(1, 5000)) if p.extra1 and p.extra2 and max(p.at1, p.at2) < 0x2A)
    key = next(k for k in range(1, 5000) if cipher.parts(k) == part)
    out = cipher.decode(bytes(0x2A), key)
    assert out[part.at1] == part.byte ^ part.extra1 and out[part.at2] == part.byte ^ part.extra2


def test_no_file_is_left_as_it_was_by_a_zero_byte(cipher):
    assert all(cipher.parts(k).byte and cipher.parts(k).at1 != cipher.parts(k).at2 for k in range(3000))


def test_every_seed_gives_a_program(cipher):
    assert len({cipher.program(seed) for seed in range(128)}) > 100


@pytest.mark.skipif(not GAMES, reason="KIRIKIRI_PACKED_REAL_GAME is not set in local.env")
@pytest.mark.parametrize("game", GAMES, ids=lambda p: p.name)
def test_every_script_of_an_installed_game_matches_its_checksum(game):
    keys = [k for k in (find_key(p.read_bytes()) for p in game.glob("*.exe") if p.stat().st_size < cx.EXE_LIMIT) if k]
    cipher = CxCipher(keys[0])
    scripts = [e for e in read_index(game / "data.xp3") if e.name.lower().endswith((".ks", ".scn"))]
    assert scripts
    for entry in scripts:
        assert zlib.adler32(cipher.decode(read_entry(game / "data.xp3", entry), entry.checksum)) == entry.checksum, entry.name
