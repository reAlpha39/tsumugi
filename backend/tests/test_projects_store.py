import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.core import proc
from app.core.config import load_settings
from app.db import session
from app.db.models import AiResponse, Job, Line, Project, PromptTemplate, ScriptFile
from app.db.session import open_db
from app.engines.kirikiri.ks_parser import ParserConfig
from app.projects import create_project, list_projects, open_project, parser_config, slugify
from sqlalchemy.dialects import sqlite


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


def test_create_project_records_the_engine(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="T", game_path=game, extracted_dir=None, game_exe=None, engine="yuris")
    with ctx.Session() as db:
        assert db.get_one(Project, ctx.slug).engine == "yuris"
    plain = create_project(load_settings(), title="K", game_path=game, extracted_dir=None, game_exe=None)
    with plain.Session() as db:
        assert db.get_one(Project, plain.slug).engine == "kirikiri"  # the default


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


def test_stale_running_job_marked_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(session, "_server_process", True)  # only the server's own open fails stale jobs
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


def _create_old_table(path: Path, table, *, without: str) -> None:
    """An on-disk table as an older build left it: the model's columns minus one."""
    cols = ", ".join(
        f"{c.name} {c.type.compile(dialect=sqlite.dialect())}{' PRIMARY KEY' if c.primary_key else ''}"
        for c in table.columns
        if c.name != without
    )
    with sqlite3.connect(path) as conn:
        conn.execute(f"CREATE TABLE {table.name} ({cols})")


def test_open_db_adds_missing_columns(tmp_path):
    path = tmp_path / "old.sqlite"
    _create_old_table(path, Project.__table__, without="dump_state")
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO project (id, title, game_path) VALUES ('old', 'Old', '/g')")
    state = {"started_at": "x", "preexisting": [], "folder_existed": False}
    with open_db(path)() as db:
        project = db.get(Project, "old")
        assert project.dump_state is None
        project.dump_state = state
        db.commit()
    with open_db(path)() as db:
        assert db.get(Project, "old").dump_state == state


def test_open_db_refuses_missing_required_column(tmp_path):
    path = tmp_path / "old.sqlite"
    _create_old_table(path, ScriptFile.__table__, without="source_sha256")
    with pytest.raises(RuntimeError, match="script_file.source_sha256"):
        open_db(path)


def test_open_db_tolerates_a_concurrent_column_add(tmp_path, monkeypatch):
    # Two threads can both read dump_state as missing; the one whose ADD COLUMN loses must not fail the open.
    monkeypatch.setattr(session, "_table_columns", lambda conn, table: {c.name for c in table.columns} - {"dump_state"})
    with open_db(tmp_path / "new.sqlite")() as db:
        assert db.query(Project).count() == 0


def test_open_db_adds_fluency_guard_standalone_honorifics(tmp_path):
    path = tmp_path / "old.sqlite"
    _create_old_table(path, Project.__table__, without="fluency_guard_standalone_honorifics")
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO project (id, title, game_path) VALUES ('old', 'Old', '/g')")
    with open_db(path)() as db:
        project = db.get(Project, "old")
        assert project.fluency_guard_standalone_honorifics is True


def test_open_db_adds_assistant_mode_to_an_older_database(tmp_path):
    path = tmp_path / 'old-assistant.sqlite'
    with open_db(path)() as db:
        db.add(Project(id='old', title='Old', game_path='/g'))
        db.commit()
    with sqlite3.connect(path) as conn:
        conn.execute('ALTER TABLE project DROP COLUMN assistant_mode')
    open_db.cache_clear()
    with open_db(path)() as db:
        assert db.get(Project, 'old').assistant_mode is None
    with sqlite3.connect(path) as conn:
        assert 'assistant_mode' in {row[1] for row in conn.execute('PRAGMA table_info(project)')}


def test_open_db_adds_build_time_and_usage_to_an_older_database(tmp_path):
    path = tmp_path / 'old-overview.sqlite'
    with open_db(path)() as db:
        db.add(Project(id='old', title='Old', game_path='/g'))
        db.commit()
    with sqlite3.connect(path) as conn:
        conn.execute('ALTER TABLE project DROP COLUMN patch_built_at')
        conn.execute('ALTER TABLE project DROP COLUMN assistant_usage')
        conn.execute('ALTER TABLE project DROP COLUMN installed_built_at')
    open_db.cache_clear()
    with open_db(path)() as db:
        project = db.get(Project, 'old')
        assert (project.patch_built_at, project.assistant_usage, project.installed_built_at) == (None, None, None)


def test_project_out_shape_unchanged(tmp_path):
    from app.api.projects import project_out
    from app.projects import ProjectContext
    with open_db(tmp_path / 'project.sqlite')() as db:
        project = Project(id='test', title='Test', game_path='/g')
        db.add(project)
        db.flush()
        assert 'assistant_mode' not in project_out(ProjectContext('test', tmp_path, None), db, project)


def test_open_db_adds_installed_files_to_an_older_database(tmp_path):
    path = tmp_path / "old-installed.sqlite"
    _create_old_table(path, Project.__table__, without="installed_files")
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO project (id, title, game_path) VALUES ('old', 'Old', '/g')")
    with open_db(path)() as db:
        assert db.get(Project, "old").installed_files == {}


def test_open_db_adds_install_method_to_an_older_database(tmp_path):
    path = tmp_path / "old-method.sqlite"
    _create_old_table(path, Project.__table__, without="install_method")
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO project (id, title, game_path) VALUES ('old', 'Old', '/g')")
    with open_db(path)() as db:
        assert db.get(Project, "old").install_method == "version_dll"


def test_open_db_adds_missing_indexes(tmp_path):
    # The review and polish checks look up ai_response by line_id once per line; without the index each lookup
    # scans the whole table, so a run's selection and finish grow with lines times responses.
    path = tmp_path / "old.sqlite"
    _create_old_table(path, AiResponse.__table__, without="")
    open_db(path)
    with sqlite3.connect(path) as conn:
        names = {row[1] for row in conn.execute("PRAGMA index_list(ai_response)")}
    assert "ix_ai_response_line_id" in names


def test_open_outside_the_server_leaves_jobs_and_live_processes_alone(tmp_path, monkeypatch):
    """A side script opening a live project must not fail the server's running job or kill its agy calls."""
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe=None)
    with ctx.Session() as db:
        db.add(Job(stage="draft", status="running", runner={}, scope={}, options={}, log=[]))
        db.commit()
    killed = []
    monkeypatch.setattr(session, "_server_process", False)  # a test of main() in this process sets it
    monkeypatch.setattr(proc, "kill_tree_by_pid", killed.append)
    monkeypatch.setattr(proc, "_pid_file", lambda: tmp_path / "live_pids.json")
    (tmp_path / "live_pids.json").write_text("[4242]", encoding="utf-8")
    open_db.cache_clear()
    with open_project(load_settings(), ctx.slug).Session() as db:
        job = db.query(Job).one()
        assert job.status == "running" and job.log == []
    assert killed == [] and (tmp_path / "live_pids.json").is_file()


def test_open_db_adds_escalate_group_size_as_5(tmp_path):
    path = tmp_path / "old-escalate-group.sqlite"
    _create_old_table(path, Project.__table__, without="escalate_group_size")
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO project (id, title, game_path) VALUES ('old', 'Old', '/g')")
    with open_db(path)() as db:
        assert db.get(Project, "old").escalate_group_size == 5


@pytest.mark.parametrize("status, finished, live", [
    ("queued", False, True), ("running", False, True), ("paused", False, True), ("cancelled", False, True),
    ("cancelled", True, False), ("done", True, False), ("failed", True, False),
])
def test_has_live_job_looks_at_every_open_project(tmp_path, status, finished, live):
    open_db.cache_clear()  # projects of other tests
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="x", game_path=game, extracted_dir=None, game_exe=None)
    create_project(load_settings(), title="idle", game_path=game, extracted_dir=None, game_exe=None)
    with ctx.Session() as db:
        db.add(Job(stage="draft", status=status, runner={}, scope={}, options={}, log=[],
                   finished_at=datetime.now(UTC) if finished else None))
        db.commit()
    assert session.has_live_job() is live
