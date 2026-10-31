"""Fake VNTextPatch: `fake_vntextpatch.py extractlocal <scn_dir> <json_dir>`, same contract as
`fakes.fake_vntextpatch`: FAKE_SCN_MAGIC then JSON entries; no JSON for an empty list; exit 1 on a
non-PSB file. FAKE_VNTEXTPATCH_SLEEP makes it sleep first."""
import json
import os
import sys
import time
from pathlib import Path

MAGIC = b"FAKESCN\n"


def main() -> int:
    time.sleep(float(os.environ.get("FAKE_VNTEXTPATCH_SLEEP", "0")))
    command, scn_dir, json_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if command != "extractlocal":
        print(f"unknown command {command}", file=sys.stderr)
        return 1
    for folder in (scn_dir, json_dir):
        if not folder.is_dir():
            print(f"{folder} does not exist", file=sys.stderr)
            return 1
    for scn in sorted(scn_dir.glob("*.scn")):
        data = scn.read_bytes()
        if not data.startswith(MAGIC):
            print(f"{scn.name} is not a PSB file", file=sys.stderr)
            return 1
        entries = json.loads(data[len(MAGIC):])
        if entries:
            (json_dir / f"{scn.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
