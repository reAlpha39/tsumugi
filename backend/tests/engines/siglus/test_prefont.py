from pathlib import Path

from app.engines.siglus.prefont import find_font_a
from app.engines.siglus.ss_parser import code_lines

SCENE = "_config_text.ss"


def _write(tmp_path: Path, name: str, text: str) -> None:
    (tmp_path / name).write_bytes(text.encode("cp932"))


def test_the_one_call_is_found(tmp_path):
    _write(tmp_path, SCENE, '\t$$set_config_prefont_name(0, "Noto Sans CJK JP DemiLight")\r\n')
    _write(tmp_path, "other.ss", '$$set_config_prefont_name(1, "FOT-キアロ Std B")\r\n')

    assert find_font_a(tmp_path, [SCENE, "other.ss"]) == (SCENE, "Noto Sans CJK JP DemiLight")


def test_spacing_inside_the_call_is_allowed(tmp_path):
    _write(tmp_path, SCENE, '$$set_config_prefont_name( 0 ,"X" )\r\n')

    assert find_font_a(tmp_path, [SCENE]) == (SCENE, "X")


def test_a_commented_call_is_not_found(tmp_path):
    call = '$$set_config_prefont_name(0, "X")'
    for text in (f"// {call}\r\n", f"; {call}\r\n", f"/* {call} */\r\n", f"/*\r\n{call}\r\n*/\r\n"):
        _write(tmp_path, SCENE, text)
        assert find_font_a(tmp_path, [SCENE]) is None, text


def test_two_calls_or_none_give_nothing(tmp_path):
    call = '$$set_config_prefont_name(0, "X")\r\n'
    _write(tmp_path, "a.ss", call)
    _write(tmp_path, "b.ss", call)
    _write(tmp_path, "c.ss", "nothing here\r\n")

    assert find_font_a(tmp_path, ["a.ss", "b.ss"]) is None
    assert find_font_a(tmp_path, ["c.ss"]) is None


def test_an_undecodable_scene_is_skipped(tmp_path):
    _write(tmp_path, SCENE, '$$set_config_prefont_name(0, "X")\r\n')
    (tmp_path / "bad.ss").write_bytes(b"\x81\x00")

    assert find_font_a(tmp_path, ["bad.ss", SCENE]) == (SCENE, "X")


def test_code_lines_strips_comments_and_keeps_strings():
    assert code_lines('a // b\n@T("x // y")R\n/* c') == ["a ", '@T("x // y")R', ""]


def test_an_empty_name_is_no_call(tmp_path):
    _write(tmp_path, SCENE, '$$set_config_prefont_name(0, "")\r\n')

    assert find_font_a(tmp_path, [SCENE]) is None
