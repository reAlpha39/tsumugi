"""What both AdvHD fakes (`fake_advhd_vntextpatch.py`, `engines/advhd/fake_tool.py`) share: which readers accept a
script, which one a config pins, and the readers line the real tool prints.

A fixture `<name>.ws2` may have `<name>.readers` beside it, the readers that reach its end, space separated, in
canonical order; with none it is accepted by `cp932-3` only. A reader returns `<name>.<reader>.json` when that exists,
else `<name>.json`. Kept free of `app` imports so the subprocess fake can load it from its own folder.
"""
import json
import re
from pathlib import Path

DEFAULT_ACCEPTED = ("cp932-3",)
PIN = re.compile(r'key="AdvHdReader"\s+value="([^"\r\n]*)"')
FAILED = "Failed to read file"


def pinned(config: Path | None) -> str:
    """The reader `config` pins, or "" when it is unpinned, missing or has no such key."""
    if config is None or not config.is_file():
        return ""
    found = PIN.search(config.read_text(encoding="utf-8-sig"))
    return found.group(1) if found else ""


def fixture_for(known: Path, data: bytes) -> Path | None:
    """The fixture `.ws2` whose bytes are `data`."""
    return next((p for p in sorted(known.glob("*.ws2")) if p.read_bytes() == data), None)


def accepted_by(fixture: Path | None) -> tuple[str, ...]:
    readers = None if fixture is None else fixture.with_suffix(".readers")
    if readers is None or not readers.is_file():
        return DEFAULT_ACCEPTED
    return tuple(readers.read_text(encoding="utf-8").split())


def readers_to_report(accepted: tuple[str, ...], pin: str) -> tuple[str, ...] | None:
    """What the tool lists: every accepting reader unpinned, only the pin when it accepts, None when it does not."""
    if not pin:
        return accepted
    return (pin,) if pin in accepted else None


def readers_line(name: str, listed: tuple[str, ...]) -> str:
    return f"AdvHdReaders: {name} used={listed[0]} accepted={','.join(listed)}"


def entries_for(fixture: Path, reader: str) -> list[dict]:
    own = fixture.with_suffix(f".{reader}.json")
    return json.loads((own if own.is_file() else fixture.with_suffix(".json")).read_text(encoding="utf-8"))
