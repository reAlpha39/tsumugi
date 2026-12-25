"""Reads a written `.ybn` against its source, without the writer's map of what moved."""

from collections.abc import Mapping

from app.engines.yuris.script import (
    DESCRIPTOR, EXPRESSION_TYPE, HEADER, JUMPS, Script, ScriptError, constant_text, letters, sections, xor,
)

QUOTES = (b'"', b"'", b"`")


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
    return (constant_text(value) is not None and quote in QUOTES and value.endswith(quote)
            and quote not in letters(value[4:-1]))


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
            if command.name in JUMPS and place:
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
