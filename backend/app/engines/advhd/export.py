"""AdvHD export: each staged script's translated messages written by VNTextPatch, then read back to prove they landed.

One `insertlocal` call per script: a batch reports one result for the whole folder, so a script it could not write
could not be named. The tool exits 0 either way (spec finding 3), so what it wrote is the only signal: every written
script is read back with `extractlocal` and compared entry by entry against what was asked for.

A message goes back through `markup.from_plain` with the tokens of that entry's own raw sidecar message, so a `%XS20`
code returns and a `《reading》` hint is dropped. A `<@…>` macro name is left alone: `ExportMessage.speaker` is None
there, and None writes no `name`.

The tool writes `" \\r\\n"` where the source had a break (spec finding 4). Task 0's spike on a real game proved the
game draws that as a plain break, so both sides normalise it away instead of fighting it.

The export runs a copy of the tool with `MonospaceCharactersPerLine` off (`yuris.adapter._nowrap_settings`), so a
message nobody translated is not re-wrapped behind the owner's back. The bundled folder is never touched.

The same copy pins the game's reader (`AdvHdReader`, stored by the extraction), so `insertlocal` and the read-back
`extractlocal` both use the reader that read the script's original. Unpinned, the read-back takes the first reader that
reaches the end of the written file, which may read it with fewer entries than were written.
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.core.config import Settings
from app.engines.advhd.markup import from_plain, to_plain
from app.engines.advhd.reader import READERS, is_readers_line, set_reader
from app.engines.base import ExportMessage, StaleExport
from app.engines.kirikiri import scn
from app.engines.yuris.adapter import _nowrap_settings


def export_scripts(
    settings: Settings, workdir: Path, messages: dict[str, list[ExportMessage]], out_dir: Path, reader: str | None
) -> list[Path]:
    """Write each script with a translated message to `out_dir/<stem>/<name>.ws2`, and return those paths.

    `messages` is keyed `<archive stem>/<entry name>`, the key the import staged the script under, so the folder the
    build repacks is the key's first segment. A script with no translated message is not written: its archive is not
    rebuilt and the game keeps the original. `reader` is the project's pinned reader; a project without one is refused
    before any tool runs (after the nothing-to-export check, which stays a `ValueError`).
    """
    rels = sorted(rel for rel, msgs in messages.items() if msgs)
    if not rels:
        raise ValueError("nothing to export")  # ValueError, not RuntimeError: the build route reads it as 409, like Siglus
    if reader not in READERS:
        raise RuntimeError("no AdvHD script reader is pinned for this project; extract again: "
                           "run Extract with bundled tools, then import")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    written: list[Path] = []
    nowrap, stage = _nowrap_settings(settings)  # once per export: the copy is the whole tool folder
    try:
        set_reader(nowrap.tool_dir / f"{scn.VNTEXTPATCH}.config", reader)  # the copy's config, before the first call
        for rel in rels:
            target = out_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            _write_one(nowrap, workdir, rel, messages[rel], target)
            written.append(target)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return written


def _write_one(settings: Settings, workdir: Path, rel: str, msgs: list[ExportMessage], target: Path) -> None:
    """One script: the replaced sidecar, one `insertlocal` call, the read-back, and only then the file in `out_dir`.

    The temporary folders hold exactly this script: `insertlocal` copies every input script it has no JSON for.
    """
    entries = _sidecar_entries(workdir / "source" / f"{rel}.json", rel, msgs)
    name = Path(rel).name
    with tempfile.TemporaryDirectory(dir=workdir) as tmp:
        script_dir, json_dir, out, back = (Path(tmp, part) for part in ("script", "json", "out", "back"))
        for folder in (script_dir, json_dir, out):  # the real tool fails when its output folder is missing
            folder.mkdir()
        shutil.copyfile(workdir / "source" / rel, script_dir / name)
        (json_dir / f"{Path(rel).stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        output = _insert(settings, rel, script_dir, json_dir, out)
        written = out / name
        if not written.is_file() or not written.stat().st_size:
            raise RuntimeError(f"VNTextPatch wrote no {name}: {_tool_message(output, {name})}")
        back.mkdir()
        _check_written(settings, rel, written, back, entries, msgs)
        target.write_bytes(written.read_bytes())  # only now: a script that failed the read-back leaves no file


def _insert(settings: Settings, rel: str, script_dir: Path, json_dir: Path, out: Path) -> str:
    """One `insertlocal` call, returning its output. It exits 0 whether or not it wrote anything."""
    try:
        proc = scn.run_tool(settings, scn.VNTEXTPATCH, ["insertlocal", str(script_dir), str(json_dir), str(out)])
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"VNTextPatch failed on {rel}: {e.stderr or e.stdout}") from e
    return f"{proc.stdout or ''}{proc.stderr or ''}"


def _check_written(
    settings: Settings, rel: str, written: Path, back: Path, entries: list[dict], msgs: list[ExportMessage]
) -> None:
    """Read the written script back and compare it with what was asked for: the same number of entries, and every
    translated one holding the message and name the export wrote."""
    try:
        proc = scn.run_tool(settings, scn.VNTEXTPATCH, ["extractlocal", str(written.parent), str(back)])
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"VNTextPatch could not read back {rel}: {e.stderr or e.stdout}") from e
    output = f"{proc.stdout or ''}{proc.stderr or ''}"
    path = back / f"{written.stem}.json"
    try:
        read = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        raise RuntimeError(f"VNTextPatch wrote {rel} and could not read it back: "
                           f"{_tool_message(output, {written.name})}") from None
    if not isinstance(read, list) or len(read) != len(entries):
        raise RuntimeError(f"VNTextPatch wrote {len(read) if isinstance(read, list) else 'no'} of {len(entries)} "
                           f"entries of {rel}")
    for m in msgs:
        got = read[m.ordinal]
        if _normalise(got.get("message", "")) != _normalise(entries[m.ordinal]["message"]):
            raise RuntimeError(f"VNTextPatch wrote no translation into {rel}: line {m.ordinal} is not in the script")
        if got.get("name") != entries[m.ordinal].get("name"):
            raise RuntimeError(f"VNTextPatch wrote the wrong name into {rel}: line {m.ordinal} is not in the script")


def _sidecar_entries(sidecar: Path, rel: str, msgs: list[ExportMessage]) -> list[dict]:
    """The staged sidecar's entries with the exported messages replaced. The hash is checked against the sidecar's own
    entry, before any replacing, so a source that changed since the import is a `StaleExport`, not a wrong write."""
    try:
        entries = json.loads(sidecar.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        raise RuntimeError(f"cannot read the {rel} sidecar; re-import the game") from None
    replaced = {}
    for m in msgs:
        entry = entries[m.ordinal] if 0 <= m.ordinal < len(entries) else None
        if entry is None or not isinstance(entry.get("message"), str) or \
                scn.entry_hash(entry.get("name"), entry["message"]) != m.source_hash:
            raise StaleExport(rel)
        speaker = {} if m.speaker is None else {"name": m.speaker}  # None leaves a macro or an unnamed entry alone
        replaced[m.ordinal] = {**entry, **speaker,
                               "message": from_plain(m.body, to_plain(entry["message"])[1])}
    return [replaced.get(i, entry) for i, entry in enumerate(entries)]


def _normalise(message: str) -> str:
    """Without the space the tool writes before a break: it is invisible in game (spec finding 4)."""
    return message.replace(" \r\n", "\r\n")


def _tool_message(output: str, filenames: set[str]) -> str:
    """The tool's own error line: its output lists the files it looked at before saying what went wrong. A copy of
    `extract._tool_message`, because that module imports this one's adapter and the import would cycle."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    reason = [line for line in lines if not line.endswith((".ws2", ".scn")) and line not in filenames
              and not is_readers_line(line)]
    return "; ".join(reason) or "VNTextPatch read no script"
