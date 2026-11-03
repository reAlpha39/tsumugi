"""Fake `siglus-ssu` as a command line: the three calls an extraction makes, driven by a JSON plan.

`FAKE_SIGLUS_PLAN` names the plan file and `FAKE_SIGLUS_LOG` the file each call's argv is appended to, as one JSON
line per call. The plan's keys are the ones `tests/engines/siglus/conftest.py` documents.

The shapes here are the ones measured on 0.5.8: the `test` report's `results[0]` fields, the `Output: ...` and
`Extracted scenes: N` lines of `-x`, one absolute `.dat.csv` path per text map from `-m`, a CSV written UTF-8 with a
BOM, and the `key source` lines that every call reading the key prints.
"""

import csv
import json
import os
import sys
import time
from pathlib import Path

KEY = "00112233"
HEADER = ["index", "kind", "original", "replacement"]
STAMP = "20261103_120000"


def _log(argv: list[str]) -> None:
    path = os.environ.get("FAKE_SIGLUS_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(argv, ensure_ascii=False) + "\n")


def _fail(message: str, pck: str) -> int:
    print(f"{message}: {pck}", file=sys.stderr, flush=True)
    return 2


def _report(path: str, pck: str, plan: dict) -> int:
    """`test --report-json F P`: the round-trip report. `detail` defaults to what a good archive prints."""
    detail = plan.get("detail")
    if detail is None:
        detail = (f"profile={plan['profile']} same=79 text_only=0 real_diff=0 unavailable=0"
                  if "profile" in plan else "")
    result = {"path": pck, "status": plan.get("status", "PAYLOAD_SAME"), "detail": detail,
              "elapsed": 0.1, "timings": []}
    if "profile" in plan:
        result["profile"] = plan["profile"]  # absent, not null, when the plan has no profile
    Path(path).write_text(json.dumps({"decompile": False, "results": [result]}), encoding="utf-8")
    print(f"{pck}: {result['status']}", flush=True)
    return 0


def _unpack(pck: str, base: str, plan: dict) -> int:
    """`--const-profile N -x P B`: one `output_*` folder per `folders`, each with the plan's scenes beside the files
    the real tool writes."""
    if plan.get("fail") == "x":
        return _fail("cannot unpack", pck)
    scenes = plan.get("scenes", {})
    for k in range(plan.get("folders", 1)):
        folder = Path(base, f"output_{STAMP}_00000000{k}")
        folder.mkdir(parents=True, exist_ok=True)
        for stem, scene in scenes.items():
            target = folder / f"{stem}.ss"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(scene.get("ss", "").encode("cp932"))
            (folder / f"{stem}.dat").write_bytes(b"DAT")
        (folder / "暗号.dat").write_bytes(b"KEY")
        (folder / "Gameexe.ini").write_text("[Game]\n", encoding="cp932")
        (folder / "x.inc").write_text("// inc\n", encoding="cp932")
        print(f"Output: {folder}", flush=True)
        print(f"Extracted original sources: {len(scenes)}", flush=True)
        print(f"Extracted scenes: {len(scenes)}", flush=True)
    return 0


def _maps(folder: str, pck: str, plan: dict) -> int:
    """`--const-profile N -m F --angou P`: `<stem>.dat.csv` beside every `.dat` in F the plan names, one path each."""
    if plan.get("fail") == "m":
        return _fail("cannot write the text maps", pck)
    for stem, scene in plan.get("scenes", {}).items():
        if not Path(folder, f"{stem}.dat").is_file():
            continue
        target = Path(folder, f"{stem}.dat.csv")
        with target.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(HEADER)
            writer.writerows(scene.get("csv", []))
        print(str(target.resolve()), flush=True)
    return 0


def main(argv: list[str]) -> int:
    _log(argv)
    plan = json.loads(Path(os.environ["FAKE_SIGLUS_PLAN"]).read_text(encoding="utf-8"))
    if argv[:1] == ["test"]:
        time.sleep(float(plan.get("sleep", 0)))
        return _report(argv[argv.index("--report-json") + 1], argv[-1], plan)
    # The key lines come first, as the real tool prints them at the start of every call that reads the key.
    print(f"key source try: {KEY}", flush=True)
    print(f"key source accepted: {KEY}", flush=True)
    time.sleep(float(plan.get("sleep", 0)))
    time.sleep(float(plan.get("hang", 0)))  # a call that outlives its timeout, with the key already on the pipe
    profile = argv[argv.index("--const-profile") + 1]
    if str(plan.get("profile")) != profile:  # a wrong profile must fail loudly, never extract garbage
        return _fail(f"cannot use --const-profile {profile}: the archive's profile is {plan.get('profile')}",
                     argv[-1])
    if "-x" in argv:
        return _unpack(argv[argv.index("-x") + 1], argv[argv.index("-x") + 2], plan)
    if "-m" in argv:
        return _maps(argv[argv.index("-m") + 1], argv[argv.index("--angou") + 1], plan)
    return _fail(f"the fake siglus-ssu does not know {argv}", argv[-1])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
