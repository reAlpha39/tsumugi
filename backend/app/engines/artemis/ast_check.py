"""Reads a written `.ast` back and compares it with its source, without the writer's list of edits."""

from collections.abc import Mapping

from app.engines.artemis.ast_script import AstError, Item, Node, Place, Script, is_break, parse, parse_table, pieces
from app.engines.artemis.ast_text import Tag, Wanted

_BREAK = ("table", ((1, False, ("string", "rt2")),))

# A node as nested (kind, value) without its offsets; the replacements are keyed by the offset of a source node.
_Shape = tuple[str, object]


def check(source: Script, data: bytes, wanted: Mapping[int, Wanted]) -> None:
    """Raise `AstError` unless `data` is `source` with exactly `wanted` written into it."""
    written = parse(data)
    for index, want in wanted.items():
        _refuse_wanted(index, source.places[index], want)
    try:
        _compare(source, written, wanted)
    except RecursionError:
        raise AstError("nested too deeply to compare") from None


def _compare(source: Script, written: Script, wanted: Mapping[int, Wanted]) -> None:
    expected: dict[int, _Shape] = {}
    for index, want in wanted.items():
        _expect(expected, source.places[index], want)
    for index, (old, new) in enumerate(zip(source.places, written.places)):
        if _shape(old.node, expected) != _shape(new.node, {}):
            raise AstError(f"entry {index + 1}: not written as meant")
    if _items(written.items, {}) != _items(source.items, expected):
        raise AstError("the written script differs from its source outside the translated lines")


def _refuse_wanted(index: int, place: Place, want: Wanted) -> None:
    """What would compare equal and still be wrong on screen."""
    strings = [part for row in want.rows for part in row if isinstance(part, str)]
    if not any(text.strip() for text in strings):
        raise AstError(f"entry {index + 1}: no text to write")
    if want.second_name is not None and (place.names is None or not place.names.value):
        raise AstError(f"entry {index + 1}: a second name without a first one")
    if any(text.startswith("$") for text in [*strings, want.second_name or ""]):
        raise AstError(f"entry {index + 1}: a string starts with $, which the game does not show")


def _expect(expected: dict[int, _Shape], place: Place, want: Wanted) -> None:
    """Add what the nodes of `place` must read as."""
    if place.kind == "choice":
        ((choice,),) = want.rows
        expected[place.node.start] = ("string", choice)
        return
    if want.second_name is not None:
        expected[place.names.start] = _named(place.names, want.second_name)
    keyed = tuple((item.key, True, _shape(item.value, expected)) for item in place.node.value if item.keyed)
    expected[place.node.start] = ("table", keyed + _numbered(_pieces(place.node, want)))


def _named(names: Node, second: str) -> _Shape:
    strings = [_shape(item.value, {}) for item in names.value]
    strings[1:2] = [("string", second)]
    return "table", _numbered(strings)


def _pieces(message: Node, want: Wanted) -> list[_Shape]:
    new: list[_Shape] = []
    for at, row in enumerate(want.rows):
        if at:
            new.append(_BREAK)
        new += [_shape(parse_table(p.source), {}) if isinstance(p, Tag) else ("string", p) for p in row]
    old = pieces(message)
    if old and is_break(old[-1]):
        new.append(_BREAK)
    return new


def _numbered(values: list[_Shape]) -> tuple:
    return tuple((number, False, value) for number, value in enumerate(values, 1))


def _shape(node: Node, replaced: Mapping[int, _Shape]) -> _Shape:
    if node.start in replaced:
        return replaced[node.start]
    return node.kind, _items(node.value, replaced) if node.kind == "table" else node.value


def _items(items: tuple[Item, ...], replaced: Mapping[int, _Shape]) -> tuple:
    return tuple((item.key, item.keyed, _shape(item.value, replaced)) for item in items)
