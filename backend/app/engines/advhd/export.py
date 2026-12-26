"""AdvHD export: each staged script rewritten by `ws2` with its translated messages, and checked against its source.

A message goes back through `markup.from_plain` with the tokens of that entry in the script itself, so a `%XS20` code
returns and a `《reading》` hint is dropped. A `<@…>` macro name is left alone: `ExportMessage.speaker` is None there,
and None leaves the name as it is.
"""

import re
import shutil
from pathlib import Path

from app.engines.advhd import ws2
from app.engines.advhd.markup import from_plain, to_plain
from app.engines.advhd.reader import READERS
from app.engines.base import ExportMessage, StaleExport
from app.engines.kirikiri import scn


def export_scripts(
    workdir: Path, messages: dict[str, list[ExportMessage]], out_dir: Path, reader: str | None
) -> list[Path]:
    """Write each script with a translated message to `out_dir/<stem>/<name>.ws2`, and return those paths.

    `messages` is keyed `<archive stem>/<entry name>`, the key the import staged the script under, so the folder the
    build repacks is the key's first segment. A script with no translated message is not written: its archive is not
    rebuilt and the game keeps the original. `reader` is the one the import stored; a project without one is refused
    (after the nothing-to-export check, which stays a `ValueError`).
    """
    rels = sorted(rel for rel, msgs in messages.items() if msgs)
    if not rels:
        raise ValueError("nothing to export")  # ValueError, not RuntimeError: the build route reads it as 409, like Siglus
    if reader not in READERS:
        raise RuntimeError("no AdvHD script reader is stored for this project; import the game again")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    # Every script is built and checked before the first is written, so a refused export leaves no file.
    scripts = {rel: _translated(workdir / "source" / rel, rel, messages[rel], reader) for rel in rels}
    written: list[Path] = []
    for rel, data in scripts.items():
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        written.append(target)
    return written


def _translated(source: Path, rel: str, msgs: list[ExportMessage], reader: str) -> bytes:
    """The staged script with the messages in it, checked. Every refusal starts with the script's name."""
    try:
        script = ws2.read(source.read_bytes(), reader)
        edits = {m.ordinal: _edit(script, rel, m, reader) for m in msgs}
        data = ws2.write(script, edits)
        ws2.check(script, data, edits)
    except ws2.Ws2Error as e:
        raise RuntimeError(f"{rel}: {e}") from e
    except OSError as e:
        raise RuntimeError(f"{rel}: cannot read the staged script; import the game again") from e
    return data


def _edit(script: ws2.Script, rel: str, m: ExportMessage, reader: str) -> tuple[str | None, str]:
    """`m` as `ws2.write` takes it. The line's hash is checked against the script's own entry first, so a source that
    changed since the import is a `StaleExport`, not a wrong write."""
    entry = script.entries[m.ordinal] if 0 <= m.ordinal < len(script.entries) else None
    name = entry.name.shown if entry and entry.name else None
    if entry is None or scn.entry_hash(name, entry.message.shown) != m.source_hash:
        raise StaleExport(rel)
    body = re.sub(r"\r\n?|\n", "\r\n", m.body)  # Enter in the editor stores a lone LF; the game reads only CR LF
    return m.speaker or None, from_plain(body, to_plain(entry.message.shown, reader)[1], reader)
