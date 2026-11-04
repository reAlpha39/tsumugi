"""The whole Siglus loop through the real routes: extract, import, build, install, uninstall.

The game folder holds one `Scene.pck`, which is the archive `siglus-ssu` reads here (a JSON string table, the shape
the fake writes), so the build, the install's record and the uninstall's restore are all the production path. The
extraction job runs inline, as in `test_extract_job.py`: `POST /extract/cxdec` queues it and the test runs it.
"""

import hashlib
import json
from types import SimpleNamespace

import pytest

from app.db.models import Line, Project, ScriptFile
from app.siglus_extract import run_siglus_extract
from tests.engines.siglus.conftest import INCOUNTS, siglus_fake  # noqa: F401  the fake CLI and its plan, as a fixture

SANA = 'KOE(000100020,001)@T("【サナ】「さむっ…」")R'
NARRATION = '@T("地の文")R'
# What the game's `Scene.pck` holds: one string table per scene, and the counts `-a` prints.
ROWS = {"a": [[0, 3, "_00ef_ny"], [1, 3, "【サナ】「さむっ…」"], [2, 3, "地の文"]], "b": [[0, 3, "地の文"]]}
ARCHIVE = {"counts": {**INCOUNTS, "scn_name": 2, "scn_data_index": 2, "scn_data_cnt": 2}, "scenes": ROWS}
# What the tool unpacks and what its text maps hold; the Sana line is the one the flow translates. An untouched row's
# replacement is its own text, as the tool writes it (an empty one means the export blanked the row).
SCENES = {
    "a": {"ss": f"{SANA}\n",
          "csv": [(0, 3, "_00ef_ny", "_00ef_ny"), (1, 3, "【サナ】「さむっ…」", "【サナ】「さむっ…」"),
                  (2, 3, "地の文", "地の文")]},
    "b": {"ss": f"{NARRATION}\n", "csv": [(0, 3, "地の文", "地の文")]},
}
TRANSLATED = "【サナ】So cold..."
BACKUP = "Scene.pck.tsumugi-orig"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def project(app, client, ctx_for, tmp_path):
    """A Siglus project created through `POST /api/projects`, its game folder holding the archive."""
    game = tmp_path / "siglus-game"
    game.mkdir()
    (game / "SiglusEngine.exe").write_bytes(b"MZ")
    (game / "Scene.pck").write_text(json.dumps(ARCHIVE), encoding="utf-8")
    r = client.post("/api/projects", json={"title": "Siglus", "game_path": str(game), "game_exe": "SiglusEngine.exe"})
    assert r.status_code == 201
    slug = r.json()["id"]
    return SimpleNamespace(url=f"/api/projects/{slug}", slug=slug, game=game, ctx=ctx_for(slug),
                           settings=app.state.settings)


@pytest.fixture
def extract(client, siglus_fake, monkeypatch):
    """`POST /extract/cxdec`, then the job itself inline: the thread the route starts is stubbed for that one call."""

    def run(project) -> None:
        siglus_fake.plan(profile=2, scenes=SCENES)
        with monkeypatch.context() as m:
            m.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
            r = client.post(f"{project.url}/extract/cxdec")
        assert r.status_code == 201
        run_siglus_extract(project.ctx, project.settings, r.json()["job_id"])

    return run


def translate(project, text: str = TRANSLATED) -> None:
    """One line of `a.ss`, translated and accepted, as the owner would leave it."""
    with project.ctx.Session() as db:
        line = db.query(Line).join(ScriptFile).filter(ScriptFile.relative_path == "a.ss", Line.ordinal == 0).one()
        line.translation, line.status = text, "accepted"
        db.commit()


def row(project) -> Project:
    with project.ctx.Session() as db:
        return db.get_one(Project, project.slug)


def test_build_install_and_uninstall_through_the_routes(client, project, extract):
    extract(project)
    translate(project)
    original = (project.game / "Scene.pck").read_bytes()

    r = client.post(f"{project.url}/patch/build")
    assert r.status_code == 200, r.json()
    assert r.json()["patch"].endswith("Scene.pck")
    built = (project.ctx.dir / "build" / "Scene.pck").read_bytes()

    r = client.post(f"{project.url}/patch/install")
    assert r.status_code == 200, r.json()
    assert r.json()["name"] == "Scene.pck"
    assert (project.game / "Scene.pck").read_bytes() == built
    assert (project.game / BACKUP).read_bytes() == original
    installed = row(project)
    assert installed.installed_patch_name == "Scene.pck"
    assert installed.installed_patch_sha256 == sha(built)
    assert installed.installed_files == {"Scene.pck": sha(built), BACKUP: sha(original)}

    assert client.post(f"{project.url}/patch/uninstall").status_code == 204
    assert (project.game / "Scene.pck").read_bytes() == original
    assert not (project.game / BACKUP).exists()
    cleared = row(project)
    assert (cleared.installed_patch_name, cleared.installed_patch_sha256, cleared.installed_files) == (None, None, {})


def test_a_build_with_nothing_translated_is_409(client, project, extract):
    extract(project)
    r = client.post(f"{project.url}/patch/build")
    assert (r.status_code, r.json()) == (409, {"detail": "nothing_to_export"})


def test_a_build_with_unencodable_text_is_422_and_names_the_line(client, project, extract):
    extract(project)
    translate(project, "Caf\u00e9")
    r = client.post(f"{project.url}/patch/build")
    assert r.status_code == 422 and r.json()["detail"] != "nothing_to_export"
    assert "a.ss:0" in r.json()["detail"]  # the shared cp932 check, not a silent `?` in the game
    assert not (project.ctx.dir / "build" / "Scene.pck").exists()


def test_a_build_with_a_scene_changed_since_the_import_is_409_stale(client, project, extract):
    extract(project)
    translate(project)
    (project.ctx.dir / "source" / "a.ss").write_bytes(SCENES["a"]["ss"].replace("さむっ", "あつっ").encode("cp932"))
    r = client.post(f"{project.url}/patch/build")
    assert (r.status_code, r.json()) == (409, {"detail": "stale", "file": "a.ss"})


def test_installing_before_building_is_422(client, project):
    r = client.post(f"{project.url}/patch/install")
    assert (r.status_code, r.json()) == (422, {"detail": "build the patch first"})


def test_uninstall_after_the_scene_pck_changed_is_409_and_changes_nothing(client, project, extract):
    extract(project)
    translate(project)
    assert client.post(f"{project.url}/patch/build").status_code == 200
    assert client.post(f"{project.url}/patch/install").status_code == 200
    (project.game / "Scene.pck").write_bytes(b"an official update replaced it")
    before = sorted(p.name for p in project.game.iterdir())
    r = client.post(f"{project.url}/patch/uninstall")
    assert r.status_code == 409
    assert "not the patch we installed" in r.json()["detail"]
    assert (project.game / "Scene.pck").read_bytes() == b"an official update replaced it"
    assert sorted(p.name for p in project.game.iterdir()) == before  # the backup stays, so nothing is lost
    assert row(project).installed_patch_name == "Scene.pck"  # the record still says what is installed


def test_extracting_after_an_install_reads_the_backup(client, project, extract, siglus_fake):
    """The last step of the loop: our patch is in place, so the extraction must read the game's own archive."""
    extract(project)
    translate(project)
    assert client.post(f"{project.url}/patch/build").status_code == 200
    assert client.post(f"{project.url}/patch/install").status_code == 200
    original = (project.game / BACKUP).read_bytes()
    extract(project)
    assert [call[-1] for call in siglus_fake.calls() if call[:1] == ["test"]][-1] == str(project.game / BACKUP)
    assert (project.ctx.dir / "dump" / "Scene.original.pck").read_bytes() == original
