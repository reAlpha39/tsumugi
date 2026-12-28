"""Which script names which, read from the scripts themselves."""

import struct
import zlib

from app.script_links import read_links


def _links(tmp_path, files: dict[str, bytes]) -> dict[str, list[str]]:
    for name, data in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)
    names = dict(enumerate(files, 1))
    return {names[i]: [names[j] for j in to] for i, to in read_links(tmp_path, names).items() if to}


def test_reads_the_scripts_a_script_names_in_order_and_in_any_encoding(tmp_path):
    assert _links(tmp_path, {
        "a.ks": '[jump storage="B_1.ks"][call storage="愛子_1.ks"][jump storage="a.ks"]'.encode("cp932"),
        "b_1.ks": '@jump storage=愛子_1.ks'.encode("utf-8"),
        "愛子_1.ks": '\ufeff@jump storage=a.ks'.encode("utf-16-le"),
    }) == {"a.ks": ["b_1.ks", "愛子_1.ks"], "b_1.ks": ["愛子_1.ks"], "愛子_1.ks": ["a.ks"]}


def test_reads_names_out_of_binary_and_packed_scripts(tmp_path):
    body = b"\x01\x02next b_1\x00\xff\x00"
    wide = b"\x07\x00\x00\x00" + "b_1".encode("utf-16-le") + b"\x00\x00" + bytes(40)
    assert _links(tmp_path, {
        "Rio/a_1.ws2": b"\x01\x04\x07b_1\x00\xff",
        "b_1.scn": b"mdf\0" + struct.pack("<I", 9) + zlib.compress(b"\xff\x00a_1\x00c_1\x00"[:9]),
        "c_1.cst": b"CatScene" + struct.pack("<II", len(zlib.compress(body)), len(body)) + zlib.compress(body),
        "d_1.ws2": wide,
    }) == {"Rio/a_1.ws2": ["b_1.scn"], "b_1.scn": ["Rio/a_1.ws2", "c_1.cst"], "c_1.cst": ["b_1.scn"],
           "d_1.ws2": ["b_1.scn"]}


def test_a_longer_name_or_a_voice_file_is_no_link(tmp_path):
    assert _links(tmp_path, {"a_1.ks": b"b_1_2 xb_1 hs-b_1-0001 b_10", "b_1.ks": b""}) == {}


def test_a_word_in_a_sentence_is_no_link_to_the_script_of_that_name(tmp_path):
    files = {"a.ks": b"The opening ceremony, the opening. An opening!", "opening.ks": b"[jump storage=reina]",
             "b.ks": b"@jump target=opening\n", "reina.ks": b"Reina, go. I like Reina."}
    assert _links(tmp_path, files) == {"opening.ks": ["reina.ks"], "b.ks": ["opening.ks"]}


def test_two_scripts_of_one_name_get_no_links(tmp_path):
    assert _links(tmp_path, {"x/a.ks": b"b", "one/b.ks": b"", "two/b.ks": b"a"}) == {"two/b.ks": ["x/a.ks"]}


def test_a_missing_or_damaged_script_has_no_links(tmp_path):
    (tmp_path / "b.scn").write_bytes(b"mdf\0\xff\xff\xff\xffbroken")
    (tmp_path / "c.cst").write_bytes(b"CatScene")
    assert read_links(tmp_path, {1: "a.ks", 2: "b.scn", 3: "c.cst"}) == {}
    assert read_links(tmp_path / "none", {1: "a.ks"}) == {}
