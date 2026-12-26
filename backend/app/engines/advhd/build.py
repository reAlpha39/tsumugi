"""Building an AdvHD patch: each archive the export touched, repacked from the extraction's own copy of it.

The game reads its story from `.arc` archives, so a patch is a folder of whole archives (`build/scripts/arc/<rel>`),
each carrying every entry of the original and the exported scripts in place of theirs. The copy the extraction kept
(`workdir/source/<stem>.arc`, hashed in `source/archives.json`) is the baseline, never the game's archive: while our
patch is installed the game's own file holds our English, and repacking that would carry the last build forward.
Nothing here is trusted: the copy's hash is checked against the manifest's, an exported script the archive does not
hold is refused, and every written archive is read back and compared entry by entry with the original before the
record is written. The record goes last, so a refused build leaves nothing Install would take.

`scripts_dir` is also where the export wrote `<stem>/<name>.ws2`, so a previous build's `arc/` and record are what
this clears, never the exported scripts.
"""
import hashlib
import json
import logging
import shutil
from dataclasses import replace
from pathlib import Path

from app.engines.advhd.arc import ArcEntry, ArcFormatError, read_arc, write_arc
from app.engines.yuris.adapter import _inside

logger = logging.getLogger(__name__)

BUILD_MANIFEST = "advhd-build.json"  # what install reads back: each archive's original and patch hash
PATCH_DIR = "arc"  # the archives the patch carries, at the game folder's own relative paths
MANIFEST = "archives.json"  # the extraction's record, in workdir/source
EXTRACT_AGAIN = "extract again: run Extract with bundled tools, then import"


def build_archives(scripts_dir: Path, workdir: Path) -> Path:
    """Repack every archive holding an exported script into `scripts_dir/arc/<rel>`, check each one, then write the
    record. Returns `scripts_dir`, which is what Install takes. A previous build's output is cleared first; the
    exported scripts beside it are left alone.
    """
    archives = _manifest(workdir / "source" / MANIFEST)
    changed = _changed(scripts_dir)
    _check_named(changed, archives)
    _clear(scripts_dir)
    records = []
    for entry in archives:
        stem = entry["folder"]
        exported = changed.get(stem.lower())
        if not exported:
            continue  # nothing translated here: the game keeps its own archive
        original = _original(workdir / "source", entry)
        try:
            entries = read_arc(original)
        except ArcFormatError as e:  # an extraction that GARbro or msg-tool had to help with
            raise RuntimeError(f"cannot read {entry['rel']} to build the patch from it: {e}") from e
        packed = _repack(entries, exported, entry["rel"])
        target = _target(scripts_dir, entry["rel"])
        target.parent.mkdir(parents=True, exist_ok=True)
        write_arc(target, packed)
        _check(target, entries, exported, entry["rel"])
        records.append({"rel": entry["rel"], "original_sha256": entry["sha256"],
                        "patch_sha256": _sha256(target), "patch": f"{PATCH_DIR}/{entry['rel']}"})
        logger.info("Repacked %s: %d entries, %d translated", entry["rel"], len(packed), len(exported))
    (scripts_dir / BUILD_MANIFEST).write_text(json.dumps({"archives": records}), encoding="utf-8")
    return scripts_dir


def _manifest(path: Path) -> list[dict]:
    """The extraction's archive records, each with the game-folder path, the folder its scripts sit in, that path and
    the copy's hash. A dump made before part 2 has no `rel`/`sha256`, and one made by neither has no file at all:
    both say to extract again, because the build cannot say where its patch goes."""
    try:
        archives = json.loads(path.read_bytes().decode("utf-8-sig"))["archives"]
    except (OSError, ValueError, KeyError, TypeError):
        raise RuntimeError(f"the project has no {MANIFEST}; {EXTRACT_AGAIN}") from None
    if not isinstance(archives, list) or not all(
        isinstance(a, dict) and all(isinstance(a.get(key), str) and a[key] for key in ("folder", "rel", "sha256"))
        for a in archives
    ):
        raise RuntimeError(f"the project's {MANIFEST} was written before this part; {EXTRACT_AGAIN}")
    return archives


def _changed(scripts_dir: Path) -> dict[str, dict[str, Path]]:
    """Every exported script, keyed by its archive folder (case-insensitively, as Windows reads a folder name) and then
    by its own path inside the archive (also case-insensitively, since `01_00.WS2` and `01_00.ws2` are one entry). The
    export writes `<stem>/<name>.ws2`, so a nested entry keeps its sub-path and cannot collide with a root one of the
    same name. A script at the top level has no archive to repack, so it is refused."""
    found: dict[str, dict[str, Path]] = {}
    if not scripts_dir.is_dir():
        return found
    for path in sorted(scripts_dir.rglob("*")):
        rel = path.relative_to(scripts_dir)
        if not path.is_file() or path.suffix.lower() != ".ws2" or rel.parts[0].lower() == PATCH_DIR:
            continue
        if len(rel.parts) < 2:
            raise RuntimeError(f"{rel.as_posix()} is not inside an archive folder; {EXTRACT_AGAIN}")
        found.setdefault(rel.parts[0].lower(), {})["/".join(rel.parts[1:]).lower()] = path
    return found


def _check_named(changed: dict[str, dict[str, Path]], archives: list[dict]) -> None:
    """Every exported folder must be an archive the extraction named. The loop below walks the manifest, so a folder
    the manifest does not name would be dropped silently and its translation would ship as nothing."""
    named = {entry["folder"].lower() for entry in archives}
    for stem in sorted(changed):
        if stem not in named:
            raise RuntimeError(f"the exported folder {stem!r} is not an archive the extraction recorded; {EXTRACT_AGAIN}")


def _clear(scripts_dir: Path) -> None:
    """A previous build's archives and record, so a build refused now leaves nothing for Install to take. The exported
    scripts beside them are Task 3's output and stay."""
    # shortcut: a stale archive the game or a scanner holds open survives on Windows, and Install reads the record first;
    # upgrade to a retry-then-report loop if a real game ever leaves one behind
    shutil.rmtree(scripts_dir / PATCH_DIR, ignore_errors=True)
    (scripts_dir / BUILD_MANIFEST).unlink(missing_ok=True)


def _original(source: Path, entry: dict) -> Path:
    """The extraction's copy of the archive, by its folder (`dump/<stem>.arc`), never by the basename of `rel`, which
    may sit in a subfolder of the game. Its hash must still be the manifest's, or the patch would be built on a
    different game than the lines came from."""
    copy = source / f"{entry['folder']}.arc"
    if not copy.is_file():
        raise RuntimeError(f"the extraction kept no copy of {entry['rel']}; {EXTRACT_AGAIN}")
    if _sha256(copy) != entry["sha256"]:
        raise RuntimeError(f"the copy of {entry['rel']} changed since it was extracted; {EXTRACT_AGAIN}")
    return copy


def _repack(entries: list[ArcEntry], exported: dict[str, Path], rel: str) -> list[ArcEntry]:
    """The original's entries in their own order, each exported script's bytes in place of its own. A replaced entry
    keeps the name the archive stored. An exported script the archive does not hold means the export and the archive
    disagree about what the project is, so it is refused rather than dropped."""
    known = {entry.name.lower(): entry for entry in entries}
    for name, path in exported.items():
        if name not in known:
            raise RuntimeError(f"{name} is not in {rel}; {EXTRACT_AGAIN}")
    return [replace(entry, data=exported[entry.name.lower()].read_bytes())
            if entry.name.lower() in exported else entry for entry in entries]


def _target(scripts_dir: Path, rel: str) -> Path:
    """`scripts_dir/arc/<rel>`, refusing a manifest path that would write outside it."""
    target = scripts_dir / PATCH_DIR / rel
    if not _inside(target, scripts_dir / PATCH_DIR):
        raise RuntimeError(f"{rel} is not inside the game folder; {EXTRACT_AGAIN}")
    return target


def _check(target: Path, original: list[ArcEntry], exported: dict[str, Path], rel: str) -> None:
    """Read the written archive back and prove it is the original with only the exported scripts changed: the same
    entry names in the same order, each replaced entry holding the exported bytes, every other entry the original's.
    A wrong write here is a patch that loses a scene, so anything else is a refusal naming the archive and the entry.
    """
    written = read_arc(target)
    names = [entry.name for entry in original]
    if [entry.name for entry in written] != names:
        raise RuntimeError(f"the repacked {rel} does not hold the original's entry {_out_of_place(written, names)}")
    for was, now in zip(original, written):
        want = exported.get(was.name.lower())
        expected = want.read_bytes() if want is not None else was.data
        if now.data != expected:
            raise RuntimeError(f"the repacked {rel} holds the wrong {now.name}")


def _out_of_place(written: list[ArcEntry], names: list[str]) -> str:
    """The first entry that is not where the original has it: the expected name, or the written one that is extra."""
    for i, name in enumerate(names):
        if i >= len(written) or written[i].name != name:
            return name
    return written[-1].name


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
