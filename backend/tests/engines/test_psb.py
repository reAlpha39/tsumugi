import contextlib
import struct
import tracemalloc
import zlib

import pytest

from app.engines.kirikiri.psb import Psb, PsbError
from tests.helpers.psb import build_psb, everything, value

SCENE = {
    "name": "a.ks",
    "scenes": [{"title": "t", "texts": [["創眞", None, "あ\\nい"], [None, None, "地"], ["創眞", None, "地"]]}],
}
TEXTS = ("scenes", 0, "texts")
FIRST = TEXTS + (0,)


def texts(psb):
    return everything(psb)["scenes"][0]["texts"]


def header(data, index):
    """Header field: 0 length, 1 names, 2 string offsets, 3 strings, 4-6 resources, 7 entries."""
    return int.from_bytes(data[8 + 4 * index : 12 + 4 * index], "little")


@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.parametrize("mdf", [False, True])
def test_reads_both_versions_plain_and_compressed(version, mdf):
    psb = Psb(build_psb(SCENE, version, mdf=mdf))
    assert everything(psb) == SCENE and psb.version == version and psb.data.startswith(b"PSB\0")


def version_4():
    data = bytearray(build_psb(SCENE))
    data[4:6] = (4).to_bytes(2, "little")
    return bytes(data)


def scrambled():
    data = build_psb(SCENE)
    return data[:8] + bytes(b ^ 0x5A for b in data[8:40]) + data[40:]


@pytest.mark.parametrize(
    "data, reason",
    [
        (b"", "not a PSB file"),
        (b"garbage", "not a PSB file"),
        (b"mdf\0\x10\0\0\0nonsense", "the compressed data is damaged"),
        (version_4(), "PSB version 4 is not supported"),
        (scrambled(), "its header does not fit the file"),
    ],
)
def test_says_why_a_file_cannot_be_read(data, reason):
    with pytest.raises(PsbError, match=reason):
        Psb(data)


def test_an_mdf_that_unpacks_to_more_than_it_claims_is_refused_without_unpacking_it_all():
    data = b"mdf\0" + struct.pack("<I", 10) + zlib.compress(bytes(50_000_000), 9)
    tracemalloc.start()
    try:
        with pytest.raises(PsbError, match="the compressed data is damaged"):
            Psb(data)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 1_000_000


@pytest.mark.parametrize("resources", [(), (b"RES1",)])
@pytest.mark.parametrize("mdf", [False, True])
def test_a_file_cut_short_is_never_read(mdf, resources):
    data = build_psb(SCENE, resources=resources, mdf=mdf)
    for size in range(len(data)):
        with pytest.raises(PsbError):
            Psb(data[:size])


def test_a_damaged_byte_gives_a_psb_error_or_a_value_and_never_hangs():
    data = build_psb(SCENE)
    for at in range(8, len(data)):
        for flip in (0x01, 0xFF):
            broken = bytearray(data)
            broken[at] ^= flip
            with contextlib.suppress(PsbError):
                everything(Psb(bytes(broken)))


def test_a_damaged_byte_never_gets_another_error_out_of_writing():
    data = build_psb(SCENE)
    for at in range(8, len(data)):
        for flip in (0x01, 0xFF):
            broken = bytearray(data)
            broken[at] ^= flip
            with contextlib.suppress(PsbError):
                psb = Psb(bytes(broken))
                psb.changed_paths(Psb(psb.write({FIRST + (2,): "A"})))


@pytest.mark.parametrize("version", [2, 3])
def test_writing_nothing_gives_the_same_bytes(version):
    assert Psb(build_psb(SCENE, version)).write({}) == build_psb(SCENE, version)
    assert Psb(build_psb(SCENE, version, mdf=True)).write({}) == build_psb(SCENE, version)


def test_a_value_written_with_its_own_text_gives_the_same_bytes():
    data = build_psb(SCENE)
    assert Psb(data).write({FIRST + (2,): "あ\\nい", TEXTS + (1, 2): "地"}) == data


def test_writes_a_text_and_fills_an_empty_place():
    old = Psb(build_psb(SCENE))
    new = Psb(old.write({FIRST + (1,): "Souma", FIRST + (2,): "A"}))
    assert texts(new) == [["創眞", "Souma", "A"], [None, None, "地"], ["創眞", None, "地"]]
    assert old.changed_paths(new) == {FIRST + (1,), FIRST + (2,)}
    assert new.text(value(new, ("name",))) == "a.ks"


def test_only_the_asked_value_changes_when_two_share_a_text():
    old = Psb(build_psb(SCENE))
    new = Psb(old.write({TEXTS + (1, 2): "ground"}))
    assert [row[2] for row in texts(new)] == ["あ\\nい", "ground", "地"]
    assert old.changed_paths(new) == {TEXTS + (1, 2)}


def test_equal_children_that_share_their_bytes_part_when_one_changes():
    old = Psb(build_psb([["x"], ["x"]]))
    first, second = old.items(old.root)
    assert first.at == second.at
    new = Psb(old.write({(0, 0): "y"}))
    assert everything(new) == [["y"], ["x"]] and old.changed_paths(new) == {(0, 0)}


@pytest.mark.parametrize("count", [255, 256, 65_536])
def test_a_string_number_grows_when_it_must(count):
    strings = [str(i) for i in range(count)]
    old = Psb(build_psb(strings))
    new = Psb(old.write({(0,): "new"}))
    assert everything(new) == ["new", *strings[1:]]
    assert old.changed_paths(new) == {(0,)}


def test_string_offsets_may_grow_wider():
    old = Psb(build_psb(["a", "x" * 300]))
    new = Psb(old.write({(0,): "new"}))
    assert everything(new) == ["new", "x" * 300]
    assert old.changed_paths(new) == {(0,)}


def test_the_version_3_header_checksum_is_right():
    data = Psb(build_psb(SCENE)).write({FIRST + (2,): "A"})
    assert zlib.adler32(data[8:40]) == int.from_bytes(data[40:44], "little")


@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.parametrize("text", ["A", "ABCDEFGHIJKLMNOPQ"])
def test_resources_keep_their_bytes_and_alignment(version, text):
    source = build_psb({**SCENE, "res": b"RES1"}, version, resources=(b"RES1",))
    new = Psb(source).write({FIRST + (2,): text})
    old_at, new_at = header(source, 6), header(new, 6)
    assert (new_at - old_at) % 16 == 0 and new[new_at:] == b"RES1"
    assert texts(Psb(new))[0][2] == text


@pytest.mark.parametrize(
    "path", [("scenes",), ("nope",), FIRST + (9,), FIRST + (-1,), FIRST + ("x",), FIRST + (2, 0), ()]
)
def test_refuses_to_write_where_no_text_can_go(path):
    with pytest.raises(PsbError):
        Psb(build_psb(SCENE)).write({path: "A"})


@pytest.mark.parametrize("text", ["ab\0cd", "ab\ud800"], ids=["NUL", "lone surrogate"])
def test_refuses_a_text_a_scn_cannot_hold(text):
    with pytest.raises(PsbError, match="a text holds a character a .scn cannot hold"):
        Psb(build_psb(SCENE)).write({FIRST + (2,): text})


@pytest.mark.parametrize(
    "old, new, resources",
    [({"a": 5}, {"a": 6}, ()), ([b"R1"], [b"R2"], (b"R1", b"R2"))],
    ids=["int", "resource index"],
)
def test_changed_paths_names_a_changed_value_that_is_no_string(old, new, resources):
    source, other = (Psb(build_psb(root, resources=resources)) for root in (old, new))
    assert source.changed_paths(other) == {(key,) for key in (old if isinstance(old, dict) else range(len(old)))}


@pytest.mark.parametrize(
    "source, other",
    [
        (build_psb({"a": "x"}), build_psb({"b": "x"})),
        (build_psb(["x"]), build_psb(["y"])),
        (build_psb([b"R1"], resources=(b"R1",)), build_psb([b"R2"], resources=(b"R2",))),
    ],
    ids=["names", "old strings", "resources"],
)
def test_changed_paths_refuses_other_names_old_strings_or_resources(source, other):
    with pytest.raises(PsbError):
        Psb(source).changed_paths(Psb(other))


@pytest.mark.parametrize("first", [["x", "x"], {"a": "x"}], ids=["size", "kind"])
def test_changed_paths_names_a_container_that_is_no_longer_the_same_kind_or_size(first):
    old = Psb(build_psb([["x"], {"a": "x"}]))
    assert old.changed_paths(Psb(build_psb([first, {"a": "x"}]))) == {(0,)}


def test_a_name_table_that_loops_is_refused():
    data = bytearray(build_psb({"ab": "x"}))
    at = header(data, 1)
    at += 3 + data[at + 1] * (data[at + 2] - 0x0C)  # past the bases, to the parents
    count, width = data[at + 1], data[at + 2] - 0x0C
    for i in range(1, count):
        data[at + 3 + i * width : at + 3 + (i + 1) * width] = i.to_bytes(width, "little")
    with pytest.raises(PsbError, match="its data is damaged"):
        Psb(bytes(data))


def test_a_version_2_header_of_the_wrong_length_is_refused():
    data = bytearray(build_psb(SCENE, 3))
    data[4:6] = struct.pack("<H", 2)
    with pytest.raises(PsbError, match="its header does not fit the file"):
        Psb(bytes(data))
