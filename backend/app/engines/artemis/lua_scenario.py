"""Reading and writing a generated Artemis `scenario/*.lua`.

The older Artemis build (`リアルエロゲシチュエーション！ H×3`) keeps its story in Lua tables instead of `.ast`:

    scenario["01_k_01"] = {
    [1] = \t{
    \t\t["text"] = {[[…]]},  
    \t\t["tag"] = {[1] = {[1] = "終端", ["0"] = [[normal]]}, [2] = {[1] = "name", ["0"] = [[彩愛]], ["1"] = [[fem_aya_0001]]}, },  
    \t\t["prev"] = {["endedge"] = {[1] = "1", [2] = [[終端]]}, },  
    \t\t},
    }

Measured over the game's 303 scripts (32,084 messages, 72 choices): UTF-8, CRLF, no BOM; every block's own message is
one `[[…]]` string under `["text"]`; a name tag sits in the same block as its text (0 exceptions); no message holds a
newline or `]]`; `[=[` levelled brackets are never used. The files are generated, so the grammar is narrow and a
scanner for exactly this shape is smaller and safer than a general Lua parser (and a new dependency).

Anything outside that grammar returns `None`, so the caller reports the script unreadable rather than importing half
of it: an unknown block key, a `["text"]` that is not one `{[[…]]}` table, a name tag with no speaker slot, a choice
tag with no text, a line break inside a string. A string that is not `[[…]]` or `"…"` — a levelled bracket among
them — is refused too. `["prev"]` is skipped whole, never read.

A choice is a tag of its own (`sel_text`, `charsel_text`) inside the block's `["tag"]` table, not a block, so its text
becomes an entry of its own after the block's message, in tag order.

`write_script` walks that same scanner, so the byte span it splices each message into is the span `read_entries` read the
message from and the two cannot drift apart. Decoding and re-encoding UTF-8 is exact for the bytes this grammar admits,
so every byte outside a message string survives unchanged.
"""

WHITESPACE = " \t\r\n"
CHOICE_TAGS = ("sel_text", "charsel_text")


def is_scenario(rel: str, data: bytes | None = None) -> bool:
    """Whether a GARbro entry is a scenario script: `scenario/…/*.lua`, and a `scenario["…"]` table when read.

    The extraction filters an archive's listing by name, before any bytes are at hand, so the name alone is enough
    there. The game's own `scenario/label.lua` is a label index in that same folder, so a caller that does hold the
    bytes passes them and gets a `False` for it instead of a script reported unreadable. Whether the file is
    *fully* understood is still `read_entries`' answer, and its `None` is what the extraction reports.
    """
    parts = rel.replace("\\", "/").lower().split("/")
    if not (len(parts) > 1 and parts[0] == "scenario" and parts[-1].endswith(".lua")):
        return False
    return data is None or b'scenario["' in data


def read_entries(data: bytes) -> list[dict] | None:
    """Every block of every `scenario["<name>"] = { … }` table, in file order.

    A block gives `{"name": <speaker>, "message": <text>}` (`{"message": …}` for narration), then one
    `{"message": …}` per choice tag in that block. `[]` when the tables are understood and hold no blocks (four of
    the game's scripts are like that); `None` for a file this reader does not fully understand.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    try:
        return _Reader(text).entries()
    except _Refused:
        return None


def write_script(data: bytes, messages: list[str]) -> bytes:
    """`data` with the i-th entry's message replaced by `messages[i]`, everything else byte-identical.

    Raises `ValueError` when `messages` does not line up with the file's entries, when the file is not one this module
    fully understands, and for a message that cannot sit inside `[[…]]` (it holds `]]`, ends in `]`, or holds a line
    break), naming the entry: a script is written whole or not at all.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"not a UTF-8 script: {exc}") from exc
    reader = _Reader(text)
    try:
        entries = reader.entries()
    except _Refused as exc:
        raise ValueError(f"not a scenario this writer understands: {exc}") from exc
    if len(messages) != len(entries) or len(reader.spans) != len(entries):
        raise ValueError(f"{len(entries)} messages expected, {len(messages)} given")
    for number, message in enumerate(messages, 1):
        if "]]" in message or message.endswith("]") or "\n" in message or "\r" in message:
            raise ValueError(f"entry {number}: {message!r} cannot sit inside [[…]]")
    # the spans are in entry order, not file order: a block's `["tag"]` can precede its `["text"]`, so splice by
    # offset, latest first, and no earlier span shifts
    for number, (start, end) in sorted(enumerate(reader.spans), key=lambda span: span[1][0], reverse=True):
        text = text[:start] + messages[number] + text[end:]
    return text.encode("utf-8")


class _Refused(Exception):
    """A byte outside the measured grammar. Carries what was expected, for a probe's eyes only."""


class _Reader:
    def __init__(self, text: str) -> None:
        self.text = text
        self.at = 0
        # the body span of every message, in entry order, as `write_script` splices them
        self.spans: list[tuple[int, int]] = []
        self.span: tuple[int, int] | None = None  # set by `_long`, cleared by `_string`

    def entries(self) -> list[dict]:
        """Every scenario table in the file, refusing a file that holds none."""
        entries: list[dict] = []
        tables = 0
        while True:
            self._skip()
            if self.at >= len(self.text):
                break
            self._literal("scenario[")
            self._string()
            self._skip()
            self._literal("]")
            self._equals()
            self._literal("{")
            entries.extend(self._blocks())
            tables += 1
        if not tables:
            raise _Refused("no scenario table")
        return entries

    def _blocks(self) -> list[dict]:
        """The numbered blocks of one scenario table, up to its closing brace."""
        entries: list[dict] = []
        while True:
            self._skip()
            if self._close():
                return entries
            entries.extend(self._block())
            self._comma()

    def _block(self) -> list[dict]:
        self._index()
        self._equals()
        self._literal("{")
        message: str | None = None
        own_span: tuple[int, int] | None = None
        name: str | None = None
        choices: list[str] = []
        choice_spans: list[tuple[int, int]] = []
        while True:
            self._skip()
            if self._close():
                break
            key = self._key()
            if key == "text":
                if message is not None:
                    raise _Refused("two text keys in one block")
                message = self._text()
                own_span = self.span
            elif key == "tag":
                found, chosen, chosen_spans = self._tags()
                name = found if name is None else name  # a character-select block names two; the first shows
                choices.extend(chosen)
                choice_spans.extend(chosen_spans)
            elif key == "prev":
                self._skip_table()
            else:
                raise _Refused(f"unknown block key {key!r}")
            self._comma()
        if message is None:
            self.spans.extend(choice_spans)
            return [{"message": choice} for choice in choices]
        own = {"name": name, "message": message} if name is not None else {"message": message}
        self.spans.append(own_span)  # the block's own message comes before its choices, as its entry does
        self.spans.extend(choice_spans)
        return [own] + [{"message": choice} for choice in choices]

    def _tags(self) -> tuple[str | None, list[str], list[tuple[int, int]]]:
        """The speaker a block's `["tag"]` table names, and the choice texts it holds in order, with their spans."""
        self._literal("{")
        name: str | None = None
        choices: list[str] = []
        choice_spans: list[tuple[int, int]] = []
        while True:
            self._skip()
            if self._close():
                return name, choices, choice_spans
            self._index()  # the tag's own position in the block's tag table; the order is all that matters
            self._equals()
            self._literal("{")
            tag, slots, spans = self._tag_table()
            if tag == "name":
                if name is None:
                    name = self._speaker(slots)
            elif tag in CHOICE_TAGS:
                if "text" not in slots:
                    raise _Refused(f"a {tag} tag with no text")
                if "text" not in spans:
                    raise _Refused(f"a {tag} tag whose text is not a [[…]] string")
                choices.append(slots["text"])
                choice_spans.append(spans["text"])
            self._comma()

    def _tag_table(self) -> tuple[str, dict[str, str], dict[str, tuple[int, int]]]:
        """One tag's own table, already open: `[1] = "<tag>"` then `["<slot>"] = <string>` pairs.

        The tag's name, its string slots and the body span of every slot written as `[[…]]` are returned; nothing else
        in the grammar reads a slot.
        """
        if self._index() != 1:
            raise _Refused("a tag with no name in slot 1")
        self._equals()
        tag = self._string()
        self._comma()
        slots: dict[str, str] = {}
        spans: dict[str, tuple[int, int]] = {}
        while True:
            self._skip()
            if self._close():
                return tag, slots, spans
            slot = self._key()
            slots[slot] = self._string()
            if self.span is not None:
                spans[slot] = self.span
            self._comma()

    def _speaker(self, slots: dict[str, str]) -> str:
        """A name tag's `["0"]`: the speaker key the game's name box looks up, and the tag `speaker_raw` holds."""
        if "0" not in slots:
            raise _Refused("a name tag with no speaker in slot 0")
        return slots["0"]

    def _text(self) -> str:
        """A block's own message: `{[[…]]}`, and nothing else. Its body span is left in `self.span`."""
        self._literal("{")
        self._skip()
        message = self._long()
        self._skip()
        self._literal("}")
        return message

    def _skip_table(self) -> None:
        """`["prev"]` is not read at all: skip its balanced table, strings and all.

        Only `[[…]]` and `"…"` are recognised as strings here, so a `prev` holding a Lua comment or a single-quoted
        string would refuse the whole file; every measured `prev` is numbers and long brackets.
        """
        self._literal("{")
        depth = 1
        while depth:
            if self.at >= len(self.text):
                raise _Refused("unclosed table")
            if self._at("[["):
                self._long()
            elif self.text[self.at] == '"':
                self._string()
            elif self.text[self.at] == "{":
                depth += 1
                self.at += 1
            elif self.text[self.at] == "}":
                depth -= 1
                self.at += 1
            else:
                self.at += 1

    def _key(self) -> str:
        """`["<key>"]` and the `=` after it, leaving the reader on the value."""
        self._literal('["')
        start = self.at
        while self.at < len(self.text) and self.text[self.at] not in '"]':
            self.at += 1
        key = self.text[start : self.at]
        self._literal('"]')
        self._equals()
        return key

    def _index(self) -> int:
        """`[<n>]`, the numbered key a block and a tag's own name sit under."""
        self._literal("[")
        start = self.at
        while self.at < len(self.text) and self.text[self.at].isdigit():
            self.at += 1
        if self.at == start:
            raise _Refused("a key that is not a number")
        number = int(self.text[start : self.at])
        self._skip()
        self._literal("]")
        return number

    def _string(self) -> str:
        """Either form of string: `[[…]]` or `"…"` with backslash escapes."""
        self.span = None
        return self._long() if self._at("[[") else self._quoted()

    def _long(self) -> str:
        """`[[…]]`, whose body never holds a line break in this grammar. Leaves the body's span in `self.span`."""
        self._literal("[[")
        start = self.at
        end = self.text.find("]]", self.at)
        if end < 0:
            raise _Refused("unclosed [[")
        body = self.text[start:end]
        if "\n" in body or "\r" in body:
            raise _Refused("a line break inside [[…]]")
        self.at = end + 2
        self.span = (start, end)
        return body

    def _quoted(self) -> str:
        """`"…"`, backslash escapes skipped, body returned as written (no escape is decoded: nothing read needs it)."""
        self._literal('"')
        start = self.at
        while True:
            if self.at >= len(self.text):
                raise _Refused("unclosed quoted string")
            char = self.text[self.at]
            if char == "\\":
                self.at += 2
                continue
            if char == '"':
                break
            self.at += 1
        body = self.text[start : self.at]
        self.at += 1
        return body

    def _equals(self) -> None:
        self._skip()
        self._literal("=")
        self._skip()

    def _comma(self) -> None:
        self._skip()
        if self._at(","):
            self.at += 1

    def _close(self) -> bool:
        """Whether the next byte closes the open table; takes it when it does."""
        if not self._at("}"):
            return False
        self.at += 1
        return True

    def _literal(self, literal: str) -> None:
        if not self.text.startswith(literal, self.at):
            raise _Refused(f"expected {literal!r} at {self.at}")
        self.at += len(literal)

    def _at(self, literal: str) -> bool:
        return self.text.startswith(literal, self.at)

    def _skip(self) -> None:
        while self.at < len(self.text) and self.text[self.at] in WHITESPACE:
            self.at += 1
