"""Building a Siglus `Scene.pck`: stage the compiled tables, apply the text maps, repack, then check three ways.

An exit code from `siglus-ssu` proves nothing. It exits 0 for an archive whose `.inc` global tables were dropped
(`inc_prop 356 -> 0`), for a comparison it could not finish, and for a repack that wrote an archive nothing can read.
So every report it prints is parsed (`report.py`) and the build refuses what it cannot vouch for:

- the counts of the built archive equal the original's (`-a`, which also fails on a dropped `.inc`);
- no scene's payload really differs (`-a --payload`), cross-checked against the summary line, since a blank line inside
  the table ends a reader early;
- one translated row reads back from the built archive exactly as it was written (`-x` then `-m`), which a comparison
  cannot catch: a wrong key or string XOR still compares structurally.

Everything is staged in a scratch folder under the project and removed on every path, success and failure, and a
refused check takes the archive and the record with it: `build/` never holds a `Scene.pck` nothing vouches for. A
missing input is a `RuntimeError` saying to extract and import again, because the build route answers 424 with the
message and `patching.build` re-raises it (the export already wrote files, so "nothing to export" would be a lie).

Measured on `siglus-ssu` 0.5.8 (Sana-chan, profile 2) and encoded here:

- `-m --apply` needs a `.dat.csv` beside **every** `.dat` in the stage, not only the translated scenes; a missing one
  prints `textmap: map file not found: <scene>.dat.csv` and the call exits 1. A scene the export did not touch gets
  the untouched CSV the import staged, and the build refuses that line even at exit 0.
- `textmap: applied N changes` counts rows whose replacement differs, and an untouched file prints no `applied` line.
- `-a <archive>` is accepted with `--const-profile` and `--angou`, and a real repack gives the original's counts.
"""

import hashlib
import json
import logging
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from app.engines.siglus import report, tool
from app.engines.siglus.gameexe import GAMEEXE, GAMEEXE_ORIGINAL, build_gameexe, readable_with
from app.engines.siglus.extract import Run, _tail  # the same scrubbed tail the extraction reports a refusal with
from app.engines.siglus.routine_fix import ROUTINE_SCENE, find_routine, patched_routine
from app.engines.siglus.textmap import CsvRow, read_rows

logger = logging.getLogger(__name__)

EXE_KEY_WARNING = ("Gameexe.dat uses the engine's own key, which siglus-ssu cannot write back; "
                   "only font A is renamed")
EXPORT_MANIFEST = "siglus-export.json"  # the export's record: the const profile and its warnings
BUILD_MANIFEST = "siglus-build.json"  # what install reads back: the original's hash
ORIGINAL_PCK = "Scene.original.pck"  # the game's own archive, the `--angou` key source and the baseline
KEY_TABLE = "暗号.dat"  # the key table: a `.dat`, but no scene and no text map
BUILD_INPUT_SUFFIXES = (".dat", ".inc")
TEXT_MAP_SUFFIX = ".dat.csv"
MAP_MISSING = "map file not found"
# The lines `-m --apply` prints when it will not write a `.dat`: the tool's own words reach the build's message.
MAP_PROBLEMS = (MAP_MISSING, "skip index", "out of range", "mapping errors")
NO_INPUTS = "run Extract with bundled tools and import again"

_Report = TypeVar("_Report")


@dataclass(frozen=True)
class Changed:
    """One row a text map changes: the scene's name, the row's `index`, and the text the game must show."""
    scene: str
    index: int
    text: str


def _missing(name: str) -> RuntimeError:
    return RuntimeError(f"the project has no {name}; {NO_INPUTS}")


def _refused(step: str, returncode: int, lines: Sequence[str]) -> RuntimeError:
    return RuntimeError(f"siglus-ssu {step} failed (exit {returncode}): {_tail(lines)}")


def _parsed(parse: Callable[[Sequence[str]], _Report], lines: Sequence[str]) -> _Report:
    """A report the build cannot read is the tool not doing what it asked, never a value to guess."""
    try:
        return parse(lines)
    except report.ReportError as e:
        raise RuntimeError(f"siglus-ssu printed what the build cannot read: {e}") from None


def _export(scripts: Path) -> tuple[int, list[str], str | None, str | None]:
    """The const profile, the export's warnings, the message font (None: none chosen) and the scene whose font A it
    renamed (None: none), from the export's record."""
    path = scripts / EXPORT_MANIFEST
    if not path.is_file():
        raise _missing(EXPORT_MANIFEST)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError(f"{EXPORT_MANIFEST} cannot be read; {NO_INPUTS}") from None
    profile = record.get("const_profile") if isinstance(record, dict) else None
    if not isinstance(profile, int) or isinstance(profile, bool):  # `0` is a real profile, None is not
        raise _missing(f"const profile in {EXPORT_MANIFEST}")
    warnings = record.get("warnings")
    font, font_scene = record.get("font"), record.get("font_scene")
    return (profile, [str(warning) for warning in warnings] if isinstance(warnings, list) else [],
            font if isinstance(font, str) else None, font_scene if isinstance(font_scene, str) else None)


def _rows(path: Path) -> list[CsvRow]:
    try:
        return read_rows(path.read_text("utf-8-sig"))
    except (OSError, ValueError) as e:  # a `CsvError` is a `ValueError`
        raise RuntimeError(f"{path.name} cannot be read: {e}; {NO_INPUTS}") from None


def _copy(path: Path, stage: Path, taken: dict[str, Path]) -> None:
    """Copy one file flat into the stage, refusing a second file of the same name in any case."""
    other = taken.setdefault(path.name.lower(), path)
    if other != path:
        raise RuntimeError(f"{other} and {path} would share one name in the build's folder; rename one scene")
    shutil.copy2(path, stage / path.name)


def _maps(files: Sequence[Path]) -> dict[tuple[Path, str], Path]:
    """Every file by its folder and case-folded name: a `.dat`'s text map is the one beside it, whatever its case."""
    return {(path.parent, path.name.lower()): path for path in files}


def _stage(source: Path, scripts: Path, stage: Path) -> tuple[Changed, ...]:
    """Step 1: the `.dat`, `.inc` and `暗号.dat` files flat in `stage`, each `.dat` with its text map.

    Measured: `-m --apply` needs a `.dat.csv` beside every `.dat` in the stage, so a scene the export did not touch
    gets the untouched CSV the import staged. The export's filled copy wins where it exists. Returns the rows the
    build expects the tool to change, which is what `applied N changes` must equal.
    """
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    taken: dict[str, Path] = {}
    files = [path for path in sorted(source.rglob("*")) if path.is_file()]
    maps = _maps(files)  # one scan: a listing per `.dat` costs about 45 s at 1,200 scenes
    # `Gameexe.original.dat` is a `.dat` but no scene: it is the font build's input, never the archive's.
    inputs = [path for path in files if path.suffix.lower() in BUILD_INPUT_SUFFIXES
              and path.name.casefold() != GAMEEXE_ORIGINAL.casefold()]
    dats = [path for path in inputs if path.suffix.lower() == ".dat" and path.name != KEY_TABLE]
    if not dats:
        raise _missing("compiled scene (.dat)")
    if not any(path.name == KEY_TABLE for path in inputs):
        raise _missing(KEY_TABLE)
    for path in inputs:
        _copy(path, stage, taken)
    filled = {path.name.lower(): path for path in sorted(scripts.glob(f"*{TEXT_MAP_SUFFIX}")) if path.is_file()}
    rows: list[Changed] = []
    for dat in dats:
        text_map = (filled.pop(f"{dat.name}.csv".lower(), None)
                    or maps.get((dat.parent, f"{dat.name}.csv".lower())))
        if text_map is None:
            raise _missing(f"text map for {dat.name}")
        changed = [row for row in _rows(text_map) if row.replacement != row.original]
        rows.extend(Changed(dat.stem, row.index, row.replacement) for row in changed)
        _copy(text_map, stage, taken)
    if filled:  # a filled CSV whose `.dat` the project does not hold: the build would ship the rest and lose it
        raise _missing(f"compiled scene for {next(iter(filled.values())).name}")
    return tuple(sorted(rows, key=lambda row: (row.scene, row.index)))


def _analyze_args(profile: int, pck: Path, original: Path) -> list[str]:
    return ["--const-profile", str(profile), "-a", str(pck), "--angou", str(original)]


def _apply_args(profile: int, stage: Path, original: Path) -> list[str]:
    return ["--const-profile", str(profile), "-m", "--apply", str(stage), "--angou", str(original)]


def _repack_args(profile: int, stage: Path, built: Path) -> list[str]:
    return ["--const-profile", str(profile), "-c", "--dat-repack", str(stage), str(built)]


def _compile_args(profile: int, folder: Path, pck: Path) -> list[str]:
    return ["--const-profile", str(profile), "-c", str(folder), str(pck)]


def _payload_args(profile: int, original: Path, built: Path) -> list[str]:
    return ["--const-profile", str(profile), "-a", "--payload", str(original), str(built), "--angou", str(original)]


def _unpack_args(profile: int, built: Path, base: Path) -> list[str]:
    return ["--const-profile", str(profile), "-x", str(built), str(base)]


def _map_args(profile: int, dat: Path, original: Path) -> list[str]:
    return ["--const-profile", str(profile), "-m", str(dat), "--angou", str(original)]


def _counts(profile: int, pck: Path, original: Path, run: Run, work: Path) -> dict[str, int]:
    """The archive's `counts:` block, which is what says whether its global tables survived the repack."""
    returncode, lines = run(tool.command(*_analyze_args(profile, pck, original)), work)
    if returncode != 0:
        raise _refused("-a", returncode, lines)
    return _parsed(report.parse_counts, lines)


def _apply(profile: int, stage: Path, original: Path, run: Run, work: Path, expected: int) -> None:
    """Step 3: write the text maps into the `.dat` files, and refuse anything but exactly the expected change."""
    returncode, lines = run(tool.command(*_apply_args(profile, stage, original)), work)
    # Measured: a `.dat` with no text map is a `map file not found` line and the call exits 1 even though it applied
    # every other scene, so the line itself fails the build, whatever the exit code. Its own line about a row says
    # what the build's message says: a mismatch, an index out of range, a count of mapping errors.
    problems = [line.strip() for line in tool.scrub(lines) if any(marker in line for marker in MAP_PROBLEMS)]
    if returncode != 0 or problems:
        raise RuntimeError(f"siglus-ssu refused the translation: {'; '.join(problems) or _tail(lines)}")
    applied = _parsed(report.parse_applied, lines)
    if applied != expected:
        raise RuntimeError(f"siglus-ssu applied {applied} changes, expected {expected}")


def _repack(profile: int, stage: Path, built: Path, run: Run, work: Path) -> None:
    """Steps 4 and 5: drop the text maps, then repack the stage into the archive.

    The CSVs never reach the repack, and an old archive is deleted first: a repack that fails must not leave the
    previous translation where Install would pick it up as this build's result. A repack that dies part-way through
    leaves part of the archive; `_build`'s failure path takes that with it.
    """
    for text_map in stage.glob(f"*{TEXT_MAP_SUFFIX}"):
        text_map.unlink()
    built.unlink(missing_ok=True)
    returncode, lines = run(tool.command(*_repack_args(profile, stage, built)), work)
    if returncode != 0:
        raise _refused("-c --dat-repack", returncode, lines)
    if not built.is_file() or not built.stat().st_size:
        raise RuntimeError(f"siglus-ssu wrote no {built.name}; the repack failed")


def _check_counts(profile: int, built: Path, original: Path, baseline: dict[str, int], run: Run, work: Path) -> None:
    """Step 6: the built archive must hold exactly what the original held, or the game reads a broken table."""
    got = _counts(profile, built, original, run, work)
    for key in report.COUNT_KEYS:
        if got[key] != baseline[key]:
            hint = ("; the .inc files must be staged, or the archive loses its global tables"
                    if key.startswith("inc_") else "")
            raise RuntimeError(f"the built archive's {key} is {got[key]}, the original's is {baseline[key]}{hint}")


def _check_payload(profile: int, built: Path, original: Path, run: Run, work: Path, fixed: str | None) -> None:
    """Step 7: no scene's payload may really differ, and the summary line must agree with the table.

    The one exception is the text routine `fixed` swapped in: its recompiled scene is a real difference, and the only
    one allowed. It must show up as `real_diff` (else the fix never reached the archive) and the summary must count
    exactly that one.
    """
    returncode, lines = run(tool.command(*_payload_args(profile, original, built)), work)
    if returncode != 0:
        raise _refused("-a --payload", returncode, lines)
    rows = _parsed(report.parse_payload, lines)
    bad = report.bad_scenes(rows)
    if fixed is not None:
        if not any(row.name.casefold() == fixed.casefold() and row.payload.lower() == "real_diff" for row in bad):
            raise RuntimeError(f"the text routine fix did not reach {fixed}; the built archive's payload for it is "
                               f"not a real difference, so the game would still read the original routine")
        bad = [row for row in bad if row.name.casefold() != fixed.casefold()]
    if bad:
        named = ", ".join(f"{row.name}: {row.payload}" for row in bad)
        raise RuntimeError(f"the built archive's payload differs from the original's: {named}")
    scenes = report.scene_rows(rows)
    summary = _parsed(report.parse_payload_summary, lines)
    counted = summary["same"] + summary["text_only"]
    if summary["real_diff"] != (fixed is not None) or summary["unavailable"] or summary["INCOMPLETE"]:
        raise RuntimeError(f"the payload comparison is incomplete (a `-` row is a scene the tool could not compare): "
                           f"{_summary(summary)}")
    if counted != len(scenes):
        # A blank line inside the table ends the parse early, so the summary is what catches a table cut short.
        raise RuntimeError(f"the payload comparison counts {counted} scenes and its table lists {len(scenes)}; "
                           f"{_summary(summary)}")


def _summary(summary: dict[str, int]) -> str:
    return " ".join(f"{key}={value}" for key, value in summary.items())


def _unpack(profile: int, built: Path, base: Path, run: Run, work: Path) -> Path:
    """The one folder `-x` writes for `built` under `base`."""
    base.mkdir(parents=True, exist_ok=True)
    returncode, lines = run(tool.command(*_unpack_args(profile, built, base)), work)
    if returncode != 0:
        raise _refused("-x", returncode, lines)
    folders = [path for path in base.iterdir() if path.is_dir()]
    if len(folders) != 1:
        raise RuntimeError(f"siglus-ssu -x left {len(folders)} output folders, expected exactly one")
    return folders[0]


def _probe(changed: Sequence[Changed]) -> Changed | None:
    """The row the read-back must find: the first changed row whose replacement is non-empty.

    The export blanks every row of a ruby-split run but the first (`adapter.py`), and the tool drops a blanked row from
    the compiled table, so a blanked row is never in the read-back. Nothing to prove when every row is blank.
    """
    return next((row for row in changed if row.text), None)


def _read_back(profile: int, built: Path, original: Path, run: Run, work: Path, changed: Changed) -> None:
    """Step 8: a translated row must read back out of the built archive exactly as it was written.

    A payload comparison cannot catch a wrong key or a wrong string XOR; a readable line can. The read-back goes
    through the game's own text map writer, so it is the same decoding path the game uses.
    """
    dat = _unpack(profile, built, work / "readback", run, work) / f"{changed.scene}.dat"
    if not dat.is_file():
        raise RuntimeError(f"the built archive holds no {dat.name}; the repack lost a scene")
    returncode, lines = run(tool.command(*_map_args(profile, dat, original)), work)
    if returncode != 0:
        raise _refused("-m", returncode, lines)
    rows = {row.index: row for row in _rows(dat.with_name(f"{dat.name}.csv"))}
    got = rows[changed.index].original if changed.index in rows else None
    if got != changed.text:
        raise RuntimeError(f"the built archive does not read back {changed.scene} row {changed.index}; "
                           "its key or string table is wrong")


def _named(folder: Path, name: str) -> Path | None:
    """The file in `folder` whose name equals `name` in any case."""
    return next((path for path in sorted(folder.iterdir()) if path.name.casefold() == name.casefold()), None)


def _fix_routine(profile: int, source: Path, scripts: Path, stage: Path, run: Run, work: Path) -> str | None:
    """Step 3b: compile the patched text routine and swap its `.dat` into the stage; its stem, or None when unchanged.

    The game's `_00_fkds.ss` drops every English `n` (`routine_fix.py`). Only the known routine is patched; any other
    copy is logged and shipped as the game has it. The routine's own scene cannot also be translated: the swap would
    discard the translation, so a filled text map for it refuses the build.
    """
    routine = find_routine(source)
    if routine is None:
        return None
    patched = patched_routine(routine)
    staged = _named(stage, f"{ROUTINE_SCENE}.dat")
    if patched is None:
        logger.warning("Siglus build: %s is not the text routine this build knows how to patch; shipped as the game "
                       "has it, so English n and N will drop", routine)
        return None
    if staged is None:
        logger.warning("Siglus build: the project holds the text routine's source %s but no compiled %s.dat; the "
                       "build ships without the fix, so English n and N will drop", routine, ROUTINE_SCENE)
        return None
    text_map = _named(scripts, f"{ROUTINE_SCENE}{TEXT_MAP_SUFFIX}")
    if text_map and any(row.replacement != row.original for row in _rows(text_map)):
        raise RuntimeError(f"{staged.name} holds a translated line, but the build replaces that scene with the patched "
                           "text routine; translate nothing in it")
    folder, pck = work / "routine-src", work / "routine.pck"
    folder.mkdir(parents=True)
    taken: dict[str, Path] = {}
    for path in sorted(source.rglob("*")):
        if path.is_file() and (path.suffix.lower() in (".ss", ".inc") or path.name == KEY_TABLE):
            _copy(path, folder, taken)
    (folder / routine.name).write_bytes(patched.encode("cp932"))
    returncode, lines = run(tool.command(*_compile_args(profile, folder, pck)), work)
    if returncode != 0:
        raise _refused("-c", returncode, lines)
    if not pck.is_file() or not pck.stat().st_size:
        raise RuntimeError(f"siglus-ssu wrote no {pck.name}; the text routine did not compile")
    compiled = _named(_unpack(profile, pck, work / "routine-x", run, work), staged.name)
    if compiled is None:
        raise RuntimeError(f"the compiled text routine holds no {staged.name}")
    shutil.copy2(compiled, staged)
    logger.info("Siglus build: patched the text routine in %s so an English N shows", staged.stem)
    return staged.stem


def _write_manifest(out_dir: Path, original: Path, built: Path, profile: int, fixed: str | None,
                    font: str | None = None, gameexe_original: Path | None = None) -> None:
    """Step 9: what Install compares against, so a game update is never overwritten and a truncated archive that a
    killed repack left behind is never installed. With a font, the same for `Gameexe.dat`; without, none of its keys."""
    record = {"original_sha256": _sha256(original), "patch_sha256": _sha256(built), "const_profile": profile,
              "routine_fixed": fixed}
    if font is not None and gameexe_original is not None:
        record |= {"font": font, "gameexe_sha256": _sha256(out_dir / GAMEEXE),
                   "gameexe_original_sha256": _sha256(gameexe_original)}
    (out_dir / BUILD_MANIFEST).write_text(json.dumps(record, ensure_ascii=False), "utf-8")


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _build(source: Path, scripts: Path, out_dir: Path, work: Path, run: Run) -> Path:
    profile, warnings, font, font_scene = _export(scripts)
    original = source / ORIGINAL_PCK
    if not original.is_file():
        raise _missing(ORIGINAL_PCK)
    gameexe_original = source / GAMEEXE_ORIGINAL
    if font is not None and not gameexe_original.is_file():
        raise _missing(GAMEEXE_ORIGINAL)
    work.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / GAMEEXE).unlink(missing_ok=True)  # a stale one from an earlier build is not this build's
    changed = _stage(source, scripts, work / "stage")
    if font is not None and not readable_with(gameexe_original, original, work / "gameexe-key", run):
        logger.warning("Siglus build: %s", EXE_KEY_WARNING)  # font A is a scene's text map, so it is still renamed
        font = None  # no Gameexe step, and a manifest with none of its keys
    logger.info("Siglus build: const profile %d, %d row(s) to apply", profile, len(changed))
    for warning in warnings:  # a line the export could not write whole: the owner is the only one who can judge it
        logger.warning("Siglus build: %s", warning)
    if font_scene is not None:
        logger.info("Siglus build: renamed font A in %s", font_scene)
    if not changed:
        raise RuntimeError("the translations equal the source; nothing to apply")
    stage, built = work / "stage", out_dir / "Scene.pck"
    probe = _probe(changed)
    baseline = _counts(profile, original, original, run, work)
    _apply(profile, stage, original, run, work, len(changed))
    fixed = _fix_routine(profile, source, scripts, stage, run, work)
    try:  # an archive nothing vouches for is deleted with the record: a `Scene.pck` in `build/` is what Install takes
        _repack(profile, stage, built, run, work)
        _check_counts(profile, built, original, baseline, run, work)
        _check_payload(profile, built, original, run, work, fixed)
        if probe is None:  # every change is blank: the tool dropped the rows, so there is nothing to read back
            logger.warning("Siglus build: every changed row is blank; skipping the read-back check")
        else:
            _read_back(profile, built, original, run, work, probe)
        if font is not None:
            shutil.copyfile(build_gameexe(gameexe_original, original, source / KEY_TABLE, font, work / "gameexe", run),
                            out_dir / GAMEEXE)
    except BaseException:
        built.unlink(missing_ok=True)
        (out_dir / GAMEEXE).unlink(missing_ok=True)
        (out_dir / BUILD_MANIFEST).unlink(missing_ok=True)
        raise
    _write_manifest(out_dir, original, built, profile, fixed, font, gameexe_original)
    logger.info("Siglus build: wrote %s", built)
    return built


def build_scene_pck(source: Path, scripts: Path, out_dir: Path, work: Path, run: Run = tool.run_sync) -> Path:
    """The built `Scene.pck` in `out_dir`, or a `RuntimeError` naming what the build could not vouch for.

    `source` is the project's staged folder (the compiled tables and the game's own archive), `scripts` the export's
    folder (the filled `.dat.csv` files), `work` a scratch folder removed on every path. `run` is an `extract.Run`, so
    a test drives the fake CLI and the route gets the tracked, timed, scrubbed one.
    """
    shutil.rmtree(work, ignore_errors=True)
    try:
        return _build(source, scripts, out_dir, work, run)
    finally:
        shutil.rmtree(work, ignore_errors=True)
