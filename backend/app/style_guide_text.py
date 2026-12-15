"""Pure text helpers for the style guide: sections, History labels, Project rules."""

import re
from collections.abc import Sequence

PROJECT_RULES = "Project rules"
_NAME_MAX = 40
_SEPARATOR = r"\n\s*\n"


def normalized(text: str) -> str:
    """The text with trailing spaces dropped from every line and from the whole."""
    return "\n".join(line.rstrip() for line in text.split("\n")).rstrip()


def blocks(text: str) -> list[str]:
    """The text's blocks: runs of lines split at blank lines, stripped, none empty."""
    parts = (part.strip() for part in re.split(_SEPARATOR, text))
    return [part for part in parts if part]


def block_name(block: str) -> str | None:
    """The block's first line cut at its first colon; None for a rule or a long line."""
    lines = block.strip().split("\n")
    first = lines[0].strip()
    if first.startswith("- "):
        return None
    name = first.split(":", 1)[0].strip()
    if not name or len(name) > _NAME_MAX:
        return None
    return name


def change_label(before: str, after: str) -> str:
    """A short History label for the change from one guide to the next."""
    old, new = blocks(before), blocks(after)
    changed = [block for block in new if block not in old]
    removed = [block for block in old if block not in new]
    if not changed:
        if not removed:
            return "Reordered sections"
        name = block_name(removed[0]) if len(removed) == 1 else None
        return f"Removed {name}" if name else "Edited the guide"
    if len(changed) > 2:
        return f"Edited {len(changed)} sections"
    names = [block_name(block) for block in changed]
    if any(name is None for name in names):
        return "Edited the guide"
    return "Edited " + " and ".join(str(name) for name in names)


def line_changes(before: str, after: str) -> tuple[list[str], list[str]]:
    """Non-blank lines only in `before` (removed) and only in `after` (added), in text order."""
    old = [line for line in before.splitlines() if line.strip()]
    new = [line for line in after.splitlines() if line.strip()]
    return [line for line in old if line not in new], [line for line in new if line not in old]


def with_project_rules(guide: str, rules: Sequence[str]) -> str:
    """The guide with `rules` added to its Project rules block (made at the end if absent).

    A rule the guide already holds as a line is not added again.
    """
    text = guide.rstrip()
    held = {line.strip() for line in text.splitlines()}
    fresh = [rule for rule in rules if rule.strip() not in held]
    if not fresh:
        return text
    added = "\n".join(fresh)
    parts = re.split(f"({_SEPARATOR})", text)
    for index in range(0, len(parts), 2):
        lines = parts[index].strip().split("\n")
        if lines[0].strip() == PROJECT_RULES:
            return "".join(parts[:index] + [parts[index].rstrip() + "\n" + added] + parts[index + 1 :])
    block = f"{PROJECT_RULES}\n{added}"
    return f"{text}\n\n{block}" if text else block


CONTEXT_OPENING = "This is the English localization of a fictional Japanese visual novel."
_CONTEXT_LINE = re.compile(r"^Context:[ ]*", re.MULTILINE)
_TRANSLATE_SENTENCE = "Translate every line"


def context_span(guide: str) -> tuple[int, int] | None:
    """Offsets of the text after `Context:` on the guide's first Context line, up to `Translate every line` or the line end.

    When nothing follows `Context:` on its line, the span is the lines under it up to the next blank line (a premise
    written on its own line), so it is replaced and not left beside the new one.
    """
    found = _CONTEXT_LINE.search(guide)
    if not found:
        return None
    start = found.end()
    newline = guide.find("\n", start)
    end = len(guide) if newline < 0 else newline
    if newline >= 0 and not guide[start:newline].strip():
        blank = re.compile(_SEPARATOR).search(guide, newline)
        if blank is None or blank.start() > newline:  # a line under it before any blank line
            start, end = newline + 1, len(guide) if blank is None else blank.start()
    sentence = guide.find(_TRANSLATE_SENTENCE, start, end)
    if sentence >= 0:
        end = max(start, len(guide[:sentence].rstrip(" ")))
    return start, end


def with_context(guide: str, text: str) -> str:
    """The guide with its Context text replaced by the fixed opening plus `text` (put first when there is none).
    Exactly one space follows `Context:`."""
    span = context_span(guide)
    sentence = f"{CONTEXT_OPENING} {text}"
    if span is None:
        return f"Context: {sentence}\n\n{guide}"
    start, end = span
    rest = guide[end:]
    if rest.lstrip(" ").startswith(_TRANSLATE_SENTENCE):
        rest = " " + rest.lstrip(" ")
    return guide[:start].rstrip() + " " + sentence + rest
