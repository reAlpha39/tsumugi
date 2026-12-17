"""CJK and typographic punctuation detection and ASCII normalisation."""

import re

from app.wrap import map_visible, visible_text

_TYPOGRAPHIC = set("…—–‘’“”")

_FIX_MAP: dict[str, str] = {
    "\u3000": " ",
    "［": "[[",  # stored translations escape `[` as `[[`; a bare `[` would read as a tag
    "「": '"',
    "」": '"',
    "『": '"',
    "』": '"',
    "、": ",",
    "。": ".",
    "…": "...",
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "—": "-",
    "–": "-",
}


def _is_check_char(ch: str) -> bool:
    code = ord(ch)
    return 0x3000 <= code <= 0x303F or 0xFF01 <= code <= 0xFF5E or ch in _TYPOGRAPHIC


def punctuation_chars(text: str) -> list[str]:
    """Distinct characters of visible_text(text) in the check set, in order of first appearance."""
    seen: set[str] = set()
    result: list[str] = []
    for ch in visible_text(text):
        if _is_check_char(ch) and ch not in seen:
            seen.add(ch)
            result.append(ch)
    return result


def to_ascii(text: str) -> tuple[str, list[str]]:
    """Replace mapped punctuation characters outside markup atoms with ASCII equivalents.

    Returns the transformed text and a list of "<old> to <new>" strings for each distinct
    character mapped, in order of first appearance.
    """
    changes: dict[str, str] = {}

    def replace_stretch(s: str) -> str:
        parts: list[str] = []
        for ch in s:
            if ch in _FIX_MAP:
                rep = _FIX_MAP[ch]
                if ch not in changes:
                    changes[ch] = rep
                parts.append(rep)
            elif 0xFF01 <= ord(ch) <= 0xFF5E:
                rep = chr(ord(ch) - 0xFEE0)
                if ch not in changes:
                    changes[ch] = rep
                parts.append(rep)
            else:
                parts.append(ch)
        return "".join(parts)

    replaced = map_visible(text, replace_stretch)
    return replaced, [f"{old} to {new}" for old, new in changes.items()]


_SPEECH_OPEN, _SPEECH_CLOSE = "「『", "」』"
_BRACKETS = "「」『』（）()"  # any of these in the Japanese means it is not plain narration
_TAG = r"\[(?!\[)[^\]\r\n]*\]"  # an engine code; `[[` is an escaped bracket, which is text
_EDGES = re.compile(rf"^((?:{_TAG})*)(.*?)((?:{_TAG})*)$", re.S)


def with_dialogue_quotes(source_raw: str, text: str, speaker: str | None = None) -> str:
    """Make the English's quote marks follow the Japanese. When the Japanese is one line wrapped in 「」 or 『』, a
    translation that lost its opening or closing `"` (or both) gets it back, inside any engine codes at its edges.
    When a line with no speaker has no brackets at all in its Japanese (plain narration), one pair of straight quotes that wraps the whole
    English line is taken off. A speech that runs on into the next line, an inner thought in parentheses, narration
    that quotes someone inline, and English with typographic quotes or several quoted parts are left as they are.
    A speech whose only quotes are inside it (a name it quotes) is wrapped, its inner quotes made single. A `\\"` a
    model left from escaping its JSON is a plain `"` on every line."""
    text = text.replace('\\"', '"')
    visible = visible_text(source_raw)
    source = visible.strip(" 　\t")
    if not text.strip():
        return text
    is_speech = source[:1] in _SPEECH_OPEN and source[-1:] in _SPEECH_CLOSE
    is_narration = not (speaker or "").strip() and not any(ch in visible for ch in _BRACKETS)
    if not (is_speech or is_narration):
        return text
    lead, core, trail = _EDGES.match(text).groups()
    if not core.strip() or "“" in core or "”" in core:
        return text
    count = core.count('"')
    if is_narration:
        if count == 2 and core.startswith('"') and core.endswith('"'):
            core = core[1:-1]
        return f"{lead}{core}{trail}"
    if count == 0:
        core = f'"{core}"'
    elif count % 2 == 0 and not (core.startswith('"') and core.endswith('"')):
        core = '"' + core.replace('"', "'") + '"'
    elif count % 2 and core.startswith('"'):
        core = f'{core}"'
    elif count % 2 and core.endswith('"'):
        core = f'"{core}'
    return f"{lead}{core}{trail}"
