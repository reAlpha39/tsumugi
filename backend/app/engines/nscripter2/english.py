"""A translation as the script text the game gets, and its size in the game's cells.

Text that does not fit stops the game, so QC, the preview and Build all measure it here, always after the replacements.
"""

import re

from app.engines.bgi.encoding import exportable

_RUBY = re.compile(r"《[^《》]*》")
_HEART = re.compile("[♥❤♡]\ufe0f?")  # models often put the invisible U+FE0F after a heart
_MESSAGE = str.maketrans("&{}\\", "＆｛｝＼")  # the game draws nothing for `&`, and the others are codes
# The full-width quote `＂` cannot be stored, so `"` becomes `”`. `;` and `//` may start a comment in a command.
_ANSWER = str.maketrans('"\\&;/', "”＼＆；／")
_NAME = str.maketrans('/[]"\\&', "／［］”＼＆")


def cells(text: str) -> int:
    """An ASCII character is one cell, any other two. Counts `text` as given, so pass it the finished text."""
    return sum(1 if char.isascii() else 2 for char in text)


def rows(text: str, width: int) -> list[str]:
    """The rows as a player sees them, at most `width` cells each; a wider word is a row of its own."""
    text = _HEART.sub("♥", _unescape(text)).translate(_MESSAGE).strip()
    if text.endswith("_"):
        text = text[:-1] + "＿"  # a final `_` is a code
    out: list[str] = []
    for word in text.split():
        if out and cells(out[-1]) + 1 + cells(word) <= width:
            out[-1] += f" {word}"
        else:
            out.append(word)
    return out


def message(text: str, width: int) -> str:
    """The rows as the script gets them. `\\n` is the game's row break and `〓` its heart, as wide as `♥`."""
    return "\\n".join(rows(text, width)).replace("♥", "〓")


def answer(text: str) -> str:
    """An answer of a choice. Hearts are left out: only message text is sure to be turned back into one."""
    return _one_line(_HEART.sub("", _unescape(text)).translate(_ANSWER))


def name(text: str) -> str:
    """A speaker name. It is plain text, so `[[` stays two brackets."""
    return _one_line(exportable(text).translate(_NAME))


def _unescape(stored: str) -> str:
    """The stored translation without ruby readings, with `[[` as `[` and the export's letter swaps made."""
    return exportable(_RUBY.sub("", stored).replace("[[", "["))


def _one_line(text: str) -> str:
    return " ".join(text.split())
