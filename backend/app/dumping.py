"""Dump by playing (spec 2.2): while extract-unencrypted.txt is in the game folder, the bundled version.dll saves
every file the game reads into <game>/unencrypted/. Finish collects the scripts into <workspace>/<slug>/dump/ and
deletes only what appeared there since Start."""

import shutil
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from app import patching
from app.core.config import Settings
from app.db.models import Project
from app.engines import extraction_refusal
from app.engines.kirikiri.adapter import DLL, DUMP_TRIGGER, OVERRIDE_DIR, dll_to_place
from app.project_paths import full_extracted, stored_extracted
from app.projects import ProjectContext, check_inputs
from app.queries import active_extract_job_id

SCRIPT_SUFFIXES = (".ks", ".scn", ".bgi", ".ybn", ".ast", ".lua", ".ss", ".ws2")


class DumpRefused(Exception):
    """Start while our patch is installed, a dump or an agent is running, or Finish with no dump running."""


class DumpLocked(Exception):
    """The game still has a dumped file open. Nothing is lost and Finish can be retried."""


def dump_dir(ctx: ProjectContext) -> Path:
    return ctx.dir / "dump"


def start_dump(ctx: ProjectContext, settings: Settings) -> dict:
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if refusal := extraction_refusal(project.engine):  # version.dll is Kirikiri's, and nothing would remove it
            raise DumpRefused(refusal)
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        if project.installed_patch_name:
            raise DumpRefused("uninstall the patch first")
        if project.dump_state is not None:
            raise DumpRefused("a dump is already running")
        if active_extract_job_id(db) is not None:
            raise DumpRefused("an extract is running; stop it or let it finish first")
        bundled = dll_to_place(settings, game_path)
        folder, was_ours = game_path / OVERRIDE_DIR, project.installed_dll
        # Committed before anything is written, so a Finish after any failure below still removes the trigger.
        # Finish works on game_path as recorded here: `preexisting` describes this folder and no other.
        project.dump_state = {
            "started_at": datetime.now(UTC).isoformat(),
            "game_path": str(game_path),
            "preexisting": _files(folder),
            "folder_existed": folder.is_dir(),
        }
        project.installed_dll = was_ours or bundled is not None
        db.commit()
        try:
            if bundled:
                shutil.copyfile(bundled, game_path / DLL)
            (game_path / DUMP_TRIGGER).touch()
            patching.launch(ctx, settings, use_loader=False)
        except BaseException:
            (game_path / DUMP_TRIGGER).unlink(missing_ok=True)
            if bundled:
                (game_path / DLL).unlink(missing_ok=True)
            project.dump_state, project.installed_dll = None, was_ours
            db.commit()
            raise
    return dump_status(ctx)


def dump_status(ctx: ProjectContext) -> dict:
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
    if (state := project.dump_state) is None:
        return {"running": False, "started_at": None, "scripts_seen": 0}
    preexisting = set(state["preexisting"])
    files = _files(Path(state["game_path"]) / OVERRIDE_DIR)
    return {
        "running": True,
        "started_at": state["started_at"],
        "scripts_seen": sum(_is_script(rel) and rel not in preexisting for rel in files),
    }


def finish_dump(ctx: ProjectContext, settings: Settings) -> dict:
    """Repeatable: dump_state stays set until every file step is done, so a retry after any failure is safe.
    A game folder that is gone (deleted, an unplugged drive) holds no trigger and no dumped files: every file
    step finds nothing, and the dump ends instead of failing on every retry."""
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if (state := project.dump_state) is None:
            raise DumpRefused("no dump is running")
        game_path = Path(state["game_path"])
        try:
            (game_path / DUMP_TRIGGER).unlink(missing_ok=True)
            counts = _collect(game_path / OVERRIDE_DIR, state, dump_dir(ctx))
        except PermissionError as e:  # Windows: the game still has the file open
            raise DumpLocked(f"close the game first: {e}") from e
        seed_dump_from(full_extracted(ctx.dir, project.extracted_dir), dump_dir(ctx))
        project.dump_state, project.extracted_dir = None, stored_extracted(ctx.dir, dump_dir(ctx))
        db.commit()
    return counts


def _collect(folder: Path, state: dict, target: Path) -> dict:
    """Copies every script to target/<basename> (of two with the same name, the later one wins), then deletes what
    appeared since Start. Copy, then delete: a rename cannot cross drives, and a failed delete loses nothing."""
    preexisting = set(state["preexisting"])
    files = _files(folder)
    new = [rel for rel in files if rel not in preexisting]
    kept_scripts = [rel for rel in files if rel in preexisting and _is_script(rel)]
    target.mkdir(parents=True, exist_ok=True)
    for rel in [*kept_scripts, *filter(_is_script, new)]:
        shutil.copy2(folder / rel, target / PurePosixPath(rel).name)
    for rel in new:
        (folder / rel).unlink()
    # ponytail: every empty subfolder goes, even one that was empty before Start; it holds nothing to lose.
    for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(sub.iterdir()):
            sub.rmdir()
    if not state["folder_existed"] and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
    moved = sum(map(_is_script, new))
    return {"moved": moved, "copied": len(kept_scripts), "deleted": len(new) - moved}


def seed_dump_from(previous: Path | None, target: Path) -> int:
    """Before the project's extracted folder becomes target (dump/), copies in the scripts of the folder it was (a
    partial extraction, say) whose names target lacks, so the next import does not orphan their lines. What target
    holds is newer and wins. Reads previous only; returns the count.

    A `.lua` keeps its path: it is a scenario only under `scenario/`, so flattening it to its basename would orphan
    every line it holds. Every other script flattens, as a dump is.
    """
    if previous is None or not previous.is_dir() or previous.resolve() == target.resolve():
        return 0
    # a `.lua` is deduped by its whole path, because two `scenario/NN/a.lua` share a basename and only one would survive
    present = {_seed_key(p, target) for p in _scripts(target)}
    copied = 0
    for path in _scripts(previous):
        rel = path.relative_to(previous) if path.suffix.lower() == ".lua" else Path(path.name)
        key = rel.as_posix().lower() if path.suffix.lower() == ".lua" else rel.name.lower()
        if key not in present:
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target / rel)
            sidecar = path.with_name(path.name + ".json")  # a BGI, Yu-ris or Artemis script's strings, read once by the job
            if path.suffix.lower() in (".bgi", ".ybn", ".ast", ".lua") and sidecar.is_file():
                shutil.copy2(sidecar, (target / rel).with_name(rel.name + ".json"))
            text_map = path.with_suffix(".dat.csv")  # a Siglus scene's rows: `a.ss` reads `a.dat.csv`
            if path.suffix.lower() == ".ss" and text_map.is_file():
                shutil.copy2(text_map, target / text_map.name)
            present.add(key)
            copied += 1
    return copied


def _seed_key(path: Path, root: Path) -> str:
    """How `seed_dump_from` dedupes a script already in target: a `.lua` by its whole path, everything else by name."""
    return path.relative_to(root).as_posix().lower() if path.suffix.lower() == ".lua" else path.name.lower()


def _scripts(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if _is_script(p.name) and p.is_file())


def count_scripts(folder: Path) -> int:
    return len(_scripts(folder))


def _files(folder: Path) -> list[str]:
    if not folder.is_dir():
        return []
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def _is_script(rel: str) -> bool:
    return rel.lower().endswith(SCRIPT_SUFFIXES)
