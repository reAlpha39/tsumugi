import pytest

from app.core.config import load_settings
from app.db.models import Line, Project, ScriptFile
from app.db.session import open_db
from app.main_app import create_app
from tests.conftest import _logged_in
from tests.fakes import fake_scn
from tests.fixtures import SAMPLE_KS, ks_bytes


@pytest.fixture(autouse=True)
def launched(monkeypatch):
    calls = []
    monkeypatch.setattr("app.patching.subprocess.Popen", lambda args, cwd: calls.append(args))
    return calls


def test_finish_after_restart(client, project_slug, sample_game, fake_tools):
    url = f"/api/projects/{project_slug}/dump"
    assert client.post(f"{url}/start").json()["running"] is True
    (sample_game / "unencrypted/scenario").mkdir(parents=True)
    (sample_game / "unencrypted/scenario/first.ks").write_bytes(ks_bytes(SAMPLE_KS, "cp932"))
    open_db.cache_clear()  # a new server process: nothing cached from before
    fresh = _logged_in(create_app(load_settings()), ("127.0.0.1", 50000))
    assert fresh.get(url).json()["scripts_seen"] == 1
    r = fresh.post(f"{url}/finish")
    assert r.status_code == 200 and r.json()["dump"] == {"moved": 1, "copied": 0, "deleted": 0}
    assert r.json()["import"]["kept"] == 7 and fresh.get(url).json()["running"] is False


def test_game_folder_change_refused_while_dumping(client, project_slug, sample_game, tmp_path, fake_tools):
    url = f"/api/projects/{project_slug}"
    other = tmp_path / "other copy"  # another copy of the game, with the user's own loose files
    other.mkdir()
    for name in ("game.exe", "data.xp3"):
        (other / name).write_bytes((sample_game / name).read_bytes())
    (other / "unencrypted").mkdir()
    (other / "unencrypted/fan.ks").write_bytes(b"fan")
    assert client.post(f"{url}/dump/start").status_code == 200
    r = client.patch(f"{url}/game", json={"game_path": str(other)})
    assert (r.status_code, r.json()) == (409, {"detail": "finish the dump before changing the game folder"})
    assert client.patch(f"{url}/game", json={"game_path": str(sample_game), "game_exe": "game.exe"}).status_code == 200
    (sample_game / "unencrypted/scenario").mkdir(parents=True)
    (sample_game / "unencrypted/scenario/first.ks").write_bytes(ks_bytes(SAMPLE_KS, "cp932"))
    assert client.post(f"{url}/dump/finish").status_code == 200
    assert (other / "unencrypted/fan.ks").read_bytes() == b"fan"
    assert client.patch(f"{url}/game", json={"game_path": str(other)}).status_code == 200  # no dump running now


def _dump(client, url, game, files: dict[str, bytes]) -> dict:
    assert client.post(f"{url}/start").status_code == 200
    (game / "unencrypted").mkdir(exist_ok=True)
    for name, data in files.items():
        (game / "unencrypted" / name).write_bytes(data)
    r = client.post(f"{url}/finish")
    assert r.status_code == 200, r.json()
    return r.json()["import"]


def test_finish_imports_a_game_whose_archive_index_is_unreadable(client, project_slug, sample_game, fake_tools, vntextpatch):
    (sample_game / "broken.xp3").write_bytes(b"junk" * 20)  # scripts from a dump mean the game is protected
    summary = _dump(client, f"/api/projects/{project_slug}/dump", sample_game, {"a.ks.scn": fake_scn([{"message": "あ"}])})
    assert summary["new"] == 1 and summary["needs_unencrypted_dll"] is True


def test_second_dump_keeps_translations(client, project_slug, sample_game, db_for, fake_tools, vntextpatch):
    url = f"/api/projects/{project_slug}/dump"
    a = fake_scn([{"message": "あ"}, {"name": "少女", "message": "「え？」"}])
    assert _dump(client, url, sample_game, {"a.ks.scn": a})["new"] == 2
    with db_for(project_slug) as db:
        line = db.query(Line).join(ScriptFile).filter(ScriptFile.relative_path == "a.ks.scn", Line.ordinal == 0).one()
        line.translation, line.status = "Ah", "accepted"
        db.commit()
    summary = _dump(client, url, sample_game, {"a.ks.scn": a, "b.ks.scn": fake_scn([{"message": "い"}])})
    assert summary["kept"] >= 1 and summary["new"] == 1
    with db_for(project_slug) as db:
        assert db.get(Line, line.id).translation == "Ah"


def test_dump_keeps_the_scripts_only_in_the_previous_extracted_folder(
    client, project_slug, sample_game, tmp_path, db_for, fake_tools, vntextpatch
):
    url = f"/api/projects/{project_slug}"
    (tmp_path / "garbro/scenario").mkdir(parents=True)  # a partial extraction the user set before dumping
    (tmp_path / "garbro/scenario/b.ks.scn").write_bytes(fake_scn([{"message": "い"}]))
    assert client.patch(f"{url}/game", json={"extracted_dir": str(tmp_path / "garbro")}).status_code == 200
    assert client.post(f"{url}/import", json={}).json()["new"] == 1
    with db_for(project_slug) as db:
        line = db.query(Line).join(ScriptFile).filter(ScriptFile.relative_path == "scenario/b.ks.scn").one()
        line.translation, line.status = "I", "accepted"
        db.commit()
    summary = _dump(client, f"{url}/dump", sample_game, {"a.ks.scn": fake_scn([{"message": "あ"}])})
    assert (summary["new"], summary["kept"], summary["orphaned"]) == (1, 1, 0)
    with db_for(project_slug) as db:
        assert (db.get(Line, line.id).status, db.get(Line, line.id).translation) == ("accepted", "I")


def test_dump_routes_host_only(lan_client, project_slug):
    url = f"/api/projects/{project_slug}/dump"
    assert lan_client.post(f"{url}/start").status_code == 403
    assert lan_client.post(f"{url}/finish").status_code == 403
    r = lan_client.get(url)
    assert (r.status_code, r.json()) == (200, {"running": False, "started_at": None, "scripts_seen": 0})


def test_dump_route_errors(client, project_slug, sample_game, db_for, fake_tools, monkeypatch):
    url = f"/api/projects/{project_slug}/dump"
    assert client.post(f"{url}/finish").status_code == 409  # no dump running
    (sample_game / "version.dll").write_bytes(b"someone else's dll")
    assert client.post(f"{url}/start").status_code == 409
    (sample_game / "version.dll").unlink()
    with db_for(project_slug) as db:
        db.get(Project, project_slug).game_exe = None; db.commit()
    assert client.post(f"{url}/start").status_code == 422
    with db_for(project_slug) as db:
        db.get(Project, project_slug).game_exe = "game.exe"; db.commit()
    assert client.post(f"{url}/start").status_code == 200
    assert client.post(f"{url}/start").status_code == 409  # already running
    (sample_game / "unencrypted").mkdir()
    (sample_game / "unencrypted/bg.tlg").write_bytes(b"bg")

    def in_use(self, missing_ok=False):
        raise PermissionError(13, "in use", str(self))

    monkeypatch.setattr("pathlib.Path.unlink", in_use)
    r = client.post(f"{url}/finish")
    assert (r.status_code, r.json()) == (409, {"detail": "close the game first"})
