"""Siglus `.ss` SceneScript: which lines are messages, who speaks them and what the player reads.

A `.ss` file is a text scene script in cp932. Two statement shapes carry a line of dialogue: a project macro,
`@T("...")` or `@T_GF("...", ...)`, whose first argument is the text; and a bare string statement, which Siglus's
compiler accepts only for two-byte characters. The optional `KOE(digits,digits)` before either is the voice cue (one
number, or spaces around either, are read too). A third shape is a choice menu, `selbtn(option, option, ...)`, assigned (`@選択肢 = selbtn(`) or bare, on one line or
over several until its closing `)` (the closing line can carry a trailing command, `)@選択肢終了`): each option is one
`choice` message with no speaker, read by the same markup as a native statement. The whole call is consumed before
native reading, so an option line (the last one has no comma) never becomes a native message. An argument that is not
text is skipped only as the call's first argument (a mode number) or right after an option (its condition); any other
is an error, because a silently dropped option would lose a choice of the game.

The parser is narrow on purpose. A bare statement counts as text only after its markup is read and no unquoted ASCII
is left but spaces, so a code, label or comment line can never be mistaken for dialogue; anything else is skipped, and
a later stage reports what it could not claim. The markup (`read_native_markup`) is: `nl` and `NLI`, in any case, are
line breaks; `ruby("<reading>")<base>ruby` (spaces allowed around each part) reads as its base, the reading dropped; a
`"..."` literal reads as its content, ASCII and spaces included, and a break word inside one is plain text, but a
statement of literals alone with no closing `R` is the argument line of a multi-line call, not a message; an inline
`@name(args)` command is removed; a half-width space outside a literal is where the compiler splits the text into
rows and is in none of them, so `text` drops it and `text_raw` keeps it. The closing `R` is optional. A macro call that
does not fit the shapes the measured games write is an error rather than a skip, because a silently dropped `@T` would
lose a line of the game.

Comments are read the way the compiler reads them: `//` and `;` run to the end of the line (the `;>>` style is a
comment too, and one can trail a statement), and `/* ... */` spans lines, holding real-looking `@T` calls that are not
messages. A `/*` with no `*/` raises: silently swallowing the rest of a scene would import it as nothing.

Three commands native text writes without an `@` (`PP`, `clear`, `timewait(<digits>)`, as whole words outside a
literal) are removed like an inline tag and cut the rows where they stood. Inline tags in front of a `【speaker】` box
are removed before the speaker is read, and an inline tag whose argument list is open at the end of a line continues
on the next line when that line closes it.

`text_raw` keeps the line-break tokens, the ruby construct and the quotes because the text maps in the game's `.dat`
files quote lines that way (inline commands and the closing `R` are gone); `text` is the form the player reads. A macro body's leading `#Z` is a marker, not text, and it is stripped from the
message; the CSV row keeps it in 470 of Sana-chan's 471 `#Z` bodies, so the matcher normalises both sides rather than
trusting either.

An inline tag's name ends where text begins, and the two can be fused: `010_プロローグ0705.ss:257` writes
`@大声なんかいた！`, whose tag name is `大声` and whose dialogue is `なんかいた！`. Stripping the whole token would eat
that line. The rule is a vocabulary: a token written before a space, a bracket or an opening quote is a tag name
(`@大声「…」` is what says `大声` is one), a token that only ever appears fused is stripped whole, and a token starting
with a known name keeps the rest as text. The vocabulary is the game's: `tag_names` reads one scene, and the import, the
export and `measure` pass the union over every scene (`vocabulary.py`) as `parse_ss`'s `extra_names`, so a scene that
only writes `@大声` fused still splits by the name another scene writes alone. A scene's own names always apply, so with no extra names the
scene reads by itself. A name no scene writes alone loses the message, which its unclaimed CSV row then reports.

That inferred vocabulary is the fallback. The game's own `.inc` files (`inc_dict.py`) decide first: an inline token is
split by the longest `.inc` command name that is a prefix of it (`@揺れ小` is the command `揺れ` and the word `小`), and a
token no `.inc` name starts is split by the inferred names as above, which `SsMessage.fallback_tags` counts for
`measure`. A `【name】` box the `.inc` files define as another name keeps its written speaker and carries the define
(`SsMessage.defined_speaker`): the matcher tries the speaker as written first and the define only when no row names it. When a statement is one `.inc` command token fused to leftover text
with no closing `R` (`@揺れ小`), the compiler carries the text to the statement after it: the two are one message, and
only when that next statement is plain text with no speaker. With no dictionary a scene reads as it did before.
"""

import re
from dataclasses import dataclass, field
from typing import Literal, NamedTuple

from app.engines.siglus.inc_dict import EMPTY, IncDictionary, longest_command


class SsParseError(ValueError):
    def __init__(self, line_no: int, reason: str):
        super().__init__(f"line {line_no}: {reason}")
        self.line_no = line_no
        self.reason = reason


# The voice cue in front of a message: `KOE(000100020,001)`, `KOE(603800817)`, `KOE(999300001, 002)`.
_KOE = re.compile(r"^KOE\( *\d+ *(?:, *\d+ *)?\)")
# The speaker box, which may not itself hold a bracket.
_SPEAKER = re.compile(r"^【([^【】]+)】")
# An inline tag: `@大声`, `@声リセット`, `@nyef_dispchat(1)`. The name stops at whitespace, `@`, a bracket or a quote
# character, because those are text, not part of the tag (`@大声【陽彩】` is the tag `大声` and a speaker box); the
# optional group is the call's argument list.
_TAG_NAME = r"[^\s@()（）「」『』【】]+"
_TAG = re.compile(rf"@({_TAG_NAME})(\([^()]*\))?")
# Tags written in front of a speaker box, which is read after them.
_TAGS_BEFORE_SPEAKER = re.compile(rf"(?:@{_TAG_NAME}(?:\([^()]*\))?)+(?=【)")
# A tag whose argument list is still open at the end of the line (`…@bc(2765,ri11_04@0a`), and a line that closes it.
_OPEN_TAG = re.compile(rf"@{_TAG_NAME}\([^()]*$")
_CLOSES_TAG = re.compile(r"[^()]*\)")
# The commands native text writes without an `@`: `PP`, `clear` and `timewait(2000)`. Words, so a letter, digit or
# underscore on either side makes it something else.
_COMMAND = re.compile(r"(?<![A-Za-z0-9_])(?:PP|clear|timewait\( *\d+ *\))(?![A-Za-z0-9_])")
# What ends a tag name rather than continuing it: a space, a bracket, or the opening of a quote. A closing quote does
# not (`「ほんじゃま、@大声かー！！！」` ends a tag's *text*), and neither does `@` (`@大声なんかいた！@声リセット` fuses
# a name to dialogue).
_TAG_END = " \t()（）「『【"
# A `@T`/`@T_GF` call the macro branch could not read. `@T` must end its name there, so `@TIME_FADE(` and `@TRIAL(`
# (123 lines, neither a text call) are not mistaken for one.
_MACRO_ATTEMPT = re.compile(r"@T(?:_GF[A-Za-z0-9_]*)?\s*\(")
# `NLI` is a line break unless ASCII letters sit on both sides of it, so `ONLINE` is a word but `NLINLI` is two breaks.
_NLI = re.compile(r"(?<![A-Za-z])NLI|NLI(?![A-Za-z])")
# `ruby("りっか")六花ruby`: the reading is a literal, the base runs to the next `ruby`; spaces may sit around each part.
_RUBY = re.compile(r'ruby *\( *"([^"]*)" *\)(.*?) *ruby')
# The two line-break words of native text, longest first so `NLI` is not read as `NL` and a stray `I`.
_BREAK_WORDS = ("nli", "nl")
_MACRO_PREFIXES = ("@T(", "@T_GF(")
# The start of a choice menu: optionally assigned (`@選択肢 =`, `l[0] =`), then `selbtn(`.
_SELBTN = re.compile(r"(?:[^\s=]+\s*=\s*)?selbtn\s*\(")
# A statement of string literals alone (spaces between them): the argument line of a multi-line call.
_LITERALS_ONLY = re.compile(r'(?: *"(?:[^"\\]|\\.)*")+ *')
_ESCAPES = {"\\": "\\", '"': '"', "n": "\n"}
_STRIP = " \t\u3000"


def decode_ss(data: bytes) -> str:
    return data.decode("cp932")


def nli_to_newline(s: str) -> str:
    return _NLI.sub("\n", s)


@dataclass(frozen=True)
class SsMessage:
    ordinal: int
    shape: Literal["macro", "native", "choice"]
    speaker: str | None
    text: str
    text_raw: str
    # How many inline tokens the inferred vocabulary split (the `.inc` dictionary had no name for them): `measure`'s
    # fallback count. Not part of what a message is, so two messages that read alike are equal.
    fallback_tags: int = field(default=0, compare=False)
    # What the `.inc` files define the speaker's box as, if they do: the matcher uses it only when no row of the text map
    # names the speaker as written (`textmap.MatchResult.renamed`).
    defined_speaker: str | None = field(default=None, compare=False)


class _Statement(NamedTuple):
    """A statement before it is numbered: `leads` marks a command's leftover text that joins the statement after it."""

    shape: str
    speaker: str | None
    text: str
    raw: str
    fallback: int = 0
    leads: bool = False
    defined: str | None = None


def _closing_quote(line: str, start: int) -> int:
    """The index of the quote closing the literal opened at `start`; `len(line)` or more when it is not closed."""
    close = start + 1
    while close < len(line) and line[close] != '"':
        close += 2 if line[close] == "\\" else 1
    return close


def _code(line: str, in_block: bool) -> tuple[str, bool]:
    """The line without its comments, and whether a `/* ... */` block is still open at its end.

    One pass, left to right, the way the compiler reads it: inside a string literal nothing is a comment; outside one,
    `//` or `;` ends the line and `/*` opens a block. Removing the blocks first would let a `/*` inside a line comment
    or a string swallow the lines after it.
    """
    out: list[str] = []
    i = 0
    while i < len(line):
        if in_block:
            end = line.find("*/", i)
            if end < 0:
                return "".join(out), True
            in_block, i = False, end + 2
            continue
        char = line[i]
        if char == '"':
            close = _closing_quote(line, i)
            out.append(line[i:close + 1])
            i = close + 1
        elif char == ";" or line.startswith("//", i):
            break
        elif line.startswith("/*", i):
            in_block, i = True, i + 2
        else:
            out.append(char)
            i += 1
    return "".join(out), in_block


def code_lines(text: str) -> list[str]:
    """Each line of a scene with its comments removed and its string literals kept, by the scanner `parse_ss` uses.

    A `/*` left open is closed at the end of the text rather than raised, because a caller that only looks for one
    call has no use for an error.
    """
    in_block = False
    lines = []
    for line in text.split("\n"):
        code, in_block = _code(line.removesuffix("\r"), in_block)
        lines.append(code)
    return lines


def _read_literal(line: str, start: int, line_no: int) -> tuple[str, int]:
    """Reads the string literal whose opening quote is at `start`; returns its value and the index after it."""
    out: list[str] = []
    i = start + 1
    while i < len(line):
        char = line[i]
        if char == '"':
            return "".join(out), i + 1
        if char != "\\":
            out.append(char)
            i += 1
            continue
        i += 1
        if i == len(line):
            break
        escaped = _ESCAPES.get(line[i])
        if escaped is None:
            raise SsParseError(line_no, f"unknown escape \\{line[i]}")
        out.append(escaped)
        i += 1
    raise SsParseError(line_no, "unterminated string literal")


def _split_speaker(value: str) -> tuple[str | None, str]:
    match = _SPEAKER.match(value)
    return (match.group(1), value[match.end():]) if match else (None, value)


def _t_gf_tail(tail: str) -> bool:
    """Whether a `@T_GF` call's tail is `)R` or comma-separated arguments and then `)R` (measured:
    `,"CG_SN01_GF",1699,413,0)R`). A bracket in the arguments means a group is unbalanced or text trails the call, so
    the tail is not read."""
    if not tail.endswith(")R"):
        return False
    arguments = tail[:-2]
    return arguments == "" or (arguments.startswith(",") and not any(c in arguments for c in "()"))


def _macro(rest: str, line_no: int) -> tuple[str | None, str]:
    """The speaker and raw text of a `@T` call, or a `SsParseError` when it is not a shape this engine writes."""
    prefix = next(p for p in _MACRO_PREFIXES if rest.startswith(p))
    if not rest.startswith('"', len(prefix)):
        raise SsParseError(line_no, "the call's argument is not a string literal")
    value, end = _read_literal(rest, len(prefix), line_no)
    tail = rest[end:]
    # A `@T` call ends at `)R`; a `@T_GF` call carries four more arguments before it (measured shape).
    readable = tail == ")R" if prefix == "@T(" else _t_gf_tail(tail)
    if not readable:
        raise SsParseError(line_no, f"unexpected {tail!r} after the call")
    return _split_speaker(value.removeprefix("#Z"))


def tag_names(text: str) -> frozenset[str]:
    """Every tag name the scene writes on its own, which is what says a fused prefix is a name and not dialogue."""
    names = set()
    for line in text.split("\n"):
        line = line.removesuffix("\r").strip(_STRIP).removesuffix("R")
        for match in _TAG.finditer(line):
            name_end = match.start(2) if match.group(2) else match.end()
            if name_end == len(line) or line[name_end] in _TAG_END:
                names.add(match.group(1))
    return frozenset(names)


def _split_at(name: str, names: frozenset[str], dictionary: IncDictionary) -> tuple[int, bool]:
    """Where a tag token's name ends, and whether the inferred vocabulary (not the `.inc` dictionary) split it.

    The longest `.inc` command name that is a prefix of the token is the name. With none, the scene's inferred names
    decide: a token that is a known name goes whole, a known prefix keeps the rest as text, and a token the scene never
    writes on its own goes whole too, because there is nothing to tell its name from its text.
    """
    if defined := longest_command(name, dictionary):
        return defined, False
    split = len(name) if name in names else next(
        (end for end in range(len(name) - 1, 0, -1) if name[:end] in names), len(name)
    )
    return split, split < len(name)


def _strip_tags(body: str, names: frozenset[str], dictionary: IncDictionary = EMPTY) -> tuple[str, int]:
    """The body without its inline tags, keeping any dialogue fused to a tag name, and how many tokens the inferred
    vocabulary split.

    `@大声なんかいた！` keeps `なんかいた！` when `大声` is a command name (`_split_at`). A tag is removed with nothing
    left in its place, because that is how the CSV rows join: `「ほんじゃま、` and `かー！！！」` are two rows with no
    separator.
    """
    out: list[str] = []
    position = fallback = 0
    for match in _TAG.finditer(body):
        out.append(body[position:match.start()])
        name = match.group(1)
        split, inferred = _split_at(name, names, dictionary)
        out.append(name[split:])
        fallback += inferred
        position = match.end()
    out.append(body[position:])
    return "".join(out).strip(_STRIP), fallback


def _read_markup(source: str) -> tuple[str, str] | None:
    """Walks tag-free native text once: (what the player reads, the same with its markup kept), or None when any
    unquoted ASCII besides spaces, break words and a whole ruby construct is left."""
    text: list[str] = []
    raw: list[str] = []
    i = 0
    while i < len(source):
        char = source[i]
        if char == '"':
            close = source.find('"', i + 1)
            if close < 0:
                return None
            text.append(source[i + 1:close])
            raw.append(source[i:close + 1])
            i = close + 1
            continue
        command = _COMMAND.match(source, i)
        if command:  # removed with nothing in its place, like an inline tag: the rows are cut where it stood
            i = command.end()
            continue
        ruby = _RUBY.match(source, i) if char == "r" else None
        if ruby:
            base = _read_markup(ruby.group(2).strip(" "))
            if base is None:
                return None
            text.append(base[0])
            raw.append(ruby.group(0))
            i = ruby.end()
            continue
        word = next((w for w in _BREAK_WORDS if source[i:i + len(w)].lower() == w), None)
        if word:
            text.append("\n")
            raw.append(source[i:i + len(word)])
            i += len(word)
        elif char == " ":
            # Where the compiler splits the rows: the space is in no row, so the player's text drops it.
            raw.append(char)
            i += 1
        elif ord(char) > 0x7F:
            text.append(char)
            raw.append(char)
            i += 1
        else:
            return None
    # A command can leave a half-width space at an end (`。timewait(2000) clear`); none is text there.
    return "".join(text), "".join(raw).strip(" ")


def _read_native(body: str, names: frozenset[str], dictionary: IncDictionary) -> tuple[str, str, int] | None:
    """`read_native_markup`, and the count of tokens the inferred vocabulary split."""
    stripped, fallback = _strip_tags(body, names, dictionary)
    markup = _read_markup(stripped) if stripped else None
    return (*markup, fallback) if markup and markup[0] else None


def read_native_markup(body: str, names: frozenset[str],
                       dictionary: IncDictionary = EMPTY) -> tuple[str, str] | None:
    """What a native statement (or one argument of a `selbtn(` call) says: `(text, text_raw)`, or None when it is not
    text. `text_raw` is the body without its inline commands and with its markup kept verbatim."""
    read = _read_native(body, names, dictionary)
    return read[:2] if read else None


def _native(body: str, names: frozenset[str], dictionary: IncDictionary) -> tuple[str, str, int] | None:
    """The message's text, raw text and fallback count when the statement is bare text, else None. The closing `R` is
    optional."""
    return _read_native(body.removesuffix("R"), names, dictionary)


def _selbtn_arguments(call: str) -> list[str] | None:
    """The comma-separated arguments of a `selbtn(` call whose text after the `(` is `call`, or None while its closing
    `)` has not been seen. A comma inside a literal or a nested call (`ruby("あ")`) does not split."""
    arguments: list[str] = []
    depth, start, i = 1, 0, 0
    while i < len(call):
        char = call[i]
        if char == '"':
            i = _closing_quote(call, i) + 1
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return [*arguments, call[start:i]]
        elif char == "," and depth == 1:
            arguments.append(call[start:i])
            start = i + 1
        i += 1
    return None


def _choices(arguments: list[str], names: frozenset[str], dictionary: IncDictionary,
             line_no: int) -> list[tuple[str, str, int]]:
    """Each option's `(text, text_raw, fallback count)`. An empty argument is line layout (a trailing comma). A non-text argument is
    skipped when it is the call's first (a mode number, `selbtn(1, "■スピカ_正面", …)`) or directly follows an option
    (its condition, `selbtn(歌ってみる, $$reverse_flag(@…), …)`); any other is an error, because it could be an option
    that was dropped."""
    reads = []
    after_option = True  # the first argument is read as if it followed an option
    for argument in (a.strip(_STRIP + "\r\n") for a in arguments):
        if not argument:
            continue
        read = _read_native(argument, names, dictionary)
        if read is None and not after_option:
            raise SsParseError(line_no, f"a selbtn( argument that is not text: {argument!r}")
        after_option = read is not None
        if read is not None:
            reads.append(read)
    return reads


def _leads_text(body: str, dictionary: IncDictionary) -> bool:
    """D4: whether the statement is one `.inc` command token fused to leftover text, with no closing `R` (`@揺れ小`:
    the command `揺れ` and the word `小`). The compiler carries such text over to the statement after it."""
    tag = _TAG.fullmatch(body)
    return tag is not None and 0 < longest_command(tag.group(1), dictionary) < len(tag.group(1)) and not body.endswith("R")


def _statement(line: str, line_no: int, names: frozenset[str], dictionary: IncDictionary) -> _Statement | None:
    """One non-choice statement, or None when it is not a message."""
    koe = _KOE.match(line)
    rest = line[koe.end():] if koe else line
    if rest.startswith(_MACRO_PREFIXES):
        speaker, text_raw = _macro(rest, line_no)
        return _Statement("macro", speaker, nli_to_newline(text_raw), text_raw)
    if before := _TAGS_BEFORE_SPEAKER.match(rest):
        rest = rest[before.end():]
    speaker, after = _split_speaker(rest)
    read = _native(after, names, dictionary)
    if read is None:
        if _MACRO_ATTEMPT.search(line):
            raise SsParseError(line_no, "a @T call of a shape this parser cannot read")
        return None
    leads = speaker is None and _leads_text(after, dictionary)
    return _Statement("native", speaker, *read, leads, dictionary.names.get(speaker or ""))


def _joined(leftover: _Statement, text: _Statement) -> _Statement:
    """D4: a command's leftover text and the statement it continues, one message."""
    return _Statement("native", None, leftover.text + text.text, leftover.raw + text.raw,
                      leftover.fallback + text.fallback, text.leads)


def parse_ss(text: str, extra_names: frozenset[str] = frozenset(),
             dictionary: IncDictionary = EMPTY) -> list[SsMessage]:
    """The scene's messages in source order. `extra_names` are tag names written alone in other scenes of the game; a
    scene's own names always apply, so the extra ones can only add to the vocabulary. `dictionary` is the game's
    `.inc` files, which decide a command's name and a speaker's name first; the default reads as before they were."""
    messages: list[SsMessage] = []
    names = tag_names(text) | extra_names
    in_block = False
    block_line = 0
    call: tuple[int, str] | None = None  # an open `selbtn(`: its line and the text after its `(` so far
    open_tag: tuple[int, str] | None = None  # a statement ending in a tag whose argument list is still open

    held: _Statement | None = None  # D4: a command's leftover text, waiting for the statement it continues

    def emit(statement: _Statement) -> None:
        messages.append(SsMessage(len(messages), *statement[:4], statement.fallback, statement.defined))

    def add(statement: _Statement | None) -> None:
        nonlocal held
        pending, held = held, None
        if pending and statement and statement.shape == "native" and statement.speaker is None:
            statement, pending = _joined(pending, statement), None
        if pending:  # anything else keeps today's rules: the leftover is a message of its own
            emit(pending)
        if statement and statement.leads:
            held = statement
        elif statement:
            emit(statement)

    for line_no, line in enumerate(text.split("\n"), start=1):
        line = line.removesuffix("\r").strip(_STRIP)
        opened_here = not in_block
        line, in_block = _code(line, in_block)
        if opened_here and in_block:
            block_line = line_no
        line = line.strip(_STRIP)
        if not line:
            continue
        if open_tag:
            if _CLOSES_TAG.match(line):
                line_no, line, open_tag = open_tag[0], open_tag[1] + line, None
            else:  # nothing closes it: it is read as the line it is, and this line on its own
                add(_statement(open_tag[1], open_tag[0], names, dictionary))
                open_tag = None
        if call or (opening := _SELBTN.match(line)):
            call = (call[0], f"{call[1]}\n{line}") if call else (line_no, line[opening.end():])
            arguments = _selbtn_arguments(call[1])
            if arguments is not None:
                reads = _choices(arguments, names, dictionary, call[0])
                add(None)
                first = len(messages)
                messages.extend(SsMessage(first + n, "choice", None, t, r, f) for n, (t, r, f) in enumerate(reads))
                call = None
            continue
        if _LITERALS_ONLY.fullmatch(line):
            continue
        if _OPEN_TAG.search(line):
            open_tag = (line_no, line)
            continue
        add(_statement(line, line_no, names, dictionary))
    if open_tag:
        add(_statement(open_tag[1], open_tag[0], names, dictionary))
    add(None)
    if call:
        raise SsParseError(call[0], "a selbtn( call is never closed")
    if in_block:
        # An unclosed `/*` would swallow the rest of the scene and leave it importing as nothing, saying nothing.
        raise SsParseError(block_line, "a /* block comment is never closed")
    return messages
