"""The English row cap: one immediate byte in a Hibiki game's exe.

Window setup stores a hard-coded per-row character cap (`mov dword ptr [eax+0xc8], 0x1f`), which breaks English
mid-word after about 30 characters while each row is half empty. The cap is found by its instruction bytes, not by
the exe's hash, and only its immediate's low byte changes.
"""

MIN_CAP = 31  # one above the game's own 0x1f: a lower cap would only shorten rows
MAX_CAP = 255  # the immediate's low byte; the other three stay zero
