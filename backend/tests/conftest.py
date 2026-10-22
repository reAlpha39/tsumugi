import keyring
import pytest
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

from app.core.config import load_settings
from app.main_app import create_app
from app.projects import create_project

BASE = "http://127.0.0.1:8765"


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
def client(app):
    return _logged_in(app, ("127.0.0.1", 50000))


@pytest.fixture
def lan_client(app):
    return _logged_in(app, ("192.168.1.20", 50000))
