"""Artemis inline markup: the `[txruby …]` ruby span, the `[exfont]` font change, and any other bracket refused.

Measured on the real game (one Artemis title): 47 ruby spans, 3 `[exfont]` pairs, and nothing else inside square
brackets; the other Artemis title that keeps its story in `scenario/*.lua` writes ruby once, in a second form.

- Ruby has two spellings, both handled the same: `[txruby text="reading"]base[txruby]` in an `.ast`, and
  `[ruby text="reading"]base[/ruby]` in a `.lua` scene. Ordinary furigana should not survive into English (the reading
  is only how to say the kanji), but some readings carry a name or a joke. So the reading is handed over the way
  Kirikiri and BGI already hand one over, as `base《reading》`, and the prompt's existing "Text in 《》 is a ruby reading
  hint; never output it" line applies. Export drops it, because the engine would draw it as furigana over English.
  Each form is closed by its own tag: `[ruby …]` ended by `[txruby]` is refused, not guessed at.
- `[exfont size="…"]…[exfont]` changes the font size around a stretch of text. It is kept, not dropped: the view
  carries `[Tn]` per tag and export writes the tag back verbatim. `[Tn]`, not `[[Tn]]`, for the reason in
  `bgi/markup.py`'s module note: the pipeline reads this source with the Kirikiri parser, which masks `[Tn]` into a
  kept tag that QC checks, while a stored `[[` would reach the model as text.
- Nothing else is known, and guessing is worse than stopping: the same parser reads a stray `[...]` as a phantom tag,
  so an unknown tag, an unclosed `[txruby …]` or `[ruby …]`, an orphan `[txruby]` or `[/ruby]`, or a bare bracket
  raises `UnknownMarkup` naming the text, rather than being translated around and written back over the game's markup.
"""

import re

RUBY = re.compile(
    r'\[(?P<open>txruby|ruby) text="(?P<reading>[^"\[\]]*)"\](?P<base>.*?)\[(?P<close>txruby|/ruby)\]', re.S
)
# the close tag each open tag takes: an `.ast` closes `[txruby …]` with `[txruby]`, a `.lua` closes `[ruby …]` with `[/ruby]`
RUBY_CLOSE = {"txruby": "txruby", "ruby": "/ruby"}
EXFONT = re.compile(r"\[exfont(?: [^\]]*)?\]")
BRACKET = re.compile(r"[\[\]]")


class UnknownMarkup(ValueError):
    """Markup this engine does not know. Carries the offending bracket text."""


def to_plain(message: str) -> tuple[str, tuple[str, ...]]:
    """The message as the pipeline should see it, and the tokens that must come back on export.

    Ruby becomes `base《reading》` with no placeholder (a blank reading leaves the base alone). Each font tag becomes
    `[Tn]` and is kept verbatim. Anything else in brackets raises.
    """
    text = RUBY.sub(_ruby, message)
    tokens: list[str] = []
    parts: list[str] = []
    at = 0
    for found in EXFONT.finditer(text):
        parts.append(_plain(text[at : found.start()]))
        parts.append(f"[T{len(tokens)}]")
        tokens.append(found.group(0))
        at = found.end()
    parts.append(_plain(text[at:]))
    return "".join(parts), tuple(tokens)


def from_plain(view: str, tokens: tuple[str, ...]) -> str:
    """The reverse: `[Tn]` back to its tag (an out-of-range `n` is left standing), and every `《reading》` dropped."""

    def placeholder(m: re.Match[str]) -> str:
        n = int(m.group(1))
        return tokens[n] if n < len(tokens) else m.group(0)

    return re.sub(r"《[^》]*》", "", re.sub(r"\[T(\d+)\]", placeholder, view))


def _ruby(m: re.Match[str]) -> str:
    if RUBY_CLOSE[m["open"]] != m["close"]:  # a span is closed by its own tag, never the other form's
        raise UnknownMarkup(f"unknown Artemis markup: [{m['open']} …] closed by [{m['close']}]")
    reading = m["reading"].strip()
    return f"{m['base']}《{reading}》" if reading else m["base"]


def _plain(segment: str) -> str:
    """A stretch that should hold no markup at all: refuse the first bracket in it, naming the bracket text."""
    found = BRACKET.search(segment)
    if not found:
        return segment
    close = segment.find("]", found.end())
    end = close + 1 if found.group(0) == "[" and close >= 0 else found.end()
    raise UnknownMarkup(f"unknown Artemis markup: {segment[found.start() : end]}")
