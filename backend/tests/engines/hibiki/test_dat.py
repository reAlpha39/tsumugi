import pytest

from app.engines.hibiki.dat import (
    DatEntry,
    ExeBundle,
    HibikiFormatError,
    build_dat,
    choose_patch_slot,
    extract_rsrc_idi_arc,
    parse_toc,
    read_archive_scripts,
    read_exe_bundle,
    recover_key,
    resolve_archives,
    xor_payload,
)
from tests.engines.hibiki.helpers import (
    KEY,
    build_idi_arc,
    build_pe,
    make_dat_with_lst,
    variant_loop,
)

# A long comment (longer than the key) pins the key length in Method B: one byte short
# half-decrypts byte 258 ('A' ^ 0x55 = a control byte) and fails the init.txt text check.
INIT = (
    '; ' + 'A' * 400 + '\n'
    '@addarc path="arc\\\\system.dat"\n'
    '@addarc path="add_base.dat"\n'
    '@addarc path="add0.dat"\n'
    '@addarc path="append01.dat"\n'
    '// a trailing comment\n'
)
INIT_BASE = (
    '@addarc path="arc\\\\system.dat"\n'
    '@addarc path="add0.dat"\n'
)


# --- parse_toc / build_dat / xor_payload ------------------------------------------------


def test_an_empty_archive_is_two_bytes_and_parses_empty():
    data = build_dat([], KEY)
    assert data == b"\x80\x80"
    assert parse_toc(data) == []


@pytest.mark.parametrize("payload", [b"", b"x", b"ab", b"x" * 4000])
def test_build_and_parse_round_trip(payload):
    data = build_dat([("01.ks", payload)], KEY)
    (entry,) = parse_toc(data)
    assert entry == DatEntry("01.ks", 0xFFFF, len(payload), 2 + 266)
    assert xor_payload(data[entry.offset:entry.offset + entry.size], KEY) == payload


def test_a_cp932_filename_round_trips():
    data = build_dat([("00共通_010401_00.ks", b"body")], KEY)
    assert parse_toc(data)[0].name == "00共通_010401_00.ks"


def test_an_entry_shorter_than_the_key_is_fully_encrypted():
    data = build_dat([("a.ks", b"hi")], KEY)
    assert data[-2:] != b"hi"
    assert xor_payload(data[-2:], KEY) == b"hi"


def test_an_entry_longer_than_the_key_keeps_its_tail_plain():
    payload = bytes(range(256)) * 2  # 512 bytes, key is 259
    data = build_dat([("a.ks", payload)], KEY)
    body = data[2 + 266:]
    assert body[len(KEY):] == payload[len(KEY):]
    assert xor_payload(body, KEY) == payload


def test_a_filename_of_256_bytes_is_rejected():
    with pytest.raises(HibikiFormatError, match="255"):
        build_dat([("a" * 256, b"x")], KEY)


def test_parse_toc_rejects_a_truncated_buffer():
    data = build_dat([("a.ks", b"x")], KEY)
    with pytest.raises(HibikiFormatError):
        parse_toc(data[:2 + 265])


def test_parse_toc_rejects_a_count_that_overruns_the_buffer():
    with pytest.raises(HibikiFormatError):
        parse_toc(b"\x00\x00")  # count 0x8080


def test_xor_payload_handles_empty_and_short_keys():
    assert xor_payload(b"", KEY) == b""
    assert xor_payload(b"abc", b"") == b"abc"
    assert xor_payload(b"abc", b"\x01") == b"\x60bc"
    assert xor_payload(b"abcdef", b"\x01\x02") == b"``cdef"


# --- PE resource reader ----------------------------------------------------------------


def test_extract_rsrc_idi_arc_round_trips_the_resource():
    idi = build_idi_arc(b'@addarc path="x.dat"\n', [DatEntry("a.ks", 0xFFFF, 1, 0)])
    assert extract_rsrc_idi_arc(build_pe(idi)) == idi


def test_extract_rsrc_idi_arc_is_none_on_non_pe_bytes():
    assert extract_rsrc_idi_arc(b"not a pe at all") is None
    assert extract_rsrc_idi_arc(b"MZ" + bytes(0x3A) + (0x1000).to_bytes(4, "little")) is None


def test_extract_rsrc_idi_arc_is_none_without_that_resource():
    idi = build_idi_arc(b"@addarc path=\"x.dat\"\n", [DatEntry("a.ks", 0xFFFF, 1, 0)])
    pe = build_pe(idi).replace("IDI_ARC".encode("utf-16-le"), "OTHERXX".encode("utf-16-le"))
    assert extract_rsrc_idi_arc(pe) is None


# --- key recovery ----------------------------------------------------------------------


def test_recover_key_reads_the_text_loop():
    lst = [DatEntry("00common.ks", 0xFFFF, 4, 2)]
    idi = build_idi_arc(INIT.encode("cp932"), lst)
    assert recover_key(build_pe(idi, with_loop=True), idi) == KEY


def test_recover_key_falls_back_to_the_lst_padding():
    lst = [DatEntry("00common_010401_00.ks", 0xFFFF, 4, 2)]
    idi = build_idi_arc(INIT.encode("cp932"), lst)
    assert recover_key(build_pe(idi, with_loop=False), idi) == KEY


def test_recover_key_reads_a_general_loop_variant():
    lst = [DatEntry("00common.ks", 0xFFFF, 4, 2)]
    idi = build_idi_arc(INIT.encode("cp932"), lst)
    pe = build_pe(idi, text=variant_loop(0x402000, len(KEY)))
    assert recover_key(pe, idi) == KEY


def test_recover_key_raises_when_nothing_verifies():
    other = bytes(b ^ 0x5A for b in KEY)
    lst = [DatEntry("00common_010401_00.ks", 0xFFFF, 4, 2)]
    idi = build_idi_arc(INIT.encode("cp932"), lst, key=other)
    with pytest.raises(HibikiFormatError):
        recover_key(build_pe(idi, with_loop=False), idi)


def test_read_exe_bundle_decrypts_init_and_lsts(tmp_path):
    sys_lst = [DatEntry("only.ks", 0xFFFF, 3, 2)]
    idi = build_idi_arc(INIT.encode("cp932"), sys_lst)
    exe = tmp_path / "bride.exe"
    exe.write_bytes(build_pe(idi))
    bundle = read_exe_bundle(exe)
    assert bundle.key == KEY
    assert bundle.init_text == INIT
    assert bundle.lsts["system"] == sys_lst


# --- init.txt load order ---------------------------------------------------------------


def _game_with_base(tmp_path):
    (tmp_path / "arc").mkdir()
    sys_dat, sys_lst = make_dat_with_lst(
        [("only_in_system.ks", b"sysbody"), ("dup.ks", b"system")]
    )
    (tmp_path / "arc" / "system.dat").write_bytes(sys_dat)
    (tmp_path / "add_base.dat").write_bytes(build_dat([("dup.KS", b"base")], KEY))
    (tmp_path / "add0.dat").write_bytes(build_dat([("dup.ks", b"zero")], KEY))
    (tmp_path / "append01.dat").write_bytes(build_dat([("dup.ks", b"append")], KEY))
    return sys_lst


def test_resolve_archives_follows_init_order_and_normalises_backslashes(tmp_path):
    _game_with_base(tmp_path)
    archives = resolve_archives(tmp_path, INIT)
    assert [p.relative_to(tmp_path).as_posix() for p in archives] == [
        "arc/system.dat", "add_base.dat", "add0.dat", "append01.dat"
    ]


def test_resolve_archives_falls_back_to_sorted_dat_files(tmp_path):
    (tmp_path / "arc").mkdir()
    (tmp_path / "arc" / "b.dat").write_bytes(b"")
    (tmp_path / "arc" / "a.dat").write_bytes(b"")
    (tmp_path / "root.dat").write_bytes(b"")
    (tmp_path / "unins000.dat").write_bytes(b"")
    archives = resolve_archives(tmp_path, None)
    assert [p.relative_to(tmp_path).as_posix() for p in archives] == [
        "arc/a.dat", "arc/b.dat", "root.dat"
    ]


def test_read_archive_scripts_uses_lst_and_later_overrides_earlier(tmp_path):
    sys_lst = _game_with_base(tmp_path)
    bundle = ExeBundle(tmp_path / "bride.exe", KEY, INIT, {"system": sys_lst})
    scripts, ks_archives = read_archive_scripts(tmp_path, bundle)
    by_name = {name: data for name, data, _ in scripts}
    assert by_name["only_in_system.ks"] == b"sysbody"  # from system.lst, not the dummy header
    assert by_name["dup.ks"] == b"append"  # append01 wins over add_base's differently-cased dup.KS
    assert [p.name for p in ks_archives] == ["system.dat", "add_base.dat", "add0.dat", "append01.dat"]


def test_read_archive_scripts_skips_and_overrides(tmp_path):
    sys_lst = _game_with_base(tmp_path)
    bundle = ExeBundle(tmp_path / "bride.exe", KEY, INIT, {"system": sys_lst})
    patched = tmp_path / "arc" / "system.dat"
    original = tmp_path / "arc" / "system.dat.tsumugi-orig"
    original.write_bytes(patched.read_bytes())
    patched.write_bytes(build_dat([("only_in_system.ks", b"patched")], KEY))

    scripts, _ = read_archive_scripts(
        tmp_path, bundle, archive_override={patched: original}
    )
    assert {name: data for name, data, _ in scripts}["only_in_system.ks"] == b"sysbody"

    scripts, arches = read_archive_scripts(tmp_path, bundle, skip_paths={patched})
    assert all(name != "only_in_system.ks" for name, _, _ in scripts)
    assert patched not in arches


# --- patch slot ------------------------------------------------------------------------


def _ks_archives(tmp_path, init, sys_lst):
    bundle = ExeBundle(tmp_path / "bride.exe", KEY, init, {"system": sys_lst})
    return read_archive_scripts(tmp_path, bundle)[1]


def test_choose_patch_slot_takes_a_free_addarc(tmp_path):
    sys_lst = _game_with_base(tmp_path)
    init = INIT_BASE + '@addarc path="append7.dat"\n'
    ks = _ks_archives(tmp_path, init, sys_lst)
    assert choose_patch_slot(tmp_path, init, ks) == "append7.dat"


def test_choose_patch_slot_skips_an_existing_addarc(tmp_path):
    sys_lst = _game_with_base(tmp_path)
    (tmp_path / "append7.dat").write_bytes(b"")
    init = INIT_BASE + '@addarc path="append7.dat"\n@addarc path="append0.dat"\n'
    ks = _ks_archives(tmp_path, init, sys_lst)
    assert choose_patch_slot(tmp_path, init, ks) == "append0.dat"


def test_choose_patch_slot_falls_back_to_the_last_ks_archive(tmp_path):
    sys_lst = _game_with_base(tmp_path)
    (tmp_path / "append7.dat").write_bytes(b"")
    init = INIT_BASE + '@addarc path="append7.dat"\n'
    ks = _ks_archives(tmp_path, init, sys_lst)
    assert choose_patch_slot(tmp_path, init, ks) == "add0.dat"


def test_choose_patch_slot_finds_the_next_unused_add_patch_slot(tmp_path):
    sys_lst = _game_with_base(tmp_path)
    (tmp_path / "arc" / "add0.dat").write_bytes(build_dat([("x.ks", b"x")], KEY))
    init = INIT_BASE + '@add_patch name="arc\\\\add"\n'
    ks = _ks_archives(tmp_path, init, sys_lst)
    assert choose_patch_slot(tmp_path, init, ks) == "arc/add1.dat"
