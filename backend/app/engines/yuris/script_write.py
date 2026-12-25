"""Writing English into a `.ybn`: only the translated sentences and shown names change.

The values are joined again and every pointer to them is worked out again. `check` then reads the new script on its
own, without the writer's map of what moved.
"""

import re
import struct
from collections.abc import Collection, Mapping
from typing import NamedTuple

from app.engines.yuris.script import (
    CODE, CONSTANT, DESCRIPTOR, EXPRESSION_TYPE, HEADER, NAMED, WORD_TYPE, Entry, Script, ScriptError,
    call_arguments, constant_text, entries, is_lead, sections, shown_text, speaker, standard, xor,
)

_UNCHANGEABLE = "it cannot be written back unchanged"
_JUMPS = ("IF", "ELSE", "LOOP")
_GAME_BREAK = b"\xef\xf0"
_QUOTES = (b'"', b"'", b"`")
_MARKS = {b"\xef\xf2", b"\xef\xf3", b"\xef\xf5"}  # \p, \c and \u
_TAG = re.compile(r"【[^】]*】")
_ESCAPED = {b"\\": b"\\\\", **{bytes([c]): b"\\" + e.encode() for c, e in zip(b"\a\b\f\n\r\t\v", "abfnrtv")}}
_JAPANESE = re.compile(r"[ぁ-ゖァ-ヺー一-鿿々]")
_FONTS = ("ゴシック", "明朝")


class Written(NamedTuple):
    blob: bytes
    skipped: tuple[int, ...]  # indexes of entries with a text that were left as they are: blank ones and settings
    unnamed: tuple[str, ...]  # name-list names left in Japanese
    dropped: tuple[int, ...]  # entries whose variable inside the sentence was dropped


class _Slot(NamedTuple):
    """One attribute of an entry: the bytes the game shows, and the same as the entry's text."""

    raw: bytes
    text: str
    kind: str  # "word", "constant", "variable", or "" for a spelled control mark


def _letters(data: bytes) -> list[bytes]:
    """The cp932 letters. A second byte can be a backslash or a backtick, so bytes are never searched."""
    found, at = [], 0
    while at < len(data):
        size = 2 if is_lead(data[at]) else 1
        found.append(data[at:at + size])
        at += size
    return found


def _lines(text: str) -> str:
    return re.sub(r"(?<!\r)\n", "\r\n", text)


def _unescaped(expression: bytes) -> bytes:
    """The bytes a string constant shows."""
    letters = iter(_letters(expression[4:-1]))
    plain = {escape[1:]: byte for byte, escape in _ESCAPED.items()}
    out = []
    for letter in letters:
        if letter == b"\\":
            escaped = next(letters, letter)
            letter = plain.get(escaped, escaped)
        out.append(letter)
    return b"".join(out)


def _constant(data: bytes, preferred: bytes = b'"') -> bytes:
    """`data` as an expression that is one quoted string."""
    letters = _letters(data)
    quote = next((q for q in (preferred, *_QUOTES) if q not in letters), None)
    if quote is None:
        letters, quote = [b"'" if c == b"`" else c for c in letters], b"`"
    body = quote + b"".join(_ESCAPED.get(c, c) for c in letters) + quote
    if len(body) > 0xFFFF:
        raise ScriptError("a line is too long for the game")
    return bytes([CONSTANT]) + struct.pack("<H", len(body)) + body


def _slot(script: Script, index: int) -> _Slot:
    attr = script.attrs[index]
    text = shown_text(attr)
    if text is None:
        return _Slot(b"", "", "variable" if attr.value else "")
    if attr.type == WORD_TYPE:
        return _Slot(attr.value, text, "word" if attr.value else "")  # an empty one holds no text
    if constant_text(attr.value) is not None:
        return _Slot(_unescaped(attr.value), text, "constant")
    return _Slot(text.encode("cp932", "replace"), text, "")  # spelled control marks


def _value_of(script: Script, index: int, slot: _Slot, raw: bytes) -> bytes:
    """The attribute value that shows `raw`."""
    attr = script.attrs[index]
    if attr.type == WORD_TYPE:
        return raw
    return _constant(raw, attr.value[3:4] if slot.kind == "constant" else b'"')


def _cut(slot: _Slot, length: int) -> int:
    """Where the first `length` characters of the slot's text end in its bytes."""
    at = 0
    for letter in (b"", *_letters(slot.raw)):
        at += len(letter)
        head = slot.raw[:at]
        text = standard(head).decode("cp932", "replace") if slot.kind == "word" else head.decode("cp932", "replace")
        if (text if slot.kind == "word" else _lines(text)) == slot.text[:length]:
            return at
    raise ScriptError("a line cannot be cut at its sentence")


def _without_length(slots: list[_Slot], code_end: int) -> list[_Slot]:
    """The voice code with 00 for the length of the first row, or the game breaks the English there."""
    found, start = list(slots), 0
    for at, slot in enumerate(slots):
        for digit in range(code_end - 2, code_end):
            if start <= digit < start + len(slot.text):
                here = digit - start
                raw, text = found[at].raw, found[at].text
                raw, text = raw[:here] + b"0" + raw[here + 1:], text[:here] + "0" + text[here + 1:]
                found[at] = slot._replace(raw=raw, text=text)
        start += len(slot.text)
    return found


class _Sentence(NamedTuple):
    start: int
    end: int
    paren: bool = False  # the source's （） stay around it
    quoted: bool = False  # the source's 「」 or 『』 stay around it


def _sentence(whole: str, listed: Collection[str]) -> _Sentence:
    """Where the sentence stands: inside the marks after a speaker, else after a leading voice code."""
    code = CODE.match(whole)
    start = code.end() if code else 0
    named = NAMED.match(whole)
    if named:
        name = named["name"][start:]
        if not name.strip() or speaker(named["name"], listed) is not None:
            if named["text"] is not None:
                return _Sentence(*named.span("text"), quoted=True)
            first, end = named.span("paren")
            return _Sentence(first + 1, end - 1, paren=True)
    return _Sentence(start, len(whole))


def _closes_at_end(text: str) -> bool:
    """Whether the bracket `text` starts with is the one it ends with."""
    depth = 0
    for at, letter in enumerate(text):
        depth += (letter in "（(") - (letter in "）)")
        if not depth:
            return at == len(text) - 1
    return False


def _english(message: str, sentence: _Sentence, has_code: bool) -> str:
    """The translation without what the source's bytes around it already say."""
    if has_code and (code := CODE.match(message)):
        message = message[code.end():]
    if sentence.paren and message[:1] in ("（", "(") and _closes_at_end(message):
        message = message[1:-1]
    if sentence.quoted:
        pair = message[:1] + message[-1:] if len(message) > 1 else ""
        if pair in ('""', "“”") and not set(message[1:-1]) & set('"“”'):
            message = message[1:-1]
    return message


def _encoded(message: str, row_break: bytes) -> bytes:
    rows = []
    for row in re.split(r"\r?\n", message):
        try:
            rows.append(row.encode("cp932"))
        except UnicodeEncodeError as error:
            raise ScriptError(f"the letter {row[error.start]!r} cannot be stored in the game") from error
    return row_break.join(rows)


def _touched(slots: list[_Slot], sentence: _Sentence) -> list[tuple[int, int]]:
    """The slots that hold part of the sentence, each with where its text starts."""
    found, start = [], 0
    for at, slot in enumerate(slots):
        end = start + len(slot.text)
        inside = start < sentence.end and end > sentence.start if slot.text else (
            sentence.start <= start <= sentence.end)
        if inside:
            found.append((at, start))
        start = end
    return found


def _is_setting(whole: str, listed: Collection[str]) -> bool:
    """Whether a string is a setting of the game, which English would break."""
    named = whole in listed or f"【{whole}】" in listed
    return named or not _JAPANESE.search(whole) or any(font in whole for font in _FONTS)


def _is_unfaithful(slot: _Slot) -> bool:
    """Whether a slot holds what writing it again would lose: a control mark, or a letter that does not decode."""
    if slot.kind not in ("word", "constant"):
        return "\\" in slot.text  # a spelled mark
    letters = [letter for letter in _letters(slot.raw) if letter != _GAME_BREAK]
    return not _MARKS.isdisjoint(letters) or "\ufffd" in b"".join(letters).decode("cp932", "replace")


def _is_left(entry: Entry, slots: list[_Slot], whole: str, listed: Collection[str]) -> bool:
    """Whether an entry stays as it is."""
    if not entry.message.strip() or any(map(_is_unfaithful, slots)):
        return True
    if entry.kind == "string":
        return _is_setting(whole, listed)
    if entry.kind != "text" or not listed:
        return False
    sentence = _sentence(whole, listed)
    return not (sentence.quoted or sentence.paren) and bool(_TAG.match(whole, sentence.start))  # a lost name box


def _edits(script: Script, entry: Entry, message: str, listed: Collection[str]) -> tuple[dict[int, bytes], bool] | None:
    """The new values of an entry's attributes and whether a variable is lost; None to leave the entry alone."""
    slots = [_slot(script, index) for index in entry.slots]
    whole = "".join(slot.text for slot in slots)
    if _is_left(entry, slots, whole, listed):
        return None
    code = CODE.match(whole)
    source = slots
    if code:
        slots = _without_length(slots, code.end())
        whole = "".join(slot.text for slot in slots)
    sentence = _sentence(whole, listed)
    touched = _touched(slots, sentence)
    target = next((t for t in touched[:1] if slots[t[0]].kind in ("word", "constant")), None) or next(
        (t for kind in ("word", "constant") for t in touched if slots[t[0]].kind == kind), None)
    if target is None:
        return None
    (first, first_at), (last, last_at) = touched[0], touched[-1]
    before = slots[first].raw[:_cut(slots[first], sentence.start - first_at)] if sentence.start > first_at else b""
    after = slots[last].raw[_cut(slots[last], max(sentence.end - last_at, 0)):]
    breaks = entry.kind == "text" or entry.kind == "string" and code
    raw = before + _encoded(_english(message, sentence, bool(code)), _GAME_BREAK if breaks else b" ") + after
    changed = {  # a code that stands before the sentence
        entry.slots[at]: _value_of(script, entry.slots[at], slot, slot.raw)
        for at, slot in enumerate(slots) if slot != source[at]
    }
    changed |= {entry.slots[at]: b"" for at, _ in touched}
    changed[entry.slots[target[0]]] = _value_of(script, entry.slots[target[0]], slots[target[0]], raw)
    return changed, any(slots[at].kind == "variable" for at, _ in touched)


def _shown_names(script: Script, shown: Mapping[str, str]) -> tuple[dict[int, bytes], tuple[str, ...]]:
    """The second argument of every `ES.CHAR.NAME` call in English, and the names that have none."""
    changed, unnamed = {}, {}
    for command in script.commands:
        if command.name != "GOSUB":
            continue
        kind, arguments = call_arguments(script, command)
        if kind != "name" or len(arguments) < 2:
            continue
        first, second = arguments[:2]
        name = shown_text(script.attrs[first])
        if not name or script.attrs[second].type != EXPRESSION_TYPE:
            continue
        bare = name.removeprefix("【").removesuffix("】")
        english = shown.get(name) or shown.get(bare)
        if english:
            old = shown_text(script.attrs[second]) or ""
            if old.startswith("【") and old.endswith("】"):
                english = f"【{english}】"
            changed[second] = _constant(_encoded(english, b" "))
        elif _JAPANESE.search(name):
            unnamed[name] = None
    return changed, tuple(unnamed)


def _rebuild(script: Script, changed: Mapping[int, bytes]) -> bytes:
    """The script with the values joined again in their own order, and every pointer to them worked out again."""
    if not script.attrs:
        return script.blob
    _, _, count, code_size, descriptor_size, values_size, _, _ = HEADER.unpack_from(script.blob)
    values, placed, moved, old, new = [], {}, {0: 0}, 0, 0
    for index, attr in enumerate(script.attrs):
        if attr.value is None:
            continue
        if attr.offset != old:
            raise ScriptError(_UNCHANGEABLE)
        value = changed.get(index, attr.value)
        values.append(value)
        placed[index] = (len(value), new)
        old, new = old + attr.size, new + len(value)
        moved[old] = new
    jumps = {i for command in script.commands if command.name in _JUMPS for i in command.attrs[1:]}
    if old != values_size or any(script.attrs[i].offset not in moved for i in jumps):
        raise ScriptError(_UNCHANGEABLE)
    descriptors = b"".join(
        DESCRIPTOR.pack(attr.id, attr.type, *placed.get(
            index, (attr.size, moved[attr.offset] if index in jumps else attr.offset)))
        for index, attr in enumerate(script.attrs)
    )
    start = HEADER.size + code_size
    return b"".join((
        script.blob[:0x14], struct.pack("<I", new), script.blob[0x18:start], xor(descriptors, script.key),
        xor(b"".join(values), script.key), script.blob[start + descriptor_size + values_size:],
    ))


def write(script: Script, texts: Mapping[int, str], shown: Mapping[str, str], listed: Collection[str]) -> Written:
    """`texts` maps an entry's index to its English, `shown` a Japanese name to the name to show."""
    if _rebuild(script, {}) != script.blob:
        raise ScriptError(_UNCHANGEABLE)
    found = entries(script)
    changed, unnamed = _shown_names(script, shown)
    skipped, dropped = [], []
    for index, message in sorted(texts.items()):
        entry = found[index]
        edits = None if entry.kind == "name" else _edits(script, entry, message, listed)
        if edits is None:
            skipped.append(index)
            continue
        changed |= edits[0]
        if edits[1]:
            dropped.append(index)
    blob = _rebuild(script, changed)
    check(script, blob, changed)
    return Written(blob, tuple(skipped), unnamed, tuple(dropped))


def _jump_rules(size: int, offset: int, command: int, starts: list[int]) -> set[str]:
    """What a jump's offset can stand for: the command it names, the end of its own condition, or nothing."""
    found = {"target": starts[size] if size < len(starts) else None, "own": starts[command + 1], "none": 0}
    return {rule for rule, at in found.items() if at == offset}


def _starts(script: Script, sizes: list[int]) -> list[int]:
    """The value position where each command starts, and where the last one ends."""
    found = [0]
    for command in script.commands:
        found.append(found[-1] + sum(sizes[i] for i in command.attrs if script.attrs[i].value is not None))
    return found


def _is_one_string(value: bytes) -> bool:
    quote = value[3:4]
    return (constant_text(value) is not None and quote in _QUOTES and value.endswith(quote)
            and quote not in _letters(value[4:-1]))


def _check_values(source: Script, descriptors: list, values: bytes, changed: Mapping[int, bytes]) -> None:
    at = 0
    for index, (attr, (attr_id, kind, size, offset)) in enumerate(zip(source.attrs, descriptors)):
        if (attr_id, kind) != (attr.id, attr.type):
            raise ScriptError(f"value {index} changed its kind")
        if attr.value is None:
            continue
        value = values[offset:offset + size]
        if offset != at or len(value) != size or value != changed.get(index, attr.value):
            raise ScriptError(f"value {index} is not what was meant")
        if index in changed and kind == EXPRESSION_TYPE and value and not _is_one_string(value):
            raise ScriptError(f"value {index} is not one string")
        at += size
    if at != len(values):
        raise ScriptError("the script holds a value nothing points to")


def _check_numbers(source: Script, descriptors: list) -> None:
    before = _starts(source, [attr.size for attr in source.attrs])
    after = _starts(source, [size for _, _, size, _ in descriptors])
    for number, command in enumerate(source.commands):
        for place, index in enumerate(command.attrs):
            attr, (_, _, size, offset) = source.attrs[index], descriptors[index]
            if command.name == "RETURNCODE" and (size, offset) != (attr.size, attr.offset):
                raise ScriptError(f"message number {index} changed")
            if command.name in _JUMPS and place:
                old = _jump_rules(attr.size, attr.offset, number, before)
                if size != attr.size or not old & _jump_rules(size, offset, number, after):
                    raise ScriptError(f"jump {index} lost its command")


def check(source: Script, blob: bytes, changed: Mapping[int, bytes]) -> None:
    """Raise unless `blob` is `source` with exactly the `changed` values, every jump still on its command."""
    if not source.attrs:
        if blob != source.blob:
            raise ScriptError("a script with no values changed")
        return
    code, descriptors, values, lines = sections(blob)
    old_code, old_descriptors, _, old_lines = sections(source.blob)
    same_header = blob[:0x14] == source.blob[:0x14] and blob[0x18:HEADER.size] == source.blob[0x18:HEADER.size]
    tail = blob[HEADER.size + len(code + descriptors + values):]
    old_tail = source.blob[HEADER.size + sum(HEADER.unpack_from(source.blob)[3:6]):]
    if not same_header or code != old_code or lines != old_lines or tail != old_tail:
        raise ScriptError("something but the values changed")
    if len(descriptors) != len(old_descriptors):
        raise ScriptError("the script changed its number of values")
    decoded = list(DESCRIPTOR.iter_unpack(xor(descriptors, source.key)))
    _check_values(source, decoded, xor(values, source.key), changed)
    _check_numbers(source, decoded)
