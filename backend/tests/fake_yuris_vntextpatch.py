"""Fake VNTextPatch for Yu-ris scripts as a command line: `fake_yuris_vntextpatch.py extractlocal <ybn_dir> <json_dir>`.

The contract is `tests.fakes.fake_vntextpatch`'s, run in-process and printed the way the real tool prints it, so the
extraction job can drive it through its real stop-aware runner. FAKE_VNTEXTPATCH_SLEEP makes it sleep first."""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))  # `tests.fakes` and `app` live under backend/

from app.core.config import load_settings  # noqa: E402
from app.engines.kirikiri.scn import VNTEXTPATCH  # noqa: E402
from tests.fakes import fake_vntextpatch  # noqa: E402


def main() -> int:
    time.sleep(float(os.environ.get("FAKE_VNTEXTPATCH_SLEEP", "0")))
    try:
        done = fake_vntextpatch(load_settings(), VNTEXTPATCH, sys.argv[1:])
    except subprocess.CalledProcessError as e:
        print(f"{e.stdout or ''}{e.stderr or ''}", file=sys.stderr, flush=True)
        return e.returncode
    print(f"{done.stdout}{done.stderr}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
