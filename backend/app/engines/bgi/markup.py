"""BGI inline markup: the `<R …>` ruby tags, the `FF 01` cue and the bare `<` that end a line.

Measured on the two real games (Triple Pairing, Happy Weekend):

- `FF 01` appears inside messages 482 times and **is destroyed by a write**: `0xFF` decodes to `U+F8F3`, and
  VNTextPatch's tunnel encoder refuses any byte `>= 0xF0` and re-encodes it as `?`. 261 messages in Triple Pairing
  therefore cannot build at all. It is a game cue, so it is carried through untouched rather than encoded.
- `<R reading>base</R>` is ruby. Ordinary furigana should not survive into English (the reading is only how to say the
  kanji), but some readings carry the joke or a name — 「女王様」read `クイーンビー`, the bar `Le colore`, a character's
  name. So the reading is handed over the way Kirikiri already hands one over, as `base《reading》`, and the prompt's
  existing "Text in 《》 is a ruby reading hint; never output it" line applies. The model can tell a pun from furigana
  because it can read the sentence; a regex cannot.
- 677 messages end with a bare `<`, the opening of a ruby tag whose remainder is not in this string. Left alone it
  reaches the translator as text and is translated away or mangled.

Masking happens on import and unmasking on export. The pipeline reads a BGI source with the Kirikiri parser, so the cue
is stored as the tag `[Tn]`: that parser masks it into its own kept `[[Tn]]` placeholder, QC checks the translation
keeps it, and unmask writes `[Tn]` back. A stored `[[Tn]]` would not do: the parser reads `[[` as an escaped bracket,
so the model saw `[Tn]]` as text and the export shipped it.
"""

import re

# `FF 01` as it appears once the two bytes are decoded as cp932. Carried verbatim; never encoded again.
CUE = "\uf8f3\x01"
# ONE NIGHT AFTER writes the player's chosen family and given name where these strings stand, in the text and the
# name box alike, so they go back to the game unchanged.
PLAYER_NAMES = ("主人公（姓）", "主人公（名）")
# Everything carried through as a `[Tn]` placeholder, in reading order.
KEPT = re.compile("|".join(re.escape(t) for t in (CUE, *PLAYER_NAMES)))
RUBY = re.compile(r"<R\s*(?P<reading>[^>]*)>(?P<base>.*?)</R>", re.S)
# A `<` that opens no complete tag on this line: markup whose body is not in this string.
STRAY_OPEN = re.compile(r"<(?![^<>]*>)")


def to_plain(message: str) -> tuple[str, tuple[str, ...]]:
    """The message as the pipeline should see it, and the tokens that must come back on export.

    The cue and a player-name placeholder become the tag `[Tn]` (see the module note for why not `[[Tn]]`). A ruby span
    becomes `base《reading》` with no placeholder: the reading is a hint the translator is told to drop. A stray `<` is
    dropped, since it is markup with no body.
    """
    tokens: list[str] = []

    def placeholder(m: re.Match[str]) -> str:
        tokens.append(m.group(0))
        return f"[T{len(tokens) - 1}]"

    text = KEPT.sub(placeholder, message)

    text = RUBY.sub(lambda m: f"{m['base']}《{m['reading'].strip()}》" if m["reading"].strip() else m["base"], text)
    return STRAY_OPEN.sub("", text), tuple(tokens)


def from_plain(view: str, tokens: tuple[str, ...]) -> str:
    """The reverse: `[Tn]` back to the cue. A `《reading》` left in the text is dropped, because the engine would
    draw it as furigana over English."""

    def placeholder(m: re.Match[str]) -> str:
        n = int(m.group(1))
        return tokens[n] if n < len(tokens) else m.group(0)

    return re.sub(r"《[^》]*》", "", re.sub(r"\[T(\d+)\]", placeholder, view))
