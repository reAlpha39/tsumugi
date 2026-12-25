"""Test doubles shared by the pipeline, jobs API and script tests."""

import json
import re
import shutil
import struct
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

from app.engines.kirikiri.scn import VNTEXTPATCH
from app.engines.yuris import ystb
from app.translation.context_evidence import CONTEXT_SYSTEM
from app.translation.runners import ChunkRequest, Reply, RunnerError, RunnerResult
from app.translation.speakers import SYSTEM_PREFIX
from tests.helpers.psb import build_psb

FAKE_YBN_MAGIC = b"FAKEYBN\n"
FAKE_YSC_MAGIC = b"YSCM"
# The script extensions the fake VNTextPatch reads, each with its own magic (the real tool dispatches on it).
FAKE_SCRIPTS = {".ybn": FAKE_YBN_MAGIC}
COMMAND_LIST = "ysc.ybn"  # Yu-ris: the command list a scenario is read with, from the script's own folder
# VNTextPatch's `MonospaceCharactersPerLine`, from the bundled `VNTextPatch.exe.config`: its writer breaks any
# message longer than this, including one it was not asked to change. The export turns it off; a test that wants
# the real tool's re-wrapping sets it back.
MONOSPACE_PER_LINE = 50
NAME_MARK = "\x01"  # prefixes a name record in the stand-in `YSTB` values, so a name survives a round trip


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
    """Test double for prepare jobs; returns answer(req) or raises if it returns a RunnerError. The Scan's
    speaker-naming call (its system text starts with SYSTEM_PREFIX) never reaches `answer`: it is kept in
    `naming_requests` (so `requests` holds only the Scan's own batches) and answered from `names` (number -> name;
    no replies, which leaves every tag unnamed, when it is None) or raises `naming_error`. The Context request
    (CONTEXT_SYSTEM) is kept apart the same way, in `context_requests`, and answered by `context` (default: a usable
    premise)."""

    author, name, model = "api:fake", "fake", "fake-model"
    chunk_size = 30

    def __init__(
        self,
        answer: Callable[[ChunkRequest], dict[int, Reply] | RunnerError],
        max_concurrency: int = 1,
        cost: float | None = None,
        names: dict[int, str] | None = None,
        naming_error: RunnerError | None = None,
        context: Callable[[ChunkRequest], dict[int, Reply] | RunnerError] | None = None,
    ):
        self.answer = answer
        self.context = context or (lambda req: {1: Reply("A premise.", "from the samples")})
        self.context_requests: list[ChunkRequest] = []
        self.cost = cost
        self.max_concurrency = max_concurrency
        self.names, self.naming_error = names, naming_error
        self.requests: list[ChunkRequest] = []
        self.naming_requests: list[ChunkRequest] = []

    def translate(self, req: ChunkRequest, on_retry=None) -> RunnerResult:
        if req.system.startswith(SYSTEM_PREFIX):
            self.naming_requests.append(req)
            if self.naming_error is not None:
                raise self.naming_error
            names = self.names or {}
            return RunnerResult({i: Reply(names[i], None) for i in req.line_ids if i in names}, 100, 20, 5, "fake-model")
        if req.system == CONTEXT_SYSTEM:
            self.context_requests.append(req)
            result = self.context(req)
        else:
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
                extra = {k: v for k, v in act.items() if k not in ("text", "note")}  # "ask", "new_form" pass through
            else:
                action = "keep"
                text = ""
                note = None
                extra = {}
            replies[i] = Reply(text, note, extra={**extra, "action": action})
        return RunnerResult(replies, 100, 20, 5, self.model)


class FakeFluencyRunner(FakeReviewRunner):
    """Test double for fluency stage; inherits FakeReviewRunner with fluency runner name and model."""

    name, model = "fake-fluency", "fake-fluency-model"


class FakeEscalateRunner(FakeReviewRunner):
    """Test double for escalate stage; inherits FakeReviewRunner with escalate runner name and model. Its default
    answer is a keep with no note."""

    name, model = "fake-escalate", "fake-escalate-model"


def fake_scn(entries: list[dict]) -> bytes:
    """A real `.scn` holding the entries: one scene, each line laid out as the games' own."""
    texts = []
    for entry in entries:
        message = entry["message"].replace("\r\n", "\\n")
        texts.append([entry.get("name"), [[None, message, len(message), message, message]], None, 0, {}])
    return build_psb({"scenes": [{"texts": texts}]})


def fake_ybn(entries: list[dict]) -> bytes:
    """A stand-in Yu-ris `.ybn` scenario: the same shape behind its own magic."""
    return FAKE_YBN_MAGIC + json.dumps(entries, ensure_ascii=False).encode("utf-8")


def fake_ystb(entries: list[dict], key: bytes = b"\x60\x5e\x41\x4a") -> bytes:
    """A real-shaped `YSTB`: the plain 32-byte header, an attribute descriptor whose own header holds the XOR key,
    then the attribute values, which from `0x20` on are XORed with that key as a rotating 4-byte pattern. The
    messages sit in the values, so a test can assert what a write actually put there."""
    body = b"".join(ystb_entry(e) for e in entries)
    values = b"\x00" * 4 + body  # a few bytes of leading opcodes, as a real scene has
    descriptor = b"\x00" * 16  # its header holds the key at +8, which is zero in the clear and so the key when XORed
    # magic, version, an unused word, the descriptor's offset, the values' offset and length, then two unused words
    header = struct.pack("<4s7i", b"YSTB", 0x1EE, 0, 0, len(descriptor), len(values), 0, 0)
    plain = header + descriptor + values
    return plain[:0x20] + bytes(b ^ key[i % 4] for i, b in enumerate(plain[0x20:]))


def ystb_raw(message: str) -> bytes:
    """A message as a `YSTB` stores it: cp932, its own line breaks as the tool's break bytes."""
    return b"\xef\xf0".join(part.encode("cp932") for part in message.split("\r\n"))


def ystb_entry(entry: dict) -> bytes:
    """One entry as the stand-in stores it: its name (if any) then its message, each NUL-terminated. The real format
    keeps the name in its own record; this keeps both so a name survives a round trip."""
    name = entry.get("name")
    head = b"" if name is None else NAME_MARK.encode() + ystb_raw(name) + b"\x00"
    return head + ystb_raw(entry.get("message", "")) + b"\x00"


def _rewrapped(message: str, width: int | None) -> bytes:
    """What the tool writes for a message: each of its own runs broken every `width` characters, as its writer does
    to every message it writes, changed or not. `None` leaves the message alone, which is what the export asks for."""
    if not width:
        return ystb_raw(message)
    return b"\xef\xf0".join(
        b"\xef\xf0".join(run[i:i + width].encode("cp932") for i in range(0, len(run), width))
        for run in message.split("\r\n"))


def _fake_scripts(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir()
                  if p.is_file() and p.suffix.lower() in FAKE_SCRIPTS and p.name.lower() != COMMAND_LIST)


def _ystb_entries(blob: bytes) -> list[dict]:
    """The entries a real-shaped `YSTB` holds, read the way the tool reads them: NUL-terminated records in the
    attribute values, a name record before the message when the entry has one. A stand-in for the tool's parser."""
    records = [r for r in ystb.values(blob).split(b"\x00")[1:] if r]  # the leading opcodes precede the first NUL
    entries: list[dict] = []
    pending: str | None = None
    for record in records:
        text = record.replace(b"\xef\xf0", b"\r\n").decode("cp932")
        if pending is not None:
            entries.append({"name": pending, "message": text})
            pending = None
        elif text.startswith(NAME_MARK):
            pending = text[len(NAME_MARK):]  # a name record: the next record is its message
        else:
            entries.append({"message": text})
    return entries


def _ystb_write(blob: bytes, entries: list[dict], width: int | None) -> bytes:
    """The script with `entries` written into its values, re-wrapped the way the tool re-wraps every message it
    writes. The descriptor and the sections before the values are carried through untouched, and only the values
    length in the header moves, as the real writer does."""
    key, offset, length = ystb._parse(blob)
    decoded = ystb.decode(blob)
    written = b"".join(_ystb_entry(e, width) for e in entries)
    body = decoded[offset:offset + 4] + written  # the leading opcodes stay, as the tool leaves them
    out = bytearray(decoded[:offset]) + body + decoded[offset + length:]
    struct.pack_into("<i", out, 0x14, len(body))
    return bytes(out[:0x20]) + bytes(b ^ key[i % 4] for i, b in enumerate(out[0x20:]))


def _ystb_entry(entry: dict, width: int | None) -> bytes:
    """One entry as the stand-in writes it, its records re-wrapped at `width` as the real writer re-wraps every
    message it writes, including one it was not asked to change."""
    name = entry.get("name")
    head = b"" if name is None else NAME_MARK.encode() + _rewrapped(name, width) + b"\x00"
    return head + _rewrapped(entry.get("message", ""), width) + b"\x00"


def _wrap_width(settings) -> int | None:
    """The tool's `MonospaceCharactersPerLine`, as the bundled config sets it; `None` when it has been turned off."""
    config = Path(settings.tool_dir) / f"{VNTEXTPATCH}.config"
    text = config.read_text(encoding="utf-8-sig") if config.is_file() else ""
    found = re.search(r'MonospaceCharactersPerLine"\s+value="(\d+)"', text)
    width = int(found[1]) if found else MONOSPACE_PER_LINE
    return None if width >= 1_000_000 else width


def fake_vntextpatch(settings, name, args, cwd=None):
    """A stand-in for `run_tool` honouring VNTextPatch v0.0.41's contract for `extractlocal` and `insertlocal`,
    over Yu-ris `.ybn` scripts. A missing folder is a hard failure (the real tool exits 1). A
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
        if magic == FAKE_YBN_MAGIC and raw.startswith(ystb.MAGIC):  # a real-shaped scenario: read its values
            try:
                entries = _ystb_entries(raw)
            except (ystb.YstbFormatError, ValueError):
                lines.append(f"Unable to read beyond the end of the stream. ({script.name})")
        elif not raw.startswith(magic):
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
        width = _wrap_width(settings)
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
            if script.read_bytes().startswith(ystb.MAGIC):
                target.write_bytes(_ystb_write(script.read_bytes(), translated, width))
            else:
                target.write_bytes(magic + json.dumps(translated, ensure_ascii=False).encode("utf-8"))
    else:
        raise fail(f"unknown command {command}")
    return subprocess.CompletedProcess([name, *args], 0, "\n".join(lines) + "\n", "")
