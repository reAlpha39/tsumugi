"""The readers a `.ws2` can be read and written with, and the choice of the one a game needs.

A reader name gives the text's encoding and the version of the operand table. Nothing of kirikiri is imported, so
`ks_parser` may import this module.
"""

from collections.abc import Mapping

from app.engines.advhd import ws2

READERS = ("cp932-1", "cp932-2", "cp932-3", "utf16-1", "utf16-2", "utf16-3")


def choose_reader(scripts: Mapping[str, bytes], stored: str | None) -> str:
    """The reader that reads the most of `scripts` with text. On a tie the `stored` one wins, then the one that reads
    the most scripts at all, then the first in `READERS`. A `.ws2` does not say which it needs."""

    def score(reader: str) -> tuple[int, bool, int]:
        with_text = readable = 0
        for data in scripts.values():
            try:
                script = ws2.read(data, reader)
            except ws2.Ws2Error:
                continue
            readable += 1
            with_text += bool(script.entries)
        return with_text, reader == stored, readable

    return max(READERS, key=score)  # `max` keeps the first of equal scores
