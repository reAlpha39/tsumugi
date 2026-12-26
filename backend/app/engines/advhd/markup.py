"""AdvHD inline markup: `{base:reading}` ruby and `%` control codes such as `%XS20`.

Measured on the owner's games (Task 1 Step 4, 2026-11-05): 11 ruby spans and 2 `%XS20` codes in one 1.9.x game, none
in the 2.1.x one, and no `[`, `<` or `\\` in any message.

- Ruby is handed over as `base《reading》`, the way Kirikiri, BGI and Artemis hand one over: the prompt says the 《》
  text is a hint never to output, and export drops it, because the engine would draw it as furigana over English. A
  reading can carry the joke or a name (`{ＰＮ:ペンネーム}`), which the model can tell from furigana and a regex cannot.
- `{base;・}` marks emphasis in Tengoku no Vinea, which also has one `{base;}`; keep the text without the mark.
- A `%` code (`%` then capitals, then digits) is kept: the view carries `[Tn]` and export writes the code back
  verbatim. `[Tn]`, not `[[Tn]]`, for the reason in `bgi/markup.py`: the pipeline reads this source with the Kirikiri
  parser, which masks `[Tn]` into a kept tag QC checks. A `%` with no capital after it is a percent sign.
- A Shift-JIS script holds its heart as the private character U+E63E (`F8 9F`), which says nothing to a model and shows as
  an empty box on screen: the view carries `❤` and export writes the game's character back. It is known to be a heart in
  `eromanga` only (read in the game 2026-12-26). A UTF-16 script can hold both characters, so there neither changes.
- Anything else in `{}` or `[]` raises `UnknownMarkup`: it would otherwise be translated around and written back over
  the game's own markup. So does a literal `《` or `》`: the view uses those two characters for a ruby hint, and
  `from_plain` deletes every `《…》` pair, so text holding one would ship with the words inside it cut out.
"""

import re

RUBY = re.compile(r"\{(?P<base>[^{}:\[\]]+):(?P<reading>[^{}\[\]]*)\}")
EMPHASIS = re.compile(r"\{([^{}:;\[\]]+);・?\}")
CODE = re.compile(r"%[A-Z]+\d*")
ANGLE = re.compile(r"[\u300a\u300b]")
BRACKET = re.compile(r"[{}\[\]]")
PRIVATE_HEART, HEART = "\ue63e", "❤"


class UnknownMarkup(ValueError):
    """Markup this engine does not know. Carries the offending text."""


def _is_shift_jis(reader: str) -> bool:
    return reader.startswith("cp932")


def to_plain(message: str, reader: str) -> tuple[str, tuple[str, ...]]:
    """The message as the pipeline should see it, and the tokens that must come back on export.

    `《` and `》` are refused before the ruby is rewritten, so a span can hold neither in its base nor in its reading:
    once rewritten, every `《…》` in the text is indistinguishable from a hint `from_plain` deletes.
    """
    if found := ANGLE.search(message):
        raise UnknownMarkup(f"unknown AdvHD markup at {message[max(0, found.start() - 5):found.end() + 5]!r}")
    text = message.replace(PRIVATE_HEART, HEART) if _is_shift_jis(reader) else message
    text = EMPHASIS.sub(r"\1", text)
    text = RUBY.sub(lambda m: f"{m['base']}《{m['reading'].strip()}》" if m["reading"].strip() else m["base"], text)
    if found := BRACKET.search(text):
        raise UnknownMarkup(f"unknown AdvHD markup at {text[max(0, found.start() - 5):found.end() + 5]!r}")
    tokens: list[str] = []

    def token(m: re.Match[str]) -> str:
        tokens.append(m.group(0))
        return f"[T{len(tokens) - 1}]"

    return CODE.sub(token, text), tuple(tokens)


def from_plain(view: str, tokens: tuple[str, ...], reader: str) -> str:
    """The reverse: `[Tn]` back to its code (an out-of-range `n` is left standing), every `《reading》` dropped, and the
    heart as the script stores it."""

    def placeholder(m: re.Match[str]) -> str:
        n = int(m.group(1))
        return tokens[n] if n < len(tokens) else m.group(0)

    text = re.sub(r"《[^》]*》", "", re.sub(r"\[T(\d+)\]", placeholder, view))
    return text.replace(HEART, PRIVATE_HEART) if _is_shift_jis(reader) else text
