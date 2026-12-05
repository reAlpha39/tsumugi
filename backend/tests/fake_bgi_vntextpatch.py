"""Fake VNTextPatch for BGI scripts: `fake_bgi_vntextpatch.py extractlocal <scn_dir> <json_dir>`.

A `.bgi` whose bytes equal one of the `*.bgi` files in `FAKE_VNTEXTPATCH_KNOWN` gets that file's committed `*.json`,
exactly as the real tool produced it. `MAGIC + b"EMPTY"` prints `Total lines: 0` and writes no JSON: read fine, no
strings. Anything else prints the real tool's disassembler message and writes no JSON, and the tool still exits 0 —
VNTextPatch reports a crash that way, so a caller cannot go by the exit code alone.
"""
import json
import os
import sys
from pathlib import Path

MAGIC = b"BurikoCompiledScript"
EMPTY = MAGIC + b"EMPTY"
CRASH = "Opcode 0x020D at 0x724 is not in the operand table"  # what VNTextPatch prints since 2026-12-05


def main() -> int:
    command, scn_dir, json_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if command != "extractlocal":
        print(f"unknown command {command}", file=sys.stderr)
        return 1
    for folder in (scn_dir, json_dir):
        if not folder.is_dir():
            print(f"{folder} does not exist", file=sys.stderr)
            return 1
    known = Path(os.environ.get("FAKE_VNTEXTPATCH_KNOWN", "."))
    for script in sorted(scn_dir.glob("*.bgi")):
        data = script.read_bytes()
        match = next((p for p in sorted(known.glob("*.bgi")) if p.read_bytes() == data), None)
        if match is not None:
            entries = json.loads(match.with_suffix(".json").read_text(encoding="utf-8"))
            (json_dir / f"{script.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            print(f"Total lines: {len(entries)}", flush=True)
        else:
            print("Total lines: 0" if data == EMPTY else CRASH, flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
