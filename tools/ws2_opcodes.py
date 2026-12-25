"""Print the opcode table inside an AdvHD game's program where it differs from ours.

A script holding an opcode our table lacks cannot be read; the import names it
(`Opcode 0x8D at 0x724 is not in the operand table`). The game's program holds the shape of every opcode it runs, so
it is looked up there, not guessed.

Our table is `backend/app/engines/advhd/opcodes_table.json`; this compares version 3 of it. To add an opcode, edit that
file, restart the server, then import the game again.

Usage (from the repo root):

    python tools/ws2_opcodes.py path/to/AdvHD.exe

A shape has one letter per operand: `b` 1 byte, `h` 2 bytes, `i` a 4-byte number, `a` a 4-byte address, `f` a float,
`s` a string, and `x*` a 1-byte count with that many `x`. The program does not say whether a 4-byte number is an
address, so it prints as `?`: decide before adding it. `-` means that side lacks the opcode. A packed program cannot be
read.
"""

import argparse
import json
import struct
import sys
from pathlib import Path

TABLE_PATH = Path(__file__).resolve().parents[1] / "backend/app/engines/advhd/opcodes_table.json"
# the shape of opcode 0x01 as the program stores it; the pointer to it is the table's second slot
ANCHOR = bytes.fromhex("0001050404ff")
LETTERS = {0: "b", 1: "h", 2: "h", 3: "?", 4: "?", 5: "f", 6: "s", 9: "s", 10: "s"}
COUNTED, SKIPPED, END = 7, 8, b"\xff"
LONGEST = 60  # more bytes than any opcode's shape: the pointer leads somewhere else


class Program:
    """A PE file, 32 or 64 bit: its pointers and where they land in the file."""

    def __init__(self, data: bytes):
        self.data = data
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        count, optional_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
        optional = pe + 24
        wide = struct.unpack_from("<H", data, optional)[0] == 0x20B
        self.pointer = struct.Struct("<Q" if wide else "<I")
        self.base = self.pointer.unpack_from(data, optional + (24 if wide else 28))[0]
        first = optional + optional_size
        # (virtual size, virtual address, size in the file, offset in the file) of each section
        self.sections = [struct.unpack_from("<IIII", data, at + 8) for at in range(first, first + 40 * count, 40)]

    def address(self, offset: int) -> int | None:
        for _, virtual, size, raw in self.sections:
            if raw <= offset < raw + size:
                return self.base + virtual + offset - raw
        return None

    def offset(self, address: int) -> int | None:
        for _, virtual, size, raw in self.sections:
            if self.base + virtual <= address < self.base + virtual + size:
                return raw + address - self.base - virtual
        return None


def shape(raw: bytes) -> str:
    """One entry of the program's table in our letters."""
    if len(raw) > LONGEST or any(kind > max(LETTERS) for kind in raw):
        return f"unreadable ({raw[:12].hex()})"
    found, star = "", ""
    for kind in raw:
        if kind == SKIPPED:
            continue
        if kind == COUNTED:
            star = "*"
            continue
        found, star = found + LETTERS[kind] + star, ""
    return found


def read_table(data: bytes) -> dict[int, str]:
    """Opcode -> shape, or nothing when the file holds no table we can find."""
    if data[:2] != b"MZ":
        return {}
    try:
        program = Program(data)
        anchor = data.find(ANCHOR)
        address = program.address(anchor) if anchor >= 0 else None
        pointer_at = data.find(program.pointer.pack(address)) if address else -1
        if pointer_at < 0:
            return {}
        start = pointer_at - program.pointer.size
        table = {}
        for opcode in range(256):
            entry = program.offset(program.pointer.unpack_from(data, start + opcode * program.pointer.size)[0])
            if entry is not None and (stop := data.find(END, entry)) >= 0:
                table[opcode] = shape(data[entry:stop])
        return table
    except struct.error:  # cut off, or not the PE file it says it is
        return {}


def differences(ours: dict[int, str], program: dict[int, str]) -> list[str]:
    """One line per opcode that differs or that one side lacks."""

    def loose(text: str | None) -> str | None:
        return None if text is None else text.replace("i", "?").replace("a", "?")

    def shown(text: str | None) -> str:
        return {None: "-", "": "(none)"}.get(text, text)

    return [
        f"{opcode:02X}  ours: {shown(ours.get(opcode))}  program: {shown(program.get(opcode))}"
        for opcode in sorted(ours.keys() | program.keys())
        if loose(ours.get(opcode)) != loose(program.get(opcode))
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare an AdvHD program's opcode table with ours.")
    parser.add_argument("program", type=Path, help="the game's .exe")
    args = parser.parse_args(argv)

    try:
        data = args.program.read_bytes()
        table = json.loads(TABLE_PATH.read_text(encoding="utf-8"))["3"]
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(f"cannot read: {e}") from e
    program = read_table(data)
    if not program:
        print(f"no operand table in {args.program}; is it packed?", file=sys.stderr)
        return 1
    ours = {int(opcode, 16): text for opcode, text in table.items()}
    lines = differences(ours, program)
    print(*lines, f"{len(lines)} differ; the program has {len(program)} opcodes, our table {len(ours)}", sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
