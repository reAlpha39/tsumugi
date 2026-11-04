"""Reading a generated Artemis `scenario/*.lua` into message entries.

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


class _Refused(Exception):
    """A byte outside the measured grammar. Carries what was expected, for a probe's eyes only."""


class _Reader:
    def __init__(self, text: str) -> None:
        self.text = text
        self.at = 0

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
        name: str | None = None
        choices: list[str] = []
        while True:
            self._skip()
            if self._close():
                break
            key = self._key()
            if key == "text":
                if message is not None:
                    raise _Refused("two text keys in one block")
                message = self._text()
            elif key == "tag":
                found, chosen = self._tags()
                name = found if name is None else name  # a character-select block names two; the first shows
                choices.extend(chosen)
            elif key == "prev":
                self._skip_table()
            else:
                raise _Refused(f"unknown block key {key!r}")
            self._comma()
        if message is None:
            return [{"message": choice} for choice in choices]
        own = {"name": name, "message": message} if name is not None else {"message": message}
        return [own] + [{"message": choice} for choice in choices]

    def _tags(self) -> tuple[str | None, list[str]]:
        """The speaker a block's `["tag"]` table names, and the choice texts it holds in order."""
        self._literal("{")
        name: str | None = None
        choices: list[str] = []
        while True:
            self._skip()
            if self._close():
                return name, choices
            self._index()  # the tag's own position in the block's tag table; the order is all that matters
            self._equals()
            self._literal("{")
            tag, slots = self._tag_table()
            if tag == "name":
                if name is None:
                    name = self._speaker(slots)
            elif tag in CHOICE_TAGS:
                if "text" not in slots:
                    raise _Refused(f"a {tag} tag with no text")
                choices.append(slots["text"])
            self._comma()

    def _tag_table(self) -> tuple[str, dict[str, str]]:
        """One tag's own table, already open: `[1] = "<tag>"` then `["<slot>"] = <string>` pairs.

        The tag's name and its string slots are returned; nothing else in the grammar reads a slot.
        """
        if self._index() != 1:
            raise _Refused("a tag with no name in slot 1")
        self._equals()
        tag = self._string()
        self._comma()
        slots: dict[str, str] = {}
        while True:
            self._skip()
            if self._close():
                return tag, slots
            slot = self._key()
            slots[slot] = self._string()
            self._comma()

    def _speaker(self, slots: dict[str, str]) -> str:
        """A name tag's `["0"]`: the speaker key the game's name box looks up, and the tag `speaker_raw` holds."""
        if "0" not in slots:
            raise _Refused("a name tag with no speaker in slot 0")
        return slots["0"]

    def _text(self) -> str:
        """A block's own message: `{[[…]]}`, and nothing else."""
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
        return self._long() if self._at("[[") else self._quoted()

    def _long(self) -> str:
        """`[[…]]`, whose body never holds a line break in this grammar."""
        self._literal("[[")
        end = self.text.find("]]", self.at)
        if end < 0:
            raise _Refused("unclosed [[")
        body = self.text[self.at : end]
        if "\n" in body or "\r" in body:
            raise _Refused("a line break inside [[…]]")
        self.at = end + 2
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
