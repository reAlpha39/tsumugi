"""CatSystem2's codes inside message text, turned into the source text the pipeline sees.

A code that must survive translation is a `[Tn]` token, ruby is `base《reading》`, and a literal `[` is `[[`. Markup we
do not know is refused, so a script is never imported with a code shown to the translator as text.
"""

import re

_RUBY = re.compile(r"\[([^\[\]/]+)/([^\[\]/]*)\]")
_BRACKETED = re.compile(r"\[[^\[\]]*\]")
_KEPT = re.compile(r"\\n\\w[0-9]+;|\\f(?:n|ss?|ll?|[0-9]+)|\\c0x[0-9A-Fa-f]{8};|\$str[0-9]+")
_SHOWN = 40  # characters of a refused text quoted in the error


class UnknownMarkup(ValueError):
    pass


def to_plain(text: str) -> tuple[str, tuple[str, ...]]:
    """The source text, and the codes that its `[Tn]` tokens stand for. The order of the steps matters."""
    def refuse() -> UnknownMarkup:
        return UnknownMarkup(f"unknown markup in {text[:_SHOWN]!r}")

    if "《" in text or "》" in text:
        raise refuse()
    view = _RUBY.sub(lambda m: f"{m[1]}《{m[2]}》" if m[2] else m[1], text)
    if _BRACKETED.search(view):
        raise refuse()
    view = view.replace("[", "[[")
    tokens: list[str] = []

    def placeholder(m: re.Match[str]) -> str:
        tokens.append(m[0])
        return f"[T{len(tokens) - 1}]"

    view = _KEPT.sub(placeholder, view).replace("\\@", "").replace("\\n", "\n").strip("\n")
    if "\\" in view:
        raise refuse()
    return view, tuple(tokens)
