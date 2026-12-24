"""NScripter2's codes inside message text, turned into the source text the pipeline sees.

Ruby is `base《reading》`, a literal `[` is `[[` and the game's heart is `♥`. Messages of the test games hold no other
code, so a `\\` code or an unfinished `{` is refused, and the line stays Japanese.
"""

import re

_RUBY = re.compile(r"\{([^{}/]+)/([^{}/]*)\}")
_SPACES = " 　"
_SHOWN = 40  # characters of a refused text quoted in the error


class UnknownMarkup(ValueError):
    pass


def to_plain(raw: str, hearts: bool) -> str:
    """The source text. `hearts` says whether the game shows `〓` as a heart. The order of the steps matters."""
    def refuse() -> UnknownMarkup:
        return UnknownMarkup(f"unknown markup in {raw[:_SHOWN]!r}")

    if not raw.strip(_SPACES):
        return raw
    if any(code in raw for code in "\\《》"):
        raise refuse()
    text = raw.removeprefix("　").rstrip(_SPACES)
    view = _RUBY.sub(lambda m: f"{m[1]}《{m[2]}》" if m[2] else m[1], text)
    if "{" in view:
        raise refuse()
    view = view.replace("[", "[[")
    return view.replace("〓", "♥") if hearts else view
