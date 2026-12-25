"""The AdvHD readers line, the pin in a copy of the tool config, the `ParserConfig` key and the two fakes."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import Settings
from app.engines.advhd import export as advhd_export, extract as advhd_extract, ws2
from app.engines.advhd.reader import (CONFIG_KEY, READERS, READERS_PREFIX, Readers, is_readers_line, choose_reader,
                                      parse_readers, pinned_settings, set_reader)
from app.engines.kirikiri.ks_parser import ParserConfig
from tests.engines.advhd import fake_tool
from tests.engines.advhd.helpers import FIXTURES, UNPINNED_CONFIG, build_ws2, message, name, op

FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_advhd_vntextpatch.py"
BUNDLED_CONFIG = Path(__file__).parents[4] / "tools/VNTextPatch/VNTextPatch.exe.config"
LINE = "AdvHdReaders: {} used={} accepted={}"


def test_parse_readers_reads_the_one_line():
    out = "Total lines: 3\n" + LINE.format("Rio1 シーン 01.ws2", "cp932-1", "cp932-1,utf16-2") + "\r\nTotal lines: 3\n"
    assert parse_readers(out) == Readers("cp932-1", ("cp932-1", "utf16-2"))


def test_a_file_name_the_console_garbled_still_parses():
    out = LINE.format("Rio1/��\udc83.ws2 used=x", "utf16-3", "utf16-3")
    assert parse_readers(out) == Readers("utf16-3", ("utf16-3",))


def test_a_missing_line_is_none():
    assert parse_readers("Total lines: 3\nFailed to read file\n") is None


def test_two_lines_are_none():
    line = LINE.format("a.ws2", "cp932-3", "cp932-3")
    assert parse_readers(f"{line}\n{line}\n") is None


@pytest.mark.parametrize("used,accepted", [
    ("cp932-9", "cp932-9"),  # unknown name
    ("cp932-2", "cp932-1,cp932-2"),  # used is not the first accepted
    ("utf16-1", "utf16-1,cp932-1"),  # out of canonical order
    ("cp932-1", "cp932-1,cp932-1"),  # a repeat
    ("cp932-1", ""),
])
def test_a_line_that_breaks_the_format_is_none(used, accepted):
    assert parse_readers(LINE.format("a.ws2", used, accepted)) is None


def test_is_readers_line_is_the_prefix_only():
    assert is_readers_line("  " + LINE.format("a.ws2", "cp932-3", "cp932-3") + "\r")
    assert is_readers_line(READERS_PREFIX)
    assert not is_readers_line("Failed to read file")
    assert not is_readers_line("see AdvHdReaders: here")


def _config(tmp_path, text=UNPINNED_CONFIG) -> Path:
    path = tmp_path / "VNTextPatch.exe.config"
    path.write_text(text, encoding="utf-8")
    return path


def test_set_reader_rewrites_the_one_value_and_nothing_else(tmp_path):
    path = _config(tmp_path)
    set_reader(path, "utf16-2")
    assert path.read_text(encoding="utf-8") == UNPINNED_CONFIG.replace(f'{CONFIG_KEY}" value=""',
                                                                       f'{CONFIG_KEY}" value="utf16-2"')
    set_reader(path, "cp932-1")  # a pinned config can be pinned again
    assert f'{CONFIG_KEY}" value="cp932-1"' in path.read_text(encoding="utf-8")


def test_set_reader_reads_a_bom(tmp_path):
    path = tmp_path / "x.config"
    path.write_text(UNPINNED_CONFIG, encoding="utf-8-sig")
    set_reader(path, "cp932-3")
    assert 'value="cp932-3"' in path.read_text(encoding="utf-8")


def test_set_reader_with_no_key_names_the_file(tmp_path):
    path = _config(tmp_path, "<configuration><appSettings></appSettings></configuration>")
    with pytest.raises(RuntimeError, match="VNTextPatch.exe.config has no AdvHdReader"):
        set_reader(path, "cp932-3")


@pytest.mark.parametrize("bad", ["", "cp932", "utf8-1", 'cp932-1" /><add key="x', "../x"])
def test_set_reader_refuses_an_unknown_name(tmp_path, bad):
    path = _config(tmp_path)
    with pytest.raises(ValueError, match="unknown AdvHD reader"):
        set_reader(path, bad)
    assert path.read_text(encoding="utf-8") == UNPINNED_CONFIG


def test_pinned_settings_copies_only_the_vntextpatch_folder(tmp_path):
    tools = tmp_path / "tools"
    (tools / "VNTextPatch").mkdir(parents=True)
    (tools / "Other").mkdir()
    (tools / "Other" / "big.bin").write_bytes(b"x")
    (tools / "VNTextPatch" / "VNTextPatch.exe").write_bytes(b"exe")
    original = tools / "VNTextPatch" / "VNTextPatch.exe.config"
    original.write_text(UNPINNED_CONFIG, encoding="utf-8")
    parent = tmp_path / "work"
    parent.mkdir()
    settings, folder = pinned_settings(Settings(tool_dir=tools), "utf16-1", parent)
    copy = settings.tool_dir
    assert folder in copy.parents and parent in folder.parents
    assert sorted(p.name for p in copy.iterdir()) == ["VNTextPatch"]
    assert (copy / "VNTextPatch/VNTextPatch.exe").read_bytes() == b"exe"
    assert 'AdvHdReader" value="utf16-1"' in (copy / "VNTextPatch/VNTextPatch.exe.config").read_text(encoding="utf-8")
    assert original.read_text(encoding="utf-8") == UNPINNED_CONFIG  # the bundled one is never edited


def test_a_pinned_copy_that_fails_is_removed(tmp_path):
    tools = tmp_path / "tools"
    (tools / "VNTextPatch").mkdir(parents=True)
    (tools / "VNTextPatch" / "VNTextPatch.exe.config").write_text("<configuration/>", encoding="utf-8")
    parent = tmp_path / "work"
    parent.mkdir()
    with pytest.raises(RuntimeError, match="no AdvHdReader"):
        pinned_settings(Settings(tool_dir=tools), "cp932-3", parent)
    assert list(parent.iterdir()) == []


def test_the_bundled_config_ships_the_reader_key_empty():
    assert '<add key="AdvHdReader" value="" />' in BUNDLED_CONFIG.read_text(encoding="utf-8-sig")


def test_readers_are_the_six_in_order():
    assert READERS == ("cp932-1", "cp932-2", "cp932-3", "utf16-1", "utf16-2", "utf16-3")


# --- the fakes agree with the real line ---

def _subprocess_fake(tmp_path, script: bytes, pin: str) -> str:
    scripts, jsons = tmp_path / "s", tmp_path / "j"
    scripts.mkdir(exist_ok=True)
    jsons.mkdir(exist_ok=True)
    (scripts / "x.ws2").write_bytes(script)
    config = _config(tmp_path)
    if pin:
        set_reader(config, pin)
    env = {**os.environ, "FAKE_VNTEXTPATCH_KNOWN": str(FIXTURES), "FAKE_VNTEXTPATCH_CONFIG": str(config)}
    done = subprocess.run([sys.executable, str(FAKE_VNTEXTPATCH), "extractlocal", str(scripts), str(jsons)],
                          env=env, capture_output=True, text=True, encoding="utf-8")
    return done.stdout


def _in_process_fake(tmp_path, script: bytes, pin: str, command: str) -> str:
    tools = tmp_path / "tools"
    (tools / "VNTextPatch").mkdir(parents=True, exist_ok=True)
    config = tools / "VNTextPatch/VNTextPatch.exe.config"
    config.write_text(UNPINNED_CONFIG, encoding="utf-8")
    if pin:
        set_reader(config, pin)
    scripts, jsons, out = tmp_path / "s", tmp_path / "j", tmp_path / "o"
    scripts.mkdir(exist_ok=True)
    jsons.mkdir(exist_ok=True)
    (scripts / "x.ws2").write_bytes(script)
    args = ["extractlocal", str(scripts), str(jsons)] if command == "extractlocal" else \
        ["insertlocal", str(scripts), str(jsons), str(out)]
    return fake_tool.run_tool(Settings(tool_dir=tools), "VNTextPatch/VNTextPatch.exe", args).stdout


SCENE_C = (FIXTURES / "scene_c.ws2").read_bytes()
SCENE_G = (FIXTURES / "scene_g.ws2").read_bytes()


def test_the_fakes_agree_with_the_real_line(tmp_path):
    cases = [(SCENE_C, "", Readers("cp932-1", ("cp932-1", "cp932-3"))),
             (SCENE_C, "cp932-3", Readers("cp932-3", ("cp932-3",))),
             (SCENE_G, "utf16-1", Readers("utf16-1", ("utf16-1",)))]
    for n, (script, pin, want) in enumerate(cases):
        here = tmp_path / str(n)
        here.mkdir()
        assert parse_readers(_subprocess_fake(here, script, pin)) == want
        sub = here / "insert"  # the in-process fake knows a fixture by its bytes when it writes
        sub.mkdir()
        assert parse_readers(_in_process_fake(sub, script, pin, "insertlocal")) == want


def test_the_in_process_fake_reads_back_what_it_wrote_with_the_line(tmp_path):
    written = fake_tool.MAGIC + b"[]"
    got = parse_readers(_in_process_fake(tmp_path, written, "", "extractlocal"))
    assert got == Readers("cp932-3", ("cp932-3",))
    pinned = tmp_path / "pinned"
    pinned.mkdir()
    assert "Failed to read file" in _in_process_fake(pinned, written, "utf16-1", "extractlocal")


def test_a_pinned_reader_the_script_lacks_fails_without_a_line(tmp_path):
    out = _subprocess_fake(tmp_path, SCENE_C, "utf16-3")
    assert parse_readers(out) is None and "Failed to read file" in out
    assert not list((tmp_path / "j").iterdir())
    again = tmp_path / "again"
    again.mkdir()
    assert "Failed to read file" in _in_process_fake(again, SCENE_C, "utf16-3", "insertlocal")


def test_a_pinned_reader_returns_its_own_entries(tmp_path):
    _subprocess_fake(tmp_path, SCENE_C, "cp932-1")
    assert len(json.loads((tmp_path / "j/x.json").read_text(encoding="utf-8"))) == 2
    other = tmp_path / "o"
    other.mkdir()
    _subprocess_fake(other, SCENE_C, "cp932-3")
    assert len(json.loads((other / "j/x.json").read_text(encoding="utf-8"))) == 3


# --- the tool's own error line survives the readers line ---

@pytest.mark.parametrize("module", [advhd_extract, advhd_export])
def test_tool_message_drops_the_readers_line(module):
    out = "x.ws2\n" + LINE.format("x.ws2", "cp932-3", "cp932-3") + "\nNot enough strings\n"
    assert module._tool_message(out, {"x.ws2"}) == "Not enough strings"
    assert module._tool_message(LINE.format("x.ws2", "cp932-3", "cp932-3"), {"x.ws2"}) == "VNTextPatch read no script"


# --- ParserConfig ---

def test_advhd_reader_round_trips_and_is_omitted_when_unset():
    assert ParserConfig.from_dict({"advhd_reader": "utf16-3"}).advhd_reader == "utf16-3"
    assert ParserConfig.from_dict({"advhd_reader": "cp932-1"}).to_dict()["advhd_reader"] == "cp932-1"
    assert "advhd_reader" not in ParserConfig().to_dict()


@pytest.mark.parametrize("bad", ["", "cp932", 3, None, True])
def test_advhd_reader_rejects_an_unknown_name(bad):
    with pytest.raises(ValueError, match="invalid value for parser_config key: advhd_reader"):
        ParserConfig.from_dict({"advhd_reader": bad})


def test_to_dict_keeps_advhd_reader_so_a_client_that_round_trips_the_config_keeps_it():
    sent = ParserConfig.from_dict({"advhd_reader": "cp932-3", "siglus_const_profile": 0}).to_dict()
    assert ParserConfig.from_dict(sent).advhd_reader == "cp932-3"


# --- choosing the game's reader from its scripts ---


def _scripts(reader: str) -> dict[str, bytes]:
    return {f"{n}.ws2": build_ws2(name("A"), message("「こんにちは」%K%P"), op(0xFF), reader=reader) for n in range(3)}


@pytest.mark.parametrize("reader", ["cp932-1", "cp932-3", "utf16-1", "utf16-3"])
def test_chooses_the_reader_that_reads_the_scripts(reader):
    assert choose_reader(_scripts(reader), None) == reader


def test_a_tie_goes_to_the_stored_reader():
    # Versions 1 and 2 read a plain name and message alike.
    assert choose_reader(_scripts("utf16-1"), "utf16-2") == "utf16-2"


def test_a_stored_reader_that_reads_less_does_not_win():
    assert choose_reader(_scripts("utf16-1"), "cp932-3") == "utf16-1"


def test_a_tie_with_none_stored_goes_to_the_one_that_reads_more_scripts():
    # 0x5F has no text and is no opcode of version 1.
    scripts = _scripts("cp932-1") | {"x.ws2": build_ws2(op(0x5F, b"\0"), reader="cp932-1")}
    assert choose_reader(scripts, None) == "cp932-2"
    assert choose_reader(scripts, "cp932-1") == "cp932-1"  # the stored one comes before the count of all scripts


def test_more_scripts_with_text_beat_more_scripts_read():
    # 0x16 takes one byte more in version 3; only version 3 reads its own message.
    scripts = {"t.ws2": build_ws2(message("a"), reader="cp932-3")}
    scripts |= {f"{n}.ws2": build_ws2(op(0x16, b"\0"), reader="cp932-2") for n in range(3)}

    def readable(reader: str) -> int:
        count = 0
        for data in scripts.values():
            try:
                ws2.read(data, reader)
                count += 1
            except ws2.Ws2Error:
                pass
        return count

    assert readable("cp932-2") > readable("cp932-3")
    assert choose_reader(scripts, None) == "cp932-3"


def test_no_readable_script_still_gives_a_name():
    assert choose_reader({"a.ws2": b"junk"}, None) == "cp932-1"
