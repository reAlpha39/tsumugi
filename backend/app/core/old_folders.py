"""Until 2026-12-31 the app's folders were named GameTranslator; the first start of a newer build moves them.

`workspace_root` in settings.json and `extracted_dir` in each project.db hold full paths, so they change with the
folder. The settings folder moves last: while it stands under the old name, the next start goes on with the rest. Until
then `config.app_folder` keeps answering the old name, so a move that cannot be done costs no settings and no projects.
"""
import json
import logging
import os
import socket
import sqlite3
from contextlib import closing
from pathlib import Path

from app.core.config import APP_FOLDER, OLD_APP_FOLDER, SETTINGS_FILE, Settings, app_folder, config_home, data_home

logger = logging.getLogger(__name__)


def move_old_folders() -> None:
    """Called before the settings are read and before the log, which lies in one of the folders, is opened."""
    old, new = (config_home() / name for name in (OLD_APP_FOLDER, APP_FOLDER))
    if os.environ.get("GT_CONFIG_DIR") or app_folder(config_home()) != old:
        return
    try:
        path = old / SETTINGS_FILE
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if _is_served(saved.get("port", Settings.model_fields["port"].default)):
            return
        old_root, root = (data_home() / name / "workspace" for name in (OLD_APP_FOLDER, APP_FOLDER))
        if Path(saved.get("workspace_root", old_root)) == old_root:
            if old_root.parent.is_dir():
                old_root.parent.rename(root.parent)
            if path.exists():
                path.write_text(json.dumps({**saved, "workspace_root": str(root)}, indent=2), encoding="utf-8")
        # a list, not a generator: one database that cannot be read must not keep the others from their new path
        if all([_follow(db, old_root, root) for db in root.glob("*/project.db")]):
            old.rename(new)
    except (OSError, ValueError):
        logger.warning("could not move the folder %s to its new name; the next start tries again", old, exc_info=True)


def _is_served(port: int) -> bool:
    """Whether a server runs, which would go on in the old folders. Any program on its port counts."""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
    except OSError:
        return False
    return True


def _follow(db: Path, old_root: Path, root: Path) -> bool:
    """Points the project at its extracted scripts again, when they moved with the workspace. Not by open_db, which
    would upgrade the database."""
    try:
        with closing(sqlite3.connect(db)) as con, con:
            for slug, folder in con.execute("SELECT id, extracted_dir FROM project").fetchall():
                if folder and Path(folder).is_relative_to(old_root):
                    moved = str(root / Path(folder).relative_to(old_root))
                    con.execute("UPDATE project SET extracted_dir = ? WHERE id = ?", (moved, slug))
        return True
    except sqlite3.Error:
        logger.warning("could not change the scripts folder in %s", db, exc_info=True)
        return False
