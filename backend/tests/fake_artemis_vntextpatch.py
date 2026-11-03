"""Fake VNTextPatch for Artemis scripts: `fake_artemis_vntextpatch.py extractlocal <script_dir> <json_dir>`.

The scripts are the invented `.ast` format `tests.engines.artemis.helpers` renders, so no test holds text from a game.
`extractlocal` writes the JSON the real tool writes for a script it read, prints `Total lines: 0` and no JSON for a
stub, and prints the real tool's message for a script it cannot parse — the tool still exits 0, so a caller cannot go
by the exit code alone. `insertlocal` writes the patched script, and refuses a change in the speaker slot count by
printing `Translation type mismatch` and writing an empty file, exactly as measured.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))  # `tests` lives under backend/

from tests.engines.artemis.helpers import parse, render_written  # noqa: E402

NO_ATTRIBUTE = 'No "=" found after attribute name'
MISMATCH = "Translation type mismatch"


def _slots(entry: dict) -> int:
    return len(entry.get("names", [entry["name"]] if "name" in entry else []))


def extractlocal(script_dir: Path, json_dir: Path) -> int:
    for script in sorted(script_dir.glob("*.ast")):
        entries = parse(script.read_bytes())
        if entries is None:
            print(NO_ATTRIBUTE, flush=True)
        elif entries:
            (json_dir / f"{script.stem}.json").write_text(
                json.dumps(entries, ensure_ascii=False), encoding="utf-8"
            )
            print(f"Total lines: {len(entries)}", flush=True)
        else:
            print("Total lines: 0", flush=True)
    return 0


def insertlocal(script_dir: Path, json_dir: Path, out_dir: Path) -> int:
    for script in sorted(script_dir.glob("*.ast")):
        target = out_dir / script.name
        sidecar = json_dir / f"{script.stem}.json"
        if not sidecar.is_file():
            target.write_bytes(script.read_bytes())
            continue
        entries = json.loads(sidecar.read_text(encoding="utf-8"))
        source = parse(script.read_bytes()) or []
        if len(source) != len(entries) or any(_slots(a) != _slots(b) for a, b in zip(source, entries)):
            print(MISMATCH, flush=True)
            target.write_bytes(b"")
            continue
        target.write_bytes(render_written(entries))
        print(f"Total lines: {len(entries)}", flush=True)
    return 0


def main() -> int:
    time.sleep(float(os.environ.get("FAKE_VNTEXTPATCH_SLEEP", "0")))
    command, folders = sys.argv[1], [Path(arg) for arg in sys.argv[2:]]
    if command not in ("extractlocal", "insertlocal") or len(folders) not in (2, 3):
        print(f"unknown command {command}", file=sys.stderr)
        return 1
    for folder in folders:
        if not folder.is_dir():
            print(f"{folder} does not exist", file=sys.stderr)
            return 1
    return extractlocal(*folders) if command == "extractlocal" else insertlocal(*folders)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
