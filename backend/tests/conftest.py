import os
import tempfile
from pathlib import Path

import keyring
import pytest
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

from app.core.config import load_settings, save_settings
from app.db.models import Job, Line, Project, ScriptFile
from app.engines.base import promote_source
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.kirikiri.ks_parser import parse
from app.importer import apply_import
from app.main_app import create_app
from app.projects import ProjectContext, create_project, open_project
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes
from tests.helpers.xp3 import write_xp3

BASE = "http://127.0.0.1:8765"


def _load_local_env() -> None:
    """`local.env` at the repo root (git-ignored): KEY=value lines for the paths that differ per machine, so a test
    that needs a real game on this box reads it from there instead of having the path in the source."""
    try:
        text = (Path(__file__).resolve().parents[2] / "local.env").read_text(encoding="utf-8")
    except OSError:
        return
    for line in text.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


_load_local_env()

# Some test modules read the settings while they are imported, before `isolated_env`: never from the user's own folder.
_import_folder = tempfile.TemporaryDirectory(prefix="tsumugi-tests-")
os.environ["GT_CONFIG_DIR"], os.environ["GT_WORKSPACE"] = _import_folder.name, str(Path(_import_folder.name) / "ws")


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        self._store: dict[tuple[str, str], str] = {}

    def set_password(self, service, username, password):
        self._store[(service, username)] = password

    def get_password(self, service, username):
        return self._store.get((service, username))

    def delete_password(self, service, username):
        if (service, username) not in self._store:
            raise PasswordDeleteError("not found")
        del self._store[(service, username)]


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("GT_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("GT_WORKSPACE", str(tmp_path / "ws"))
    keyring.set_keyring(MemoryKeyring())


@pytest.fixture
def app():
    return create_app(load_settings())


def _logged_in(app, client_addr):
    c = TestClient(app, base_url=BASE, client=client_addr, headers={"Origin": BASE})
    r = c.post("/api/session", json={"token": app.state.settings.access_token})
    assert r.status_code == 204
    return c


@pytest.fixture
def project_ctx(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    return create_project(load_settings(), title="t", game_path=game, extracted_dir=None, game_exe=None)


@pytest.fixture
def db(project_ctx):
    session = project_ctx.Session()
    yield session
    session.close()


@pytest.fixture
def db_for():  # `with db_for(slug) as db:` closes the session on exit
    return lambda slug: open_project(load_settings(), slug).Session()


@pytest.fixture
def ctx_for():
    return lambda slug: open_project(load_settings(), slug)


@pytest.fixture
def client(app):
    return _logged_in(app, ("127.0.0.1", 50000))


@pytest.fixture
def lan_client(app):
    return _logged_in(app, ("192.168.1.20", 50000))


def _kirikiri_game(folder, ks_text):
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    write_xp3(folder / "data.xp3", {"scenario/first.ks": ks_bytes(ks_text, "cp932")})
    return folder


@pytest.fixture
def sample_game(tmp_path):  # a space and Japanese in the path (Review Focus 4)
    return _kirikiri_game(tmp_path / "ゲーム フォルダ", SAMPLE_KS)


def import_sample(ctx: ProjectContext, game: Path) -> None:
    """Imports the sample game into ctx's own project DB (its 7 lines, all untranslated)."""
    config = SAMPLE_CONFIG.to_dict()
    result = KirikiriAdapter(load_settings()).import_scripts(game, None, ctx.dir, config, frozenset(), None)
    with ctx.Session() as session:
        session.get(Project, ctx.slug).parser_config = config
        apply_import(session, result)
        session.commit()
    promote_source(ctx.dir)


@pytest.fixture
def imported_lines(db, project_ctx, sample_game):
    import_sample(project_ctx, sample_game)
    return db.query(Line).order_by(Line.ordinal).all()


@pytest.fixture
def make_job(db):
    def make(*, stage, options, status="queued"):
        job = Job(stage=stage, status=status, runner={}, scope={}, options=options, log=[])
        db.add(job)
        db.flush()
        return job

    return make


@pytest.fixture
def ctx_with_lines(sample_game):
    """A project with the 7 sample lines, ordered by ordinal; line 0 (the voice-tag line) is approved "X"."""
    settings = load_settings()
    ctx = create_project(settings, title="Pipeline", game_path=sample_game, extracted_dir=None, game_exe="game.exe")
    import_sample(ctx, sample_game)
    with ctx.Session() as session:
        lines = session.query(Line).order_by(Line.ordinal).all()
        lines[0].status, lines[0].translation = "approved", "X"
        session.commit()
    return ctx, lines


@pytest.fixture
def make_job_ctx():
    def make(ctx, *, stage, options, status="queued") -> int:
        with ctx.Session() as session:
            job = Job(stage=stage, status=status, runner={}, scope={}, options=options, log=[])
            session.add(job)
            session.commit()
            return job.id

    return make


@pytest.fixture
def many_lines(db):  # 75 lines in one file
    script = ScriptFile(relative_path="many.ks", source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"行{i}", source_hash=f"h{i}")
        for i in range(75)
    ]
    db.add_all(lines)
    db.flush()
    return lines


@pytest.fixture
def fake_tools(tmp_path, request, monkeypatch):
    """Dummy bundled tools, as the folder load_settings() gives (the adapter calls it)."""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "Xp3Pack.exe").write_bytes(b"MZ")
    (tools / "KirikiriDescrambler.exe").write_bytes(b"MZ")
    (tools / "version.dll").write_bytes(b"bundled dll")
    (tools / "KrkrPatch").mkdir()
    (tools / "KrkrPatch" / "KrkrPatchLoader.exe").write_bytes(b"MZ loader")
    (tools / "KrkrPatch" / "KrkrPatch.dll").write_bytes(b"MZ krkrpatch dll")
    monkeypatch.setattr("app.core.config.TOOL_DIR", tools)
    settings = load_settings()
    if "app" in request.fixturenames:  # that app was built with the settings from before
        request.getfixturevalue("app").state.settings = settings
    return tools


@pytest.fixture
def imported_workdir(tmp_path):
    source = tmp_path / "w/source/scenario/first.ks"
    source.parent.mkdir(parents=True)
    source.write_bytes(ks_bytes(SAMPLE_KS, "cp932"))
    return tmp_path / "w", parse(SAMPLE_KS, SAMPLE_CONFIG)


@pytest.fixture
def broken_game(tmp_path):
    return _kirikiri_game(tmp_path / "broken", "あ\r\nい[voice\r\n")


@pytest.fixture
def project(db):  # the Project row of db's own project, the one imported_lines fills
    return db.query(Project).one()


@pytest.fixture
def settings_with_le(app):
    app.state.settings = app.state.settings.model_copy(update={"locale_emulator_path": "C:/LE/LEProc.exe"})
    save_settings(app.state.settings)


@pytest.fixture
def project_without_exe(client, sample_game):
    r = client.post("/api/projects", json={"title": "No exe", "game_path": str(sample_game)})
    assert r.status_code == 201
    return r.json()["id"]


@pytest.fixture
def project_slug(client, sample_game):
    r = client.post("/api/projects", json={"title": "Sample", "game_path": str(sample_game), "game_exe": "game.exe"})
    assert r.status_code == 201
    slug = r.json()["id"]
    assert client.patch(f"/api/projects/{slug}", json={"parser_config": SAMPLE_CONFIG.to_dict()}).status_code == 200
    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200
    return slug
