import hashlib
import threading

import pytest

import app.api.projects as projects_api
import app.engines as engines
from app.core.config import load_settings
from app.db.models import Character, Job, Line, Project
from app.engines import ADAPTERS, BY_ENGINE
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.importer import apply_import as real_apply_import
from app.projects import open_project
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes
from tests.engines.hibiki.helpers import KEY, build_idi_arc, build_pe, make_dat_with_lst
from tests.helpers.ybn import build_ysc, story
from tests.helpers.ypf import build_ypf, extract_game
from tests.helpers.xp3 import write_xp3
from tests.prepare_helpers import seed_character, seed_style_guide


def session_for(slug):
    return open_project(load_settings(), slug).Session()


def hibiki_game(folder, scripts):
    """A synthetic hibiki game folder: a PE with `IDI_ARC` plus one base `.dat`."""
    (folder / "arc").mkdir(parents=True, exist_ok=True)
    payloads = [(name, text if isinstance(text, bytes) else text.encode("cp932")) for name, text in scripts.items()]
    raw, lst = make_dat_with_lst(payloads)
    (folder / "arc/system.dat").write_bytes(raw)
    (folder / "bride.exe").write_bytes(build_pe(build_idi_arc(b'@addarc path="arc/system.dat"\n', lst)))
    return folder


def test_lan_cannot_create(lan_client, sample_game):
    assert lan_client.post("/api/projects", json={"title": "x", "game_path": str(sample_game)}).status_code == 403


def test_create_import_and_reimport(client, sample_game):
    slug = client.post("/api/projects", json={"title": "Sample", "game_path": str(sample_game)}).json()["id"]
    client.patch(f"/api/projects/{slug}", json={"parser_config": SAMPLE_CONFIG.to_dict()})
    assert client.post(f"/api/projects/{slug}/import", json={}).json()["new"] == 7
    assert client.post(f"/api/projects/{slug}/import", json={}).json()["kept"] == 7
    assert client.get(f"/api/projects/{slug}").json()["progress"]["total"] == 7


def test_import_resolves_speakers(client, sample_game):
    slug = client.post("/api/projects", json={"title": "Sample", "game_path": str(sample_game)}).json()["id"]
    client.patch(f"/api/projects/{slug}", json={"parser_config": SAMPLE_CONFIG.to_dict()})
    with session_for(slug) as db:
        rin = Character(name_jp="凛", aliases=["リン"])
        db.add(rin)
        db.commit()
        rin_id = rin.id

    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200

    with session_for(slug) as db:
        owners = {line.speaker_raw: line.character_id for line in db.query(Line)}
    assert owners["リン"] == rin_id
    assert {owner for speaker, owner in owners.items() if speaker != "リン"} == {None}


def test_bad_parser_config_rejected(client, project_slug):
    assert client.patch(f"/api/projects/{project_slug}", json={"parser_config": {"boundary_tags": 5}}).status_code == 422


def test_bad_siglus_font_rejected_and_a_good_one_saved(client, project_slug):
    url = f"/api/projects/{project_slug}"
    assert client.patch(url, json={"parser_config": {"siglus_font": 'a"b'}}).status_code == 422
    assert client.patch(url, json={"parser_config": {"siglus_font": "ＭＳ ゴシック"}}).status_code == 200


def test_import_parse_error_shape(client, broken_game):
    slug = client.post("/api/projects", json={"title": "B", "game_path": str(broken_game)}).json()["id"]
    body = client.post(f"/api/projects/{slug}/import", json={}).json()
    assert body["detail"] == "parse_error" and body["line"] == 2


def test_hibiki_import_returns_events_on_200_and_422_while_kirikiri_omits_them(client, sample_game, tmp_path):
    ok = hibiki_game(tmp_path / "ok", {"common.ks": '@nm t="A" s=a\nこんにちは[np]\n'})
    slug = client.post("/api/projects", json={"title": "H", "game_path": str(ok)}).json()["id"]
    assert client.post(f"/api/projects/{slug}/import", json={}).json()["events"][-1]["stage"] == "import"

    bad = hibiki_game(tmp_path / "bad", {"bad.ks": b"\x81"})
    slug2 = client.post("/api/projects", json={"title": "H2", "game_path": str(bad)}).json()["id"]
    r = client.post(f"/api/projects/{slug2}/import", json={})
    assert r.status_code == 422 and r.json()["events"][-1]["kind"] == "failed"

    kiri = client.post("/api/projects", json={"title": "K", "game_path": str(sample_game)}).json()["id"]
    client.patch(f"/api/projects/{kiri}", json={"parser_config": SAMPLE_CONFIG.to_dict()})
    assert "events" not in client.post(f"/api/projects/{kiri}/import", json={}).json()


def test_failed_reimport_leaves_source_untouched(client, project_slug, sample_game):  # spec 4.2: nothing is written
    src = load_settings().workspace_root / project_slug / "source/scenario/first.ks"
    before = src.read_bytes()
    write_xp3(sample_game / "data.xp3", {"scenario/first.ks": ks_bytes("あ\r\nい[voice\r\n", "cp932")})
    assert client.post(f"/api/projects/{project_slug}/import", json={}).status_code == 422
    assert src.read_bytes() == before and not (src.parents[2] / "source.new").exists()


def test_progress_counts_and_needs_you(client, project_slug):
    with open_project(load_settings(), project_slug).Session() as db:
        a, b, c, d = db.query(Line).order_by(Line.ordinal).limit(4)
        a.status, a.translation, a.qc_status = "drafted", "x", "error"
        b.status, b.translation, b.flags = "drafted", "y", [{"stage": "review", "author": "m", "note": "n", "created_at": "t"}]
        c.status, c.translation = "accepted", "z"
        d.status, d.translation = "reviewed", "w"  # a human edit
        db.add(Job(stage="draft", status="done", runner={}, scope={}, options={"pipeline": True}, log=[{"line_ids": [99999], "error": "x"}]))
        db.commit()
    p = client.get(f"/api/projects/{project_slug}").json()
    assert p["progress"] == {
        "total": 7, "translated": 4, "accepted": 1, "reviewed": 1, "approved": 0, "needs_you": 2, "errors": 1, "warnings": 0
    }
    assert p["last_run"]["status"] == "done"


def test_needs_you_counts_latest_run_failures_and_orphans(client, project_slug):
    with session_for(project_slug) as db:
        a, b, c = db.query(Line).order_by(Line.ordinal).limit(3)
        c.status, c.translation = "orphaned", "kept"  # an orphan counts while it holds a translation
        def job(status, options, failed_ids):
            log = [{"line_ids": failed_ids, "error": "Runner error: x"}] if failed_ids else []
            return Job(stage="draft", status=status, runner={}, scope={}, options=options, log=log)

        db.add_all([
            job("failed", {"pipeline": True}, [b.id]),
            job("done_with_errors", {"pipeline": True}, [a.id]),
            job("done", {}, []),  # newest, but not a pipeline run
        ])
        db.commit()
    p = client.get(f"/api/projects/{project_slug}").json()
    assert (p["progress"]["needs_you"], p["progress"]["total"]) == (2, 6)  # a (latest run failed it) and the orphan
    assert p["last_run"]["status"] == "done_with_errors" and p["last_run"]["finished_at"] is None


def test_project_out_and_list(client, project_slug):
    with session_for(project_slug) as db:
        db.get(Project, project_slug).installed_patch_sha256 = "secret-hash"
        db.get(Project, project_slug).dump_state = {"started_at": "x", "preexisting": [], "folder_existed": True}
        db.commit()
    (listed,) = client.get("/api/projects").json()
    assert listed == {k: v for k, v in client.get(f"/api/projects/{project_slug}").json().items() if k != "reference_waiting"}
    assert listed["id"] == "sample" and listed["game_exe"] == "game.exe" and listed["last_run"] is None
    assert "installed_patch_sha256" not in listed and listed["installed_patch_name"] is None
    assert "dump_state" not in listed
    assert client.get("/api/projects/nope").status_code == 404


def test_the_list_counts_several_projects_at_once_and_keeps_their_order(client, sample_game, monkeypatch):
    """In a row, 54 projects took half a second, and every new one added to it."""
    for title in ("Beta", "Alpha", "Gamma"):
        body = {"title": title, "game_path": str(sample_game), "game_exe": "game.exe"}
        assert client.post("/api/projects", json=body).status_code == 201
    together = threading.Barrier(3, timeout=10)  # breaks unless three counts are under way at the same time
    count = projects_api.project_out

    def counted(*args, **kwargs):
        together.wait()
        return count(*args, **kwargs)

    monkeypatch.setattr(projects_api, "project_out", counted)
    assert [p["id"] for p in client.get("/api/projects").json()] == ["alpha", "beta", "gamma"]


def test_create_records_the_detected_engine(client, sample_game):
    slug = client.post("/api/projects", json={"title": "Sample", "game_path": str(sample_game)}).json()["id"]
    with session_for(slug) as db:
        assert db.get(Project, slug).engine == "kirikiri"


def test_a_reimport_corrects_a_changed_engine(client, project_slug, db_for):
    with db_for(project_slug) as db:  # the game folder was replaced by one of another engine
        db.get(Project, project_slug).engine = "yuris"
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/import", json={}).status_code == 200
    with db_for(project_slug) as db:
        assert db.get(Project, project_slug).engine == "kirikiri"


def test_pointing_a_project_at_another_engines_game_corrects_the_engine(
    client, project_slug, db_for, sample_game, tmp_path, monkeypatch
):
    """The game settings route re-detects, so a project moved to a Yu-ris folder stops building for Kirikiri."""
    class StubAdapter(KirikiriAdapter):  # stands in for the Yu-ris adapter until Task 5 lands
        @classmethod
        def engine_name(cls) -> str:
            return "yuris"

        def identify(self, game_path):
            return (game_path / "game.ypf").exists()

    monkeypatch.setitem(BY_ENGINE, "yuris", StubAdapter)
    monkeypatch.setattr(engines, "ADAPTERS", [*ADAPTERS, StubAdapter])
    url = f"/api/projects/{project_slug}/game"
    yuris_game = tmp_path / "yuris"
    yuris_game.mkdir()
    (yuris_game / "game.ypf").write_bytes(b"YPF\x00")

    r = client.patch(url, json={"game_path": str(yuris_game)})
    assert r.status_code == 200 and r.json()["engine"] == "yuris"
    with db_for(project_slug) as db:
        assert db.get(Project, project_slug).engine == "yuris"

    r = client.patch(url, json={"game_path": str(sample_game)})  # and back again
    assert r.status_code == 200 and r.json()["engine"] == "kirikiri"
    with db_for(project_slug) as db:
        assert db.get(Project, project_slug).engine == "kirikiri"


def test_create_rejects_bad_input(client, tmp_path, sample_game):
    def create(**body):
        return client.post("/api/projects", json={"title": "x", **body})

    r = create(game_path=str(tmp_path / "missing"))
    assert r.status_code == 422 and "does not exist" in r.json()["detail"]
    (tmp_path / "plain").mkdir()
    assert create(game_path=str(tmp_path / "plain")).json() == {"detail": "no supported engine detected"}
    assert create(game_path=str(sample_game), game_exe="../evil.exe").status_code == 422


def test_pasted_quotes_and_spaces_are_dropped(client, sample_game):  # Windows "Copy as path" quotes the path
    r = client.post("/api/projects", json={"title": "x", "game_path": f' "{sample_game}" ', "game_exe": '"game.exe"'})
    assert r.status_code == 201
    assert (r.json()["game_path"], r.json()["game_exe"]) == (str(sample_game), "game.exe")
    r = client.patch(f"/api/projects/{r.json()['id']}/game", json={"game_exe": f'"{sample_game / "game.exe"}"'})
    assert r.status_code == 200 and r.json()["game_exe"] == str(sample_game / "game.exe")
    assert client.post("/api/projects", json={"title": "x", "game_path": ' "" '}).status_code == 422


def test_patch_project_settings(client, project_slug):
    changes = {"chars_per_line": 48, "style_guide": "Keep honorifics.", "stage_runners": {"draft": "local"}}
    r = client.patch(f"/api/projects/{project_slug}", json=changes)
    assert r.status_code == 200
    out = r.json()
    assert (out["chars_per_line"], out["lines_per_box"], out["stage_runners"]) == (48, 3, {"draft": "local"})
    assert "style_guide" not in out
    assert client.patch(f"/api/projects/{project_slug}", json={"chars_per_line": 0}).status_code == 422


def test_no_project_read_returns_the_style_guide(client, project_slug):
    client.patch(f"/api/projects/{project_slug}", json={"style_guide": "Keep honorifics."})
    assert all("style_guide" not in p for p in client.get("/api/projects").json())
    assert "style_guide" not in client.get(f"/api/projects/{project_slug}").json()
    assert client.get(f"/api/projects/{project_slug}/style-guide/history").json()["style_guide"] == "Keep honorifics."


def test_patch_project_settings_accepts_empty_stage_runner(client, project_slug):
    changes = {"stage_runners": {"draft": "local", "autofix": ""}}
    r = client.patch(f"/api/projects/{project_slug}", json=changes)
    assert r.status_code == 200
    assert r.json()["stage_runners"] == {"draft": "local", "autofix": ""}


def test_project_fluency_guard_standalone_honorifics_setting(client, project_slug):
    r = client.get(f"/api/projects/{project_slug}")
    assert r.status_code == 200
    assert r.json()["fluency_guard_standalone_honorifics"] is True

    r = client.patch(f"/api/projects/{project_slug}", json={"fluency_guard_standalone_honorifics": False})
    assert r.status_code == 200
    assert r.json()["fluency_guard_standalone_honorifics"] is False

    r = client.get(f"/api/projects/{project_slug}")
    assert r.status_code == 200
    assert r.json()["fluency_guard_standalone_honorifics"] is False


def test_patch_check_rereview_restores_round_trips(client, project_slug):
    r = client.get(f"/api/projects/{project_slug}")
    assert r.json()["check_rereview_restores"] is True

    r = client.patch(f"/api/projects/{project_slug}", json={"check_rereview_restores": False})
    assert r.status_code == 200
    assert r.json()["check_rereview_restores"] is False

    r = client.get(f"/api/projects/{project_slug}")
    assert r.json()["check_rereview_restores"] is False


def test_game_settings_host_only_and_validated(client, lan_client, project_slug, tmp_path):
    url = f"/api/projects/{project_slug}/game"
    assert lan_client.patch(url, json={"game_exe": "game.exe"}).status_code == 403
    assert client.patch(url, json={"game_exe": "../evil.exe"}).status_code == 422
    assert client.patch(url, json={"extracted_dir": str(tmp_path / "missing")}).status_code == 422
    ext = tmp_path / "ext"
    ext.mkdir()
    r = client.patch(url, json={"extracted_dir": str(ext)})
    assert r.status_code == 200 and r.json()["extracted_dir"] == str(ext) and r.json()["game_exe"] == "game.exe"
    assert client.patch(url, json={"extracted_dir": None}).json()["extracted_dir"] is None


def test_parser_config_change_rechecks_qc(client, project_slug):  # tag classes need no re-import (spec 4.2)
    with session_for(project_slug) as db:
        line = db.query(Line).filter(Line.source_raw.contains("聖杯")).one()  # its source holds a reflow [r]
        line.translation, line.status = "The Holy Grail War begins tonight. No turning back.", "drafted"
        db.commit()
    keep = [*SAMPLE_CONFIG.tag_classes["keep"], "r"]
    config = {**SAMPLE_CONFIG.to_dict(), "tag_classes": {"keep": keep, "reflow": []}}
    assert client.patch(f"/api/projects/{project_slug}", json={"parser_config": config}).status_code == 200
    with session_for(project_slug) as db:
        line = db.get(Line, line.id)
        assert line.qc_status == "error" and [i["message"] for i in line.qc_issues] == ["Missing tag [r]"]


def test_default_font_size_change_rechecks_the_box(client, project_slug):
    sixteen = " ".join(["aaaa"] * 16)
    client.patch(f"/api/projects/{project_slug}", json={"chars_per_line": 48, "lines_per_box": 3})
    with session_for(project_slug) as db:
        line = db.query(Line).first()
        line.translation, line.status, line.font_size = sixteen, "drafted", 45
        db.commit()
        line_id = line.id
    config = {**SAMPLE_CONFIG.to_dict(), "bgi_default_font_size": 36}
    assert client.patch(f"/api/projects/{project_slug}", json={"parser_config": config}).status_code == 200
    with session_for(project_slug) as db:
        assert "BOX_OVERFLOW" in [i["rule"] for i in db.get(Line, line_id).qc_issues]
    assert client.patch(f"/api/projects/{project_slug}", json={"parser_config": SAMPLE_CONFIG.to_dict()}).status_code == 200
    with session_for(project_slug) as db:
        assert "BOX_OVERFLOW" not in [i["rule"] for i in db.get(Line, line_id).qc_issues]


def _add_new_line_to_game(game):
    write_xp3(game / "data.xp3", {"scenario/first.ks": ks_bytes(SAMPLE_KS + "新しい行[p]\r\n", "cp932")})


def _active_job(slug, status):
    with session_for(slug) as db:
        db.add(Job(stage="draft", status=status, runner={}, scope={}, options={}, log=[]))
        db.commit()


@pytest.mark.parametrize("status", ["queued", "running", "paused"])
def test_import_refused_while_a_job_is_active(client, project_slug, sample_game, status):
    _add_new_line_to_game(sample_game)
    _active_job(project_slug, status)
    r = client.post(f"/api/projects/{project_slug}/import", json={})
    assert r.status_code == 409 and "job" in r.json()["detail"]
    with session_for(project_slug) as db:
        assert db.query(Line).count() == 7


def test_run_import_ignores_the_calling_job(project_slug, ctx_for):  # an extract job imports what it extracted
    _active_job(project_slug, "running")
    with session_for(project_slug) as db:
        job_id = db.query(Job.id).scalar()
    assert projects_api.run_import(ctx_for(project_slug), load_settings(), None, except_job_id=job_id)["kept"] == 7


def test_import_refused_when_a_job_starts_during_staging(client, project_slug, sample_game, monkeypatch):
    _add_new_line_to_game(sample_game)
    real_import_scripts = KirikiriAdapter.import_scripts

    def stage_then_job_starts(self, *args):
        result = real_import_scripts(self, *args)
        _active_job(project_slug, "queued")
        return result

    monkeypatch.setattr(KirikiriAdapter, "import_scripts", stage_then_job_starts)
    assert client.post(f"/api/projects/{project_slug}/import", json={}).status_code == 409
    with session_for(project_slug) as db:
        assert db.query(Line).count() == 7
    assert not (load_settings().workspace_root / project_slug / "source.new").exists()


def test_reimport_skips_our_installed_patch(client, project_slug, sample_game):  # Review Focus 3
    patch = sample_game / "patch2.xp3"
    write_xp3(patch, {"first.ks": ks_bytes("Ours[p]\r\n", "cp932")})
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.installed_patch_name = "patch2.xp3"
        project.installed_patch_sha256 = hashlib.sha256(patch.read_bytes()).hexdigest()
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/import", json={}).json() == \
        {"kept": 7, "moved": 0, "new": 0, "orphaned": 0, "needs_unencrypted_dll": False, "unreadable": []}


def test_reimport_skips_our_krkrpatch_archive(client, project_slug, sample_game):  # Review Focus 1
    patch = sample_game / "patch.xp3"
    write_xp3(patch, {"first.ks": ks_bytes("Ours[p]\r\n", "cp932")})
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.installed_patch_name = "krkrpatch"
        project.installed_files = {"patch.xp3": hashlib.sha256(patch.read_bytes()).hexdigest()}
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/import", json={}).json()["new"] == 0


def test_reimport_reads_an_official_patch_that_replaced_ours(client, project_slug, sample_game):
    write_xp3(sample_game / "patch2.xp3", {"first.ks": ks_bytes("Official[p]\r\n", "cp932")})  # an updater's
    with session_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.installed_patch_name, project.installed_patch_sha256 = "patch2.xp3", "0" * 64  # recorded for our file
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/import", json={}).json()["new"] == 1


def test_reimport_rechecks_translations_whose_source_changed(client, project_slug):
    with session_for(project_slug) as db:
        first = db.query(Line).order_by(Line.ordinal).first()  # its source holds a [voice] tag
        first.source_raw, first.translation, first.status = "old text", '"Get back!"', "drafted"
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/import", json={}).json()["kept"] == 7
    with session_for(project_slug) as db:
        line = db.get(Line, first.id)
        assert line.source_raw != "old text" and line.qc_status == "error"
        assert line.qc_issues[0]["rule"] == "TAG_PRESERVATION"


def test_failure_after_staging_rolls_back(client, project_slug, sample_game, monkeypatch):  # spec 4.2 step 4
    src = load_settings().workspace_root / project_slug / "source/scenario/first.ks"
    before = src.read_bytes()
    write_xp3(sample_game / "data.xp3", {"scenario/first.ks": ks_bytes(SAMPLE_KS + "新しい行[p]\r\n", "cp932")})

    def apply_then_fail(db, result):
        real_apply_import(db, result)  # flushes the new line, then fails before the commit
        raise RuntimeError("boom")

    monkeypatch.setattr(projects_api, "apply_import", apply_then_fail)
    with pytest.raises(RuntimeError, match="boom"):
        client.post(f"/api/projects/{project_slug}/import", json={})
    with session_for(project_slug) as db:
        assert db.query(Line).count() == 7
    assert src.read_bytes() == before and not (src.parents[2] / "source.new").exists()


def test_concurrent_import_rejected(client, project_slug):
    lock = projects_api._import_lock(load_settings().workspace_root / project_slug)
    with lock:
        r = client.post(f"/api/projects/{project_slug}/import", json={})
    assert r.status_code == 409
    assert client.post(f"/api/projects/{project_slug}/import", json={}).status_code == 200


def _game_with(client, tmp_path, data_xp3: bytes | dict):
    game = tmp_path / "g2"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    if isinstance(data_xp3, bytes):
        (game / "data.xp3").write_bytes(data_xp3)
    else:
        write_xp3(game / "data.xp3", data_xp3)
    return client.post("/api/projects", json={"title": "G", "game_path": str(game)}).json()["id"]


def test_a_yuris_import_reports_the_scripts_it_could_not_read(client, tmp_path):
    """One unreadable scene out of many must not fail the import, and the answer must name it."""
    game = tmp_path / "yuris"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    build_ypf(game / "data.ypf", {
        "ysbin/ysc.ybn": build_ysc(),
        "ysbin/yst00001.ybn": story([{"message": "\u3053\u3093\u306b\u3061\u306f"}]),
        "ysbin/yst00002.ybn": story([{"message": "\u4e8c"}]),
    })
    ext = extract_game(game, tmp_path / "ext")
    (ext / "ysbin/yst00002.ybn.json").unlink()  # a script the extraction left without its JSON
    payload = {"title": "Y", "game_path": str(game), "extracted_dir": str(ext)}
    slug = client.post("/api/projects", json=payload).json()["id"]
    body = client.post(f"/api/projects/{slug}/import", json={}).json()
    assert body["new"] == 1 and body["unreadable"] == ["ysbin/yst00002.ybn"]


def test_encryption_errors(client, tmp_path):
    slug = _game_with(client, tmp_path, b"junk" * 20)  # unreadable index
    r = client.post(f"/api/projects/{slug}/import", json={})
    assert (r.status_code, r.json()) == (409, {"detail": "needs_encryption_answer"})
    r = client.post(f"/api/projects/{slug}/import", json={"encrypted": True})
    assert r.status_code == 409 and r.json()["detail"] == "encrypted"
    assert r.json()["message"] == (
        "The game's raw scripts are encrypted. Get them with Dump by playing or Let an agent extract, "
        "or extract them with GARbro or KrkrExtract and set the extracted folder."
    )


def test_duplicate_script_name_has_null_line(client, tmp_path):
    slug = _game_with(client, tmp_path, {"a/x.ks": ks_bytes("あ[p]", "cp932"), "b/x.ks": ks_bytes("い[p]", "cp932")})
    body = client.post(f"/api/projects/{slug}/import", json={}).json()
    assert body["detail"] == "parse_error" and body["line"] is None and "duplicate script name" in body["reason"]


def test_missing_descrambler_is_424(app, client, tmp_path):  # always the case off Windows for scrambled scripts
    app.state.settings = app.state.settings.model_copy(update={"tool_dir": tmp_path / "no-tools"})
    slug = _game_with(client, tmp_path, {"first.ks": b"\xfe\xfe\x01" + b"\x00" * 10})
    r = client.post(f"/api/projects/{slug}/import", json={})
    assert r.status_code == 424 and "KirikiriDescrambler.exe not found" in r.json()["detail"]


def test_file_errors_are_reported_not_500(client, project_slug, monkeypatch):
    def denied(*args, **kwargs):
        raise PermissionError(13, "Permission denied", "data.xp3")

    monkeypatch.setattr(KirikiriAdapter, "import_scripts", denied)
    r = client.post(f"/api/projects/{project_slug}/import", json={})
    assert r.status_code == 422
    assert r.json()["detail"] == "import could not read or write files: Permission denied: data.xp3"


def test_the_project_reports_its_pending_proposals(client, project_slug, db_for):
    assert client.get(f"/api/projects/{project_slug}").json()["pending_proposals"] == 0
    seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug, "accepted")
    assert client.get(f"/api/projects/{project_slug}").json()["pending_proposals"] == 1


def test_box_settings_save_rechecks_all_lines(client, project_slug):
    with session_for(project_slug) as db:
        l1 = db.query(Line).filter(Line.source_raw.contains("戻れない")).one()
        l2 = db.query(Line).filter(Line.source_raw.contains("待ちなさい")).one()
        l3 = db.query(Line).filter(Line.source_raw.contains("聖杯")).one()
        l1.translation = "aaaa bbbb cccc dddd eeee"
        l1.status = "accepted"
        l1.qc_status = "clean"
        l2.translation = "aaaa bbbb cccc dddd eeee"
        l2.status = "reviewed"
        l2.qc_status = "clean"
        db.commit()
        id1, id2, id3 = l1.id, l2.id, l3.id

    res = client.patch(f"/api/projects/{project_slug}", json={"chars_per_line": 10, "lines_per_box": 2})
    assert res.status_code == 200

    with session_for(project_slug) as db:
        line1 = db.get(Line, id1)
        line2 = db.get(Line, id2)
        assert line1.status == "drafted" and line1.qc_status == "warning"
        assert any(i["rule"] == "BOX_OVERFLOW" for i in line1.qc_issues)
        assert line2.status == "reviewed" and line2.qc_status == "warning"
        assert any(i["rule"] == "BOX_OVERFLOW" for i in line2.qc_issues)

    rec = client.get(f"/api/projects/{project_slug}").json()["last_qc_recheck"]
    assert rec is not None
    assert rec["cause"] == "box settings"
    assert rec["sent_back"] == 1
    assert rec["by_reason"] == {"Too long for box": 1}

    # Saving the same values runs nothing
    with session_for(project_slug) as db:
        line3 = db.get(Line, id3)
        line3.translation = "aaaa bbbb cccc dddd eeee"
        line3.status = "accepted"
        line3.qc_status = "clean"
        db.commit()

    res2 = client.patch(f"/api/projects/{project_slug}", json={"chars_per_line": 10, "lines_per_box": 2})
    assert res2.status_code == 200

    with session_for(project_slug) as db:
        # Line 3 was untouched because re-check did not run
        assert db.get(Line, id3).status == "accepted"


def test_parser_settings_save_records_the_cause(client, project_slug):
    with session_for(project_slug) as db:
        line = db.query(Line).filter(Line.source_raw.contains("聖杯")).one()
        line.translation = "The Holy Grail War begins tonight. No turning back."
        line.status = "accepted"
        line.qc_status = "clean"
        db.commit()
        lid = line.id

    keep = [*SAMPLE_CONFIG.tag_classes["keep"], "r"]
    config = {**SAMPLE_CONFIG.to_dict(), "tag_classes": {"keep": keep, "reflow": []}}
    res = client.patch(f"/api/projects/{project_slug}", json={"parser_config": config})
    assert res.status_code == 200

    with session_for(project_slug) as db:
        l = db.get(Line, lid)
        assert l.status == "drafted"
        assert l.qc_status == "error"

    rec = client.get(f"/api/projects/{project_slug}").json()["last_qc_recheck"]
    assert rec is not None
    assert rec["cause"] == "parser settings"
    assert rec["sent_back"] == 1


def test_reimport_records_the_cause(client, project_slug):
    with session_for(project_slug) as db:
        first = db.query(Line).order_by(Line.ordinal).first()
        first.source_raw = "old text"
        first.translation = '"Get back!"'
        first.status = "accepted"
        first.qc_status = "clean"
        db.commit()
        fid = first.id

    assert client.post(f"/api/projects/{project_slug}/import", json={}).status_code == 200

    with session_for(project_slug) as db:
        l = db.get(Line, fid)
        assert l.status == "drafted"
        assert l.qc_status == "error"
        assert l.qc_issues[0]["rule"] == "TAG_PRESERVATION"

    rec = client.get(f"/api/projects/{project_slug}").json()["last_qc_recheck"]
    assert rec is not None
    assert rec["cause"] == "re-import"
    assert rec["sent_back"] == 1
    assert rec["by_reason"] == {"Tag problem": 1}


@pytest.mark.parametrize(('boundary', 'saved', 'expected'), [('', None, True), ('[p]', None, False), ('', False, False)])
def test_first_import_blank_line_decision(client, sample_game, tmp_path, boundary, saved, expected):
    from app.engines.kirikiri.adapter import PARSER_NOTE
    ext = tmp_path / 'scripts'
    ext.mkdir()
    for i in range(10):
        (ext / f'{i}.ks').write_text(f'first{boundary}\n\nsecond\n\nthird\n', encoding='utf-8')
    slug = client.post('/api/projects', json={'title': 'Detection', 'game_path': str(sample_game), 'extracted_dir': str(ext)}).json()['id']
    if saved is not None:
        client.patch(f'/api/projects/{slug}', json={'parser_config': {'blank_line_ends_message': saved}})
    result = client.post(f'/api/projects/{slug}/import', json={}).json()
    assert result.get('parser_note') == (PARSER_NOTE if expected else None)
    with session_for(slug) as db:
        assert db.query(Project).one().parser_config['blank_line_ends_message'] is expected
        if expected:
            assert db.query(Line).count() == 30
    assert client.post(f'/api/projects/{slug}/import', json={}).json()['kept'] == result['new']


def test_existing_project_does_not_decide_blank_line_setting(client, sample_game, tmp_path):
    ext = tmp_path / 'scripts'
    ext.mkdir()
    for i in range(10):
        (ext / f'{i}.ks').write_text('one\n\ntwo\n', encoding='utf-8')
    slug = client.post('/api/projects', json={'title': 'Existing', 'game_path': str(sample_game), 'extracted_dir': str(ext)}).json()['id']
    client.patch(f'/api/projects/{slug}', json={'parser_config': {'blank_line_ends_message': False}})
    assert client.post(f'/api/projects/{slug}/import', json={}).json()['new'] == 10
    with session_for(slug) as db:
        db.query(Project).one().parser_config = {}
        db.commit()
    result = client.post(f'/api/projects/{slug}/import', json={}).json()
    assert result['kept'] == 10 and 'parser_note' not in result
    with session_for(slug) as db:
        assert 'blank_line_ends_message' not in db.query(Project).one().parser_config
        assert db.query(Line).count() == 10


def test_project_out_hides_assistant_usage(client, project_slug):
    body = client.get(f"/api/projects/{project_slug}").json()
    assert "assistant_usage" not in body
    assert "patch_built_at" in body


def test_pointing_a_project_at_a_bgi_game_records_the_new_engine(client, project_slug, tmp_path):
    # an existing project must be able to become BGI, or the only route is deleting and recreating it
    bgi = tmp_path / "bgi"
    bgi.mkdir()
    (bgi / "game.exe").write_bytes(b"MZ")
    (bgi / "system.arc").write_bytes(b"BURIKO ARC20" + b"\x00" * 8)
    r = client.patch(f"/api/projects/{project_slug}/game", json={"game_path": str(bgi)})
    assert r.status_code == 200
    assert r.json()["engine"] == "bgi"
    back = client.patch(f"/api/projects/{project_slug}/game", json={"game_path": str(bgi.parent / "nope")})
    assert back.status_code == 422  # an invalid folder changes nothing
    assert client.get(f"/api/projects/{project_slug}").json()["engine"] == "bgi"


def test_the_game_folder_cannot_change_while_a_patch_is_installed(client, project_slug, tmp_path):
    # the installed patch stays in the old folder, and uninstall would look for it in the new one and forget it
    other = tmp_path / "other"
    other.mkdir()
    (other / "game.exe").write_bytes(b"MZ")
    (other / "system.arc").write_bytes(b"BURIKO ARC20" + b"\x00" * 8)
    with session_for(project_slug) as db:
        db.get_one(Project, project_slug).installed_patch_name = "patch2.xp3"
        db.commit()
    url = f"/api/projects/{project_slug}/game"
    r = client.patch(url, json={"game_path": str(other)})
    assert r.status_code == 409 and r.json()["detail"] == "uninstall the patch before changing the game folder"
    body = client.get(f"/api/projects/{project_slug}").json()
    assert body["engine"] == "kirikiri" and body["game_path"] != str(other)
    assert client.patch(url, json={"game_exe": "game.exe"}).status_code == 200  # the same folder is still editable


def test_the_game_exe_cannot_change_while_krkrpatch_is_installed(client, project_slug, tmp_path):
    # KrkrPatch.json names the exe, so a changed exe would leave a stale record
    with session_for(project_slug) as db:
        db.get_one(Project, project_slug).installed_patch_name = "krkrpatch"
        db.commit()
    url = f"/api/projects/{project_slug}/game"
    r = client.patch(url, json={"game_exe": "other.exe"})
    assert r.status_code == 409 and r.json()["detail"] == "uninstall the patch before changing the game exe"
    assert client.patch(url, json={"game_exe": "game.exe"}).status_code == 200  # the same exe is still fine


def test_the_game_exe_can_change_while_a_version_dll_patch_is_installed(client, project_slug):
    with session_for(project_slug) as db:
        db.get_one(Project, project_slug).installed_patch_name = "patch2.xp3"
        db.commit()
    assert client.patch(f"/api/projects/{project_slug}/game", json={"game_exe": "game.exe"}).status_code == 200


def test_import_api_saves_the_decided_keys(client, sample_game, tmp_path):
    ext = tmp_path / 'scripts'
    ext.mkdir()
    names = ['莉愛', '澪', '忍']
    for i in range(16):
        body = ''.join(f'@Talk name={names[(i + j) % 3]}\n本文{i}_{j}\n@Hitret id={j}\n\n' for j in range(5))
        (ext / f'{i}.ks').write_text(body, encoding='utf-8')
    slug = client.post('/api/projects', json={'title': 'Keys', 'game_path': str(sample_game), 'extracted_dir': str(ext)}).json()['id']
    result = client.post(f'/api/projects/{slug}/import', json={}).json()
    assert 'Hitret' in result['parser_note'] and 'Talk' in result['parser_note']
    config = client.get(f'/api/projects/{slug}').json()['parser_config']
    assert config['speaker_tag'] == 'Talk.name' and config['speaker_tag_export'] is False
    assert config['boundary_tags'][-1] == 'Hitret' and config['blank_line_ends_message'] is False
    again = client.post(f'/api/projects/{slug}/import', json={}).json()
    assert again['kept'] == result['new'] and again['new'] == 0
    assert client.get(f'/api/projects/{slug}').json()['parser_config'] == config


def test_import_api_keeps_a_speaker_key_held_as_null(client, sample_game, tmp_path):
    ext = tmp_path / 'scripts'
    ext.mkdir()
    names = ['莉愛', '澪', '忍']
    for i in range(16):
        body = ''.join(f'@Talk name={names[(i + j) % 3]}\n本文{i}_{j}\n@Hitret id={j}\n\n' for j in range(5))
        (ext / f'{i}.ks').write_text(body, encoding='utf-8')
    slug = client.post('/api/projects', json={'title': 'Held', 'game_path': str(sample_game), 'extracted_dir': str(ext)}).json()['id']
    assert client.patch(f'/api/projects/{slug}', json={'parser_config': {'speaker_tag': None}}).status_code == 200
    client.post(f'/api/projects/{slug}/import', json={})
    config = client.get(f'/api/projects/{slug}').json()['parser_config']
    assert 'speaker_tag' in config and config['speaker_tag'] is None
    assert 'speaker_tag_export' not in config or config['speaker_tag_export'] is True


def test_a_project_reads_ask_and_60_until_set(client, sample_game):
    slug = client.post("/api/projects", json={"title": "Q", "game_path": str(sample_game)}).json()["id"]
    p = client.get(f"/api/projects/{slug}").json()
    assert (p["quota_action"], p["quota_max_wait_min"]) == ("ask", 60)


def test_patch_saves_the_quota_choice_and_refuses_bad_values(client, sample_game):
    slug = client.post("/api/projects", json={"title": "Q", "game_path": str(sample_game)}).json()["id"]
    url = f"/api/projects/{slug}"
    saved = client.patch(url, json={"quota_action": "wait", "quota_max_wait_min": 90})
    assert saved.status_code == 200
    assert (saved.json()["quota_action"], saved.json()["quota_max_wait_min"]) == ("wait", 90)
    assert client.get(url).json()["quota_action"] == "wait"
    for bad in ({"quota_action": "never"}, {"quota_max_wait_min": 4}, {"quota_max_wait_min": 361}):
        assert client.patch(url, json=bad).status_code == 422
    assert client.patch(url, json={"quota_max_wait_min": 5}).status_code == 200
    assert client.patch(url, json={"quota_max_wait_min": 360}).status_code == 200
    assert client.get(url).json()["quota_action"] == "wait"  # a refused patch changed nothing


def test_escalate_group_size_defaults_to_5(client, project_slug):
    assert client.get(f"/api/projects/{project_slug}").json()["escalate_group_size"] == 5


def test_patch_sets_escalate_group_size(client, project_slug):
    url = f"/api/projects/{project_slug}"
    for size in (1, 5):
        r = client.patch(url, json={"escalate_group_size": size})
        assert r.status_code == 200
        assert r.json()["escalate_group_size"] == size
        assert client.get(url).json()["escalate_group_size"] == size


def test_patch_refuses_escalate_group_size_out_of_range(client, project_slug):
    url = f"/api/projects/{project_slug}"
    for bad in (0, 6):
        assert client.patch(url, json={"escalate_group_size": bad}).status_code == 422
    assert client.get(url).json()["escalate_group_size"] == 5  # a refused patch changed nothing
