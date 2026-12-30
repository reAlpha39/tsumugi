import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import app.api.projects as projects_api
from app.characters import resolve_speakers
from app.core.config import load_settings
from app.db.models import Character, Line, Project, ScriptFile
from app.engines.bgi.adapter import BgiAdapter
from app.engines.bgi.encoding import UnencodableText
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.engines.kirikiri.ks_parser import decode_script, parse
from app.engines.kirikiri.psb import PsbError
from app.engines.yuris.adapter import YurisAdapter
from app.patching import collect_exports
from tests.fakes import fake_scn
from tests.engines.advhd.helpers import advhd_game, build_ws2, message as ws2_message, name as ws2_name
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes
from tests.helpers.xp3 import write_xp3


KIRIKIRI = KirikiriAdapter(load_settings())  # the sample game's engine


def fake_xp3pack(s, n, a, cwd=None):
    Path(a[0]).with_suffix(".xp3").write_bytes(b"XP3")


def test_error_lines_not_exported(db, imported_lines, project):
    imported_lines[1].translation, imported_lines[1].status, imported_lines[1].qc_status = "Bad", "drafted", "error"
    imported_lines[2].translation, imported_lines[2].status = "Fight", "approved"
    ex = collect_exports(db, project, KIRIKIRI)
    assert [m.ordinal for m in ex["scenario/first.ks"]] == [2]


def _export_first_ks(db, project, project_ctx, out) -> str:
    """The sample script as an export writes it (the build route minus the packing)."""
    messages = collect_exports(db, project, KIRIKIRI)
    KirikiriAdapter(load_settings()).export_scripts(project_ctx.dir, dict(project.parser_config), messages, out)
    return decode_script((out / "first.ks").read_bytes())[0]


def _translate_rin_line(db, name_en: str) -> Line:
    """Adds the character holding the `[name text="リン"]` speaker, resolves it, and translates that line."""
    db.add(Character(name_jp="凛", aliases=["リン"], name_en=name_en))
    db.flush()
    assert resolve_speakers(db) == 1
    line = next(line for line in db.query(Line) if line.speaker_raw == "リン")
    line.translation, line.status = "Wait.", "accepted"
    return line


def test_exported_ks_speaker_is_the_english_name(db, imported_lines, project, project_ctx, tmp_path):
    line = _translate_rin_line(db, "Rin")
    (message,) = collect_exports(db, project, KIRIKIRI)["scenario/first.ks"]
    assert (message.ordinal, message.speaker) == (line.ordinal, "Rin")
    script = _export_first_ks(db, project, project_ctx, tmp_path / "out")
    assert '[name text="Rin"]' in script and "リン" not in script


def test_exported_speaker_prefers_speaker_en_then_given_en_then_name_en(db, imported_lines, project, project_ctx, tmp_path):
    line = _translate_rin_line(db, "Kujou Souma")
    rin = db.query(Character).one()
    rin.family_en, rin.given_en = "Kujou", "Souma"

    rin.speaker_en = "Sou"
    (message,) = collect_exports(db, project, KIRIKIRI)["scenario/first.ks"]
    assert (message.ordinal, message.speaker) == (line.ordinal, "Sou")
    script = _export_first_ks(db, project, project_ctx, tmp_path / "speaker")
    assert '[name text="Sou"]' in script and "Kujou" not in script and "リン" not in script

    rin.speaker_en = "  "  # blank: the given name is the speaker
    (message,) = collect_exports(db, project, KIRIKIRI)["scenario/first.ks"]
    assert message.speaker == "Souma"
    script = _export_first_ks(db, project, project_ctx, tmp_path / "given")
    assert '[name text="Souma"]' in script and "Kujou" not in script

    rin.name_en, rin.family_en, rin.given_en = "Rin Tohsaka", "", " "  # no parts: the full English name
    (message,) = collect_exports(db, project, KIRIKIRI)["scenario/first.ks"]
    assert message.speaker == "Rin Tohsaka"

    rin.name_en = " "  # all blank: the original speaker stays
    (message,) = collect_exports(db, project, KIRIKIRI)["scenario/first.ks"]
    assert message.speaker is None

    rin.speaker_en = " Sou "  # a speaker name alone is enough, and it is trimmed
    (message,) = collect_exports(db, project, KIRIKIRI)["scenario/first.ks"]
    assert message.speaker == "Sou"


def test_a_blank_english_name_and_a_line_without_a_character_keep_the_original(db, imported_lines, project):
    _translate_rin_line(db, "  ")  # the character holds the speaker but has no English name yet
    saber = next(line for line in imported_lines if line.speaker_raw == "セイバー")  # no character holds this one
    saber.translation, saber.status = "Hm.", "accepted"
    messages = collect_exports(db, project, KIRIKIRI)["scenario/first.ks"]
    assert len(messages) == 2 and [m.speaker for m in messages] == [None, None]


def test_a_quote_in_the_english_name_is_requoted_in_a_tag_form_speaker(db, imported_lines, project, project_ctx, tmp_path):
    line = _translate_rin_line(db, 'Rin "Q"')
    script = _export_first_ks(db, project, project_ctx, tmp_path / "out")
    speakers = {r.speaker_raw for r in parse(script, SAMPLE_CONFIG)}
    assert 'Rin "Q"' in speakers and line.speaker_raw not in speakers  # the attribute re-parses to the exact name


def test_exported_bracket_form_speaker_is_the_english_name_and_the_body_stays(db, imported_lines, project, project_ctx, tmp_path):
    saber = next(line for line in imported_lines if line.speaker_raw == "セイバー")  # the `【セイバー】` line form
    db.add(Character(name_jp="セイバー", name_en="Saber"))
    db.flush()
    assert resolve_speakers(db) == 1
    saber.translation, saber.status = "Hm.", "accepted"

    script = _export_first_ks(db, project, project_ctx, tmp_path / "out")

    assert "【Saber】" in script and "セイバー" not in script
    regions = {r.ordinal: r for r in parse(script, SAMPLE_CONFIG)}
    assert (regions[saber.ordinal].speaker_raw, regions[saber.ordinal].body_raw) == ("Saber", "Hm.")
    untouched = [r.body_raw for r in parse(SAMPLE_KS, SAMPLE_CONFIG) if r.ordinal != saber.ordinal]
    assert [r.body_raw for o, r in sorted(regions.items()) if o != saber.ordinal] == untouched  # no neighbour changed


def test_build_install_uninstall_and_lan_restrictions(client, lan_client, project_slug, sample_game, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool",
                        lambda s, n, a, cwd=None: Path(a[0]).with_suffix(".xp3").write_bytes(b"XP3"))
    assert lan_client.post(f"/api/projects/{project_slug}/patch/build").status_code == 200
    assert lan_client.post(f"/api/projects/{project_slug}/patch/install").status_code == 403
    assert lan_client.post(f"/api/projects/{project_slug}/launch").status_code == 403
    assert client.post(f"/api/projects/{project_slug}/patch/install").json()["name"] == "patch.xp3"
    assert (sample_game / "patch.xp3").read_bytes() == b"XP3"  # Review Focus 4: path with a space and Japanese
    assert client.post(f"/api/projects/{project_slug}/patch/uninstall").status_code == 204
    assert not (sample_game / "patch.xp3").exists()


def test_lan_install_follows_the_switch(client, lan_client, project_slug, sample_game, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool",
                        lambda s, n, a, cwd=None: Path(a[0]).with_suffix(".xp3").write_bytes(b"XP3"))
    url = f"/api/projects/{project_slug}"
    assert lan_client.post(f"{url}/patch/build").status_code == 200
    client.put("/api/settings/lan-host-actions", json={"enabled": True})
    assert lan_client.post(f"{url}/patch/install").json()["name"] == "patch.xp3"
    assert lan_client.post(f"{url}/launch").status_code == 403
    assert lan_client.post(f"{url}/dump/start").status_code == 403
    assert lan_client.post(f"{url}/patch/uninstall").status_code == 204
    client.put("/api/settings/lan-host-actions", json={"enabled": False})
    assert lan_client.post(f"{url}/patch/install").status_code == 403  # Review Focus 3: no restart


def test_uninstall_removes_only_a_dll_our_install_created(client, project_slug, sample_game, db_for, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    with db_for(project_slug) as db:
        db.get(Project, project_slug).needs_unencrypted_dll = True; db.commit()
    url = f"/api/projects/{project_slug}"
    assert client.post(f"{url}/patch/build").status_code == 200
    (sample_game / "version.dll").write_bytes(b"bundled dll")  # the same bytes as ours, put there by someone else
    assert client.post(f"{url}/patch/install").status_code == 200
    assert client.get(url).json()["installed_dll"] is False
    assert client.post(f"{url}/patch/uninstall").status_code == 204
    assert (sample_game / "version.dll").exists() and not (sample_game / "unencrypted.xp3").exists()
    (sample_game / "version.dll").unlink()
    assert client.post(f"{url}/patch/install").status_code == 200 and client.get(url).json()["installed_dll"] is True
    assert client.post(f"{url}/patch/uninstall").status_code == 204
    assert not (sample_game / "version.dll").exists()


def test_install_keeps_dll_ownership(client, project_slug, sample_game, db_for, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    with db_for(project_slug) as db:  # a dump placed the DLL
        project = db.get(Project, project_slug)
        project.needs_unencrypted_dll = project.installed_dll = True
        db.commit()
    (sample_game / "version.dll").write_bytes(b"bundled dll")
    url = f"/api/projects/{project_slug}"
    assert client.post(f"{url}/patch/build").status_code == 200
    assert client.post(f"{url}/patch/install").json()["name"] == "unencrypted.xp3"
    assert client.get(url).json()["installed_dll"] is True
    assert client.post(f"{url}/patch/uninstall").status_code == 204
    assert not (sample_game / "version.dll").exists() and not (sample_game / "unencrypted.xp3").exists()


def test_install_refused_by_loose_scripts_is_409(client, project_slug, sample_game, db_for, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    with db_for(project_slug) as db:
        db.get(Project, project_slug).needs_unencrypted_dll = True; db.commit()
    (sample_game / "unencrypted").mkdir()
    (sample_game / "unencrypted/x.ks.scn").write_bytes(b"dumped")
    url = f"/api/projects/{project_slug}"
    assert client.post(f"{url}/patch/build").status_code == 200
    r = client.post(f"{url}/patch/install")
    assert r.status_code == 409 and "x.ks.scn" in r.json()["detail"]
    assert not (sample_game / "unencrypted.xp3").exists() and not (sample_game / "version.dll").exists()
    assert client.get(url).json()["installed_dll"] is False


def test_install_and_uninstall_refused_while_dumping(client, project_slug, sample_game, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    monkeypatch.setattr("app.patching.subprocess.Popen", lambda args, cwd: None)  # the dump's game launch
    url = f"/api/projects/{project_slug}"
    assert client.post(f"{url}/patch/build").status_code == 200
    assert client.post(f"{url}/dump/start").status_code == 200
    (sample_game / "unencrypted/scenario").mkdir(parents=True)
    (sample_game / "unencrypted/scenario/first.ks").write_bytes(ks_bytes(SAMPLE_KS, "cp932"))
    before = sorted(p.name for p in sample_game.iterdir())
    for action in ("install", "uninstall"):
        r = client.post(f"{url}/patch/{action}")
        assert (r.status_code, r.json()) == (422, {"detail": "finish the dump first"})
    assert sorted(p.name for p in sample_game.iterdir()) == before  # the dump's DLL and trigger stay, no patch
    assert client.post(f"{url}/dump/finish").status_code == 200
    assert client.post(f"{url}/patch/install").json()["name"] == "patch.xp3"
    assert client.post(f"{url}/patch/uninstall").status_code == 204


def test_launch_uses_locale_emulator(client, project_slug, monkeypatch, settings_with_le):
    calls = []
    monkeypatch.setattr("app.patching.subprocess.Popen", lambda args, cwd: calls.append((args, cwd)))
    assert client.post(f"/api/projects/{project_slug}/launch").status_code == 204
    (args, cwd), = calls
    assert args[1:] == ["-run", str(Path(cwd) / "game.exe")] and isinstance(args, list)


def test_launch_without_exe_is_422(client, project_without_exe):
    assert client.post(f"/api/projects/{project_without_exe}/launch").status_code == 422


def test_build_exports_each_body_form(client, project_slug, db_for, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    client.patch(f"/api/projects/{project_slug}", json={"chars_per_line": 10})
    with db_for(project_slug) as db:
        lines = db.query(Line).order_by(Line.ordinal).all()
        for i, text in [(1, "One two three four"), (2, "[[Fight]"), (5, "[[Yes]")]:  # narration, link pair, select.text
            lines[i].translation, lines[i].status = text, "accepted"
        db.commit()
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert r.status_code == 200 and r.json()["readiness"]["translated"] == 3
    assert Path(r.json()["patch"]).read_bytes() == b"XP3"
    script = decode_script((Path(r.json()["patch"]).parent / "scripts/first.ks").read_bytes())[0]
    assert "One two[r]three four[l][p]" in script  # wrapped message body
    assert "[link target=*a][[Fight][endlink]" in script  # raw script text, `[` stays escaped
    assert '[select text="[Yes]" target=*c]' in script  # attribute values are literal


SCN_ENTRIES = [{"message": "あ"}, {"name": "少女", "message": "「え？」"}]


def _translated_scn_project(client, tmp_path, db_for, monkeypatch) -> str:
    """A game with one `a.ks.scn`, imported, its second entry translated "Huh? Who" at 5 characters per line."""
    game = tmp_path / "scn game"
    game.mkdir()
    (game / "game.exe").write_bytes(b"MZ")
    write_xp3(game / "data.xp3", {"a.ks.scn": fake_scn(SCN_ENTRIES)})
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    slug = client.post("/api/projects", json={"title": "Scn", "game_path": str(game)}).json()["id"]
    assert client.post(f"/api/projects/{slug}/import", json={}).status_code == 200
    client.patch(f"/api/projects/{slug}", json={"chars_per_line": 5})
    with db_for(slug) as db:
        line = db.query(Line).filter(Line.ordinal == 1).one()
        line.translation, line.status = "Huh? Who", "accepted"
        db.commit()
    return slug


def test_build_route_with_scn_project(client, tmp_path, db_for, monkeypatch, fake_tools):
    slug = _translated_scn_project(client, tmp_path, db_for, monkeypatch)
    r = client.post(f"/api/projects/{slug}/patch/build")
    assert r.status_code == 200 and r.json()["readiness"]["translated"] == 1
    script = (Path(r.json()["patch"]).parent / "scripts/a.ks.scn").read_bytes()
    assert [(e.name, e.message) for e in scn.read(script)] == [(None, "あ"), ("少女", "Huh?\r\nWho")]


def test_build_with_a_script_that_fails_its_check_is_424(client, tmp_path, db_for, monkeypatch, fake_tools):
    slug = _translated_scn_project(client, tmp_path, db_for, monkeypatch)

    def refuses(data, texts):
        raise PsbError("x")

    monkeypatch.setattr("app.engines.kirikiri.scn.write", refuses)
    r = client.post(f"/api/projects/{slug}/patch/build")
    assert (r.status_code, r.json()) == (424, {"detail": "a.ks.scn: x"})


def test_build_with_an_unencodable_translation_is_not_nothing_to_export(client, project_slug, db_for, fake_tools):
    """`UnicodeEncodeError` is a `ValueError`, which the route reads as "nothing to export"; a translation cp932
    cannot hold is a real build failure and has to say which line, or the owner cannot find the text. The check runs
    in `patching.build` itself, so the route sees it before any adapter's export does. Only a cp932 engine's build
    checks (Kirikiri's `.ks` is UTF-16 LE and its `.scn` strings are UTF-8), so this project is set to Yu-ris."""
    with db_for(project_slug) as db:
        db.get(Project, project_slug).engine = "yuris"
        line = db.query(Line).filter(Line.ordinal == 1).one()
        line.translation, line.status = "An \u00e6 ligature", "accepted"
        db.commit()

    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert r.status_code == 422 and r.json()["detail"] != "nothing_to_export"
    assert "scenario/first.ks:1" in r.json()["detail"]  # the merged message names file:ordinal


def test_build_stale_source_is_409(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.ordinal == 1).one()
        line.translation, line.status = "Changed", "accepted"
        db.commit()
    source = load_settings().workspace_root / project_slug / "source/scenario/first.ks"
    source.write_bytes(ks_bytes(SAMPLE_KS.replace("夜の", "朝の"), "cp932"))
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert (r.status_code, r.json()) == (409, {"detail": "stale", "file": "scenario/first.ks"})


def test_a_build_without_its_script_names_the_file_plainly(client, project_slug, monkeypatch):
    path = r"C:\ws\probe\source\a.bgi"

    def gone(*args, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", path)

    monkeypatch.setattr("app.patching.build", gone)
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert r.status_code == 422 and r.json()["detail"] == f"No such file or directory: {path}"


def test_empty_build_refused_by_xp3pack_is_nothing_to_export(client, project_slug, monkeypatch, fake_tools):
    def refuses(s, n, a, cwd=None):
        raise subprocess.CalledProcessError(1, n, "", "no files")

    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", refuses)
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert (r.status_code, r.json()) == (409, {"detail": "nothing_to_export"})


def test_an_empty_yuris_build_is_nothing_to_export(client, project_slug, db_for, monkeypatch):
    # Yu-ris says it with a RuntimeError, not the ValueError the other engines raise. Its real export wants an
    # imported Yu-ris game before it gets that far, so the raise is patched in.
    with db_for(project_slug) as db:
        db.get(Project, project_slug).engine = "yuris"
        db.commit()

    def refuses(self, workdir, config, messages, out_dir, names=None):
        raise RuntimeError("nothing to export")

    monkeypatch.setattr(YurisAdapter, "export_scripts", refuses)
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert (r.status_code, r.json()) == (409, {"detail": "nothing_to_export"})


def test_a_build_that_shift_jis_cannot_store_names_the_lines(client, project_slug, db_for, monkeypatch):
    # not `nothing_to_export`: that would tell the person nothing is translated while the real problem is a
    # character the engine cannot draw
    with db_for(project_slug) as db:
        db.get(Project, project_slug).engine = "bgi"
        db.commit()

    def refuses(self, workdir, config, messages, out_dir, names=None):
        raise UnencodableText([("scene_a.bgi", 3)])

    monkeypatch.setattr(BgiAdapter, "export_scripts", refuses)
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert r.status_code == 422
    assert "scene_a.bgi:3" in r.json()["detail"] and "Shift-JIS" in r.json()["detail"]


def test_a_shift_jis_refusal_lists_the_first_twenty_lines(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        db.get(Project, project_slug).engine = "bgi"
        db.commit()

    def refuses(self, workdir, config, messages, out_dir, names=None):
        raise UnencodableText([("a.bgi", n) for n in range(25)])

    monkeypatch.setattr(BgiAdapter, "export_scripts", refuses)
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    body = r.json()
    assert r.status_code == 422
    assert body["lines"] == [f"a.bgi:{n}" for n in range(20)]
    assert body["total"] == 25 and "Shift-JIS" in body["detail"]


def test_a_macro_change_during_the_build_says_so(client, project_slug, monkeypatch):
    def refuses(ctx, settings):
        raise ValueError("build the patch again: macro policy changed")

    monkeypatch.setattr("app.patching.build", refuses)
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert (r.status_code, r.json()) == (409, {"detail": "build the patch again: macro policy changed"})


def test_missing_tools_are_424(app, client, project_slug, sample_game, tmp_path, db_for):
    app.state.settings = app.state.settings.model_copy(update={"tool_dir": tmp_path / "no-tools"})
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert r.status_code == 424 and "Xp3Pack.exe not found" in r.json()["detail"]
    with db_for(project_slug) as db:
        db.get(Project, project_slug).installed_dll = True; db.commit()
    (sample_game / "version.dll").write_bytes(b"a dll")  # telling ours apart needs the bundled copy
    r = client.post(f"/api/projects/{project_slug}/patch/uninstall")
    assert r.status_code == 424 and "version.dll not found" in r.json()["detail"]
    assert (sample_game / "version.dll").exists()


def test_install_before_build_is_422(client, project_slug, fake_tools):
    r = client.post(f"/api/projects/{project_slug}/patch/install")
    assert (r.status_code, r.json()) == (422, {"detail": "build the patch first"})


def test_build_install_uninstall_refused_while_the_project_is_busy(client, project_slug, sample_game, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    url = f"/api/projects/{project_slug}/patch"
    build_dir = load_settings().workspace_root / project_slug / "build"
    busy = projects_api._import_lock(build_dir.parent)  # held by an import, a run start, a build or an install
    with busy:
        r = client.post(f"{url}/build")
        assert (r.status_code, r.json()) == (409, {"detail": projects_api.BUSY}) and not build_dir.exists()
    assert client.post(f"{url}/build").status_code == 200
    with busy:
        assert client.post(f"{url}/install").status_code == 409
        assert not (sample_game / "patch.xp3").exists()
    assert client.post(f"{url}/install").status_code == 200
    with busy:
        assert client.post(f"{url}/uninstall").status_code == 409
        assert (sample_game / "patch.xp3").exists()
    assert client.post(f"{url}/uninstall").status_code == 204  # each route released the lock


def test_readiness(client, project_slug, sample_game):
    body = client.get(f"/api/projects/{project_slug}/patch/readiness").json()
    assert body.items() >= {
        "total": 7, "translated": 0, "accepted": 0, "reviewed": 0, "approved": 0, "needs_you": 0, "errors": 0, "warnings": 0,
        "error_lines": [],
    }.items()
    assert body["ships"] == {"english": 0, "accepted": 0, "approved": 0, "edited": 0, "triage": 0, "drafted": 0,
                             "errors": 0, "untranslated": 7}
    assert body["build"] == {"state": "not_built", "installable": False, "built_at": None, "changed_lines": 0,
                             "file": None, "errors_left_out": None, "font_lowered": None}
    assert body["install"] == {"state": "none", "name": None, "removable": False, "folder": str(sample_game),
                               "exe": "game.exe"}


def _translate_first_line(client, project_slug, db_for, monkeypatch) -> int:
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.ordinal == 1).one()
        line.translation, line.status = "One", "accepted"
        db.commit()
        return line.id


def test_readiness_follows_build_edit_install_and_uninstall(client, project_slug, db_for, sample_game, monkeypatch, fake_tools):
    line_id = _translate_first_line(client, project_slug, db_for, monkeypatch)
    url = f"/api/projects/{project_slug}"

    def states() -> tuple:
        body = client.get(f"{url}/patch/readiness").json()
        return body["build"]["state"], body["build"]["installable"], body["install"]["state"], body["install"]["removable"]

    assert states() == ("not_built", False, "none", False)
    reply = client.post(f"{url}/patch/build").json()
    assert reply["readiness"] == client.get(f"{url}/patch/readiness").json()
    assert states() == ("current", True, "none", False)
    assert client.post(f"{url}/patch/install").status_code == 200
    assert states() == ("current", True, "installed", True)
    assert client.patch(f"{url}/lines/{line_id}", json={"translation": "Two"}).status_code == 200
    assert states() == ("stale", True, "installed", True)
    assert client.get(f"{url}/patch/readiness").json()["build"]["changed_lines"] == 1
    assert client.post(f"{url}/patch/build").status_code == 200
    assert states() == ("current", True, "older", True)
    assert client.post(f"{url}/patch/install").status_code == 200
    assert states() == ("current", True, "installed", True)
    assert client.post(f"{url}/patch/uninstall").status_code == 204
    assert states() == ("current", True, "none", False)


def _older_after_a_second_build(client, project_slug, db_for, monkeypatch, *, first_build_time_known):
    _translate_first_line(client, project_slug, db_for, monkeypatch)
    url = f"/api/projects/{project_slug}/patch"
    assert client.post(f"{url}/build").status_code == 200
    assert client.post(f"{url}/install").status_code == 200
    with db_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.installed_built_at = None
        if not first_build_time_known:
            project.patch_built_at = None
        db.commit()
    assert client.get(f"{url}/readiness").json()["install"]["state"] == "installed"
    assert client.post(f"{url}/build").status_code == 200
    assert client.get(f"{url}/readiness").json()["install"]["state"] == "older"


def test_an_install_from_before_the_column_turns_older_after_a_build(
        client, project_slug, db_for, sample_game, monkeypatch, fake_tools):
    _older_after_a_second_build(client, project_slug, db_for, monkeypatch, first_build_time_known=True)


def test_the_first_build_time_unknown_still_turns_older(
        client, project_slug, db_for, sample_game, monkeypatch, fake_tools):
    _older_after_a_second_build(client, project_slug, db_for, monkeypatch, first_build_time_known=False)


def test_readiness_route_returns_error_lines(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.status != "orphaned").first()
        file = db.get(ScriptFile, line.file_id)
        line.translation, line.status, line.qc_status = "é", "drafted", "error"
        line.qc_issues = [{"rule": "ENCODING", "message": "cannot store: é", "severity": "error", "key": ""}]
        db.commit()
        expected = {"id": line.id, "file": file.relative_path, "label": "Encoding"}
    body = client.get(f"/api/projects/{project_slug}/patch/readiness").json()
    assert body["errors"] == 1 and body["error_lines"] == [expected]


def _build_with_one_error_line(client, project_slug, db_for, monkeypatch) -> int:
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    with db_for(project_slug) as db:
        ones = db.query(Line).filter(Line.status != "orphaned").order_by(Line.ordinal).all()
        ones[0].translation, ones[0].status = "One", "accepted"
        ones[1].translation, ones[1].status, ones[1].qc_status = "Two", "drafted", "error"
        db.commit()
        error_id = ones[1].id
    assert client.post(f"/api/projects/{project_slug}/patch/build").status_code == 200
    return error_id


def test_install_returns_the_count_the_build_left_out(client, project_slug, db_for, sample_game, monkeypatch, fake_tools):
    error_id = _build_with_one_error_line(client, project_slug, db_for, monkeypatch)
    url = f"/api/projects/{project_slug}/patch"
    assert client.post(f"{url}/install").json() == {"name": "patch.xp3", "errors_left_out": 1}
    with db_for(project_slug) as db:
        db.get(Line, error_id).qc_status = "clean"
        db.commit()
    assert client.post(f"{url}/uninstall").status_code == 204
    assert client.post(f"{url}/install").json()["errors_left_out"] == 1  # the build's number, not live counts


def test_install_with_an_old_record_has_no_count(client, project_slug, db_for, ctx_for, sample_game, monkeypatch, fake_tools):
    _build_with_one_error_line(client, project_slug, db_for, monkeypatch)
    record = ctx_for(project_slug).dir / "build" / "semantic-policy.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    del data["errors_left_out"]
    record.write_text(json.dumps(data), encoding="utf-8")
    assert client.post(f"/api/projects/{project_slug}/patch/install").json() == {"name": "patch.xp3"}


def test_build_saves_the_time_the_build_started(client, project_slug, db_for, monkeypatch, fake_tools):
    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", fake_xp3pack)
    before = datetime.now(UTC)
    with db_for(project_slug) as db:
        assert db.get(Project, project_slug).patch_built_at is None
        line = db.query(Line).filter(Line.ordinal == 1).one()
        line.translation, line.status = "One", "accepted"
        db.commit()
    assert client.post(f"/api/projects/{project_slug}/patch/build").status_code == 200
    after = datetime.now(UTC)
    with db_for(project_slug) as db:
        built = db.get(Project, project_slug).patch_built_at
    assert before <= built <= after


def test_a_failed_build_keeps_the_old_build_time(client, project_slug, db_for, monkeypatch, fake_tools):
    old = datetime(2026, 1, 1, tzinfo=UTC)
    with db_for(project_slug) as db:
        db.get(Project, project_slug).patch_built_at = old
        db.commit()

    def refuses(s, n, a, cwd=None):
        raise subprocess.CalledProcessError(1, n, "", "no files")

    monkeypatch.setattr("app.engines.kirikiri.adapter.run_tool", refuses)
    assert client.post(f"/api/projects/{project_slug}/patch/build").status_code == 409
    source = load_settings().workspace_root / project_slug / "source/scenario/first.ks"
    with db_for(project_slug) as db:
        line = db.query(Line).filter(Line.ordinal == 1).one()
        line.translation, line.status = "Changed", "accepted"
        db.commit()
    source.write_bytes(ks_bytes(SAMPLE_KS.replace("夜の", "朝の"), "cp932"))
    assert client.post(f"/api/projects/{project_slug}/patch/build").status_code == 409  # StaleExport
    with db_for(project_slug) as db:
        assert db.get(Project, project_slug).patch_built_at == old


def test_build_on_an_advhd_project_with_nothing_translated_is_nothing_to_export(client, tmp_path):
    """The export writes no script, so the build answers as it does for any engine with nothing translated."""
    game = advhd_game(tmp_path / "advhd", {"Rio1.arc": {"01_00.ws2": b"script"}})
    slug = client.post("/api/projects", json={
        "title": "AdvHD", "game_path": str(game), "game_exe": "AdvHD.exe",
    }).json()["id"]
    r = client.post(f"/api/projects/{slug}/patch/build")
    assert (r.status_code, r.json()) == (409, {"detail": "nothing_to_export"})

def _advhd_project(client, tmp_path, scripts):
    """An AdvHD game with its dump as the extraction leaves it, a project on it, imported. Returns the game, the slug."""
    game = advhd_game(tmp_path / "advhd", {"Rio1.arc": scripts})
    dump = tmp_path / "dump/Rio1"
    dump.mkdir(parents=True)
    for name, data in scripts.items():
        (dump / name).write_bytes(data)
    (tmp_path / "dump/Rio1.arc").write_bytes((game / "Rio1.arc").read_bytes())
    (tmp_path / "dump/archives.json").write_text(json.dumps({"archives": [{
        "path": str((game / "Rio1.arc").resolve()), "folder": "Rio1", "rel": "Rio1.arc",
        "sha256": hashlib.sha256((game / "Rio1.arc").read_bytes()).hexdigest(),
    }]}), encoding="utf-8")
    slug = client.post("/api/projects", json={
        "title": "AdvHD", "game_path": str(game), "game_exe": "AdvHD.exe", "extracted_dir": str(tmp_path / "dump"),
    }).json()["id"]
    r = client.post(f"/api/projects/{slug}/import", json={})
    assert r.status_code == 200, r.json()
    return game, slug


def _translate_advhd_line(db_for, slug):
    with db_for(slug) as db:
        line = db.query(Line).join(ScriptFile).filter(ScriptFile.relative_path == "Rio1/01_00.ws2",
                                                     Line.ordinal == 0).one()
        line.translation, line.status = "Good morning.", "accepted"
        db.commit()


ADVHD_SCENE = build_ws2(ws2_name("少女"), ws2_message("「おはよう」%K%P"))


def test_advhd_build_without_a_pinned_reader_says_import_again(client, db_for, tmp_path):
    """A translated line, no `advhd_reader`: refused with the route's 424, and nothing is built."""
    _, slug = _advhd_project(client, tmp_path, {"01_00.ws2": ADVHD_SCENE})
    _translate_advhd_line(db_for, slug)
    with db_for(slug) as db:
        db.get(Project, slug).parser_config = {}
        db.commit()

    r = client.post(f"/api/projects/{slug}/patch/build")
    assert r.status_code == 424 and "import the game again" in r.json()["detail"]
    assert not (load_settings().workspace_root / slug / "build/scripts/arc").exists()


def test_advhd_build_install_and_uninstall_round_trip(client, db_for, tmp_path):
    """The whole loop through the routes: build repacks the archive, install swaps it with the game's own kept beside
    it, uninstall puts the game folder back byte for byte."""
    from app.engines.advhd import ws2
    from app.engines.advhd.arc import parse_arc
    from app.engines.advhd.build import BUILD_MANIFEST

    game, slug = _advhd_project(client, tmp_path, {"01_00.ws2": ADVHD_SCENE})
    original = (game / "Rio1.arc").read_bytes()
    before = {p.name: p.read_bytes() for p in game.iterdir() if p.is_file()}
    url = f"/api/projects/{slug}"
    with db_for(slug) as db:
        assert db.get(Project, slug).parser_config == {"advhd_reader": "cp932-3"}  # what the import stores
    _translate_advhd_line(db_for, slug)
    long = " ".join(["Good morning."] * 8)  # longer than one row of the text box
    with db_for(slug) as db:
        db.query(Line).filter(Line.translation == "Good morning.").one().translation = long
        db.commit()

    r = client.post(f"{url}/patch/build")
    assert r.status_code == 200, r.json()
    built = (load_settings().workspace_root / slug / "build/scripts/arc/Rio1.arc").read_bytes()
    assert (load_settings().workspace_root / slug / "build/scripts" / BUILD_MANIFEST).is_file()

    r = client.post(f"{url}/patch/install")
    assert r.status_code == 200, r.json()
    assert r.json()["name"] == "advhd"
    assert (game / "Rio1.arc").read_bytes() == built
    [script] = parse_arc(built, "Rio1.arc")
    shown = ws2.read(script.data, "cp932-3").entries[0].message.shown
    assert " \r\n" in shown and shown.replace(" \r\n", " ") == long  # wrapped, and nothing lost
    assert (game / "Rio1.arc.tsumugi-orig").read_bytes() == original
    with db_for(slug) as db:
        installed = db.get(Project, slug)
        assert installed.installed_files == {"Rio1.arc": hashlib.sha256(built).hexdigest(),
                                            "Rio1.arc.tsumugi-orig": hashlib.sha256(original).hexdigest()}

    assert client.post(f"{url}/patch/uninstall").status_code == 204
    assert {p.name: p.read_bytes() for p in game.iterdir() if p.is_file()} == before  # the folder ends as it was
    with db_for(slug) as db:
        cleared = db.get(Project, slug)
        assert (cleared.installed_patch_name, cleared.installed_patch_sha256, cleared.installed_files) == (None, None, {})


def test_advhd_build_writes_cp932_lookalikes(client, db_for, tmp_path):
    """cp932 holds no `é` and no em dash: the Build writes `e` and `―`."""
    from app.engines.advhd import ws2
    from app.engines.advhd.arc import parse_arc

    _, slug = _advhd_project(client, tmp_path, {"01_00.ws2": ADVHD_SCENE})
    _translate_advhd_line(db_for, slug)
    with db_for(slug) as db:
        db.query(Line).filter(Line.translation == "Good morning.").one().translation = "Café—open."
        db.commit()

    r = client.post(f"/api/projects/{slug}/patch/build")
    assert r.status_code == 200, r.json()
    built = (load_settings().workspace_root / slug / "build/scripts/arc/Rio1.arc").read_bytes()
    [script] = parse_arc(built, "Rio1.arc")
    assert ws2.read(script.data, "cp932-3").entries[0].message.shown == "Cafe\u2015open."


def test_an_advhd_script_that_became_unreadable_stops_the_import(client, db_for, ctx_for, tmp_path):
    _, slug = _advhd_project(client, tmp_path, {"01_00.ws2": ADVHD_SCENE, "02_00.ws2": ADVHD_SCENE})
    _translate_advhd_line(db_for, slug)
    with db_for(slug) as db:
        db.get(Project, slug).parser_config = {}
        db.commit()
    source = ctx_for(slug).dir / "source"

    def state():
        with db_for(slug) as db:
            lines = [(x.id, x.status, x.translation, x.source_raw) for x in db.query(Line).order_by(Line.id)]
            config = db.get(Project, slug).parser_config
        return lines, config, {p.relative_to(source).as_posix(): p.read_bytes() for p in source.rglob("*")
                               if p.is_file()}

    before = state()
    (tmp_path / "dump/Rio1/01_00.ws2").write_bytes(ADVHD_SCENE[:-9])

    r = client.post(f"/api/projects/{slug}/import", json={})
    assert r.status_code == 422 and "Rio1/01_00.ws2" in json.dumps(r.json())
    assert state() == before
    assert not (ctx_for(slug).dir / "source.new").exists()


def test_a_new_unreadable_advhd_script_is_listed_and_the_rest_imports(client, db_for, tmp_path):
    _, slug = _advhd_project(client, tmp_path, {"01_00.ws2": ADVHD_SCENE})
    (tmp_path / "dump/Rio1/02_00.ws2").write_bytes(ADVHD_SCENE[:-9])

    r = client.post(f"/api/projects/{slug}/import", json={})
    assert r.status_code == 200, r.json()
    assert r.json()["unreadable"] == ["Rio1/02_00.ws2"]
    assert (r.json()["kept"], r.json()["orphaned"]) == (1, 0)
    with db_for(slug) as db:
        assert [x.source_raw for x in db.query(Line)] == ["「おはよう」"]


def test_build_reply_carries_the_messages_it_lowered(client, project_slug, db_for, ctx_for, monkeypatch):
    from app.engines.bgi.adapter import BgiAdapter
    from tests.engines.bgi.helpers import bgi_script, font_call
    with db_for(project_slug) as db:
        project = db.get(Project, project_slug)
        project.engine, project.chars_per_line, project.lines_per_box = "bgi", 48, 3
        project.parser_config = {"bgi_default_font_size": 36}
        source = ctx_for(project_slug).dir / "source"
        source.mkdir(exist_ok=True)
        (source / "font.bgi").write_bytes(bgi_script(*font_call(65), (0x0003, "\u3053"), (0x0140,)))
        (source / "font.bgi.json").write_text('[{"message": "x"}]', encoding="utf-8")
        script = ScriptFile(relative_path="font.bgi", source_sha256="x")
        db.add(script)
        db.flush()
        db.add(Line(file_id=script.id, ordinal=0, line_type="message", source_raw="\u3042", source_hash="h",
                    translation="one two three four five six seven eight nine ten", status="accepted"))
        db.commit()
    monkeypatch.setattr(BgiAdapter, "export_scripts", lambda self, workdir, config, messages, out_dir, names=None: [])
    monkeypatch.setattr(BgiAdapter, "build_patch", lambda self, scripts, out, workdir: out / "patch.bgi")
    r = client.post(f"/api/projects/{project_slug}/patch/build")
    assert r.status_code == 200 and r.json()["font_lowered"] == 1
