"""Tag-aware word wrap for export: `[tag ...]` is zero width and `[[` (an escaped `[`) is one."""

import re

# `[[` first, so a tag cannot start at an escaped bracket.
_ATOM = r"\[\[|\[[^\]\r\n]*\]"
_MARKUP = re.compile(_ATOM)
_WORD = re.compile(rf"(?:{_ATOM}|[^ ])+")  # spaces inside a tag do not end a word


def visible_len(s: str) -> int:
    return len(_MARKUP.sub(lambda m: "[" if m.group(0) == "[[" else "", s))


def wrap_lines(text: str, width: int) -> list[str]:
    """Greedy wrap on spaces. An over-wide word sits alone on its line, unsplit."""
    lines: list[str] = []
    line = ""
    for word in _WORD.findall(text):
        used, w = visible_len(line), visible_len(word)
        # A zero-width word (a lone tag) never forces a break, and nothing breaks before visible text starts.
        if used and w and used + 1 + w > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    if line:
        lines.append(line)
    return lines


def wrap_for_export(text: str, width: int) -> str:
    return "[r]".join(wrap_lines(text, width))
