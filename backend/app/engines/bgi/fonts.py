"""The font size current at each BGI message, read from the script's code.

VNTextPatch's sidecar lists the messages in the order `walk` shows them; this notes the `_Font(size)` call in force at
each. ponytail: execution order only, a jump into the middle of a `_Font` stretch is not followed
(docs/known-limits.md).
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from app.engines.bgi.script import MAGIC, PUSH_STRING, Op, ScriptError, walk  # noqa: F401  (tests import MAGIC)
from app.wrap import box_for, wrap_lines

logger = logging.getLogger(__name__)

PUSH_INT = 0x0000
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


def read_fonts(data: bytes, entry_count: int, name: str = "") -> ScriptFonts | None:
    """The size at each message, or None (logged) when the script cannot be read or its events differ from the sidecar's."""
    try:
        sizes, fonts = _sizes(data, name)
    except ScriptError as error:
        logger.warning("BGI font sizes skipped for %s: %s", name, error)
        return None
    if len(sizes) != entry_count:
        logger.warning("BGI font sizes skipped for %s: %d messages, the sidecar has %d", name, len(sizes), entry_count)
        return None
    return fonts


def _sizes(data: bytes, name: str):
    code = walk(data)
    sizes: list[int | None] = []
    calls: list[tuple[int, int, list[int]]] = []  # offset, size, entries
    current: int | None = None  # index into calls, None for the default or an unknown size
    for event in code.events:
        if event.kind == "call" and event.text.raw == b"_Font":
            current = _font_call(code.ops[max(event.at - FONT_CALL_TAIL, 0):event.at], calls, name)
        elif event.kind == "message":
            if current is not None:
                calls[current][2].append(len(sizes))
            sizes.append(calls[current][1] if current is not None else None)
        elif event.kind == "choice":
            sizes.append(None)
    return sizes, ScriptFonts(tuple(sizes), tuple(FontCall(o, s, tuple(e)) for o, s, e in calls))


def _font_call(window: tuple[Op, ...], calls: list, name: str) -> int | None:
    """The index of the call this `_Font` call adds, or None for the default size or an unrecognised call."""
    ok = (len(window) == FONT_CALL_TAIL and [op.code for op in window[1:4]] == [PUSH_INT] * 3
          and window[0].code == PUSH_INT and window[4].code == 0x0021 and window[5].code == PUSH_STRING
          and window[3].operands[0][1] == 1)
    if not ok:
        logger.warning("BGI font sizes: unrecognised _Font call in %s, size unknown until the next one", name)
        return None
    offset, size = window[0].operands[0]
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
