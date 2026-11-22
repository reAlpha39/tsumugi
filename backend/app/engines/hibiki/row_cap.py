"""The English row cap: one immediate byte in a Hibiki game's exe.

Window setup stores a hard-coded per-row character cap (`mov dword ptr [eax+0xc8], 0x1f`), which breaks English
mid-word after about 30 characters while each row is half empty. The cap is found by its instruction bytes, not by
the exe's hash, and only its immediate's low byte changes.
"""

MIN_CAP = 32  # one above the game's own cap of 31 (0x1f): 31 would swap an identical exe, lower would shorten rows
MAX_CAP = 255  # the immediate's low byte; the other three stay zero

# `mov dword ptr [eax+0xc8], 0x1f`: the opcode and offset, then the 32-bit immediate holding the game's cap of 31.
CAP_STORE = bytes.fromhex("C7 80 C8 00 00 00 1F 00 00 00")
_IMMEDIATE = 6  # where the immediate's low byte sits in `CAP_STORE`

NO_CAP = "this game's exe has no known row cap; remove hibiki_row_cap"


class RowCapError(ValueError):
    """The row cap cannot be written: a cap out of range, or an exe without exactly one cap store."""


def patch_row_cap(exe: bytes, cap: int) -> bytes:
    """A copy of `exe` whose one cap store holds `cap`. Zero or several stores refuse: the site is not the known one."""
    if isinstance(cap, bool) or not isinstance(cap, int) or not MIN_CAP <= cap <= MAX_CAP:
        raise RowCapError(f"hibiki_row_cap must be a whole number from {MIN_CAP} to {MAX_CAP}")
    at = exe.find(CAP_STORE)
    if at < 0 or exe.find(CAP_STORE, at + 1) >= 0:
        raise RowCapError(NO_CAP)
    site = at + _IMMEDIATE
    return exe[:site] + bytes([cap]) + exe[site + 1:]
