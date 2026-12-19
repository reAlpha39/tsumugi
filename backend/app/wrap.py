"""Tag-aware word wrap for export: `[tag ...]` is zero width and `[[` (an escaped `[`) is one."""

from collections.abc import Callable
import re

# `[[` first, so a tag cannot start at an escaped bracket.
_ATOM = r"\[\[|\[[^\]\r\n]*\]"
_MARKUP = re.compile(_ATOM)
_WORD = re.compile(rf"(?:{_ATOM}|[^ ])+")  # spaces inside a tag do not end a word


def visible_text(s: str) -> str:
    return _MARKUP.sub(lambda m: "[" if m.group(0) == "[[" else "", s)


def visible_len(s: str) -> int:
    return len(visible_text(s))


def map_visible(s: str, fn: Callable[[str], str]) -> str:
    """Applies `fn` to each stretch between markup atoms, atoms untouched."""
    parts: list[str] = []
    last = 0
    for m in _MARKUP.finditer(s):
        if m.start() > last:
            parts.append(fn(s[last : m.start()]))
        parts.append(m.group(0))
        last = m.end()
    if last < len(s):
        parts.append(fn(s[last:]))
    return "".join(parts)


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


def box_for(chars_per_line: int, lines_per_box: int, default: int | None, size: int | None) -> tuple[int, int]:
    """The (width, rows) a message drawn at `size` fits, given the project box measured at `default`.

    A larger font holds proportionally fewer characters and rows; no size, no default or a size at or below the
    default leaves the project box alone.
    """
    if default is None or size is None or size <= default:
        return chars_per_line, lines_per_box
    return max(1, chars_per_line * default // size), max(1, lines_per_box * default // size)
