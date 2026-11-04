"""Kirikiri's runtime dump and agent extraction do not apply to a BGI project: the dump would leave `version.dll` in the
game folder with nothing tracking it, and the agent would spend tokens on scripts the BGI chain never reads. They must
refuse a BGI project instead of half-running."""

import pytest

from app.db.models import Job, Project
from app.engines import extraction_refusal
from app.engines.artemis.adapter import NOTHING_TO_EXTRACT as ARTEMIS_NOTHING_TO_EXTRACT
from app.engines.bgi.adapter import NOTHING_TO_EXTRACT
from app.engines.siglus.adapter import NOTHING_TO_EXTRACT as SIGLUS_NOTHING_TO_EXTRACT
from app.engines.yuris.adapter import NOTHING_TO_EXTRACT as YURIS_NOTHING_TO_EXTRACT


@pytest.mark.parametrize("route", ["dump/start", "extract"])
def test_a_bgi_project_refuses_every_way_of_extracting(client, project_slug, sample_game, db_for, route):
    with db_for(project_slug) as db:
        db.get_one(Project, project_slug).engine = "bgi"
        db.commit()
    before = sorted(p.name for p in sample_game.iterdir())
    r = client.post(f"/api/projects/{project_slug}/{route}")
    assert (r.status_code, r.json()) == (409, {"detail": NOTHING_TO_EXTRACT})
    assert sorted(p.name for p in sample_game.iterdir()) == before  # no DLL, no trigger
    with db_for(project_slug) as db:
        project = db.get_one(Project, project_slug)
        assert project.dump_state is None and not project.installed_dll
        assert db.query(Job).count() == 0


@pytest.mark.parametrize("route", ["dump/start", "extract"])
def test_a_yuris_project_refuses_the_dump_and_the_agent(client, project_slug, sample_game, db_for, route):
    # Yu-ris has its own Extract with bundled tools; a dump would put Kirikiri's version.dll in its game folder
    with db_for(project_slug) as db:
        db.get_one(Project, project_slug).engine = "yuris"
        db.commit()
    before = sorted(p.name for p in sample_game.iterdir())
    r = client.post(f"/api/projects/{project_slug}/{route}")
    assert (r.status_code, r.json()) == (409, {"detail": extraction_refusal("yuris")})
    assert sorted(p.name for p in sample_game.iterdir()) == before
    with db_for(project_slug) as db:
        project = db.get_one(Project, project_slug)
        assert project.dump_state is None and not project.installed_dll
        assert db.query(Job).count() == 0


@pytest.mark.parametrize("route", ["dump/start", "extract"])
def test_an_artemis_project_refuses_the_dump_and_the_agent(client, project_slug, sample_game, db_for, route):
    # Artemis has its own Extract with bundled tools; a dump would put Kirikiri's version.dll in its game folder
    with db_for(project_slug) as db:
        db.get_one(Project, project_slug).engine = "artemis"
        db.commit()
    before = sorted(p.name for p in sample_game.iterdir())
    r = client.post(f"/api/projects/{project_slug}/{route}")
    assert (r.status_code, r.json()) == (409, {"detail": extraction_refusal("artemis")})
    assert sorted(p.name for p in sample_game.iterdir()) == before
    with db_for(project_slug) as db:
        project = db.get_one(Project, project_slug)
        assert project.dump_state is None and not project.installed_dll
        assert db.query(Job).count() == 0


@pytest.mark.parametrize("route", ["dump/start", "extract"])
def test_a_siglus_project_refuses_the_dump_and_the_agent(client, project_slug, sample_game, db_for, route):
    # Siglus has its own Extract with bundled tools; a dump would put Kirikiri's version.dll in its game folder
    with db_for(project_slug) as db:
        db.get_one(Project, project_slug).engine = "siglus"
        db.commit()
    before = sorted(p.name for p in sample_game.iterdir())
    r = client.post(f"/api/projects/{project_slug}/{route}")
    assert (r.status_code, r.json()) == (409, {"detail": extraction_refusal("siglus")})
    assert sorted(p.name for p in sample_game.iterdir()) == before
    with db_for(project_slug) as db:
        project = db.get_one(Project, project_slug)
        assert project.dump_state is None and not project.installed_dll
        assert db.query(Job).count() == 0


def test_only_kirikiri_is_offered_kirikiri_extraction():
    assert extraction_refusal("kirikiri") is None
    assert extraction_refusal("bgi") == NOTHING_TO_EXTRACT
    assert extraction_refusal("yuris") == YURIS_NOTHING_TO_EXTRACT
    assert extraction_refusal("artemis") == ARTEMIS_NOTHING_TO_EXTRACT
    assert extraction_refusal("siglus") == SIGLUS_NOTHING_TO_EXTRACT
    assert "Extract with bundled tools" in YURIS_NOTHING_TO_EXTRACT
    assert "Artemis" in ARTEMIS_NOTHING_TO_EXTRACT
    assert "Extract with bundled tools" in ARTEMIS_NOTHING_TO_EXTRACT
    assert "Extract with bundled tools" in SIGLUS_NOTHING_TO_EXTRACT
    assert extraction_refusal("nope") is None  # an unknown engine reads as Kirikiri, as the registry does
