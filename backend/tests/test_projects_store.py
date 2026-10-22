from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import load_settings
from app.db.models import Job, Line, Project, PromptTemplate, ScriptFile
from app.db.session import open_db
from app.engines.kirikiri.ks_parser import ParserConfig
from app.projects import create_project, list_projects, open_project, parser_config, slugify


def test_create_and_list(tmp_path):
    game = tmp_path / "ゲーム フォルダ"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    s = load_settings()
    a = create_project(s, title="Fate/stay night", game_path=game, extracted_dir=None, game_exe="game.exe")
    b = create_project(s, title="Fate/stay night", game_path=game, extracted_dir=None, game_exe=None)
    assert (a.slug, b.slug) == ("fate-stay-night", "fate-stay-night-2")
    assert [p.id for p in list_projects(s)] == ["fate-stay-night", "fate-stay-night-2"]
    with a.Session() as db:
        assert db.query(PromptTemplate).filter_by(stage="draft", is_active=True).count() == 1


def test_slug_for_japanese_title(tmp_path):
    assert slugify("月姫") == "project"


def test_slug_is_valid_and_bounded():
    assert slugify("  --A  B!!") == "a-b"
    assert len(slugify("x" * 200)) == 64


def test_exe_outside_game_rejected(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    with pytest.raises(ValueError):
        create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe="../evil.exe")


def test_missing_folders_rejected(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    with pytest.raises(ValueError):
        create_project(load_settings(), title="x", game_path=tmp_path / "nope", extracted_dir=None, game_exe=None)
    with pytest.raises(ValueError):
        create_project(load_settings(), title="x", game_path=game, extracted_dir=tmp_path / "nope", game_exe=None)
    assert list_projects(load_settings()) == []


def test_extracted_dir_stored(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    ext = tmp_path / "ext"
    ext.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=ext, game_exe=None)
    with ctx.Session() as db:
        assert db.query(Project).one().extracted_dir == str(ext)


def test_open_rejects_traversal_and_unknown():
    with pytest.raises(KeyError):
        open_project(load_settings(), "../x")
    with pytest.raises(KeyError):
        open_project(load_settings(), "missing")


def test_defaults_and_parser_config(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe=None)
    with ctx.Session() as db:
        p = db.query(Project).one()
        assert (p.chars_per_line, p.lines_per_box, p.installed_dll) == (60, 3, False)
        assert (p.parser_config, p.stage_runners, p.style_guide) == ({}, {}, "")
        assert parser_config(p) == ParserConfig()
        f = ScriptFile(relative_path="a.ks", source_sha256="0")
        db.add(f)
        db.flush()
        line = Line(file_id=f.id, ordinal=0, line_type="narration", source_raw="x", source_hash="h")
        db.add(line)
        db.commit()
        assert (line.status, line.qc_status) == ("untranslated", "clean")
        assert (line.qc_issues, line.qc_ignored, line.flags) == ([], [], [])


def test_in_place_json_mutation_is_saved(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe=None)
    with ctx.Session() as db:
        db.add(Job(stage="draft", status="done"))
        db.commit()
    with ctx.Session() as db:
        job = db.query(Job).one()
        job.log.append({"line_ids": [1], "error": "boom"})
        job.summary["lines"] = 3
        db.commit()
    with ctx.Session() as db:
        job = db.query(Job).one()
        assert job.log == [{"line_ids": [1], "error": "boom"}]
        assert job.summary == {"lines": 3}
        assert job.created_at.tzinfo is UTC  # reloaded rows are aware, so datetime math never mixes naive and aware
        assert datetime.now(UTC) - job.created_at >= timedelta(0)


def test_stale_running_job_marked_failed(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe=None)
    with ctx.Session() as db:
        db.add(Job(stage="draft", status="running", runner={}, scope={}, options={}, log=[]))
        db.add(Job(stage="draft", status="done", runner={}, scope={}, options={}, log=[]))
        db.commit()
    open_db.cache_clear()
    with open_project(load_settings(), ctx.slug).Session() as db:
        failed, done = db.query(Job).order_by(Job.id).all()
        assert failed.status == "failed" and failed.finished_at is not None
        assert failed.log[-1] == {"line_ids": [], "error": "server restarted"}
        assert done.status == "done" and done.finished_at is None and done.log == []
