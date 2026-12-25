"""The text box, from the `[position]` of the message layer and the settings in `Config.tjs`."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from app.engines.tyranoscript.script import Token, tag_attrs, tag_name

_LAYER = "message0"  # also the layer of a `[position]` that names none
_MARGINS = ("margint", "marginl", "marginr", "marginb")
_GLYPH = 0.52  # a half-width character's share of the font size, as measured in the test game
# `;defaultFontSize=24 // size`: a setting is a line that starts with `;`.
_SETTING = re.compile(r'^[ \t]*;[ \t]*(\w+)[ \t]*=[ \t]*(?:"[ \t]*)?([0-9]{1,5})(?![0-9])', re.MULTILINE)
_NUMBER = re.compile(r"-?[0-9]{1,5}")


class Box(NamedTuple):
    chars: int
    rows: int
    font_size: int


def read_box(scripts: Iterable[Sequence[Token]], config: str) -> Box | None:
    """None when a value is missing or cannot be read, or makes a box no game has."""
    settings = {name: int(value) for name, value in _SETTING.findall(config)}
    size, spacing = settings.get("defaultFontSize", 0), settings.get("defaultLineSpacing")
    frame = _position(scripts)
    if not 8 <= size <= 200 or spacing is None or not all(map(_NUMBER.fullmatch, frame.values())):
        return None
    if "width" not in frame or "height" not in frame:
        return None
    top, left, right, bottom = (int(frame.get(name, 0)) for name in _MARGINS)
    chars = round((int(frame["width"]) - left - right) / (_GLYPH * size))
    rows = round((int(frame["height"]) - top - bottom) / (size + spacing))
    if not (10 <= chars <= 200 and 1 <= rows <= 20):
        return None
    return Box(chars, rows, size)


def _position(scripts: Iterable[Sequence[Token]]) -> dict[str, str]:
    """The first value of each size and margin: a game sets them in more than one tag."""
    found: dict[str, str] = {}
    for tokens in scripts:
        for token in tokens:
            if token.kind != "tag" or tag_name(token) != "position":
                continue
            attrs = tag_attrs(token)
            if "layer" in attrs and attrs["layer"].value != _LAYER:
                continue
            for name in ("width", "height", *_MARGINS):
                if name in attrs:
                    found.setdefault(name, attrs[name].value.strip())
    return found
