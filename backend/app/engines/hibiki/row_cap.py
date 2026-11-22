"""The English row cap: two bytes in a Hibiki game's exe.

Window setup stores a hard-coded per-row character cap (`mov dword ptr [eax+0xc8], 0x1f`), which breaks English
mid-word after about 30 characters while each row is half empty; the immediate's low byte becomes the project's cap.
The speaker name window gets its cap from its width / 26 (390 / 26 = 15, so "Nursery teacher" wrapped); its
`sar edx,3` becomes `sar edx,2`, width / 13. The main and config sample windows overwrite their caps afterwards, so in
practice only the name box changes. Both sites are found by their instruction bytes, not by the exe's hash.
"""

MIN_CAP = 32  # one above the game's own cap of 31 (0x1f): 31 would swap an identical exe, lower would shorten rows
MAX_CAP = 255  # the immediate's low byte; the other three stay zero

# `mov dword ptr [eax+0xc8], 0x1f`: the opcode and offset, then the 32-bit immediate holding the game's cap of 31.
CAP_STORE = bytes.fromhex("C7 80 C8 00 00 00 1F 00 00 00")
_IMMEDIATE = 6  # where the immediate's low byte sits in `CAP_STORE`

# `mov eax,0x4ec4ec4f; imul [ebp+8]; mov [0x68f9bc],0; sar edx,3`: width / 26 in the cap routine at 0x462550.
NAME_BOX_DIVIDE = bytes.fromhex("B8 4F EC C4 4E F7 6D 08 C7 05 BC F9 68 00 00 00 00 00 C1 FA 03")
_SHIFT = len(NAME_BOX_DIVIDE) - 1  # the `sar` count
NAME_BOX_SHIFT = 2  # width / 13: 30 characters in the 390-pixel name box

NO_CAP = "this game's exe has no known row cap; remove hibiki_row_cap"
NO_NAME_BOX = "this game's exe has no known name box width; remove hibiki_row_cap"


class RowCapError(ValueError):
    """The row cap cannot be written: a cap out of range, or an exe without exactly one of each site."""


def _site(exe: bytes, pattern: bytes, missing: str) -> int:
    """Where `pattern` starts; zero or several matches refuse, because then the site is not the known one."""
    at = exe.find(pattern)
    if at < 0 or exe.find(pattern, at + 1) >= 0:
        raise RowCapError(missing)
    return at


def patch_row_cap(exe: bytes, cap: int) -> bytes:
    """A copy of `exe` whose cap store holds `cap` and whose name box divides by 13. Both sites are found first."""
    if isinstance(cap, bool) or not isinstance(cap, int) or not MIN_CAP <= cap <= MAX_CAP:
        raise RowCapError(f"hibiki_row_cap must be a whole number from {MIN_CAP} to {MAX_CAP}")
    edits = {_site(exe, CAP_STORE, NO_CAP) + _IMMEDIATE: cap,
             _site(exe, NAME_BOX_DIVIDE, NO_NAME_BOX) + _SHIFT: NAME_BOX_SHIFT}
    patched = bytearray(exe)
    for offset, value in edits.items():
        patched[offset] = value
    return bytes(patched)
