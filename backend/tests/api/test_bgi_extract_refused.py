"""A BGI game's scripts come straight out of its archives at import, so Kirikiri's three ways of getting raw scripts
must refuse a BGI project instead of half-running: the dump would leave `version.dll` in the game folder with nothing
tracking it, the agent would spend tokens on scripts the import ignores, and the bundled tools refused only by accident.
"""

import pytest

from app.db.models import Job, Project
from app.engines.bgi.adapter import NOTHING_TO_EXTRACT


@pytest.mark.parametrize("route", ["dump/start", "extract", "extract/cxdec"])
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
