"""The symbols of an AdvHD game's own script, from the import through QC to the built archive."""

import pytest

from app.core.config import load_settings
from app.db.models import Line, Project
from app.engines.advhd import ws2
from app.engines.advhd.arc import parse_arc
from tests.api.test_patch_api import _advhd_project
from tests.engines.advhd.helpers import build_ws2, message, name

NAME = "01_00.ws2"


def _scene(*texts, reader="utf16-3"):
    return build_ws2(*(item for text in texts for item in (name("少女"), message(text))), reader=reader)


def _reimport(client, tmp_path, slug, scene):
    (tmp_path / "dump/Rio1" / NAME).write_bytes(scene)
    r = client.post(f"/api/projects/{slug}/import", json={})
    assert r.status_code == 200, r.json()
    return r.json()


def _set(db_for, slug, ordinal, **values):
    with db_for(slug) as db:
        line = db.query(Line).filter(Line.ordinal == ordinal).one()
        for key, value in values.items():
            setattr(line, key, value)
        db.commit()


def _lines(db_for, slug):
    with db_for(slug) as db:
        return {x.ordinal: (x.status, x.qc_status, [i["rule"] for i in x.qc_issues]) for x in db.query(Line)}


REFUSED = {"qc_status": "error", "qc_issues": [
    {"rule": "ENCODING", "message": "The game's text encoding cannot store: ❤", "severity": "error", "key": ""}]}


def test_an_import_that_finds_the_heart_clears_the_refused_line_and_touches_no_other(client, db_for, tmp_path):
    """A project imported before this change has no symbols yet, so its heart line was refused."""
    scene = _scene("「あっ❤」", "「おはよう」")
    _, slug = _advhd_project(client, tmp_path, {NAME: scene})
    _set(db_for, slug, 0, translation='"Ah❤"', status="drafted", **REFUSED)
    # An accepted line QC would now warn about: a full re-check would send it back.
    _set(db_for, slug, 1, translation='"Good、morning"', status="accepted")
    with db_for(slug) as db:
        db.get(Project, slug).parser_config = {"advhd_reader": "utf16-3"}
        db.commit()

    assert _reimport(client, tmp_path, slug, scene)["kept"] == 2

    assert _lines(db_for, slug) == {0: ("drafted", "clean", []), 1: ("accepted", "clean", [])}
    with db_for(slug) as db:
        assert db.get(Project, slug).parser_config == {"advhd_reader": "utf16-3", "game_symbols": "❤"}


def test_an_import_that_finds_the_heart_reports_the_lines_that_lost_theirs(client, db_for, tmp_path):
    """Before the import QC could not ask for a heart the game was not known to hold."""
    scene = _scene("「あっ❤」", "「おはよう」")
    _, slug = _advhd_project(client, tmp_path, {NAME: scene})
    _set(db_for, slug, 0, translation='"Ah"', status="accepted")
    _set(db_for, slug, 1, translation='"Good、morning"', status="accepted")  # no heart: not checked again
    with db_for(slug) as db:
        db.get(Project, slug).parser_config = {"advhd_reader": "utf16-3"}
        db.commit()

    _reimport(client, tmp_path, slug, scene)

    assert _lines(db_for, slug) == {0: ("drafted", "warning", ["MISSING_SYMBOL"]), 1: ("accepted", "clean", [])}


def test_a_symbol_the_game_no_longer_uses_is_refused_again(client, db_for, tmp_path):
    """Otherwise the line reads clean and the Build refuses the whole patch."""
    _, slug = _advhd_project(client, tmp_path, {NAME: _scene("「おはよう」", "「あっ❤」")})
    _set(db_for, slug, 0, translation='"Morning❤"', status="accepted")
    _reimport(client, tmp_path, slug, _scene("「おはよう」", "「あっ」"))
    assert _lines(db_for, slug)[0] == ("drafted", "error", ["ENCODING"])


@pytest.mark.parametrize("reader, heart", [("utf16-3", "❤"), ("cp932-3", "\ue63e")])
def test_a_build_writes_the_games_own_heart(client, db_for, tmp_path, reader, heart):
    _, slug = _advhd_project(client, tmp_path, {NAME: _scene(f"「あっ{heart}」", reader=reader)})
    _set(db_for, slug, 0, translation='"Ah♥"', status="accepted")
    r = client.post(f"/api/projects/{slug}/patch/build")
    assert r.status_code == 200, r.json()
    built = (load_settings().workspace_root / slug / "build/scripts/arc/Rio1.arc").read_bytes()
    [script] = parse_arc(built, "Rio1.arc")
    assert ws2.read(script.data, reader).entries[0].message.shown == f'"Ah{heart}"'


def test_a_build_refuses_a_heart_in_a_game_without_one(client, db_for, tmp_path):
    _, slug = _advhd_project(client, tmp_path, {NAME: _scene("「おはよう」")})
    _set(db_for, slug, 0, translation='"Ah❤"', status="accepted")
    r = client.post(f"/api/projects/{slug}/patch/build")
    assert r.status_code == 422, r.json()
