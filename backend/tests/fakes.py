"""Test doubles shared by the pipeline, jobs API and `.scn` tests."""

import json
import shutil
import subprocess
from pathlib import Path

from app.engines.kirikiri.scn import VNTEXTPATCH
from app.translation.runners import Reply, RunnerResult

FAKE_SCN_MAGIC = b"FAKESCN\n"


class FakeRunner:
    author, name, model, max_concurrency = "api:fake", "fake", "fake-model", 2

    def __init__(self, drop=(), retries=0):
        self.drop, self.retries, self.requests = set(drop), retries, []

    def translate(self, req, on_retry=None):
        self.requests.append(req)
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        replies = {i: Reply(f"EN{i}", f"note {i}") for i in req.line_ids if i not in self.drop}
        return RunnerResult(replies, 100, 20, 5, "fake-model")


def fake_scn(entries: list[dict]) -> bytes:
    """A stand-in `.scn`: the magic, then the entries VNTextPatch would extract, as UTF-8 JSON."""
    return FAKE_SCN_MAGIC + json.dumps(entries, ensure_ascii=False).encode("utf-8")


def fake_vntextpatch(settings, name, args, cwd=None):
    """A stand-in for `run_tool` that honours VNTextPatch's folder and JSON contract for `extractlocal`
    and `insertlocal`. Like the real tool it fails on a missing folder (output ones too), on a file that
    isn't a `.scn`, writes no JSON for a script without strings, and copies an input script with no JSON
    to `insertlocal`'s output unchanged."""
    assert name == VNTEXTPATCH

    def fail(reason):
        return subprocess.CalledProcessError(1, [name, *args], "", reason)

    command, *folders = args
    scn_dir, json_dir, *out = (Path(f) for f in folders)
    for folder in (scn_dir, json_dir, *out):
        if not folder.is_dir():
            raise fail(f"{folder} does not exist")
    if command == "extractlocal":
        for scn in sorted(scn_dir.glob("*.scn")):
            data = scn.read_bytes()
            if not data.startswith(FAKE_SCN_MAGIC):
                raise fail(f"{scn.name} is not a PSB file")
            entries = json.loads(data[len(FAKE_SCN_MAGIC) :])
            if entries:
                (json_dir / f"{scn.stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    elif command == "insertlocal":
        for path in sorted(json_dir.glob("*.json")):
            entries = json.loads(path.read_text(encoding="utf-8"))
            (out[0] / f"{path.stem}.scn").write_bytes(fake_scn(entries))
        for scn in sorted(scn_dir.glob("*.scn")):  # an input script with no JSON is copied unchanged
            if not (json_dir / f"{scn.stem}.json").is_file():
                shutil.copyfile(scn, out[0] / scn.name)
    else:
        raise fail(f"unknown command {command}")
