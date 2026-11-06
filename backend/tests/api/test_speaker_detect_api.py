"""GET /speakers/detect proposes speaker keys for an imported `.ks` project without writing anything."""

from app.db.models import Line, Project, ScriptFile
from tests.api.test_projects_api import session_for

NAMES = ["莉愛", "澪", "忍"]
TAG_NAME_KEYS = {"speaker_tag_pattern": "^【(.+?)】$"}


def tag_name_script(i: int) -> str:
    return "".join(f"[【{NAMES[(i + j) % 3]}】]\n本文{i}_{j}[p]\n" for j in range(10))


def project_for(client, sample_game, tmp_path, files: dict[str, str], config: dict | None = None) -> str:
    ext = tmp_path / "scripts"
    ext.mkdir()
    for name, body in files.items():
        (ext / name).write_text(body, encoding="utf-8")
    slug = client.post("/api/projects", json={"title": "Detect", "game_path": str(sample_game), "extracted_dir": str(ext)})
    slug = slug.json()["id"]
    if config is not None:
        assert client.patch(f"/api/projects/{slug}", json={"parser_config": config}).status_code == 200
    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200
    return slug


def tag_name_files() -> dict[str, str]:
    return {f"{i}.ks": tag_name_script(i) for i in range(10)}


def detect(client, slug: str) -> dict:
    r = client.get(f"/api/projects/{slug}/speakers/detect")
    assert r.status_code == 200
    return r.json()


def imported_without_speakers(client, sample_game, tmp_path) -> str:
    """The first import saves the keys, so strip them and import again: an imported project that reads no speaker."""
    slug = project_for(client, sample_game, tmp_path, tag_name_files())
    config = client.get(f"/api/projects/{slug}").json()["parser_config"]
    assert config["speaker_tag_pattern"] == TAG_NAME_KEYS["speaker_tag_pattern"]
    stripped = {k: v for k, v in config.items() if k != "speaker_tag_pattern"}
    assert client.patch(f"/api/projects/{slug}", json={"parser_config": stripped}).status_code == 200
    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200
    return slug


def test_detect_proposes_tag_name_speakers(client, sample_game, tmp_path):
    slug = imported_without_speakers(client, sample_game, tmp_path)
    body = detect(client, slug)
    assert body["applies"] is True and body["reason"] is None
    assert body["keys"] == TAG_NAME_KEYS
    assert (body["messages"], body["named"], body["names"], body["skipped"]) == (100, 100, 3, 0)
    assert "【" in body["summary"]


def test_detect_writes_nothing(client, sample_game, tmp_path):
    slug = imported_without_speakers(client, sample_game, tmp_path)
    before = client.get(f"/api/projects/{slug}").json()["parser_config"]
    detect(client, slug)
    assert client.get(f"/api/projects/{slug}").json()["parser_config"] == before
    with session_for(slug) as db:
        assert {line.speaker_raw for line in db.query(Line)} == {None}


def test_apply_and_reimport_keeps_every_translation(client, sample_game, tmp_path):
    slug = imported_without_speakers(client, sample_game, tmp_path)
    with session_for(slug) as db:
        lines = db.query(Line).order_by(Line.id).limit(2).all()
        ids = [line.id for line in lines]
        for line in lines:
            line.translation, line.status = f"EN {line.id}", "drafted"
        total = db.query(Line).count()
        db.commit()
    config = client.get(f"/api/projects/{slug}").json()["parser_config"]
    keys = detect(client, slug)["keys"]
    assert client.patch(f"/api/projects/{slug}", json={"parser_config": {**config, **keys}}).status_code == 200
    again = client.post(f"/api/projects/{slug}/import", json={}).json()
    assert again["kept"] == total and again["orphaned"] == 0 and again["new"] == 0
    with session_for(slug) as db:
        assert [db.get(Line, i).translation for i in ids] == [f"EN {i}" for i in ids]
        assert db.query(Line).filter(Line.speaker_raw.is_not(None)).count() == total


def test_held_speaker_key_is_not_proposed(client, sample_game, tmp_path):
    slug = imported_without_speakers(client, sample_game, tmp_path)
    config = client.get(f"/api/projects/{slug}").json()["parser_config"]
    assert client.patch(f"/api/projects/{slug}", json={"parser_config": {**config, "speaker_tag": None}}).status_code == 200
    body = detect(client, slug)
    assert body["applies"] is False and body["reason"] == "set by hand" and body["keys"] == {}


def test_held_speaker_tag_export_is_not_proposed(client, sample_game, tmp_path):
    slug = imported_without_speakers(client, sample_game, tmp_path)
    config = client.get(f"/api/projects/{slug}").json()["parser_config"]
    assert client.patch(f"/api/projects/{slug}", json={"parser_config": {**config, "speaker_tag_export": True}}).status_code == 200
    assert detect(client, slug)["applies"] is False


def test_scn_project_does_not_apply(client, project_slug):
    with session_for(project_slug) as db:
        for file in db.query(ScriptFile):
            file.relative_path = file.relative_path.replace(".ks", ".ks.scn")
        db.commit()
    assert client.get(f"/api/projects/{project_slug}").json()["reads_ks"] is False
    body = detect(client, project_slug)
    assert body["applies"] is False and body["reason"]


def test_a_non_kirikiri_project_does_not_apply(client, project_slug):
    with session_for(project_slug) as db:
        db.get(Project, project_slug).engine = "bgi"
        db.commit()
    assert client.get(f"/api/projects/{project_slug}").json()["reads_ks"] is False
    assert detect(client, project_slug)["applies"] is False


def test_ks_project_reads_ks(client, sample_game, tmp_path):
    slug = project_for(client, sample_game, tmp_path, tag_name_files())
    assert client.get(f"/api/projects/{slug}").json()["reads_ks"] is True


def test_unparseable_script_is_skipped(client, sample_game, tmp_path):
    slug = imported_without_speakers(client, sample_game, tmp_path)
    source = client.get(f"/api/projects/{slug}").json()  # the project exists; break one staged script on disk
    from app.core.config import load_settings
    from app.projects import open_project

    ctx = open_project(load_settings(), slug)
    (ctx.dir / "source" / "0.ks").write_text("[iscript]\nvar a = 1;\n", encoding="utf-8")
    body = detect(client, slug)
    assert body["skipped"] == 1 and body["keys"] == TAG_NAME_KEYS and source["engine"] == "kirikiri"


def test_nothing_found_answers_empty_keys(client, sample_game, tmp_path):
    files = {f"{i}.ks": "".join(f"本文{i}_{j}[p]\n" for j in range(10)) for i in range(10)}
    slug = project_for(client, sample_game, tmp_path, files)
    body = detect(client, slug)
    assert body["applies"] is True and body["keys"] == {} and "no speaker convention" in body["summary"]


def test_a_project_with_no_ks_source_does_not_apply(client, project_slug):
    from app.core.config import load_settings
    from app.projects import open_project

    for p in (open_project(load_settings(), project_slug).dir / "source").rglob("*.ks"):
        p.unlink()
    body = detect(client, project_slug)
    assert body["applies"] is False and body["reason"]
