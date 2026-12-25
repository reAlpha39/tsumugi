"""Walk BGI (EthornellV1) scripts with the server's opcode table and report what it cannot read.

A script holding an opcode the table lacks cannot be read, so it goes untranslated: the extraction log names the first
such opcode (`Opcode 0x020D at 0x724 is not in the operand table`). This sweeps a whole folder for them and, with
`--solve`, suggests operand shapes.

The table is `backend/app/engines/bgi/opcodes_table.json`. To add an opcode, edit that file,
restart the server, then extract the game again.

Usage (from the repo root):

    python tools/bgi_opcodes.py path/to/script.bgi
    python tools/bgi_opcodes.py path/to/dump-folder
    python tools/bgi_opcodes.py path/to/script.bgi --solve

`--solve` searches operand shapes (none, and 0 to 4 of i/h/c/m, plus z) for the ones that walk the script to its
terminator. That is a lead, not proof: several shapes often walk clean, so pick one, add it to the table, restart the
server, then extract the game again and check the scene in game.
"""

import argparse
import itertools
import json
import struct
import sys
from pathlib import Path

MAGIC = b"BurikoCompiledScriptVer1.00\0"
TABLE_PATH = Path(__file__).resolve().parents[1] / "backend/app/engines/bgi/opcodes_table.json"
# opcodes with a reader of their own: 0x0003 reads a string address; the rest read nothing
SPECIALIZED = {0x0003: "m", 0x001C: "", 0x0140: "", 0x0143: "", 0x0160: ""}
SIZES = {"h": 2, "i": 4, "c": 4, "m": 4}


def load_snapshot(path: Path = TABLE_PATH) -> dict[int, str]:
    """The table the server reads scripts with."""
    try:
        return {int(op, 16): template for op, template in json.loads(path.read_text(encoding="utf-8")).items()}
    except (OSError, ValueError) as e:
        raise SystemExit(f"cannot read {path}: {e}") from e


def walk(data: bytes, templates: dict[int, str], extra: dict[int, str] | None = None) -> dict:
    """Walk the script the way `app.engines.bgi.script` does.

    Returns `status` ("clean", "unknown", "truncated", "bad", "not a script" or "loop"), the offending opcode and
    offset, and the code length; a clean walk also carries its jump targets, string operands and instruction starts.
    """
    extra = extra or {}
    if not data.startswith(MAGIC):
        return {"status": "not a script", "opcode": None, "offset": 0, "code_length": None}
    if len(data) <= len(MAGIC) + 4:
        return {"status": "truncated", "opcode": None, "offset": 0, "code_length": None}
    (header_size,) = struct.unpack_from("<i", data, len(MAGIC))
    code = len(MAGIC) + header_size
    pos, largest = code, 0
    starts, jumps, strings = set(), [], []
    for _ in range(10_000_000):
        if pos + 4 > len(data):
            return {"status": "truncated", "opcode": None, "offset": pos - code, "code_length": pos - code}
        starts.add(pos - code)
        (opcode,) = struct.unpack_from("<i", data, pos)
        pos += 4
        if opcode in extra:  # "" is a real answer (no operands), so it must not fall through
            template = extra[opcode]
        else:
            template = SPECIALIZED[opcode] if opcode in SPECIALIZED else templates.get(opcode)
        if template is None:
            return {"status": "unknown", "opcode": opcode, "offset": pos - 4 - code, "code_length": None}
        for name in template:
            if name == "z":
                end = data.find(b"\x00", pos)
                if end < 0:
                    return {"status": "truncated", "opcode": opcode, "offset": pos - code, "code_length": None}
                pos = end + 1
                continue
            if name not in SIZES or pos + SIZES[name] > len(data):
                return {"status": "bad", "opcode": opcode, "offset": pos - code, "code_length": None}
            if name in "cm":
                (address,) = struct.unpack_from("<i", data, pos)
                if name == "c":
                    largest = max(largest, address)  # only ReadCodeAddress feeds the end-of-code rule
                    jumps.append(address)
                else:
                    strings.append(address)
            pos += SIZES[name]
        if (opcode == 0x001B or opcode == 0x00F4) and largest < pos - code:
            return {
                "status": "clean",
                "opcode": None,
                "offset": pos - code,  # where the string pool starts
                "code_length": pos - code,
                "jumps": jumps,
                "strings": strings,
                "starts": starts,
            }
    return {"status": "loop", "opcode": None, "offset": pos - code, "code_length": None}


def shapes():
    for size in range(0, 5):
        for combination in itertools.product("ichm", repeat=size):
            yield "".join(combination)
    for size in range(1, 4):
        for combination in itertools.product("ichmz", repeat=size):
            if "z" in combination:
                yield "".join(combination)


def solve(data: bytes, templates: dict[int, str], opcode: int) -> tuple[list[str], set[int]]:
    """Operand shapes for `opcode` that walk this script to its terminator, and the opcodes the others stop at.

    A script can hold more than one opcode the table lacks; then no shape walks it clean and the second column says
    which opcode to solve next.
    """
    found, stopped_at = [], set()
    for shape in shapes():
        result = walk(data, templates, {opcode: shape})
        if result["status"] == "clean":
            found.append(shape)
        elif result["opcode"] is not None:
            stopped_at.add(result["opcode"])
    return found, stopped_at


def report(path: Path, templates: dict[int, str], search: bool) -> bool:
    """Print one script's result; True when it walks clean."""
    result = walk(path.read_bytes(), templates)
    if result["status"] == "clean":
        jumps, strings, starts = result["jumps"], result["strings"], result["starts"]
        stray = [j for j in jumps if j not in starts]
        print(f"{path.name}\tclean\tcode {result['code_length']:#x}, {len(jumps)} jumps, {len(strings)} strings"
              f"{f', {len(stray)} jump targets off an instruction start!' if stray else ''}")
        return True
    if result["status"] == "unknown":
        print(f"{path.name}\tunknown opcode {result['opcode']:#06x} at {result['offset']:#x}")
        if search:
            found, stopped_at = solve(path.read_bytes(), templates, result["opcode"])
            if found:
                print(f"\tshapes that walk clean ({len(found)}): {', '.join(repr(s) for s in found[:8])}")
            else:
                real = sorted(code for code in stopped_at if 0 < code < 0x10000)
                others = ", ".join(f"{code:#06x}" for code in real[:4]) or "opcodes outside the game's range"
                print(f"\tno shape walks the whole script clean; the rest stop at {others} too"
                      " (solve one opcode at a time)")
        return False
    print(f"{path.name}\t{result['status']} at {result['offset']:#x}")
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Walk BGI scripts and report opcodes the table lacks.")
    parser.add_argument("scripts", type=Path, help="a .bgi script or a folder of them")
    parser.add_argument("--solve", action="store_true", help="also search operand shapes for an unknown opcode")
    args = parser.parse_args(argv)

    templates = load_snapshot()
    paths = [args.scripts] if args.scripts.is_file() else sorted(args.scripts.glob("*.bgi"))
    if not paths:
        raise SystemExit(f"no .bgi scripts in {args.scripts}")
    clean = sum(report(path, templates, args.solve) for path in paths)
    print(f"\n{clean} of {len(paths)} scripts walk clean")
    return 0 if clean == len(paths) else 1


if __name__ == "__main__":
    sys.exit(main())
