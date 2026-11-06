"""Fake VNTextPatch for AdvHD: `extractlocal <script_dir> <json_dir>`.

A `.ws2` whose bytes equal one of the `*.ws2` files in `FAKE_VNTEXTPATCH_KNOWN` gets that file's committed `.json`
(see `fake_advhd_readers` for the readers a fixture is accepted by). It prints the readers line the fork prints, and
honours the reader pinned in the `exe.config` named by `FAKE_VNTEXTPATCH_CONFIG` (none: unpinned). A pinned reader
that does not accept the script prints the real tool's failure line and writes no JSON, exit 0.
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

import fake_advhd_readers as readers

EMPTY = b"\x16\x00\x00\x64EMPTY"
FAILED = readers.FAILED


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
    config = os.environ.get("FAKE_VNTEXTPATCH_CONFIG")
    pin = readers.pinned(Path(config) if config else None)
    for script in sorted(script_dir.glob("*.ws2")):
        data = script.read_bytes()
        match = readers.fixture_for(known, data)
        if match is None and data != EMPTY:
            print(FAILED, flush=True)
            continue
        listed = readers.readers_to_report(readers.accepted_by(match), pin)
        if listed is None:
            print(FAILED, flush=True)
            continue
        print(readers.readers_line(script.name, listed), flush=True)
        entries = [] if match is None else readers.entries_for(match, listed[0])
        if match is not None:
            (json_dir / f"{script.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        print(f"Total lines: {len(entries)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
