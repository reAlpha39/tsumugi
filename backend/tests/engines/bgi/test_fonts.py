"""The font-size walk: VNTextPatch's message order rebuilt from a BGI script's code, with the `_Font` size current
at each message."""

import json
import logging
import os
import struct
from pathlib import Path

import pytest

from app.engines.bgi.fonts import drawn_sizes, fit_size, read_fonts, script_fonts

from .helpers import bgi_script, font_call

LOGGER = "app.engines.bgi.fonts"
MESSAGE = ((0x0003, "こんにちは"), (0x0140,))


def test_font_call_sizes_the_message_after_it():
    data = bgi_script(*MESSAGE, *font_call(45), *MESSAGE, *font_call(0), *MESSAGE)

    fonts = read_fonts(data, 3)

    assert fonts.sizes == (None, 45, None)
    (call,) = fonts.calls
    assert call.size == 45 and call.entries == (1,)
    assert struct.unpack_from("<i", data, call.offset) == (45,)


def test_name_before_message_is_not_an_event():
    data = bgi_script((0x0003, "なな"), (0x0003, "こんにちは"), (0x0140,))

    assert read_fonts(data, 1).sizes == (None,)


def test_select_ex_takes_stacked_strings_as_choices():
    data = bgi_script(*font_call(45), (0x0003, "はい"), (0x0003, "いいえ"), (0x0003, "_SelectEx"), (0x001C,))

    fonts = read_fonts(data, 2)

    assert fonts.sizes == (None, None)
    assert fonts.calls[0].entries == ()


def test_unrecognised_font_call_makes_size_unknown(caplog):
    unrecognised = ((0x0008, 45), (0x0000, 0), (0x0000, 0), (0x0000, 1), (0x0021,), (0x0003, "_Font"), (0x001C,))
    data = bgi_script(*font_call(45), *unrecognised, *MESSAGE)

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        fonts = read_fonts(data, 1, "scene.bgi")

    assert fonts.sizes == (None,)
    assert fonts.calls[0].entries == ()
    assert [r.getMessage() for r in caplog.records if "scene.bgi" in r.getMessage()]


def test_count_mismatch_gives_none(caplog):
    data = bgi_script(*MESSAGE, *MESSAGE)

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert read_fonts(data, 3, "scene.bgi") is None

    assert len(caplog.records) == 1 and "scene.bgi" in caplog.records[0].getMessage()


def test_unknown_opcode_gives_none(caplog):
    data = bgi_script(*MESSAGE, (0x7FFF,), *MESSAGE)

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        assert read_fonts(data, 2, "scene.bgi") is None

    assert len(caplog.records) == 1 and "scene.bgi" in caplog.records[0].getMessage()


def test_a_bad_address_nobody_reads_does_not_cost_the_sizes():
    data = bgi_script((0x0003, 9999), (0x00FE,), *font_call(45), *MESSAGE)

    assert read_fonts(data, 1).sizes == (45,)


def test_script_fonts_reads_the_script_and_its_sidecar(tmp_path):
    (tmp_path / "source").mkdir()
    (tmp_path / "source" / "a.bgi").write_bytes(bgi_script(*font_call(30), *MESSAGE))
    (tmp_path / "source" / "a.bgi.json").write_text('[{"message": "Hello"}]', encoding="utf-8")

    assert script_fonts(tmp_path, "a.bgi").sizes == (30,)
    assert script_fonts(tmp_path, "missing.bgi") is None


@pytest.mark.skipif(not os.environ.get("BGI_REAL_SCRIPTS"), reason="BGI_REAL_SCRIPTS is not set in local.env")
def test_real_prologue_01():
    folder = Path(os.environ["BGI_REAL_SCRIPTS"])
    data = (folder / "prologue_01.bgi").read_bytes()
    count = len(json.loads((folder / "prologue_01.bgi.json").read_text(encoding="utf-8-sig")))

    fonts = read_fonts(data, count, "prologue_01.bgi")

    assert count == 1131 and len(fonts.sizes) == 1131
    assert fonts.sizes[73] == 45


TEN = " ".join(["aaaa"] * 10)
FORTY = " ".join(["aaaa"] * 40)


@pytest.mark.parametrize("texts, expected", [
    ([TEN], 54),
    (["aaaa"], 65),  # fits at the call's size: nothing to lower
    ([FORTY], 65),  # five rows even at 36: left out
    ([TEN, FORTY], 54),
])
def test_fit_size_is_the_largest_size_where_every_fittable_text_fits(texts, expected):
    assert fit_size(65, texts, 48, 3, 36) == expected


def test_drawn_sizes_lowers_a_call_and_every_entry_it_sized():
    fonts = read_fonts(bgi_script(*font_call(65), *MESSAGE, *MESSAGE), 2)

    assert drawn_sizes(fonts, {0: TEN}, 48, 3, 36) == {0: (54, 65), 1: (54, 65)}


def test_drawn_sizes_never_lowers_a_call_at_or_below_the_default():
    fonts = read_fonts(bgi_script(*font_call(30), *MESSAGE), 1)

    assert drawn_sizes(fonts, {0: FORTY}, 48, 3, 36) == {0: (30, None)}


def test_drawn_sizes_leaves_a_call_whose_texts_fit():
    fonts = read_fonts(bgi_script(*font_call(65), *MESSAGE), 1)

    assert drawn_sizes(fonts, {0: "aaaa"}, 48, 3, 36) == {0: (65, None)}


def test_drawn_sizes_has_no_entry_for_a_message_with_no_call():
    fonts = read_fonts(bgi_script(*MESSAGE, *font_call(65), *MESSAGE), 2)

    assert drawn_sizes(fonts, {0: TEN, 1: TEN}, 48, 3, 36) == {1: (54, 65)}
