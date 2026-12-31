"""Where a project's extracted scripts lie is kept relative to its folder, so the data folder can be moved."""
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import update

from app.core.config import load_settings
from app.db.models import Project
from app.db.session import open_db
from app.project_paths import full_extracted, stored_extracted
from app.projects import create_project, open_project


@pytest.mark.parametrize("inside, stored", [("a/dump", "dump"), ("b/dump", "../b/dump"), ("a", "."), ("a/x/y", "x/y")])
def test_a_folder_in_the_workspace_is_stored_relative(tmp_path, inside, stored):
    project = tmp_path / "ws" / "a"
    assert stored_extracted(project, tmp_path / "ws" / inside) == stored
    assert full_extracted(project, stored) == tmp_path / "ws" / inside


def test_a_folder_elsewhere_keeps_its_full_path(tmp_path):
    project = tmp_path / "ws" / "a"
    assert stored_extracted(project, tmp_path / "scripts") == str(tmp_path / "scripts")
    assert full_extracted(project, str(tmp_path / "scripts")) == tmp_path / "scripts"


@pytest.mark.parametrize("empty", [None, ""])
def test_no_folder_stays_none(tmp_path, empty):
    assert stored_extracted(tmp_path, empty) is None and full_extracted(tmp_path, empty) is None


def _set(ctx, **values):
    with ctx.Session() as db:
        db.execute(update(Project).values(**values))
        db.commit()


def _get(ctx):
    with ctx.Session() as db:
        return db.get(Project, ctx.slug)


def test_a_full_path_of_an_older_build_is_shortened_when_the_project_opens(project_ctx, tmp_path):
    long_ago = datetime(2026, 1, 1, tzinfo=UTC)
    _set(project_ctx, extracted_dir=str(project_ctx.dir / "dump"), updated_at=long_ago)
    open_db.cache_clear()
    again = open_project(load_settings(), project_ctx.slug)
    assert (_get(again).extracted_dir, _get(again).updated_at) == ("dump", long_ago)  # the list of projects sorts by it
    _set(again, extracted_dir=str(tmp_path / "scripts"))
    open_db.cache_clear()
    assert _get(open_project(load_settings(), project_ctx.slug)).extracted_dir == str(tmp_path / "scripts")


def test_the_projects_find_their_scripts_after_a_move(project_ctx, tmp_path, monkeypatch):
    other = create_project(load_settings(), title="u", game_path=tmp_path / "g", extracted_dir=project_ctx.dir, game_exe=None)
    assert _get(other).extracted_dir == "../t"
    open_db.cache_clear()
    Path(load_settings().workspace_root).rename(tmp_path / "moved")
    monkeypatch.setenv("GT_WORKSPACE", str(tmp_path / "moved"))
    again = open_project(load_settings(), "u")
    assert full_extracted(again.dir, _get(again).extracted_dir) == tmp_path / "moved" / "t"
