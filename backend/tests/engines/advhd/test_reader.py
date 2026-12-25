"""The AdvHD reader names, the `ParserConfig` key and the choice of the game's reader."""

import pytest

from app.engines.advhd import ws2
from app.engines.advhd.reader import READERS, choose_reader
from app.engines.kirikiri.ks_parser import ParserConfig
from tests.engines.advhd.helpers import build_ws2, message, name, op


def test_readers_are_the_six_in_order():
    assert READERS == ("cp932-1", "cp932-2", "cp932-3", "utf16-1", "utf16-2", "utf16-3")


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
