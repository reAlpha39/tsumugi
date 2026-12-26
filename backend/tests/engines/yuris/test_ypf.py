import struct
import zlib
from dataclasses import replace
from pathlib import Path

import pytest

from app.engines.yuris.ypf import NotYpfError, YpfEntry, YpfFormatError, read_names, read_ypf, write_ypf
from tests.helpers.ypf import _swap, build_ypf

SCENARIO = "ysbin/yst00001.ybn"
TAIL_SIZE = 0x16  # this version's tail, name hash and length already skipped


def _entry_field(data: bytearray, index: int, field_offset: int, width: int) -> int:
    """Read a field out of entry `index` of a two-entry archive's directory."""
    pos = 0x20
    for _ in range(index + 1):
        pos += 5 + _swap(data[pos + 4] ^ 0xFF)
        if _ == index:
            return int.from_bytes(data[pos + field_offset:pos + field_offset + width], "little")
        pos += TAIL_SIZE


def _set_offset(data: bytearray, index: int, offset: int) -> None:
    pos = 0x20
    for _ in range(index + 1):
        pos += 5 + _swap(data[pos + 4] ^ 0xFF)
        if _ == index:
            data[pos + 10:pos + 14] = offset.to_bytes(4, "little")
        pos += TAIL_SIZE


def test_reads_a_two_entry_archive(tmp_path):
    build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB" + b"\x00" * 8,
                                      "ysbin/yst00002.ybn": b"YSTB" + b"\x01" * 8})
    archive = read_ypf(tmp_path / "data.ypf")
    assert [e.name for e in archive.entries] == [SCENARIO, "ysbin/yst00002.ybn"]
    assert archive.entries[0].payload.startswith(b"YSTB")
    assert archive.version == 0x1EE and archive.key == 0xFF


def test_a_wrong_name_key_is_a_named_failure(tmp_path):
    # A name whose last byte before the extension is Japanese, so the key guessed from it is wrong
    # and the unkeyed bytes are not cp932.
    path = build_ypf(tmp_path / "data.ypf", {"ysbin/あ": b"YSTB"}, key=0x11)
    with pytest.raises(YpfFormatError, match="name key"):
        read_ypf(path)


def test_the_trailer_is_the_bytes_between_payloads(tmp_path):
    trailer = b"\x00\x04\x00\x00\x05\x00\x00\x00" + b"\xaa" * 16
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB", "ysbin/yst00002.ybn": b"YSTB"},
                     trailer=trailer)
    archive = read_ypf(path)
    assert [e.trailer for e in archive.entries] == [trailer, trailer]


def test_a_trailer_runs_to_the_next_payload_in_file_order(tmp_path):
    """Payloads are not stored in directory order, so a trailer is measured by file position."""
    first, second = b"A" * 40, b"B" * 40
    # Distinct trailer lengths, so reading them in directory order gives different bytes.
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: first, "ysbin/yst00002.ybn": second},
                     trailers=[b"\x01\x02\x03", b"\x04" * 11], packed=False)
    data = bytearray(path.read_bytes())
    a, b = _entry_field(data, 0, 10, 4), _entry_field(data, 1, 10, 4)
    # Rewrite the directory so the second entry's payload comes first in the file.
    _set_offset(data, 0, b)
    _set_offset(data, 1, a)
    path.write_bytes(bytes(data))
    entries = read_ypf(path).entries
    assert [e.payload[:1] for e in entries] == [b"B", b"A"]
    # Entry 0's payload is now last in the file, so its trailer runs to end of file: 11 bytes.
    assert [len(e.trailer) for e in entries] == [11, 3]


def test_the_header_carries_16_unused_bytes_before_the_directory(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    assert path.read_bytes()[0x10:0x20] == bytes(16)
    assert read_ypf(path).entries[0].name == SCENARIO


def test_a_stored_payload_is_not_inflated(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB" * 4}, packed=False)
    (entry,) = read_ypf(path).entries
    assert entry.payload == b"YSTB" * 4 and entry.packed is False


def test_the_name_hash_and_checksum_are_carried_through(tmp_path):
    (entry,) = read_ypf(build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})).entries
    assert (entry.name_hash, entry.checksum, entry.file_type) == (0, 0, 0)


@pytest.mark.parametrize("version", [0x1EE, 0x1DF, 0x1DE, 0xDE, 0x100])
def test_every_directory_entry_size_is_walked(tmp_path, version):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB", "ysbin/yst00002.ybn": b"YSTB"},
                     version=version)
    assert [e.name for e in read_ypf(path).entries] == [SCENARIO, "ysbin/yst00002.ybn"]


def test_a_bad_magic_is_a_named_failure(tmp_path):
    path = tmp_path / "data.ypf"
    path.write_bytes(b"XP3\x00" + b"\x00" * 28)
    with pytest.raises(YpfFormatError, match="magic"):
        read_ypf(path)


def test_a_directory_that_overruns_the_file_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    data = bytearray(path.read_bytes())
    data[0x0C:0x10] = (0x1000).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="directory"):
        read_ypf(path)


def test_a_directory_that_does_not_land_on_its_stated_size_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    data = bytearray(path.read_bytes())
    data[0x0C:0x10] = (0x40).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="directory"):
        read_ypf(path)


def test_a_payload_that_runs_past_the_end_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    path.write_bytes(path.read_bytes()[:-2])
    with pytest.raises(YpfFormatError, match="past the archive end"):
        read_ypf(path)


def test_bad_zlib_data_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    data = bytearray(path.read_bytes())
    data[-len(b"YSTB") - 4] = 0x00  # first payload byte
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="zlib"):
        read_ypf(path)


def test_an_empty_archive_reads_as_no_entries(tmp_path):
    archive = read_ypf(build_ypf(tmp_path / "data.ypf", {}))
    assert archive.entries == [] and archive.version == 0x1EE


def test_a_thirteen_byte_name_length_round_trips(tmp_path):
    """Only a name whose length is 13 tells the two orders apart; 18 and 8 agree either way."""
    name = "ysbin/yst.ybn"
    assert len(name) == 13
    path = build_ypf(tmp_path / "data.ypf", {name: b"YSTB"})
    assert path.read_bytes()[0x24] == 0xEC  # _swap(13) ^ 0xFF, as the real archives store it
    assert [e.name for e in read_ypf(path).entries] == [name]


def test_a_file_shorter_than_a_header_is_a_named_failure(tmp_path):
    path = tmp_path / "data.ypf"
    path.write_bytes(b"YPF\x00" + bytes(12))
    with pytest.raises(YpfFormatError, match="truncated"):
        read_ypf(path)


def test_a_negative_entry_count_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    data = bytearray(path.read_bytes())
    data[0x08:0x0C] = (-1).to_bytes(4, "little", signed=True)
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="negative entry count"):
        read_ypf(path)


def test_a_zero_name_length_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    data = bytearray(path.read_bytes())
    data[0x24] = 0xFF  # _swap(0xFF ^ 0xFF) is 0
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="impossible name length"):
        read_ypf(path)


def test_a_first_name_too_short_to_guess_a_key_is_a_named_failure(tmp_path):
    # No 3-byte length survives the swap table, so the length byte is set to the one that decodes
    # to 3 and the stated directory size is shrunk to match.
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    data = bytearray(path.read_bytes())
    data[0x24] = _swap(3) ^ 0xFF
    data[0x0C:0x10] = (0x20 + 5 + 3 + TAIL_SIZE).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="too short"):
        read_ypf(path)


def test_a_payload_that_runs_into_the_next_one_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB", "ysbin/yst00002.ybn": b"YSTB"})
    data = bytearray(path.read_bytes())
    pos = 0x20 + 5 + _swap(data[0x24] ^ 0xFF) + 6  # entry 0's size field
    data[pos:pos + 4] = (int.from_bytes(data[pos:pos + 4], "little") + 4).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="runs into the next one"):
        read_ypf(path)


def test_an_unpacked_size_mismatch_is_a_named_failure(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB" * 4})
    data = bytearray(path.read_bytes())
    pos = 0x20 + 5 + _swap(data[0x24] ^ 0xFF) + 2  # the tail's unpacked size field
    data[pos:pos + 4] = (100).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="declares 100"):
        read_ypf(path)


def test_a_truncated_zlib_stream_is_a_named_failure(tmp_path):
    """A stream cut off mid-way must still fail; an inflater stops quietly instead of raising."""
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"A" * 100})
    data = bytearray(path.read_bytes())
    pos = 0x20 + 5 + _swap(data[0x24] ^ 0xFF) + 6  # entry 0's stored-size field
    data[pos:pos + 4] = (int.from_bytes(data[pos:pos + 4], "little") - 4).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="truncated zlib"):
        read_ypf(path)


def _entry(name: str = SCENARIO, payload: bytes = b"YSTB" + b"\x00" * 8, *, packed: bool = True,
           trailer: bytes = b"", stored: bytes = b"") -> YpfEntry:
    return YpfEntry(name, payload, packed, trailer, 0, 0, 0, stored)


def test_a_written_archive_reads_back_identically(tmp_path):
    payload = b"YSTB" + b"\x00" * 8
    entries = [_entry(payload=payload, trailer=b"\x00\x04\x00\x00\x05\x00\x00\x00" + b"\xaa" * 16,
                      stored=zlib.compress(payload))]
    write_ypf(tmp_path / "out.ypf", entries, version=0x1EE, key=0xFF)
    (back,) = read_ypf(tmp_path / "out.ypf").entries
    assert back.name == SCENARIO
    assert back.payload == entries[0].payload
    assert back.trailer == entries[0].trailer  # carried, never regenerated
    assert back.packed is True


def test_the_trailer_survives_a_round_trip(tmp_path):
    trailers = [b"\x01\x02\x03", b"\x04" * 11]
    entries = [_entry(payload=b"A" * 40, trailer=trailers[0], packed=False, stored=b"A" * 40),
               _entry("ysbin/yst00002.ybn", b"B" * 40, trailer=trailers[1], packed=False,
                      stored=b"B" * 40)]
    write_ypf(tmp_path / "out.ypf", entries, version=0x1EE, key=0xFF)
    back = read_ypf(tmp_path / "out.ypf").entries
    assert [e.trailer for e in back] == trailers
    assert [e.payload for e in back] == [b"A" * 40, b"B" * 40]


def test_the_written_header_is_the_real_thirty_two_bytes(tmp_path):
    """Pinned against the reference archive layout, not against the reader."""
    path = tmp_path / "out.ypf"
    write_ypf(path, [_entry("ysbin/yst.ybn")], version=0x1EE, key=0xFF)
    directory_size = 0x20 + 5 + 13 + 0x16  # header, name hash + length, name, tail
    assert path.read_bytes()[:0x20] == (b"YPF\x00" + (0x1EE).to_bytes(4, "little")
                                       + (1).to_bytes(4, "little") + directory_size.to_bytes(4, "little")
                                       + bytes(16))
    assert path.read_bytes()[0x20:0x25] == bytes(4) + b"\xec"  # 13-byte length, obfuscated


def test_a_thirteen_byte_name_is_swapped_before_it_is_xored(tmp_path):
    """The two orders agree for most lengths; 13 is one where they do not."""
    name = "ysbin/yst.ybn"
    assert len(name) == 13 and (_swap(13) ^ 0xFF) != _swap(13 ^ 0xFF)
    path = tmp_path / "out.ypf"
    write_ypf(path, [_entry(name)], version=0x1EE, key=0xFF)
    assert path.read_bytes()[0x24] == 0xEC
    assert read_ypf(path).entries[0].name == name


def test_the_directory_stores_keyed_names_not_plaintext(tmp_path):
    """A plaintext name re-reads fine with key 0, so a round trip cannot catch an unkeyed write.

    The real archives key their names, and an engine expecting a key cannot resolve plaintext.
    """
    path = tmp_path / "out.ypf"
    write_ypf(path, [_entry("ysbin/yst.ybn")], version=0x1EE, key=0xFF)
    data = path.read_bytes()
    assert bytes(b ^ 0xFF for b in b"ysbin\\yst.ybn") in data
    assert b"ysbin\\yst.ybn" not in data
    assert read_ypf(path).key == 0xFF


def test_a_name_that_is_not_cp932_is_a_named_failure(tmp_path):
    with pytest.raises(YpfFormatError, match="cp932"):
        write_ypf(tmp_path / "out.ypf", [_entry("ysbin/\u2603")], version=0x1EE, key=0xFF)


def test_the_name_hash_and_checksum_are_written_through(tmp_path):
    entry = YpfEntry(SCENARIO, b"YSTB" * 4, False, b"\xff" * 5, 1, 0x1234, 0xABCD, b"YSTB" * 4)
    path = tmp_path / "out.ypf"
    write_ypf(path, [entry], version=0x1EE, key=0xFF)
    back = read_ypf(path).entries[0]
    assert (back.name_hash, back.checksum, back.file_type) == (0x1234, 0xABCD, 1)
    assert back.trailer == b"\xff" * 5


def test_a_packed_payload_is_recompressed_and_an_unpacked_one_is_not(tmp_path):
    payload = b"YSTB" * 100
    path = tmp_path / "out.ypf"
    write_ypf(path, [_entry(payload=payload), _entry("ysbin/yst00002.ybn", payload, packed=False)],
              version=0x1EE, key=0xFF)
    back = read_ypf(path).entries
    assert [e.payload for e in back] == [payload, payload]
    assert [e.packed for e in back] == [True, False]
    # The first payload is stored compressed, the second verbatim.
    assert zlib.compress(payload) in path.read_bytes()


def test_an_empty_archive_is_written(tmp_path):
    path = tmp_path / "out.ypf"
    write_ypf(path, [], version=0x1EE, key=0xFF)
    archive = read_ypf(path)
    assert archive.entries == [] and archive.version == 0x1EE and len(path.read_bytes()) == 0x20


def _compress_at_level(payload: bytes, level: int) -> bytes:
    compressor = zlib.compressobj(level, zlib.DEFLATED, 15)
    return compressor.compress(payload) + compressor.flush()


def test_a_round_trip_keeps_payloads_stored_bytes_and_trailers(tmp_path):
    trailers = [b"\x00\x04\x00\x00\x01\x00\x00\x00" + b"\xaa" * 16, b"\x09" * 7]
    source = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB" * 50, "ysbin/yst00002.ybn": b"YSTB" * 50},
                       trailers=trailers)
    first = read_ypf(source).entries
    write_ypf(tmp_path / "out.ypf", first, version=0x1EE, key=0xFF)
    second = read_ypf(tmp_path / "out.ypf").entries
    assert [e.payload for e in second] == [e.payload for e in first]
    assert [e.stored for e in second] == [e.stored for e in first]
    assert [e.trailer for e in second] == trailers


def test_an_untouched_packed_entry_keeps_its_original_compressed_bytes(tmp_path):
    """The game's stream may come from any zlib level, so it is written back, not re-compressed."""
    payload = b"YSTB" * 100
    stored = _compress_at_level(payload, 1)
    assert len(stored) == len(zlib.compress(payload)) and stored != zlib.compress(payload)
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: payload}, trailer=b"\x07" * 9)
    path.write_bytes(path.read_bytes().replace(zlib.compress(payload), stored))
    write_ypf(tmp_path / "out.ypf", read_ypf(path).entries, version=0x1EE, key=0xFF)
    written = (tmp_path / "out.ypf").read_bytes()
    assert stored in written and zlib.compress(payload) not in written
    (back,) = read_ypf(tmp_path / "out.ypf").entries
    assert (back.payload, back.stored, back.trailer) == (payload, stored, b"\x07" * 9)


def test_a_changed_payload_is_recompressed_without_a_trailer(tmp_path):
    """A stale trailer is provably wrong; the writer omits it rather than guessing the algorithm."""
    source = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB" * 20}, trailer=b"\xaa" * 20)
    (entry,) = read_ypf(source).entries
    changed = replace(entry, payload=entry.payload + b"MORE")
    write_ypf(tmp_path / "out.ypf", [changed], version=0x1EE, key=0xFF)
    (back,) = read_ypf(tmp_path / "out.ypf").entries
    assert back.payload == changed.payload and back.stored == zlib.compress(changed.payload)
    assert back.trailer == b""


def test_the_trailer_block_count_still_counts_the_compressed_stream(tmp_path):
    """The trailer header's second word counts 1024-byte blocks of the compressed stream, so it
    must survive untouched even though it disagrees with the unpacked size."""
    payload = b"YSTB" * 700
    stored = zlib.compress(payload)
    assert -(-len(stored) // 1024) != -(-len(payload) // 1024)
    trailer = struct.pack("<II", 1024, -(-len(stored) // 1024)) + b"\x5a" * 1024
    source = build_ypf(tmp_path / "data.ypf", {SCENARIO: payload}, trailer=trailer)
    write_ypf(tmp_path / "out.ypf", read_ypf(source).entries, version=0x1EE, key=0xFF)
    (back,) = read_ypf(tmp_path / "out.ypf").entries
    assert back.trailer == trailer
    assert int.from_bytes(back.trailer[4:8], "little") == -(-len(back.stored) // 1024)


def test_a_failed_write_leaves_the_old_archive_intact(tmp_path, monkeypatch):
    destination = tmp_path / "out.ypf"
    destination.write_bytes(b"the patch already installed")
    original = Path.write_bytes

    def truncating_write(self, data):
        original(self, data[:4])  # what a full disk or a killed process leaves behind
        raise OSError("no space left on device")

    monkeypatch.setattr(Path, "write_bytes", truncating_write)
    with pytest.raises(OSError, match="no space"):
        write_ypf(destination, [_entry()], version=0x1EE, key=0xFF)
    monkeypatch.undo()
    assert destination.read_bytes() == b"the patch already installed"
    assert [p.name for p in tmp_path.iterdir()] == [destination.name]


def test_an_empty_name_is_rejected(tmp_path):
    with pytest.raises(YpfFormatError, match="1 to 255"):
        write_ypf(tmp_path / "out.ypf", [_entry("")], version=0x1EE, key=0xFF)


def test_a_name_longer_than_255_bytes_is_rejected(tmp_path):
    name = "ysbin/" + "y" * 250 + ".ybn"
    assert len(name) > 255
    with pytest.raises(YpfFormatError, match="1 to 255"):
        write_ypf(tmp_path / "out.ypf", [_entry(name)], version=0x1EE, key=0xFF)


def test_inflation_stops_at_the_declared_size(tmp_path):
    """A small entry declaring a small size must not be inflated into a large allocation."""
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"A" * (4 << 20)})
    data = bytearray(path.read_bytes())
    pos = 0x20 + 5 + _swap(data[0x24] ^ 0xFF) + 2
    data[pos:pos + 4] = (1024).to_bytes(4, "little")
    path.write_bytes(bytes(data))
    with pytest.raises(YpfFormatError, match="past its declared size"):
        read_ypf(path)


# A name's length, and the byte that stands for it before the XOR, as real archives of each version store it.
@pytest.mark.parametrize("version, length, swapped", [
    (500, 10, 0x03), (500, 17, 0x18), (500, 20, 0x2E), (500, 24, 0x11), (500, 25, 0x19), (500, 46, 0x14), (500, 72, 0x48),
    (499, 10, 0x0A), (499, 17, 0x19), (499, 20, 0x14), (499, 25, 0x11), (499, 46, 0x32), (499, 72, 0x03),
])
def test_version_500_swaps_name_lengths_through_its_own_table(tmp_path, version, length, swapped):
    name = "a" * (length - 4) + ".png"
    path = tmp_path / "cg.ypf"
    write_ypf(path, [_entry(name), _entry("cg/next.png")], version=version, key=0xFF)
    assert path.read_bytes()[0x20 + 4] == swapped ^ 0xFF
    assert read_names(path) == [name, "cg/next.png"]
    assert [e.name for e in read_ypf(path).entries] == [name, "cg/next.png"]


@pytest.mark.parametrize("data", [b"\x00\x00\x01\xba" + b"\x21" * 60, b"\x00\x05\x16\x07" + b"\x00" * 60, b"junk", b""])
def test_a_file_that_is_no_archive_is_told_apart_from_a_damaged_one(tmp_path, data):
    path = tmp_path / "op.ypf"
    path.write_bytes(data)
    with pytest.raises(NotYpfError):
        read_names(path)


def test_a_damaged_archive_is_not_taken_for_another_kind_of_file(tmp_path):
    path = build_ypf(tmp_path / "data.ypf", {SCENARIO: b"YSTB"})
    path.write_bytes(path.read_bytes()[:20])
    with pytest.raises(YpfFormatError) as failure:
        read_names(path)
    assert not isinstance(failure.value, NotYpfError)
