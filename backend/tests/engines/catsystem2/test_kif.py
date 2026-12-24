import struct

import pytest

from app.engines.catsystem2.blowfish import Blowfish
from app.engines.catsystem2.kif import (
    OUR_KEY_SEED,
    KifError,
    _first_mt,
    build_archive,
    find_seed,
    open_archive,
    toc_seed,
)
from tests.engines.catsystem2.helpers import PASSPHRASE, REFERENCE, make_exe, write_archive
from tests.engines.test_pe import make_pe

M = 0xFFFFFFFF
NO_KEY = "no exe in the game folder holds this game's archive key"


@pytest.mark.parametrize("key, plain, cipher", [
    (bytes(8), (0, 0), (0x4EF99745, 0x6198DD78)),
    (b"\xff" * 8, (M, M), (0x51866FD5, 0xB85ECB8A)),
])
def test_blowfish_matches_the_published_vectors(key, plain, cipher):
    assert struct.unpack("<II", Blowfish(key).encrypt(struct.pack("<II", *plain))) == cipher
    assert struct.unpack("<II", Blowfish(key).decrypt(struct.pack("<II", *cipher))) == plain


def test_blowfish_leaves_the_bytes_past_the_last_whole_block():
    sealed = Blowfish(b"key").encrypt(b"12345678abc")
    assert sealed[:8] != b"12345678" and sealed[8:] == b"abc"


def test_the_reference_values_proven_on_real_games():
    assert [_first_mt(s) for s in (0, 1, 4357)] == [0x1C75C7C9, 0xD3F6B9E5, 0xAAE64AC3]
    assert toc_seed(b"ABC-12345678") == 0x94055B60


def test_an_archive_reads_back_what_was_built(tmp_path):
    files = [("00_01.cst", b"12345678abc"), ("Name_Ａ.cst", b""), ("x.fes", bytes(range(256)))]
    path = tmp_path / "a.int"
    path.write_bytes(build_archive(files, 0x94055B60))
    archive = open_archive(path, 0x94055B60)
    assert [(e.name, archive.read(e)) for e in archive.entries] == files
    assert archive.key_seed == OUR_KEY_SEED


def test_the_reference_archive_reads(tmp_path):
    path = tmp_path / "r.int"
    path.write_bytes(REFERENCE)
    archive = open_archive(path, toc_seed(b"TEST-1234567"))  # 0x1A6A3018
    assert (archive.key_seed, [e.name for e in archive.entries]) == (42, ["Ab_01.cst", "z.fes"])
    assert archive.read(archive.entries[0])[:8] == b"CatScene"
    assert archive.read(archive.entries[1]) == b"12345678abc"


def test_the_reference_exe_key():
    key = bytes(c ^ 0xCD for c in bytes.fromhex("a6a8b499889e99"))
    plain = Blowfish(key).decrypt(bytes.fromhex("237c8a6f515a51fbf0dbc16f6e486bfd"))
    assert plain.split(b"\0")[0] == b"TEST-1234567"


def _table(*entries: tuple[bytes, int, int]) -> bytes:
    rows = b"".join(struct.pack("<64sII", *entry) for entry in entries)
    return b"KIF\0" + struct.pack("<I", len(entries)) + rows


@pytest.mark.parametrize("data, message", [
    (b"", "not a CatSystem2 archive"),
    (b"ZIP\0" + bytes(80), "not a CatSystem2 archive"),
    (b"KIF\0" + struct.pack("<I", M) + bytes(72), "table is cut off"),
    # A (0, 0) pair was never sealed, so it decrypts to a range far past the end.
    (_table((b"__key__.dat", 0, 1), (b"a", 0, 0)), "outside the file"),
    (_table((b"a.cst", 80, 0)), "has no key entry"),
])
def test_a_malformed_archive_is_refused(tmp_path, data, message):
    path = tmp_path / "bad.int"
    path.write_bytes(data)
    with pytest.raises(KifError, match=message):
        open_archive(path, 1)


def test_a_name_that_is_not_cp932_is_refused(tmp_path):
    data = bytearray(build_archive([("a.cst", b"")], 1))
    data[8 + 72:8 + 72 + 2] = b"\x81\x00"  # a lead byte with nothing after it
    path = tmp_path / "bad.int"
    path.write_bytes(bytes(data))
    with pytest.raises(KifError, match="cp932"):
        open_archive(path, 1)


def test_a_name_too_long_for_the_table_is_refused():
    with pytest.raises(KifError, match="too long"):
        build_archive([("a" * 64, b"")], 1)


@pytest.fixture
def game(tmp_path):
    write_archive(tmp_path / "scene.int", {"00_01.cst": b"x", "00_02.cst": b"y"})
    return tmp_path


def _seed_of(game):
    return find_seed(game, game / "scene.int")


def test_the_key_in_a_later_exe_is_found(game):
    (game / "a.exe").write_bytes(make_pe({("ICON", "A"): b"x"}))
    (game / "b.EXE").write_bytes(make_exe())
    assert _seed_of(game) == (toc_seed(PASSPHRASE), "b.EXE")


def test_the_key_of_an_embedded_exe_is_found(game):
    (game / "wrapper.exe").write_bytes(make_pe({("ICON", "A"): b"x"}) + make_exe())
    assert _seed_of(game) == (toc_seed(PASSPHRASE), "wrapper.exe")


def test_another_games_key_is_passed_over(game):
    (game / "a.exe").write_bytes(make_exe(b"OTHER-000000"))
    (game / "b.exe").write_bytes(make_exe())
    assert _seed_of(game) == (toc_seed(PASSPHRASE), "b.exe")


def test_no_key_at_all_is_an_error(game):
    (game / "a.exe").write_bytes(make_exe(b"OTHER-000000"))
    (game / "empty.exe").write_bytes(make_pe({("KEY_CODE", "KEY"): b"", ("V_CODE2", "DATA"): bytes(8)}))
    with pytest.raises(KifError) as error:
        _seed_of(game)
    assert str(error.value) == NO_KEY


def test_a_file_that_is_not_an_exe_is_ignored(game):
    (game / "x.exe").write_bytes(b"not an exe")
    (game / "y.exe").write_bytes(make_exe())
    assert _seed_of(game) == (toc_seed(PASSPHRASE), "y.exe")


def test_a_wrong_key_that_scrambles_names_out_of_cp932_is_passed_over(tmp_path):
    # Fullwidth digits have a letter as their second byte, so another key's shift can leave no cp932 character.
    names = [f"{a}{b}.cst" for a in "０１２３４５６７８９" for b in "０１２３４５６７８９"]
    write_archive(tmp_path / "scene.int", {name: b"x" for name in names})
    (tmp_path / "a.exe").write_bytes(make_exe(b"OTHER-000000"))
    (tmp_path / "b.exe").write_bytes(make_exe())
    with pytest.raises(KifError, match="cp932"):
        open_archive(tmp_path / "scene.int", toc_seed(b"OTHER-000000"))
    assert _seed_of(tmp_path) == (toc_seed(PASSPHRASE), "b.exe")
