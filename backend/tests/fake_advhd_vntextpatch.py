"""Fake VNTextPatch for AdvHD: `extractlocal <script_dir> <json_dir>`.

A `.ws2` whose bytes equal one of the `*.ws2` files in `FAKE_VNTEXTPATCH_KNOWN` gets that file's committed `.json`.
`MAGIC + b"EMPTY"` prints `Total lines: 0` and writes no JSON: read fine, no strings. Anything else prints the real
tool's failure line and writes no JSON, and the tool still exits 0 — VNTextPatch reports a failure that way, so a
caller cannot go by the exit code alone. FAKE_VNTEXTPATCH_SLEEP makes it sleep first, so the job's Stop test has a
live process to kill.
"""
import json
import os
import sys
import time
from pathlib import Path

EMPTY = b"\x16\x00\x00\x64EMPTY"
FAILED = "Failed to read file"


def main() -> int:
    time.sleep(float(os.environ.get("FAKE_VNTEXTPATCH_SLEEP", "0")))
    command, script_dir, json_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if command != "extractlocal":
        print(f"unknown command {command}", file=sys.stderr)
        return 1
    for folder in (script_dir, json_dir):
        if not folder.is_dir():
            print(f"{folder} does not exist", file=sys.stderr)
            return 1
    known = Path(os.environ.get("FAKE_VNTEXTPATCH_KNOWN", "."))
    for script in sorted(script_dir.glob("*.ws2")):
        data = script.read_bytes()
        match = next((p for p in sorted(known.glob("*.ws2")) if p.read_bytes() == data), None)
        if match is not None:
            entries = json.loads(match.with_suffix(".json").read_text(encoding="utf-8"))
            (json_dir / f"{script.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            print(f"Total lines: {len(entries)}", flush=True)
        else:
            print("Total lines: 0" if data == EMPTY else FAILED, flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
