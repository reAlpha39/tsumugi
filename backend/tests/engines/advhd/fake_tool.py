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

from tests import fake_advhd_readers as readers

FIXTURES = Path(__file__).parents[2] / "fixtures/advhd"
CONFIG = "VNTextPatch/VNTextPatch.exe.config"
MAGIC = b"\x16\x00\x00\x64FAKE"  # not a fixture script, so a written one is always recognisable
SPACE = " \r\n"  # what the real tool writes where the source had a break
UNTRANSLATED = "UNTRANSLATED"  # what `MANGLED` writes in place of every message

TRUNCATE = False  # write only the first entry, as a truncated write does
SKIP_WRITE = False  # write nothing at all
MANGLED = False  # write every entry, with the source message instead of the translation
WRONG_NAME = False  # write every entry, with a name that is not the speaker asked for
WRITTEN_ACCEPTED = ("cp932-3",)  # the readers that reach the end of a script the fake wrote
SHORT_READER = "cp932-2"  # reads one entry fewer than the script holds (the real `scene_A15`: 101 of 106)


def run_tool(settings, name, args, cwd=None) -> subprocess.CompletedProcess:
    """The same signature as `scn.run_tool`, so a test can put one in place of the other."""
    command, *rest = args
    pin = readers.pinned(Path(settings.tool_dir) / CONFIG)  # the copy's config, as the real tool reads its own
    if command == "insertlocal":
        return _insert(*map(Path, rest), pin=pin)
    if command == "extractlocal":
        return _extract(*map(Path, rest), pin=pin)
    return subprocess.CompletedProcess(args, 1, "", f"unknown command {command}")


def read_back(path: Path) -> list[dict]:
    """What the fake `extractlocal` returns for a script the fake wrote."""
    return json.loads(path.read_bytes()[len(MAGIC):].decode("utf-8"))


def _insert(script_dir: Path, json_dir: Path, out_dir: Path, pin: str = "") -> subprocess.CompletedProcess:
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for script in sorted(script_dir.glob("*.ws2")):
        # a source that is no fixture is read by `cp932-3`, as every script was before readers were told apart
        listed = readers.readers_to_report(readers.accepted_by(readers.fixture_for(FIXTURES, script.read_bytes())), pin)
        if listed is None:  # the pinned reader cannot read the original: the real tool writes nothing
            lines.append(readers.FAILED)
            continue
        lines.append(readers.readers_line(script.name, listed))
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
    return subprocess.CompletedProcess(["insertlocal"], 0, "\n".join(lines), "")


def _extract(script_dir: Path, json_dir: Path, pin: str = "") -> subprocess.CompletedProcess:
    json_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for script in sorted(script_dir.glob("*.ws2")):
        listed = readers.readers_to_report(WRITTEN_ACCEPTED, pin)
        if not script.read_bytes().startswith(MAGIC) or listed is None:
            lines.append(readers.FAILED)
            continue
        lines.append(readers.readers_line(script.name, listed))
        entries = read_back(script)
        if listed[0] == SHORT_READER:
            entries = entries[:-1]
        (json_dir / f"{script.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        lines.append(f"Total lines: {len(entries)}")
    return subprocess.CompletedProcess(["extractlocal"], 0, "\n".join(lines), "")
