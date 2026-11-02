"""Test doubles shared by the pipeline, jobs API and `.scn` tests."""

import json
import shutil
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

from app.engines.kirikiri.scn import VNTEXTPATCH
from app.translation.runners import ChunkRequest, Reply, RunnerError, RunnerResult
from app.translation.speakers import SYSTEM_PREFIX

FAKE_SCN_MAGIC = b"FAKESCN\n"
FAKE_YBN_MAGIC = b"FAKEYBN\n"
FAKE_YSC_MAGIC = b"YSCM"
# The script extensions the fake VNTextPatch reads, each with its own magic (the real tool dispatches on it).
FAKE_SCRIPTS = {".scn": FAKE_SCN_MAGIC, ".ybn": FAKE_YBN_MAGIC}
COMMAND_LIST = "ysc.ybn"  # Yu-ris: the command list a scenario is read with, from the script's own folder


class FakeRunner:
    """Answers a chunk with `EN{id}` per line id. The speaker-naming call (its system text starts with SYSTEM_PREFIX)
    is answered from `names` (number -> name; no replies when it is None) and kept in `naming_requests`, so `requests`
    holds only the chunk requests."""

    author, name, model, max_concurrency = "api:fake", "fake", "fake-model", 2
    chunk_size = 30

    def __init__(self, drop=(), retries=0, names: dict[int, str] | None = None, naming_cost: float | None = None):
        self.drop, self.retries, self.names, self.naming_cost = set(drop), retries, names, naming_cost
        self.requests, self.naming_requests = [], []

    def translate(self, req, on_retry=None):
        naming = req.system.startswith(SYSTEM_PREFIX)
        (self.naming_requests if naming else self.requests).append(req)
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        if naming:
            names = self.names or {}
            replies = {i: Reply(names[i], None) for i in req.line_ids if i in names and i not in self.drop}
            return RunnerResult(replies, 100, 20, 5, "fake-model", self.naming_cost)
        else:
            replies = {i: Reply(f"EN{i}", f"note {i}") for i in req.line_ids if i not in self.drop}
        return RunnerResult(replies, 100, 20, 5, "fake-model")


class FlakyRunner(FakeRunner):
    """Fails call-by-call via a callback; answers like FakeRunner when the callback returns None."""

    def __init__(self, fail: Callable[[ChunkRequest, int], str | None], **kw):
        super().__init__(**kw)
        self.fail = fail

    def translate(self, req, on_retry=None):
        naming = req.system.startswith(SYSTEM_PREFIX)
        if naming:
            return super().translate(req, on_retry)
        self.requests.append(req)
        call_number = len(self.requests)
        reason = self.fail(req, call_number)
        if reason is not None:
            raise RunnerError(f"boom {call_number}", reason=reason, detail="raw text")
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        replies = {i: Reply(f"EN{i}", f"note {i}") for i in req.line_ids if i not in self.drop}
        return RunnerResult(replies, 100, 20, 5, "fake-model")


class PrepareRunner:
    """Test double for prepare jobs; returns answer(req) or raises if it returns a RunnerError."""

    author, name, model = "api:fake", "fake", "fake-model"
    chunk_size = 30

    def __init__(
        self, answer: Callable[[ChunkRequest], dict[int, Reply] | RunnerError], max_concurrency: int = 1, cost: float | None = None
    ):
        self.answer = answer
        self.cost = cost
        self.max_concurrency = max_concurrency
        self.requests: list[ChunkRequest] = []

    def translate(self, req: ChunkRequest, on_retry=None) -> RunnerResult:
        self.requests.append(req)
        result = self.answer(req)
        if isinstance(result, RunnerError):
            raise result
        return RunnerResult(result, 100, 20, 5, "fake-model", self.cost)


class FakeReviewRunner:
    """Test double for review stage; answers {"action": "keep"} per id unless
    actions[id] gives {"action", "text", "note"}; records requests."""

    author, name, model, max_concurrency = "api:fake", "fake-review", "fake-review-model", 2
    chunk_size = 30

    def __init__(
        self,
        actions: dict[int, dict] | None = None,
        *,
        drop: Iterable[int] = (),
        retries: int = 0,
        fail: Callable[[ChunkRequest, int], str | None] | None = None,
    ):
        self.actions = actions or {}
        self.drop = set(drop)
        self.retries = retries
        self.fail = fail
        self.requests: list[ChunkRequest] = []

    def translate(self, req: ChunkRequest, on_retry=None) -> RunnerResult:
        self.requests.append(req)
        if self.fail is not None:
            reason = self.fail(req, len(self.requests))
            if reason is not None:
                raise RunnerError(f"boom {len(self.requests)}", reason=reason, detail="raw text")
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        replies: dict[int, Reply] = {}
        for i in req.line_ids:
            if i in self.drop:
                continue
            act = self.actions.get(i)
            if act is not None:
                action = act.get("action", "keep")
                text = act.get("text", "")
                note = act.get("note")
            else:
                action = "keep"
                text = ""
                note = None
            replies[i] = Reply(text, note, extra={"action": action})
        return RunnerResult(replies, 100, 20, 5, self.model)


class FakeFluencyRunner(FakeReviewRunner):
    """Test double for fluency stage; inherits FakeReviewRunner with fluency runner name and model."""

    name, model = "fake-fluency", "fake-fluency-model"


class FakeEscalateRunner(FakeReviewRunner):
    """Test double for escalate stage; inherits FakeReviewRunner with escalate runner name and model. Its default
    answer is a keep with no note."""

    name, model = "fake-escalate", "fake-escalate-model"


def fake_scn(entries: list[dict]) -> bytes:
    """A stand-in `.scn`: the magic, then the entries VNTextPatch would extract, as UTF-8 JSON."""
    return FAKE_SCN_MAGIC + json.dumps(entries, ensure_ascii=False).encode("utf-8")


def fake_ybn(entries: list[dict]) -> bytes:
    """A stand-in Yu-ris `.ybn` scenario: the same shape behind its own magic."""
    return FAKE_YBN_MAGIC + json.dumps(entries, ensure_ascii=False).encode("utf-8")


def _fake_scripts(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir()
                  if p.is_file() and p.suffix.lower() in FAKE_SCRIPTS and p.name.lower() != COMMAND_LIST)


def fake_vntextpatch(settings, name, args, cwd=None):
    """A stand-in for `run_tool` honouring VNTextPatch v0.0.41's contract for `extractlocal` and `insertlocal`,
    over `.scn` and Yu-ris `.ybn` scripts alike. A missing folder is a hard failure (the real tool exits 1). A
    Yu-ris batch whose `ysc.ybn` is missing or unreadable, and a script whose magic it does not know, print an
    error line and exit **0** with no JSON, exactly as the real tool does, so `Total lines:` on stdout is the only
    sign a script was parsed. `insertlocal` works from the input scripts: each gets its JSON's entries or, with no
    JSON, is copied unchanged; a JSON with no script writes nothing."""
    assert name == VNTEXTPATCH

    def fail(reason):
        return subprocess.CalledProcessError(1, [name, *args], "", reason)

    command, *folders = args
    scn_dir, json_dir, *out = (Path(f) for f in folders)
    for folder in (scn_dir, json_dir, *out):
        if not folder.is_dir():
            raise fail(f"{folder} does not exist")
    scripts = _fake_scripts(scn_dir)
    lines: list[str] = []
    if any(s.suffix.lower() == ".ybn" for s in scripts):
        command_list = scn_dir / COMMAND_LIST
        if not command_list.is_file():
            lines.append(f"Could not find {command_list}")
        elif not command_list.read_bytes().startswith(FAKE_YSC_MAGIC):
            lines.append(f"Unable to read beyond the end of the stream. ({command_list.name})")
    parsed: list[tuple[Path, list[dict]]] = []
    for script in scripts:
        magic = FAKE_SCRIPTS[script.suffix.lower()]
        raw = script.read_bytes()
        entries = None
        if not raw.startswith(magic):
            lines.append(f"{script.name} is not a script file")
        elif lines:  # the command list already failed: the real tool reads no further script
            continue
        else:
            try:
                entries = json.loads(raw[len(magic):])
            except ValueError:
                lines.append(f"Unable to read beyond the end of the stream. ({script.name})")
        if entries is not None:
            parsed.append((script, entries))
    if command == "extractlocal":
        for script, entries in parsed:
            if entries:
                (json_dir / f"{script.stem}.json").write_text(json.dumps(entries, ensure_ascii=False),
                                                              encoding="utf-8")
        if not lines:
            lines.append(f"Total lines: {sum(len(entries) for _, entries in parsed)}")
    elif command == "insertlocal":
        for script, entries in parsed:
            target = out[0] / script.name
            path = json_dir / f"{script.stem}.json"
            if not path.is_file():
                shutil.copyfile(script, target)
                continue
            translated = json.loads(path.read_text(encoding="utf-8"))
            if len(translated) < len(entries):  # the real tool prints this and leaves a 0-byte script behind
                lines.append("Not enough lines in translated script")
                target.write_bytes(b"")
                continue
            magic = FAKE_SCRIPTS[script.suffix.lower()]
            target.write_bytes(magic + json.dumps(translated, ensure_ascii=False).encode("utf-8"))
    else:
        raise fail(f"unknown command {command}")
    return subprocess.CompletedProcess([name, *args], 0, "\n".join(lines) + "\n", "")
