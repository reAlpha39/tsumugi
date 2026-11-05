"""A fake VNTextPatch for the AdvHD export tests: `insertlocal` writes `MAGIC + json(entries)` and `extractlocal` reads
that back, so a translation is provable without a bytecode writer.

Both subcommands return 0, as the real tool does even when it fails (`insertlocal` reports a failure in its output
only), so a caller that went by the exit code would see the same nothing here. `TRUNCATE` and `SKIP_WRITE` reproduce
the two writes the read-back exists for; `MANGLED` and `WRONG_NAME` reproduce a write that exits 0, keeps every
entry, and still loses a translation or a speaker name, which is what the per-entry comparisons exist for.
Finding 4 is reproduced as measured on a real game: every `\\r\\n` in a
message comes out as `" \\r\\n"`.
"""

import json
import subprocess
from pathlib import Path

MAGIC = b"\x16\x00\x00\x64FAKE"  # not a fixture script, so a written one is always recognisable
SPACE = " \r\n"  # what the real tool writes where the source had a break
UNTRANSLATED = "UNTRANSLATED"  # what `MANGLED` writes in place of every message

TRUNCATE = False  # write only the first entry, as a truncated write does
SKIP_WRITE = False  # write nothing at all
MANGLED = False  # write every entry, with the source message instead of the translation
WRONG_NAME = False  # write every entry, with a name that is not the speaker asked for


def run_tool(settings, name, args, cwd=None) -> subprocess.CompletedProcess:
    """The same signature as `scn.run_tool`, so a test can put one in place of the other."""
    command, *rest = args
    if command == "insertlocal":
        return _insert(*map(Path, rest))
    if command == "extractlocal":
        return _extract(*map(Path, rest))
    return subprocess.CompletedProcess(args, 1, "", f"unknown command {command}")


def read_back(path: Path) -> list[dict]:
    """What the fake `extractlocal` returns for a script the fake wrote."""
    return json.loads(path.read_bytes()[len(MAGIC):].decode("utf-8"))


def _insert(script_dir: Path, json_dir: Path, out_dir: Path) -> subprocess.CompletedProcess:
    out_dir.mkdir(parents=True, exist_ok=True)
    for script in sorted(script_dir.glob("*.ws2")):
        if SKIP_WRITE:
            continue
        sidecar = json_dir / f"{script.stem}.json"
        if not sidecar.is_file():  # a script with no JSON is copied through, as the real tool does
            (out_dir / script.name).write_bytes(script.read_bytes())
            continue
        entries = json.loads(sidecar.read_bytes().decode("utf-8-sig"))
        if TRUNCATE:
            entries = entries[:1]
        written = [{**e, "message": e["message"].replace("\r\n", SPACE)} for e in entries]
        if MANGLED:  # every entry kept, the message replaced: what a tool that ignored the translation writes
            written = [{**w, "message": UNTRANSLATED} for w in written]
        if WRONG_NAME:
            written = [{**w, "name": "someone else"} for w in written]
        (out_dir / script.name).write_bytes(MAGIC + json.dumps(written, ensure_ascii=False).encode("utf-8"))
    return subprocess.CompletedProcess(["insertlocal"], 0, "", "")


def _extract(script_dir: Path, json_dir: Path) -> subprocess.CompletedProcess:
    json_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for script in sorted(script_dir.glob("*.ws2")):
        if not script.read_bytes().startswith(MAGIC):
            lines.append("Failed to read file")
            continue
        entries = read_back(script)
        (json_dir / f"{script.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        lines.append(f"Total lines: {len(entries)}")
    return subprocess.CompletedProcess(["extractlocal"], 0, "\n".join(lines), "")
