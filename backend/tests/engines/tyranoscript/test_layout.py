import time

import pytest

from app.engines.tyranoscript.layout import Box, read_box
from app.engines.tyranoscript.script import read_tokens

CONFIG = ";defaultFontSize=24 // size\n;defaultLineSpacing=8\n"
FRAME = '[position layer="message0" left=20 top=500 width=1240 height=200]\n'
MARGINS = '[position layer=message0 margint="45" marginl="50" marginr="70" marginb="60"]\n'
BOX = Box(chars=90, rows=3, font_size=24)


def box(script: str, config: str = CONFIG) -> Box | None:
    return read_box([read_tokens(script)], config)


def test_the_box_comes_from_the_games_own_settings():
    assert box(FRAME + MARGINS) == BOX
    assert read_box([read_tokens(FRAME), read_tokens(MARGINS)], CONFIG) == BOX


def test_only_the_message_layer_counts():
    other = '[position layer="message1" width=100 height=50 marginl=40 margint=5]\n'
    assert box(other + FRAME + MARGINS) == BOX
    assert box("[position width=1240 height=200]\n" + MARGINS) == BOX  # no layer is message0


def test_the_first_value_of_each_setting_counts():
    assert box(FRAME + MARGINS + "[position width=200 height=900 marginl=500]\n") == BOX


@pytest.mark.parametrize("script, config", [
    (MARGINS, CONFIG),                                                        # no width or height
    ("text\n", CONFIG),                                                       # no [position] at all
    ('[position width="abc" height=200]\n', CONFIG),
    ("[position width=1240 height=200 marginl=&tf.x]\n", CONFIG),
    ("[position width=100 height=200 marginl=60 marginr=60]\n", CONFIG),      # margins wider than the box
    (FRAME, ";defaultLineSpacing=8\n"),
    (FRAME, ";defaultFontSize=0\n;defaultLineSpacing=8\n"),
    (FRAME, ";defaultFontSize=24\n"),
    (FRAME, '//;defaultFontSize=24\n;defaultLineSpacing=8\n'),
])
def test_a_box_that_cannot_be_read(script, config):
    assert box(script, config) is None


def test_settings_may_be_quoted_and_spaced():
    assert box(FRAME + MARGINS, ';defaultFontSize = "24";\r\n;defaultLineSpacing="8" // gap\r\n') == BOX


def test_a_long_run_of_spaces_in_the_config_is_read_quickly():
    start = time.perf_counter()
    assert box(FRAME + MARGINS, ";a=" + " " * 300_000 + "x\n" + CONFIG) == BOX
    assert time.perf_counter() - start < 5
