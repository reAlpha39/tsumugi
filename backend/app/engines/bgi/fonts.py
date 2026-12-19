"""The font size current at each BGI message, read from the script's code.

VNTextPatch's sidecar lists the messages in the order `EthornellV1Disassembler` finds them; this walks the same code,
rebuilds that order and notes the `_Font(size)` call in force at each message. The walk is a second reader beside
`tools/bgi_opcodes.py`'s `walk` (same table, but it keeps offsets and operands). ponytail: execution order only, a
jump into the middle of a `_Font` stretch is not followed (docs/known-limits.md).
"""

import json
import logging
import struct
from dataclasses import dataclass
from pathlib import Path

from app.wrap import box_for, wrap_lines

logger = logging.getLogger(__name__)

MAGIC = b"BurikoCompiledScriptVer1.00\0"
_TABLE_JSON = json.loads(Path(__file__).with_name("opcodes_table.json").read_text("utf-8"))
TABLE = {int(op, 16): template for op, template in _TABLE_JSON.items()}
SPECIALIZED = {0x0003: "m", 0x001C: "", 0x0140: "", 0x0143: "", 0x0160: ""}
SIZES = {"h": 2, "i": 4, "c": 4, "m": 4}
PUSH_INT, PUSH_STRING, CALL, MESSAGE_OPS = 0x0000, 0x0003, 0x001C, (0x0140, 0x0143)
CHOICES, END_OPS, CLEAR_OPS = 0x0160, (0x001B, 0x00F4), (0x007E, 0x007F, 0x00FE)
FONT_CALL_TAIL = 6  # n, _, _, 1, 0x0021, "_Font": the instructions a recognised call spans before its 0x001C


@dataclass(frozen=True)
class FontCall:
    offset: int  # absolute file offset of the 4-byte size operand
    size: int
    entries: tuple[int, ...]  # the messages this call sized, up to the next `_Font` call of any form


@dataclass(frozen=True)
class ScriptFonts:
    sizes: tuple[int | None, ...]  # one per sidecar entry
    calls: tuple[FontCall, ...]  # calls with a size above 0


def _instructions(data: bytes):
    """Every `(opcode, offset, operands, code start)` up to the end rule, or None when the script cannot be read."""
    if not data.startswith(MAGIC) or len(data) <= len(MAGIC) + 4:
        return None
    code = len(MAGIC) + struct.unpack_from("<i", data, len(MAGIC))[0]
    pos, largest, out = code, 0, []
    while pos + 4 <= len(data):
        start = pos
        (opcode,) = struct.unpack_from("<i", data, pos)
        pos += 4
        template = SPECIALIZED[opcode] if opcode in SPECIALIZED else TABLE.get(opcode)
        if template is None:
            return None
        operands = []
        for kind in template:
            if kind == "z":
                end = data.find(b"\x00", pos)
                if end < 0:
                    return None
                pos = end + 1
                continue
            if pos + SIZES[kind] > len(data):
                return None
            if kind != "h":
                (value,) = struct.unpack_from("<i", data, pos)
                operands.append((pos, value))
                if kind == "c":
                    largest = max(largest, value)
            pos += SIZES[kind]
        out.append((opcode, start, operands, code))
        if opcode in END_OPS and largest < pos - code:
            return out
    return None


def _string(data: bytes, code: int, address: int) -> str | None:
    start = code + address
    end = data.find(b"\x00", start) if 0 <= address and start < len(data) else -1
    return None if end < 0 else data[start:end].decode("cp932", errors="replace")


def read_fonts(data: bytes, entry_count: int, name: str = "") -> ScriptFonts | None:
    """The size at each message, or None (logged) when the script cannot be read or its events differ from the sidecar's."""
    instructions = _instructions(data)
    walked = None if instructions is None else _walk(data, instructions, name)
    if walked is None or len(walked[0]) != entry_count:
        events = "unreadable" if walked is None else f"{len(walked[0])} messages, the sidecar has {entry_count}"
        logger.warning("BGI font sizes skipped for %s: %s", name, events)
        return None
    return walked[1]


def _walk(data: bytes, instructions: list, name: str):
    stack: list[str] = []
    history: list[tuple[int, list]] = []  # (opcode, operands) of every instruction so far
    sizes: list[int | None] = []
    calls: list[tuple[int, int, list[int]]] = []  # offset, size, entries
    current: int | None = None  # index into calls, None for the default or an unknown size
    for opcode, _, operands, code in instructions:
        history.append((opcode, operands))
        if opcode == PUSH_STRING:
            text = _string(data, code, operands[0][1])
            if text is None:
                return None
            stack.append(text)
        elif opcode == CALL:
            if not stack:
                return None
            called = stack.pop()
            if called == "_SelectEx":
                sizes.extend([None] * len(stack))
                stack.clear()
            elif called == "_Font":
                current = _font_call(history, calls, name)
        elif opcode in MESSAGE_OPS:
            message = stack.pop() if stack else ""
            if stack:
                stack.pop()
            if message:
                sizes.append(calls[current][1] if current is not None else None)
                if current is not None:
                    calls[current][2].append(len(sizes) - 1)
        elif opcode == CHOICES:
            sizes.extend([None] * len(stack))
            stack.clear()
        elif opcode in CLEAR_OPS:
            stack.clear()
    return sizes, ScriptFonts(tuple(sizes), tuple(FontCall(o, s, tuple(e)) for o, s, e in calls))


def _font_call(history: list, calls: list, name: str) -> int | None:
    """The index of the call this `_Font` call adds, or None for the default size or an unrecognised call."""
    window = history[-FONT_CALL_TAIL - 1:-1]  # the six instructions before the 0x001C
    ok = (len(window) == FONT_CALL_TAIL and [op for op, _ in window[1:4]] == [PUSH_INT] * 3
          and window[0][0] == PUSH_INT and window[4][0] == 0x0021 and window[5][0] == PUSH_STRING
          and window[3][1][0][1] == 1)
    if not ok:
        logger.warning("BGI font sizes: unrecognised _Font call in %s, size unknown until the next one", name)
        return None
    offset, size = window[0][1][0]
    if size <= 0:
        return None
    calls.append((offset, size, []))
    return len(calls) - 1


def script_fonts(workdir: Path, rel: str) -> ScriptFonts | None:
    """The fonts of `workdir/source/<rel>`, checked against its sidecar's entry count; None when either is unreadable."""
    try:
        data = (workdir / "source" / rel).read_bytes()
        count = len(json.loads((workdir / "source" / f"{rel}.json").read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError):
        return None
    return read_fonts(data, count, rel)


def _fits(text: str, cpl: int, lpb: int, default: int, size: int) -> bool:
    width, rows = box_for(cpl, lpb, default, size)
    return len(wrap_lines(text, width)) <= rows


def fit_size(call_size: int, texts: list[str], cpl: int, lpb: int, default: int) -> int:
    """The largest size from `call_size` down to `default` at which every text that fits at `default` also fits.

    A text that fits nowhere is left out (it overflows as any long line does); `call_size` when none needs lowering.
    """
    fittable = [t for t in texts if _fits(t, cpl, lpb, default, default)]
    return next(
        (s for s in range(call_size, default, -1) if all(_fits(t, cpl, lpb, default, s) for t in fittable)), default
    )


def drawn_sizes(
    fonts: ScriptFonts, texts: dict[int, str], cpl: int, lpb: int, default: int
) -> dict[int, tuple[int, int | None]]:
    """Ordinal to `(drawn size, the call's own size when lowered else None)` for every entry some call sized.

    `texts` holds the translated entries only; a call at or below the default is never lowered.
    """
    out: dict[int, tuple[int, int | None]] = {}
    for call in fonts.calls:
        covered = [texts[i] for i in call.entries if i in texts]
        target = call.size if call.size <= default else fit_size(call.size, covered, cpl, lpb, default)
        out.update({i: (target, call.size if target < call.size else None) for i in call.entries})
    return out
