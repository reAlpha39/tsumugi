"""CJK and typographic punctuation detection and ASCII normalisation."""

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
