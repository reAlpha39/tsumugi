"""`gameexe`: the font line of a Siglus `Gameexe.dat`, read and rewritten through `siglus-ssu --gei` with a read-back.

The fake CLI keeps a `Gameexe.dat` as JSON `{"ini": text, "encrypted": bool}`; the key it would derive comes from
`Scene.pck`, which the fake never opens.
"""

import json

import pytest

from app.engines.siglus import gameexe

FONT = "Noto Sans CJK JP DemiLight"
INI = ("﻿#CAPTION = \"あねもい\"\r\n#CONFIG.FONT.TYPE = 3\r\n"
       f"#CONFIG.FONT.NAME = \"{FONT}\"\r\n#WINDOW.SIZE = 1280, 720\r\n")


def _original(tmp_path, ini=INI):
    original = tmp_path / "Gameexe.original.dat"
    original.write_text(json.dumps({"ini": ini, "encrypted": True}, ensure_ascii=False), encoding="utf-8")
    pck, table = tmp_path / "Scene.pck", tmp_path / "暗号.dat"
    pck.write_bytes(b"pck")
    table.write_bytes(b"table")
    return original, pck, table


def test_font_name_reads_the_one_line():
    assert gameexe.font_name(f'#CONFIG.FONT.TYPE = 3\r\n#CONFIG.FONT.NAME = "{FONT}"\r\n') == FONT


@pytest.mark.parametrize("ini", [
    f'#CONFIG.FONT.NAME = "{FONT}"\r\n#CONFIG.FONT.NAME = "B"\r\n', "#CONFIG.FONT.TYPE = 3\r\n",
    f'// #CONFIG.FONT.NAME = "{FONT}"\r\n'])
def test_font_name_is_none_without_exactly_one_line(ini):
    assert gameexe.font_name(ini) is None


def test_with_font_changes_only_the_value():
    assert gameexe.with_font(INI, "ＭＳ ゴシック") == INI.replace(FONT, "ＭＳ ゴシック")


@pytest.mark.parametrize("name", ["", "  ", 'a"b', "a\nb", "a\rb"])
def test_with_font_refuses_a_bad_name(name):
    with pytest.raises(ValueError):
        gameexe.with_font(INI, name)


def test_with_font_refuses_a_missing_or_doubled_line():
    with pytest.raises(ValueError):
        gameexe.with_font("#CONFIG.FONT.TYPE = 3\r\n", "X")
    with pytest.raises(ValueError):
        gameexe.with_font(INI + INI, "X")


def test_restore_ini_returns_the_text_bytes_as_stored(siglus_fake, tmp_path):
    original, pck, _ = _original(tmp_path)
    assert gameexe.restore_ini(original, pck, tmp_path / "out", siglus_fake.run) == INI


def test_build_gameexe_round_trips_and_is_encrypted(siglus_fake, tmp_path):
    original, pck, table = _original(tmp_path)
    built = gameexe.build_gameexe(original, pck, table, "ＭＳ ゴシック", tmp_path / "w", siglus_fake.run)
    assert built == tmp_path / "w" / "gei" / gameexe.GAMEEXE
    data = json.loads(built.read_text(encoding="utf-8"))
    assert data["encrypted"] is True
    assert data["ini"] == INI.replace(FONT, "ＭＳ ゴシック")
    assert (tmp_path / "w" / "gei" / "暗号.dat").read_bytes() == b"table"


def test_build_gameexe_refuses_an_unencrypted_result(siglus_fake, tmp_path):
    original, pck, table = _original(tmp_path)
    siglus_fake.plan(gei_plain=True)
    with pytest.raises(RuntimeError, match="encrypted"):
        gameexe.build_gameexe(original, pck, table, "X", tmp_path / "w", siglus_fake.run)


def test_build_gameexe_refuses_a_name_before_calling_the_tool(siglus_fake, tmp_path):
    original, pck, table = _original(tmp_path)
    with pytest.raises(ValueError):
        gameexe.build_gameexe(original, pck, table, "", tmp_path / "w", siglus_fake.run)
    assert siglus_fake.calls() == []


def test_a_failed_restore_names_the_step_without_the_key(siglus_fake, tmp_path):
    original, pck, _ = _original(tmp_path)
    siglus_fake.plan(fail="gei")
    with pytest.raises(RuntimeError) as e:
        gameexe.restore_ini(original, pck, tmp_path / "out", siglus_fake.run)
    assert "-x --gei" in str(e.value) and "key source" not in str(e.value) and "angou=" not in str(e.value)


def _build_error(siglus_fake, tmp_path, **plan) -> str:
    original, pck, table = _original(tmp_path)
    siglus_fake.plan(**plan)
    with pytest.raises(RuntimeError) as e:
        gameexe.build_gameexe(original, pck, table, "X", tmp_path / "w", siglus_fake.run)
    assert "angou=" not in str(e.value) and "key source" not in str(e.value)
    return str(e.value)


def test_a_failed_compile_names_the_step_without_the_key(siglus_fake, tmp_path):
    assert "-c --gei failed" in _build_error(siglus_fake, tmp_path, fail="gei-compile")
    assert any("-c" in call for call in siglus_fake.calls())  # the restore passed, so the compile was reached


def test_a_compile_that_writes_nothing_is_refused(siglus_fake, tmp_path):
    assert "wrote no Gameexe.dat" in _build_error(siglus_fake, tmp_path, gei_empty=True)


def test_a_result_that_restores_to_other_text_is_refused(siglus_fake, tmp_path):
    assert "does not restore to the edited text" in _build_error(siglus_fake, tmp_path, gei_drift=True)


def test_restore_without_the_key_source_fails(siglus_fake, tmp_path):
    original, _, _ = _original(tmp_path)
    code, lines = siglus_fake.run(gameexe.tool.command("-x", "--gei", str(original), str(tmp_path / "o")), tmp_path)
    assert code == 1 and any("missing 暗号.dat/key.txt" in line for line in lines)


@pytest.mark.parametrize("name", ["", "  ", 'a"b', "a\nb", "a\rb"])
def test_check_font_name_refuses_what_a_gameexe_line_cannot_hold(name):
    with pytest.raises(ValueError):
        gameexe.check_font_name(name)


def test_check_font_name_accepts_a_font():
    gameexe.check_font_name("ＭＳ ゴシック")


def test_readable_with_says_whether_the_key_source_decodes_the_file(siglus_fake, tmp_path):
    original, pck, _ = _original(tmp_path)
    siglus_fake.plan()
    assert gameexe.readable_with(original, pck, tmp_path / "w", siglus_fake.run) is True
    siglus_fake.plan(gei_exe_key=True)
    assert gameexe.readable_with(original, pck, tmp_path / "w", siglus_fake.run) is False


def test_readable_with_still_raises_for_any_other_failure(siglus_fake, tmp_path):
    original, pck, _ = _original(tmp_path)
    siglus_fake.plan(fail="gei")
    with pytest.raises(RuntimeError, match="-x --gei"):
        gameexe.readable_with(original, pck, tmp_path / "w", siglus_fake.run)
