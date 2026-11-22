"""Hibiki (YaneSDK `CucumberEngine`): scripts read straight from the game `.exe` and its `.dat` archives.

There is no extraction job and no external tool. `import_scripts` reads the game executable's `ARC/IDI_ARC` resource
for the payload key, `init.txt` and the base `*.lst` tables (`dat.read_exe_bundle`), then reads every `.ks` from the
archives in `init.txt`'s load order. The translated `.ks` files are packed into one `patch.dat` and installed either
into a free `init.txt` slot (a new archive, tracked by hash) or over an existing archive (backed up as
`<name>.tsumugi-orig`, the rules in `app.engines.archive_swap`).
"""

import hashlib
import json
import shutil
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings
from app.engines.archive_swap import (
    BACKUP_SUFFIX,
    backup_of,
    check_install,
    check_uninstall,
    finish_uninstall,
    make_backup,
    original_for_read,
)
from app.engines.base import (
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallConflict,
    InstallResult,
    StaleExport,
)
from app.engines.bgi.encoding import UnencodableText, unencodable
from app.engines.hibiki import exe_swap
from app.engines.hibiki.dat import (
    HibikiFormatError,
    build_dat,
    choose_patch_slot,
    extract_rsrc_idi_arc,
    read_archive_scripts,
    read_exe_bundle,
)
from app.engines.hibiki.ks import parse_ks, rewrite_ks
from app.engines.hibiki.row_cap import RowCapError, patch_row_cap
from app.engines.kirikiri.ks_parser import ParseError
from app.engines.yuris.adapter import _copy_in_place, _inside, _is_ours, _sha256

# Dump by playing and Let an agent extract are Kirikiri's; a hibiki game's scripts are read directly from its archives.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a hibiki game's scripts are read directly from its "
    "archives"
)
META_FILE = "hibiki-meta.json"  # in workdir/source: the key and the patch slot chosen at import
BUILD_MANIFEST = "hibiki-build.json"  # beside patch.dat: what the install needs to place and account for it
EXPORT_RECORD = "hibiki-export.json"  # beside the exported scripts: the build options the export was given
EXE_DIR = "game-exe"  # in workdir/source: the game's own exe, staged at import for the row cap build

STALE_PATCH = "build the patch again: the build record is missing"
STALE_PATCH_UNRECORDED = "build the patch again: the build record does not match the patch"
NO_STAGED_EXE = "this project's import has no copy of the game's exe for hibiki_row_cap; import the game again"
NOT_INSIDE = "is not inside the game folder"

PROGRESS_EVERY = 50  # scripts between periodic progress events while a streaming import reads


class ImportCancelled(Exception):
    """Raised mid-import when the caller's `cancelled()` hook asks to stop; `source.new` is cleaned up."""


class _EventLog:
    """The import's step log, in the `JobEvent`/`EventOut` shape the UI's `ActivityLog` renders.

    A streaming caller gets each event the moment it is logged through `on_event`.
    """

    def __init__(self, on_event: Callable[[dict], None] | None = None) -> None:
        self.events: list[dict] = []
        self._on_event = on_event

    def add(self, kind: str, message: str, *, decision: bool = False, data: dict | None = None) -> None:
        event = {
            "id": len(self.events) + 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "stage": "import",
            "kind": kind,
            "decision": decision,
            "message": message,
            "line_ids": [],
            "data": data or {},
        }
        self.events.append(event)
        if self._on_event is not None:
            self._on_event(event)


def _has_dat(game_path: Path) -> bool:
    """At least one `.dat` in the folder or `arc/`, ignoring the uninstaller's `unins000.dat`."""
    for folder in (game_path, game_path / "arc"):
        try:
            found = folder.glob("*.dat")
        except OSError:
            continue
        for path in found:
            if path.is_file() and path.name.lower() != "unins000.dat":
                return True
    return False


def _exe_with_arc(game_path: Path) -> Path | None:
    """The first root `.exe` whose PE carries an `ARC/IDI_ARC` resource, or None."""
    try:
        candidates = sorted(p for p in game_path.iterdir() if p.is_file() and p.suffix.lower() == ".exe")
    except OSError:
        return None
    for path in candidates:
        try:
            if extract_rsrc_idi_arc(path.read_bytes()) is not None:
                return path
        except OSError:
            continue
    return None


def _bundle(game_path: Path, log: "_EventLog", installed_files: Mapping[str, str]):
    """The exe's name, the game's own exe and its key, `init.txt` and `*.lst` tables, or an `ImportFailed` naming why not.

    While our row cap exe is installed (`installed_files` records it), the game's own is its `.tsumugi-orig` backup.
    """
    found = _exe_with_arc(game_path)
    if found is None:
        raise ImportFailed("", 0, "no game executable with an ARC/IDI_ARC resource in the game folder")
    log.add("info", f"found game executable {found.name}", data={"exe": found.name})
    exe = original_for_read(found, installed_files.get(found.name), found.name)
    try:
        bundle = read_exe_bundle(exe)
    except (HibikiFormatError, OSError) as e:
        raise ImportFailed("", 0, f"cannot read {exe.name}: {e}") from e
    log.add(
        "info",
        f"recovered the payload key ({bundle.key_method or 'unknown'}, {len(bundle.key)} bytes)",
        decision=True,
        data={"key_method": bundle.key_method, "key_bytes": len(bundle.key)},
    )
    return found.name, exe, bundle


def _patch_state(workdir: Path, game_path: Path) -> tuple[frozenset[Path], dict[Path, Path]]:
    """What the last build installed, so a re-import reads the game's own script, not our English patch.

    A new-slot patch is skipped and still counts as free (the slot does not move); an installed replacement is read
    from its `.tsumugi-orig` backup. None of it applies without a build record.
    """
    try:
        record = json.loads((workdir / "build" / BUILD_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return frozenset(), {}
    slot_rel = record.get("slot_rel") if isinstance(record, dict) else None
    if not isinstance(slot_rel, str) or not slot_rel:
        return frozenset(), {}
    target = game_path / slot_rel.replace("\\", "/")
    if not record.get("replaces_existing"):
        return (frozenset({target}), {}) if _is_ours(target, record.get("patch_sha256")) else (frozenset(), {})
    # Always route through `original_for_read`: it returns the game's own file, the backup while ours is in place, or
    # raises when our patch is in place but the backup is gone (never read our English patch back).
    return frozenset(), {target: original_for_read(target, record.get("patch_sha256"), slot_rel)}


def _record_rel(workdir: Path) -> tuple[str | None, bool]:
    """`(slot_rel, replaces_existing)` the last build or import chose, or `(None, False)` without a record."""
    for path in (workdir / "build" / BUILD_MANIFEST, workdir / "source" / META_FILE):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        slot_rel = record.get("slot_rel") if isinstance(record, dict) else None
        if isinstance(slot_rel, str) and slot_rel:
            return slot_rel.replace("\\", "/"), bool(record.get("replaces_existing"))
    return None, False


def _excluded_state(
    workdir: Path, game_path: Path, exclude_archives: frozenset[str]
) -> tuple[frozenset[Path], dict[Path, Path]]:
    """`(skip, override)` for the archives a project already has installed.

    A replacement slot's English patch must not be read back: its `.tsumugi-orig` backup is read instead, or the
    import refuses when that backup is gone. A new slot is simply skipped (and still counts as free).
    """
    slot_rel, replaces = _record_rel(workdir)
    skip: set[Path] = set()
    override: dict[Path, Path] = {}
    for rel in exclude_archives:
        rel_posix = rel.replace("\\", "/")
        target = game_path / rel_posix
        backup = backup_of(target)
        if backup.is_file():
            override[target] = backup
        elif replaces and slot_rel == rel_posix:
            raise ImportFailed("", 0, f"the game's {rel_posix} is our patch and its backup is missing; "
                                      "uninstall or restore the original first")
        else:
            skip.add(target)
    return frozenset(skip), override


def _choose_slot(game_path: Path, bundle, ks_archives: list[Path], skip: frozenset[Path],
                 override: dict[Path, Path]) -> tuple[str, bool, str | None]:
    """The patch's relative path, whether it replaces an existing archive, and that archive's hash."""
    try:
        slot_rel = choose_patch_slot(game_path, bundle.init_text, ks_archives, skip_paths=skip)
    except HibikiFormatError as e:
        raise ImportFailed("", 0, f"cannot choose a patch slot: {e}") from e
    target = game_path / slot_rel.replace("\\", "/")
    try:
        replaces = target.is_file() and target not in skip
        # While our replacement is installed, the game's own archive is its `.tsumugi-orig` backup.
        original = _sha256(override.get(target, target)) if replaces else None
    except OSError as e:
        raise ImportFailed("", 0, f"cannot inspect {slot_rel}: {e}") from e
    return slot_rel, replaces, original


def _stage_script(stage: Path, name: str, payload: bytes) -> None:
    target = (stage / name).resolve()
    if not target.is_relative_to(stage.resolve()):
        raise ImportFailed(name, 0, "unsafe entry name")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)


def _read_meta(source: Path) -> dict:
    try:
        record = json.loads((source / META_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError("this project has no import record; import the game again") from None
    if not isinstance(record, dict) or not isinstance(record.get("key"), str) or not record.get("slot_rel"):
        raise RuntimeError("this project's import record is not usable; import the game again")
    return record


def _built(patch: Path) -> dict:
    """The build record beside the patch, checked against the patch's own bytes."""
    digest = _sha256(patch)
    if digest is None:
        raise ValueError(STALE_PATCH)
    try:
        record = json.loads((patch.parent / BUILD_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(STALE_PATCH) from None
    if not isinstance(record, dict) or not record.get("slot_rel"):
        raise ValueError(STALE_PATCH)
    if record.get("patch_sha256") != digest:
        raise ValueError(STALE_PATCH_UNRECORDED)
    return record


def _exported_row_cap(scripts_dir: Path) -> int | None:
    """The `hibiki_row_cap` the export was given, or None (unset, or a caller that did not export)."""
    try:
        record = json.loads((scripts_dir / EXPORT_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record.get("row_cap") if isinstance(record, dict) else None


def _staged_exe_rel(meta: dict) -> str | None:
    rel = meta.get("exe_rel")
    return rel if isinstance(rel, str) and rel and Path(rel).name == rel else None


def _patched_exe(source: Path, meta: dict, row_cap: int | None) -> tuple[str, bytes, bytes] | None:
    """`(exe name, the game's exe, ours)` for a set row cap, from the copy the import staged; None when unset."""
    if row_cap is None:
        return None
    rel = _staged_exe_rel(meta)
    try:
        original = (source / EXE_DIR / rel).read_bytes() if rel else None
    except OSError:
        original = None
    if original is None:
        raise RuntimeError(NO_STAGED_EXE)
    try:
        return rel, original, patch_row_cap(original, row_cap)
    except RowCapError as e:
        raise RuntimeError(str(e)) from e


def _write_exe(out_dir: Path, meta: dict, exe: tuple[str, bytes, bytes] | None, row_cap: int | None) -> dict | None:
    """Write our exe beside the patch and return its build record; without one, a stale exe goes."""
    if exe is None:
        if rel := _staged_exe_rel(meta):
            (out_dir / rel).unlink(missing_ok=True)  # Install must not find an exe the build no longer asks for
        return None
    rel, original, patched = exe
    (out_dir / rel).write_bytes(patched)
    return {"rel": rel, "original_sha256": hashlib.sha256(original).hexdigest(),
            "patch_sha256": hashlib.sha256(patched).hexdigest(), "row_cap": row_cap,
            "name_box": True}  # `patch_row_cap` always widens the name box with the cap


def _replace_slot(patch: Path, target: Path, slot_rel: str, original: str, needs_backup: bool) -> dict[str, str]:
    """Copy the patch over an existing archive, backing it up once; the slot's two `installed_files` keys."""
    if needs_backup:
        make_backup(target, original)
    try:
        _copy_in_place(patch, target)
    except OSError as e:  # a sharing violation: the game is open, so nothing half-done is left
        if needs_backup:
            backup_of(target).unlink(missing_ok=True)
        raise InstallConflict(f"could not replace {slot_rel}: close the game and try again") from e
    return {slot_rel: _sha256(target), slot_rel + BACKUP_SUFFIX: original}


def _write_new_slot(patch: Path, target: Path, slot_rel: str) -> dict[str, str]:
    """Write the patch into a free `init.txt` slot; a new slot is tracked by the install's own hash, not a key."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)  # a slot under `arc/` (a test, a rebuild)
        _copy_in_place(patch, target)
    except OSError as e:
        raise InstallConflict(f"could not write {slot_rel}: close the game and try again") from e
    return {}


class HibikiAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "hibiki"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ks` is CP932 text

    @classmethod
    def plain_text(cls) -> bool:
        return False  # the engine draws `[r]` itself, so a break stays that token

    @classmethod
    def wraps_text(cls) -> bool:
        return True  # the engine does not wrap on spaces: the export's `[r]` is the break

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return True  # a `.ks` has no regions to parse: the export rewrites it whole

    def patch_filename(self) -> str:
        return "patch.dat"

    def identify(self, game_path: Path) -> bool:
        """A root `.exe` with `ARC/IDI_ARC` and at least one game `.dat`. Never raises on a bad folder."""
        try:
            return _has_dat(game_path) and _exe_with_arc(game_path) is not None
        except OSError:
            return False

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
        *,
        on_event: Callable[[dict], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
        installed_files: Mapping[str, str] | None = None,
    ) -> ImportResult:
        """Read every `.ks` from the archives in `init.txt` order and stage it with the import record.

        `extracted_dir` and `encrypted` do not apply: the scripts are in the archives, read here.
        A later archive overrides an earlier one by name, a script with no message is skipped, and a re-import reads
        the game's own archive even while our patch is installed (`exclude_archives` from the project, else
        `_patch_state` for a direct caller).

        `on_event` streams each event as it is logged; `cancelled` is polled at the start, per script and before the
        patch slot is chosen, and a true answer raises `ImportCancelled` with `source.new` removed. `installed_files`
        (the project's) says whether the game's exe is our row cap patch, so its backup is read and staged instead.
        """
        game_path = Path(game_path)
        log = _EventLog(on_event)
        try:
            if cancelled is not None and cancelled():
                raise ImportCancelled()
            exe_name, exe, bundle = _bundle(game_path, log, installed_files or {})
            if exclude_archives:
                skip, override = _excluded_state(workdir, game_path, exclude_archives)
            else:
                skip, override = _patch_state(workdir, game_path)
            try:
                winning, ks_archives = read_archive_scripts(game_path, bundle, skip_paths=skip,
                                                            archive_override=override)
            except (HibikiFormatError, OSError) as e:
                raise ImportFailed("", 0, f"cannot read the game's archives: {e}") from e
            log.add("info", f"read {len(ks_archives)} archive(s) with {len(winning)} .ks script(s)",
                    data={"archives": len(ks_archives), "scripts": len(winning)})
            stage = workdir / "source.new"
            shutil.rmtree(stage, ignore_errors=True)
            try:
                stage.mkdir(parents=True)
            except OSError as e:
                raise ImportFailed("", 0, f"cannot stage the import: {e}") from e
            try:
                files = []
                skipped = 0
                total = len(winning)
                for index, (name, payload, _source) in enumerate(sorted(winning, key=lambda w: w[0].lower()), start=1):
                    if cancelled is not None and cancelled():
                        raise ImportCancelled()
                    try:
                        text = payload.decode("cp932")
                    except UnicodeDecodeError as e:
                        raise ImportFailed(name, 0, f"is not CP932 text: {e}") from e
                    try:
                        regions = parse_ks(text)
                    except ParseError as e:
                        raise ImportFailed(name, e.line_no, e.reason) from e
                    if not regions:
                        skipped += 1
                    else:
                        try:
                            _stage_script(stage, name, payload)
                        except OSError as e:
                            raise ImportFailed(name, 0, f"cannot stage {name}: {e}") from e
                        files.append(ExtractedFile(
                            name,
                            hashlib.sha256(payload).hexdigest(),
                            [ExtractedMessage(r.ordinal, r.line_type, r.speaker_raw, r.body_raw, r.source_hash)
                             for r in regions],
                        ))
                    if on_event is not None and index % PROGRESS_EVERY == 0:
                        log.add("info", f"parsed {index}/{total} .ks script(s)",
                                data={"parsed": index, "total": total})
                if skipped:
                    log.add("info", f"skipped {skipped} .ks script(s) with no messages",
                            data={"skipped": skipped})
                if not files:
                    raise ImportFailed("", 0, "no .ks scripts found")
                if cancelled is not None and cancelled():
                    raise ImportCancelled()
                slot_rel, replaces, original = _choose_slot(game_path, bundle, ks_archives, skip, override)
                log.add("info",
                        f"patch slot {slot_rel}" +
                        (" (replaces an existing archive)" if replaces else " (new archive)"),
                        decision=True, data={"slot_rel": slot_rel, "replaces_existing": replaces})
                try:
                    # The build patches a copy of the game's own exe, so a rebuild never reads our patched one.
                    (stage / EXE_DIR).mkdir()
                    shutil.copyfile(exe, stage / EXE_DIR / exe_name)
                    (stage / META_FILE).write_text(json.dumps({
                        "key": bundle.key.hex(), "slot_rel": slot_rel, "replaces_existing": replaces,
                        "original_sha256": original, "exe_rel": exe_name,
                    }), encoding="utf-8")
                except OSError as e:
                    raise ImportFailed("", 0, f"cannot stage the import: {e}") from e
                log.add("info",
                        f"imported {len(files)} script(s), {sum(len(f.messages) for f in files)} line(s)",
                        decision=True,
                        data={"files": len(files), "lines": sum(len(f.messages) for f in files)})
            except BaseException:
                shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
                raise
            return ImportResult(files, False, events=log.events)
        except ImportFailed as e:
            if not e.events:
                where = f"{e.relative_path}:{e.line_no}" if e.line_no else e.relative_path
                msg = f"{where}: {e.reason}" if where else e.reason
                data = ({"file": e.relative_path, **({"line": e.line_no} if e.line_no else {})}
                        if e.relative_path else None)
                log.add("failed", msg, data=data)
                e.events = list(log.events)
            raise

    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,  # unused: the speaker travels in each message's own field
    ) -> list[Path]:
        """Splice each translated message into its staged `.ks` and write it CP932 into `out_dir`.

        The same CP932 check the build makes is repeated here for a direct caller. `rewrite_ks` compares each
        message's source hash against the staged script, so a script that changed since the import is a `StaleExport`.
        """
        if lines := unencodable(messages):
            raise UnencodableText(lines)
        source = workdir / "source"
        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True)
        written: list[Path] = []
        for rel, msgs in messages.items():
            if not msgs:
                continue
            try:
                text = (source / rel).read_bytes().decode("cp932")
            except (OSError, UnicodeDecodeError):
                raise StaleExport(rel) from None
            target = out_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(rewrite_ks(text, msgs, rel).encode("cp932"))
            written.append(target)
        if not written:
            raise ValueError("nothing to export")
        # The build has no config of its own, so it reads the option the export was given (as Siglus's font).
        (out_dir / EXPORT_RECORD).write_text(json.dumps({"row_cap": config.get("hibiki_row_cap")}), encoding="utf-8")
        return written

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        """Pack the exported `.ks` files into `patch.dat` and write the build record beside it."""
        meta = _read_meta(workdir / "source")
        scripts = sorted(p for p in scripts_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".ks")
        if not scripts:
            raise RuntimeError("nothing to export")
        try:
            key = bytes.fromhex(meta["key"])
        except ValueError as e:
            raise RuntimeError("the import record's key is not valid hex; import the game again") from e
        entries = [(p.relative_to(scripts_dir).as_posix(), p.read_bytes()) for p in scripts]
        row_cap = _exported_row_cap(scripts_dir)
        exe = _patched_exe(workdir / "source", meta, row_cap)  # refuses before anything is written
        out_dir.mkdir(parents=True, exist_ok=True)
        exe_record = _write_exe(out_dir, meta, exe, row_cap)
        target = out_dir / self.patch_filename()
        try:
            target.write_bytes(build_dat(entries, key))
        except HibikiFormatError as e:
            raise RuntimeError(f"cannot build the patch: {e}") from e
        (out_dir / BUILD_MANIFEST).write_text(json.dumps({
            "slot_rel": meta["slot_rel"], "patch_sha256": _sha256(target),
            "replaces_existing": bool(meta.get("replaces_existing")),
            "original_sha256": meta.get("original_sha256"),
            **({"exe": exe_record} if exe_record else {}),
        }), encoding="utf-8")
        return target

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        """Put the patch in its `init.txt` slot: a new archive, or over an existing one with a backup.

        The record beside the patch must match the patch's bytes. A replacement follows `archive_swap`'s rules (the
        game's own archive is kept once as `<name>.tsumugi-orig`); a new slot refuses a file that is not our own
        earlier install. `needs_dll` does not apply.

        A row cap build also replaces the game's exe by the same rules (`exe_swap`), and a build without one puts back
        the exe an earlier install replaced. The exe and the slot are both checked before either changes, and the exe
        goes back when the archive copy then fails.
        """
        record = _built(patch)
        slot_rel = record["slot_rel"].replace("\\", "/")
        target = game_path / slot_rel
        if not _inside(target, game_path):
            raise InstallConflict(f"the {slot_rel} {NOT_INSIDE}")
        files = dict(installed_files or {})
        exe = exe_swap.plan_install(record.get("exe"), patch.parent, game_path, files)
        replaces = bool(record.get("replaces_existing"))
        if replaces:
            original = record.get("original_sha256")
            if not isinstance(original, str) or not original:
                raise ValueError(STALE_PATCH)
            previous = installed_sha if installed_name == slot_rel else None
            needs_backup = check_install(target, original, previous, files.get(slot_rel + BACKUP_SUFFIX), slot_rel)
        elif (target.exists() or target.is_symlink()) and not (installed_name == slot_rel and _is_ours(target, installed_sha)):
            raise InstallConflict(f"the game folder already has a {slot_rel} that is not ours; move it out first")
        prior = exe_swap.apply(exe)
        try:
            if replaces:
                slot_files = _replace_slot(patch, target, slot_rel, original, needs_backup)
            else:
                slot_files = _write_new_slot(patch, target, slot_rel)
        except BaseException:
            exe_swap.undo(exe, prior)
            raise
        exe_swap.finish(exe)
        return InstallResult(slot_rel, _sha256(target), False, slot_files | (exe.recorded if exe else {}))

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        """Put a replaced archive back from its backup, or delete the new slot we wrote, and put back a row cap exe.

        The exe and the slot are both checked before either changes; each is touched only while it is still ours.
        """
        if installed_name is None or installed_sha is None:
            return
        slot_rel = installed_name.replace("\\", "/")
        target = game_path / slot_rel
        if not _inside(target, game_path):
            raise InstallConflict(f"the {slot_rel} {NOT_INSIDE}; nothing was changed")
        files = dict(installed_files or {})
        exe = exe_swap.plan_restore(game_path, files)  # checked with the slot, before either changes
        slot_backup = slot_rel + BACKUP_SUFFIX in files
        if slot_backup:
            original = files.get(slot_rel + BACKUP_SUFFIX)
            restore = check_uninstall(target, installed_sha, original, slot_rel)
        elif target.exists() and not _is_ours(target, installed_sha):
            raise InstallConflict(f"the {slot_rel} in the game folder is not the patch we installed; nothing was changed")
        exe_swap.uninstall(exe)  # first: a running game locks it, and then nothing else has changed
        if slot_backup:
            finish_uninstall(target, restore, original)
        else:
            target.unlink(missing_ok=True)  # gone already: an earlier uninstall, or the owner removed it by hand
