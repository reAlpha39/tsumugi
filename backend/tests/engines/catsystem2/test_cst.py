import struct
import zlib

import pytest

from app.engines.catsystem2 import cst
from app.engines.catsystem2.cst import (
    CstError, String, read_messages, read_strings, shown_name, speaker_tag, write_strings)
from app.engines.catsystem2.kif import open_archive, toc_seed
from app.engines.catsystem2.markup import UnknownMarkup
from tests.engines.catsystem2.helpers import PASSPHRASE, REFERENCE, make_cst

T, N, W, C = 0x20, 0x21, 0x02, 0x30


@pytest.fixture
def reference(tmp_path):
    path = tmp_path / "scene.int"
    path.write_bytes(REFERENCE)
    archive = open_archive(path, toc_seed(PASSPHRASE))
    return archive.read(archive.entries[0])


def test_the_reference_script(reference):
    assert [(m.speaker, m.source) for m in read_messages(reference)] == [
        ("りんか", "「なにが！？どう」"), (None, "雪だ。")]


def test_the_helper_writes_the_reference_layout(reference):
    made = make_cst([tuple((s.type, s.text)) for s in read_strings(reference)])
    assert zlib.decompress(made[16:]) == zlib.decompress(reference[16:])


def test_an_uncompressed_script_reads_the_same():
    strings = [(N, "聖"), (T, "ああ"), (W, "")]
    assert read_strings(make_cst(strings, compress=False)) == read_strings(make_cst(strings))
    assert read_strings(make_cst(strings)) == [String(N, "聖"), String(T, "ああ"), String(W, "")]


def test_pieces_up_to_a_click_are_one_message():
    data = make_cst([(N, "聖"), (T, "「うん、おはよ。\\@"), (C, "wait 100"), (T, "今日も寒いねぇ……」"), (W, ""),
                     (T, "雪だ。"), (T, ""), (W, "")])
    a, b = read_messages(data)
    assert (a.kind, a.speaker, a.pieces) == ("message", "聖", ((1, "「うん、おはよ。\\@"), (3, "今日も寒いねぇ……」")))
    assert a.source == "「うん、おはよ。今日も寒いねぇ……」"
    assert (b.speaker, b.source) == (None, "雪だ。")               # the speaker does not carry over
    assert b.pieces == ((5, "雪だ。"), (6, ""))                    # Build needs the empty pieces too


@pytest.mark.parametrize("end", [0x02, 0x03, None])
def test_what_ends_a_message(end):
    strings = [(T, "一"), (end, ""), (T, "二")] if end else [(T, "一")]
    assert [m.source for m in read_messages(make_cst(strings))] == (["一", "二"] if end else ["一"])


def test_choices_follow_fselect_only():
    data = make_cst([(C, "fselect"), (C, "0 00_08_1 神宮の様子を見に行く"), (C, "1 00_08_2 Yes, go"), (C, "wait 1"),
                     (C, "0 00_08_1 これは選択肢ではない")])
    assert [(m.kind, m.source) for m in read_messages(data)] == [
        ("choice", "神宮の様子を見に行く"), ("choice", "Yes, go")]


def test_messages_stay_in_script_order_around_choices():
    data = make_cst([(T, "どうする？"), (C, "fselect"), (C, "0 a 行く"), (W, "")])
    assert [(m.kind, m.pieces) for m in read_messages(data)] == [
        ("message", ((0, "どうする？"),)), ("choice", ((2, "行く"),))]


def test_a_message_with_nothing_to_show_is_left_out():
    assert read_messages(make_cst([(T, "\\@"), (W, ""), (T, "\\n"), (W, "")])) == []


def test_a_left_out_message_takes_its_speaker_with_it():
    [message] = read_messages(make_cst([(N, "聖"), (T, "\\@"), (W, ""), (T, "雪だ。"), (W, "")]))
    assert message.speaker is None


@pytest.mark.parametrize("strings", [
    [(T, "あ\\x1;"), (W, "")],
    [(T, "雪だ。"), (W, ""), (C, "fselect"), (C, "0 a [word]")],
])
def test_unknown_markup_stops_the_whole_script(strings):
    with pytest.raises(UnknownMarkup):
        read_messages(make_cst(strings))


def test_the_hash_follows_the_speaker_and_the_pieces():
    def h(*s): return read_messages(make_cst(list(s)))[0].source_hash
    base = h((N, "聖"), (T, "ああ"), (W, ""))
    assert base == h((N, "聖"), (T, "ああ"), (W, ""))
    assert base != h((N, "渚沙"), (T, "ああ"), (W, ""))
    assert base != h((N, "聖"), (T, "あ"), (T, "あ"), (W, ""))


@pytest.mark.parametrize("raw, tag, shown", [
    ("りんか", "りんか", None), ("りんか＠？？？", "りんか", "？？？"), ("りんか＠巫女", "りんか", "巫女"),
    ("$str20", "主人公", None), (None, None, None), ("", None, None),
])
def test_speakers(raw, tag, shown):
    assert (speaker_tag(raw), shown_name(raw)) == (tag, shown)


def _stored(body: bytes, plain: int | None = None) -> bytes:
    return b"CatScene" + struct.pack("<II", 0, len(body) if plain is None else plain) + body


def _packed(body: bytes, plain: int) -> bytes:
    packed = zlib.compress(body)
    return b"CatScene" + struct.pack("<II", len(packed), plain) + packed


def _body(offsets: list[int], area: bytes, *, table: int = 0, strings: int | None = None) -> bytes:
    packed = struct.pack(f"<{len(offsets)}I", *offsets)
    strings = len(packed) if strings is None else strings
    return struct.pack("<4I", len(packed) + len(area), 0, table, strings) + packed + area


GOOD = _body([0], b"\x01\x20a\0")


@pytest.mark.parametrize("data", [
    pytest.param(b"CatScenX" + _stored(GOOD)[8:], id="wrong magic"),
    pytest.param(b"CatScene\0\0", id="truncated header"),
    pytest.param(b"CatScene" + struct.pack("<II", 4, len(GOOD)) + b"nope", id="damaged zlib"),
    pytest.param(_packed(GOOD, len(GOOD))[:-4], id="cut-off zlib"),
    pytest.param(_packed(GOOD, 0), id="stated length zero"),
    pytest.param(_packed(GOOD, len(GOOD) - 1), id="stated length too small"),
    pytest.param(_stored(GOOD, len(GOOD) + 1), id="stored body too short"),
    pytest.param(_stored(b"\0" * 8), id="body too short"),
    pytest.param(_stored(_body([0], b"", table=8, strings=4)), id="table after strings"),
    pytest.param(_stored(_body([], b"", strings=4000)), id="strings outside the body"),
    pytest.param(_stored(_body([0], b"\x01\x20a\0", strings=3)), id="ragged table"),
    pytest.param(_stored(_body([999], b"\x01\x20a\0")), id="offset outside the body"),
    pytest.param(_stored(_body([0, 0], b"\x01\x20a\0")), id="overlapping strings"),
    pytest.param(_stored(_body([0], b"\x02\x20a\0")), id="wrong flag"),
    pytest.param(_stored(_body([0], b"\x01\x20a")), id="no NUL"),
    pytest.param(_stored(_body([0], b"\x01\x20\x82\0")), id="not cp932"),
])
def test_a_malformed_script_is_refused(data):
    with pytest.raises(CstError):
        read_strings(data)


def test_the_hand_built_body_is_readable():
    assert read_strings(_stored(GOOD)) == [String(T, "a")]


SCRIPT = make_cst([(N, "聖"), (T, "ああ"), (W, ""), (C, "fselect"), (C, "0 a 行く")])


@pytest.mark.parametrize("compress", [True, False])
def test_an_unchanged_script_writes_back_to_the_same_body(compress):
    data = make_cst([(s.type, s.text) for s in read_strings(SCRIPT)], compress=compress)
    written = write_strings(data, {})
    assert cst._body(written) == cst._body(data)
    assert struct.unpack_from("<I", written, 8)[0] != 0  # packed, whichever way the original was stored


def test_only_the_chosen_strings_change():
    before = read_strings(SCRIPT)
    after = read_strings(write_strings(SCRIPT, {1: "A much longer line than before."}))
    assert [s.type for s in after] == [s.type for s in before]
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [1]
    assert after[1].text == "A much longer line than before."


def test_the_blocks_and_every_other_byte_are_carried_over():
    # Two blocks, then strings with a gap and a tail; 0x87 0x90 is a cp932 code that would re-encode as 0x81 0xe0.
    blocks = struct.pack("<4I", 1, 0, 1, 1)
    area = b"\x01\x20a\0" + b"..." + b"\x01\x20\x87\x90\0" + b"tail"
    table = struct.pack("<2I", 0, 7)
    head = struct.pack("<3I", 2, len(blocks), len(blocks) + len(table))
    body = struct.pack("<I", len(head + blocks + table + area)) + head + blocks

    written = cst._body(write_strings(_stored(body + table + area), {0: "long"}))

    expected = area.replace(b"a\0", b"long\0", 1)
    assert written == struct.pack("<I", len(written) - 16) + body[4:] + struct.pack("<2I", 0, 10) + expected


@pytest.mark.parametrize("changes", [{999: "x"}, {-1: "x"}, {1: "a\0b"}, {1: "é"}])
def test_a_change_the_script_cannot_hold_is_refused(changes):
    with pytest.raises(CstError):
        write_strings(SCRIPT, changes)


def test_a_message_knows_its_speaker_string():
    data = make_cst([(N, "りんか"), (T, "あ"), (W, ""), (T, "い"), (W, ""), (N, ""), (T, "う"), (W, ""),
                     (C, "fselect"), (C, "0 a 行く")])
    assert [m.speaker_index for m in read_messages(data)] == [0, None, None, None]


def test_the_speaker_index_is_not_in_the_hash():
    # Stored lines are matched by this hash, so these values must never change.
    assert [m.source_hash for m in read_messages(make_cst(
        [(N, "りんか"), (T, "あ"), (W, ""), (C, "fselect"), (C, "0 a 行く")]))] == [
        "800650a0fe5ec44707e33613f9b9137afc376163", "81580d1bf14e2c9370ab750a0e216b4071cec481"]
