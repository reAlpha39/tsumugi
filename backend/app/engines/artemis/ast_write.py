"""Writes translations into an `.ast` script: only the pieces of translated lines change, every other byte stays."""

from collections.abc import Iterator, Mapping

from app.engines.artemis.ast_script import Node, Place, Script, is_break, pieces
from app.engines.artemis.ast_text import Row, Tag, Wanted

_BREAK = '{"rt2"}'

_Edit = tuple[int, int, str]  # start and end in Script.text, and what goes there


def font_tags(script: Script, index: int) -> tuple[str, ...]:
    """The source text of each `exfont` command of entry `index`, which `[Tn]` counts."""
    place = script.places[index]
    if place.kind != "message":
        return ()
    return tuple(
        script.text[piece.start : piece.end]
        for piece in pieces(place.node)
        if piece.kind == "table" and piece.value[0].value.value == "exfont"
    )


def write(script: Script, wanted: Mapping[int, Wanted]) -> bytes:
    newline = "\r\n" if "\r\n" in script.text else "\n"
    edits = sorted(
        edit for index, want in wanted.items() for edit in _edits(script.text, script.places[index], want, newline)
    )
    parts: list[str] = []
    at = 0
    for start, end, new in edits:
        parts += [script.text[at:start], new]
        at = end
    return "".join([*parts, script.text[at:]]).encode("utf-8")


def _edits(text: str, place: Place, want: Wanted, newline: str) -> Iterator[_Edit]:
    if place.kind == "choice":
        ((choice,),) = want.rows
        yield place.node.start, place.node.end, _quote(choice)
        return
    if want.second_name is not None:
        yield _second_name(place.names, want.second_name)
    yield _message(text, place.node, want.rows, newline)


def _second_name(names: Node, second: str) -> _Edit:
    first, *rest = (item.value for item in names.value)
    if rest:
        return rest[0].start, rest[0].end, _quote(second)
    return first.end, first.end, "," + _quote(second)


def _message(text: str, message: Node, rows: tuple[Row, ...], newline: str) -> _Edit:
    """From the first piece to the closing `}`."""
    old = pieces(message)
    new: list[str] = []
    for at, row in enumerate(rows):
        if at:
            new.append(_BREAK)
        new += [part.source if isinstance(part, Tag) else _quote(part) for part in row]
    if old and is_break(old[-1]):
        new.append(_BREAK)
    body = "".join(f"{piece},{newline}" for piece in new)
    close = message.end - 1
    if old:
        return old[0].start, close, body
    # no piece to replace: the last key may have no separator behind it
    unseparated = message.value and not text[message.value[-1].value.end : close].strip()
    return close, close, "," + body if unseparated else body


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
