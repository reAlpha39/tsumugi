"""The game's own `.inc` dictionary (rulings D1 and D5): the command names and the `【…】` renames the compiler knows.

The fixtures are real lines of anemoi's `__lib_macro.inc` and `000_名前定義.inc`, written cp932 with CRLF as the game
ships them.
"""

import pytest

from app.engines.siglus.inc_dict import EMPTY, IncDictionary, longest_command, parse_inc, read_inc_dictionary

LIB_MACRO = "\r\n".join([
    "#define\t\t@揺れ\t\t\t@shake_round",
    "#macro\t@揺れ弱(@wait(0), @time(120), @end_order(0))\t\t@shake_round(@wait, @time, 2, 10, @end_order)",
    "#macro\t@揺れ中(@wait(0), @time(120), @end_order(0))\t\t@shake_round(@wait, @time, 3, 20, @end_order)",
    "#replace\t__DEFAULT_LARGE_FONT_SIZE\t\t48\t\t// 大声命令時の文字サイズ",
    "#replace\t@ex.f.obj\texcall.front.object",
    "",
])
NAMES = "\r\n".join([
    "#define\t\t【有村さん】\t\t\t【町民女性１】",
    "#define\t\t【幼い麦】\t\t\t\t【麦】",
    "#define\t\t【瑞希＿２】\t\t\t【女の子２】\t// 通行人",
    "",
])


def test_a_define_a_macro_and_a_replace_give_command_names_without_the_at_sign():
    d = parse_inc(LIB_MACRO)
    assert d.commands == {"揺れ", "揺れ弱", "揺れ中", "ex.f.obj"}  # the macro's name ends at its `(`
    assert d.names == {}


def test_a_name_define_maps_the_bracketed_name_to_its_value():
    assert parse_inc(NAMES).names == {"有村さん": "町民女性１", "幼い麦": "麦", "瑞希＿２": "女の子２"}
    assert parse_inc(NAMES).commands == frozenset()


@pytest.mark.parametrize("line", [
    "#command $$get_urace_bbs_select_player_text(int) : str\t\t// 掲示板選択時の主人公のテキストを取得する",
    "#property\t$sys_int_flag : intlist\t\t\t\t// 予備フラグ",
    "#replace\t__DEFAULT_LARGE_FONT_SIZE\t\t48",
    "// #define\t@コメント\t\t0",
    "#define\t@",
    "#define\t【だけ】",
    "#define\t【空】\t\t0",
    "#define\t【名前】\t\t【崩れ",
    "#macro",
    "not a directive @揺れ",
    "",
])
def test_every_other_directive_and_a_malformed_line_is_skipped_without_an_error(line):
    assert parse_inc(line) == EMPTY


def test_directives_are_read_in_any_case():
    assert parse_inc("#MACRO\t@FILTER_DEL\r\n#DEFINE\t<O_BAS>\t10\r\n").commands == {"FILTER_DEL"}


def test_the_longest_defined_name_that_is_a_prefix_decides_the_split():
    d = parse_inc(LIB_MACRO)
    assert longest_command("揺れ小", d) == 2  # `揺れ` is defined, `小` is text
    assert longest_command("揺れ弱", d) == 3  # the longer name wins over its own prefix
    assert longest_command("揺れ", d) == 2
    assert longest_command("揺れ弱雑に", d) == 3


def test_no_defined_name_as_a_prefix_gives_zero():
    d = parse_inc(LIB_MACRO)
    assert longest_command("大声", d) == 0
    assert longest_command("揺", d) == 0  # a prefix of a name is not a name
    assert longest_command("揺れ", EMPTY) == 0


def test_the_folder_reader_takes_every_inc_in_cp932_and_ignores_the_rest(tmp_path):
    (tmp_path / "__lib_macro.inc").write_bytes(LIB_MACRO.encode("cp932"))
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub/000_名前定義.INC").write_bytes(NAMES.encode("cp932"))
    (tmp_path / "a.ss").write_bytes("#define\t@無視\t0".encode("cp932"))
    d = read_inc_dictionary(tmp_path, ["__lib_macro.inc", "sub/000_名前定義.INC", "a.ss"])
    assert d.commands == {"揺れ", "揺れ弱", "揺れ中", "ex.f.obj"} and d.names["有村さん"] == "町民女性１"


def test_a_file_that_is_not_cp932_is_read_as_far_as_it_goes_and_a_missing_one_is_an_error(tmp_path):
    (tmp_path / "bad.inc").write_bytes(b"#define\t@a\t0\r\n\xff\xfe\x81\r\n#define\t@b\t0\r\n")
    assert read_inc_dictionary(tmp_path, ["bad.inc"]).commands == {"a", "b"}
    with pytest.raises(OSError):
        read_inc_dictionary(tmp_path, ["gone.inc"])


def test_the_first_file_in_name_order_wins_a_name_defined_twice(tmp_path):
    (tmp_path / "b.inc").write_bytes("#define\t【甲】\t【二】".encode("cp932"))
    (tmp_path / "a.inc").write_bytes("#define\t【甲】\t【一】".encode("cp932"))
    assert read_inc_dictionary(tmp_path, ["b.inc", "a.inc"]).names == {"甲": "一"}


def test_a_dictionary_is_a_value():
    assert IncDictionary(frozenset({"a"}), {"b": "c"}) == IncDictionary(frozenset({"a"}), {"b": "c"})
