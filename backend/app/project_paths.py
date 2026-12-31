"""Where a project's extracted scripts lie, kept relative to the project's folder when they are in the same workspace,
so the workspace can be moved or restored elsewhere. With `/`, so a copy opens on any system."""
import os
from pathlib import Path


def stored_extracted(project_dir: Path, folder: Path | str | None) -> str | None:
    """What `Project.extracted_dir` holds for this folder: `dump`, `../other/dump`, or a full path outside."""
    if not folder:
        return None
    full, project_dir = Path(folder).absolute(), project_dir.absolute()
    if full.is_relative_to(project_dir.parent):
        return Path(os.path.relpath(full, project_dir)).as_posix()
    return str(folder)


def full_extracted(project_dir: Path, stored: str | None) -> Path | None:
    if not stored:
        return None
    folder = Path(stored)
    return folder if folder.is_absolute() else Path(os.path.normpath(project_dir / folder))
