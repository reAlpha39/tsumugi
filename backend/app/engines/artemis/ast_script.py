"""Artemis `.ast` scripts: a Lua table constructor per top-level name, read without Lua.

One walk gives both the entries and the places their text is stored, so the two cannot drift apart. Anything the
reader does not know makes the script unreadable, named with its line, rather than guessed at.
"""

import re
from dataclasses import dataclass

_SPACE = re.compile(r"[ \t\r\n]*")
# a quoted string up to, not including, its closing quote: only `\"` and `\\` are escapes
_QUOTED = re.compile(r'"[^"\\\r\n]*(?:\\["\\][^"\\\r\n]*)*')
_ESCAPE = re.compile(r'\\(["\\])')
_LONG_OPEN = re.compile(r"\[(=*)\[(?:\r\n|\n\r|\n|\r)?")
# every form Lua 5.1 writes, and not run into a name or another dot
_NUMBER = re.compile(r"-?(?:0[xX][0-9a-fA-F]+|(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?![\w.])", re.ASCII)
_INTEGER = re.compile(r"-?\d+", re.ASCII)
_NAME = re.compile(r"[A-Za-z_]\w*", re.ASCII)
_WORDS = ("true", "false", "nil")
_TOO_DEEP = "line 1: nested too deeply"


class AstError(ValueError):
    """A script this reader refuses; the text starts with the line."""


@dataclass(frozen=True)
class Node:
    kind: str  # "string" | "number" | "word" | "table"
    value: "str | tuple[Item, ...]"
    start: int  # offsets into Script.text, end exclusive
    end: int


@dataclass(frozen=True)
class Item:
    key: str | int
    keyed: bool
    value: Node


@dataclass(frozen=True)
class Place:
    kind: str  # "choice" | "message"
    node: Node
    names: Node | None


@dataclass(frozen=True)
class Script:
    text: str
    items: tuple[Item, ...]
    places: tuple[Place, ...]
    older_layout: bool
    unread: int  # `text` and `select` parts that gave no place

    def entries(self) -> list[dict]:
        return [_entry(place) for place in self.places]


def parse(data: bytes) -> Script:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise AstError("line 1: not UTF-8") from None
    if text.startswith("\ufeff"):
        raise AstError("line 1: a byte-order mark")
    try:
        items = _assignments(text)
    except RecursionError:
        raise AstError(_TOO_DEEP) from None
    version, ast = _find(items, "astver"), _find(items, "ast")
    if version is not None and (version.kind != "number" or version.value not in ("2", "2.0")):
        raise _error(text, version.start, "astver is not 2.0")
    if ast is None or ast.kind != "table":
        raise _error(text, ast.start if ast else 0, "`ast` must be a table")
    older = version is None
    places, unread = ((), 0) if older else _places(text, ast)
    return Script(text, items, places, older, unread)


def parse_table(text: str) -> Node:
    """One table constructor and nothing else."""
    start = _skip(text, 0)
    if not text.startswith("{", start):
        raise _error(text, start, "expected a table")
    try:
        node = _table(text, start)
    except RecursionError:
        raise AstError(_TOO_DEEP) from None
    end = _skip(text, node.end)
    if end < len(text):
        raise _error(text, end, "unexpected text after the table")
    return node


def is_break(node: Node) -> bool:
    """Exactly `{"rt2"}`."""
    if node.kind != "table" or len(node.value) != 1:
        return False
    item = node.value[0]
    return not item.keyed and item.value.kind == "string" and item.value.value == "rt2"


def pieces(message: Node) -> tuple[Node, ...]:
    return tuple(item.value for item in message.value if not item.keyed)


# the scanner


def _error(text: str, pos: int, reason: str) -> AstError:
    line = text.count("\n", 0, pos) + 1
    return AstError(f"line {line}: {reason}")


def _skip(text: str, pos: int) -> int:
    end = _SPACE.match(text, pos).end()
    if text.startswith("--", end):
        raise _error(text, end, "a comment")
    return end


def _unexpected(text: str, pos: int) -> AstError:
    found = repr(text[pos]) if pos < len(text) else "end of file"
    return _error(text, pos, f"unexpected {found}")


def _expect(text: str, pos: int, char: str) -> int:
    """The position after `char` and the space behind it."""
    if not text.startswith(char, pos):
        raise _unexpected(text, pos)
    return _skip(text, pos + 1)


def _assignments(text: str) -> tuple[Item, ...]:
    items: dict[str, Item] = {}
    pos = _skip(text, 0)
    while pos < len(text):
        name = _NAME.match(text, pos)
        if not name:
            raise _error(text, pos, "expected an assignment")
        equals = _skip(text, name.end())
        if not text.startswith("=", equals):
            raise _error(text, pos, "expected an assignment")
        if name[0] in items:
            raise _error(text, pos, f"`{name[0]}` written twice")
        value = _value(text, _skip(text, equals + 1))
        items[name[0]] = Item(name[0], True, value)
        pos = _skip(text, value.end)
    return tuple(items.values())


def _value(text: str, pos: int) -> Node:
    if text.startswith("{", pos):
        return _table(text, pos)
    if text.startswith('"', pos):
        return _quoted(text, pos)
    if opening := _LONG_OPEN.match(text, pos):
        close = f"]{opening[1]}]"
        end = text.find(close, opening.end())
        if end < 0:
            raise _error(text, pos, "unclosed string")
        return Node("string", text[opening.end() : end], pos, end + len(close))
    if number := _NUMBER.match(text, pos):
        return Node("number", number[0], pos, number.end())
    word = _NAME.match(text, pos)
    if word and word[0] in _WORDS:
        return Node("word", word[0], pos, word.end())
    raise _unexpected(text, pos)


def _quoted(text: str, pos: int) -> Node:
    body = _QUOTED.match(text, pos)
    end = body.end()
    if not text.startswith('"', end):
        if text.startswith("\\", end):
            raise _error(text, end, "unknown escape")
        raise _error(text, pos, "unclosed string")
    return Node("string", _ESCAPE.sub(r"\1", body[0][1:]), pos, end + 1)


def _table(text: str, start: int) -> Node:
    items: list[Item] = []
    written: set[str | int] = set()
    position = 0
    pos = _skip(text, start + 1)
    while not text.startswith("}", pos):
        if pos >= len(text):
            raise _error(text, start, "unclosed table")
        key, at = _key(text, pos)
        value = _value(text, at)
        if key is None:
            position += 1
            items.append(Item(position, False, value))
        elif key in written:
            raise _error(text, pos, f"key {key!r} written twice")
        else:
            written.add(key)
            items.append(Item(key, True, value))
        pos = _skip(text, value.end)
        if text.startswith((",", ";"), pos):
            pos = _skip(text, pos + 1)
        elif pos < len(text) and not text.startswith("}", pos):
            raise _unexpected(text, pos)
    return Node("table", tuple(items), start, pos + 1)


def _key(text: str, pos: int) -> tuple[str | int | None, int]:
    """The key written at `pos` (None for an item without one) and where the value starts."""
    if text.startswith("[", pos) and not _LONG_OPEN.match(text, pos):
        inner = _skip(text, pos + 1)
        if number := _INTEGER.match(text, inner):
            key, end = int(number[0]), number.end()
        elif text.startswith('"', inner):
            node = _quoted(text, inner)
            key, end = node.value, node.end
        else:
            raise _unexpected(text, inner)
        return key, _expect(text, _expect(text, _skip(text, end), "]"), "=")
    if name := _NAME.match(text, pos):
        equals = _skip(text, name.end())
        if text.startswith("=", equals):
            return name[0], _skip(text, equals + 1)
    return None, pos


# the walk


def _find(items: tuple[Item, ...], key: str) -> Node | None:
    return next((item.value for item in items if item.keyed and item.key == key), None)


def _child(node: Node | None, key: str) -> Node | None:
    return _find(node.value, key) if node is not None and node.kind == "table" else None


def _places(text: str, ast: Node) -> tuple[tuple[Place, ...], int]:
    """The places, and how many `text` and `select` parts gave none."""
    places: list[Place] = []
    unread = 0
    for block in ast.value:
        if not block.keyed or block.value.kind != "table":
            continue
        for part, read in (("select", _choices), ("text", _message)):
            found = read(text, block.value)
            places += found
            unread += not found and _child(block.value, part) is not None
    return tuple(places), unread


def _choices(text: str, block: Node) -> list[Place]:
    items = _language(text, block, "select")
    return [Place("choice", item.value, None) for item in items if not item.keyed and item.value.kind == "string"]


def _message(text: str, block: Node) -> list[Place]:
    spoken = _language(text, block, "text")
    if len(spoken) != 1 or spoken[0].keyed or spoken[0].value.kind != "table":
        return []
    message = spoken[0].value
    _check_message(text, message)
    return [Place("message", message, _child(message, "name"))]


def _language(text: str, block: Node, part: str) -> tuple[Item, ...]:
    """The items of `block.<part>.ja`, or none."""
    table = _child(_child(block, part), "ja")
    if table is None or table.kind != "table":
        return ()
    _no_number_keys(text, table)
    return table.value


def _no_number_keys(text: str, table: Node) -> None:
    for item in table.value:
        if item.keyed and isinstance(item.key, int):
            raise _error(text, item.value.start, "a number as key")


def _check_message(text: str, message: Node) -> None:
    _no_number_keys(text, message)
    after_text = False
    for item in message.value:
        if not item.keyed:
            after_text = True
            _check_piece(text, item.value)
        elif after_text:
            raise _error(text, item.value.start, "a key after the text")
    if names := _child(message, "name"):
        _check_names(text, names)


def _check_piece(text: str, piece: Node) -> None:
    if piece.kind == "string":
        return
    if piece.kind != "table":
        raise _error(text, piece.start, "neither a string nor a command")
    items = piece.value
    if not items or items[0].keyed or items[0].value.kind != "string":
        raise _error(text, piece.start, "a command does not start with its name")
    for item in items[1:]:
        if not (item.keyed and isinstance(item.key, str) and item.value.kind in ("string", "number")):
            raise _error(text, item.value.start, "a command holds more than name=value")


def _check_names(text: str, names: Node) -> None:
    if names.kind != "table":
        raise _error(text, names.start, "`name` is not a table of strings")
    _no_number_keys(text, names)
    for item in names.value:
        if item.keyed or item.value.kind != "string":
            raise _error(text, item.value.start, "`name` is not a table of strings")
        if not item.value.value:
            raise _error(text, item.value.start, "an empty name")


# the entries


def _entry(place: Place) -> dict:
    if place.kind == "choice":
        return {"message": place.node.value}
    names = [item.value.value for item in place.names.value] if place.names else []
    speaker = {"name": names[0]} if len(names) == 1 else {"names": names} if names else {}
    return {**speaker, "message": "".join(map(_piece_text, pieces(place.node))).strip()}


def _piece_text(piece: Node) -> str:
    if piece.kind == "string":
        return piece.value
    if is_break(piece):
        return "\r\n"
    command, *arguments = piece.value
    parts = [command.value.value]
    for item in arguments:
        value = item.value.value
        if item.value.kind == "string":
            value = '"' + value.replace('"', '\\"') + '"'
        parts.append(f"{item.key}={value}")
    return f"[{' '.join(parts)}]"
