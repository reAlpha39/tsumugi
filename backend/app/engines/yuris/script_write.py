"""Writing English into a `.ybn`: only the translated sentences and shown names change.

The values are joined again and every pointer to them is worked out again. `script_check.check` then reads the new
script on its own.
"""

import re
import struct
from collections.abc import Collection, Iterator, Mapping
from typing import NamedTuple

from app.engines.yuris.script import (
    CODE, CONSTANT, DESCRIPTOR, EXPRESSION_TYPE, HEADER, JUMPS, NAMED, WORD_TYPE, Entry, Script, ScriptError,
    call_arguments, constant_text, entries, letters, shown_text, speaker, standard, xor,
)
from app.engines.yuris.script_check import QUOTES, check

_UNCHANGEABLE = "it cannot be written back unchanged"
_GAME_BREAK = b"\xef\xf0"
_MARKS = {b"\xef\xf2", b"\xef\xf3", b"\xef\xf5"}  # \p, \c and \u
_TAG = re.compile(r"\s*【[^】]*】")  # an indented tag counts
_ESCAPED = {b"\\": b"\\\\", **{bytes([c]): b"\\" + e.encode() for c, e in zip(b"\a\b\f\n\r\t\v", "abfnrtv")}}
_JAPANESE = re.compile(r"[ぁ-ゖァ-ヺー一-鿿々]")
_FONTS = ("ゴシック", "明朝")


class Written(NamedTuple):
    blob: bytes
    skipped: tuple[int, ...]  # entries left as they are: blank, a setting, a name, a tag or mark that would be lost
    dropped: tuple[int, ...]  # entries whose variable inside the sentence was dropped


class _Slot(NamedTuple):
    """One attribute of an entry: the bytes the game shows, and the same as the entry's text."""

    raw: bytes
    text: str
    kind: str  # "word", "constant", "variable", or "" for a spelled control mark


def _lines(text: str) -> str:
    return re.sub(r"(?<!\r)\n", "\r\n", text)


def _unescaped(expression: bytes) -> bytes:
    """The bytes a string constant shows."""
    coded = iter(letters(expression[4:-1]))
    plain = {escape[1:]: byte for byte, escape in _ESCAPED.items()}
    out = []
    for letter in coded:
        if letter == b"\\":
            escaped = next(coded, letter)
            letter = plain.get(escaped, escaped)
        out.append(letter)
    return b"".join(out)


def _constant(data: bytes, preferred: bytes = b'"') -> bytes:
    """`data` as an expression that is one quoted string."""
    held = letters(data)
    quote = next((q for q in (preferred, *QUOTES) if q not in held), None)
    if quote is None:
        held, quote = [b"'" if c == b"`" else c for c in held], b"`"
    body = quote + b"".join(_ESCAPED.get(c, c) for c in held) + quote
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
    for letter in (b"", *letters(slot.raw)):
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
        return "\\" in slot.text or "\ufffd" in slot.text  # a spelled mark
    held = [letter for letter in letters(slot.raw) if letter != _GAME_BREAK]
    return not _MARKS.isdisjoint(held) or "\ufffd" in b"".join(held).decode("cp932", "replace")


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


def name_calls(script: Script) -> Iterator[tuple[str, int]]:
    """Each `ES.CHAR.NAME` call that shows a name: the name it looks for and the attribute with the shown one."""
    for command in script.commands:
        if command.name != "GOSUB":
            continue
        kind, arguments = call_arguments(script, command)
        if kind != "name" or len(arguments) < 2:
            continue
        first, second = arguments[:2]
        name = shown_text(script.attrs[first])
        if name and script.attrs[second].type == EXPRESSION_TYPE:
            yield name, second


def name_english(name: str, shown: Mapping[str, str]) -> str | None:
    """The English for a listed name, looked up as it stands and then without `【】`."""
    return shown.get(name) or shown.get(name.removeprefix("【").removesuffix("】")) or None


def unnamed_names(script: Script, shown: Mapping[str, str]) -> list[str]:
    """The listed Japanese names that stay as they are, for want of English."""
    return [n for n, _ in name_calls(script) if _JAPANESE.search(n) and not name_english(n, shown)]


def _shown_names(script: Script, shown: Mapping[str, str]) -> dict[int, bytes]:
    """The second argument of every `ES.CHAR.NAME` call in English."""
    changed = {}
    for name, second in name_calls(script):
        english = name_english(name, shown)
        if english:
            old = shown_text(script.attrs[second]) or ""
            if old.startswith("【") and old.endswith("】"):
                english = f"【{english}】"
            changed[second] = _constant(_encoded(english, b" "))
    return changed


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
    jumps = {i for command in script.commands if command.name in JUMPS for i in command.attrs[1:]}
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
    changed = _shown_names(script, shown)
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
    return Written(blob, tuple(skipped), tuple(dropped))
