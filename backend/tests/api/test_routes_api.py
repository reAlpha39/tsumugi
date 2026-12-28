import pytest

from app.db.models import Line, ScriptFile
from app.importer import ORPHANED

NANA = {"name": "Nana", "before": [], "scripts": [1]}


def _script(db, path, live, orphaned=0):
    script = ScriptFile(relative_path=path, source_sha256="x")
    db.add(script)
    db.flush()
    db.add_all(Line(file_id=script.id, ordinal=n, line_type="narration", source_raw="x", source_hash="h",
                    status="untranslated" if n < live else ORPHANED) for n in range(live + orphaned))
    return script.id


def test_routes_and_the_switch_round_trip(client, project_slug):
    url = f"/api/projects/{project_slug}"
    before = client.get(url).json()
    assert before["routes"] == [] and before["route_review"] is False
    routes = [{"name": "Prologue", "before": [], "scripts": [1]},
              {"name": "Nana", "before": ["Prologue"], "scripts": []}]
    assert client.patch(url, json={"routes": routes, "route_review": True}).status_code == 200
    after = client.get(url).json()
    assert after["routes"] == routes and after["route_review"] is True


def test_spaces_around_a_route_name_are_not_stored(client, project_slug):
    url = f"/api/projects/{project_slug}"
    routes = [{"name": "Prologue "}, {"name": " Nana", "before": [" Prologue"]}]
    assert client.patch(url, json={"routes": routes}).status_code == 200
    assert client.get(url).json()["routes"] == [{"name": "Prologue", "before": [], "scripts": []},
                                               {"name": "Nana", "before": ["Prologue"], "scripts": []}]


def test_an_empty_list_clears_the_routes_and_a_patch_without_them_leaves_them(client, project_slug):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"routes": [NANA]})
    assert client.patch(url, json={"route_review": True}).json()["routes"] == [NANA]
    cleared = client.patch(url, json={"routes": []}).json()
    assert cleared["routes"] == [] and cleared["route_review"] is True


@pytest.mark.parametrize("routes, message", [
    ([{"name": " "}], "Give every route a name."),
    ([{"name": "X"}, {"name": "X"}], 'Two routes are named "X".'),
    ([{"name": "A", "scripts": [1]}, {"name": "B", "scripts": [1]}], "A script can be in one route only."),
    ([{"name": "A", "scripts": [999]}], "A script in a route is not in this project."),
    ([{"name": "A", "before": ["B"]}], '"A" reads "B" first, but there is no route "B".'),
    ([{"name": "A", "before": ["B"]}, {"name": "B", "before": ["A"]}], '"A" and "B" wait for each other.'),
])
def test_routes_that_cannot_be_read_are_refused_and_change_nothing(client, project_slug, routes, message):
    url = f"/api/projects/{project_slug}"
    client.patch(url, json={"routes": [NANA]})
    refused = client.patch(url, json={"routes": routes, "route_review": True})
    assert refused.status_code == 422 and refused.json()["detail"] == message
    project = client.get(url).json()
    assert project["routes"] == [NANA] and project["route_review"] is False


def test_a_script_whose_lines_are_all_orphaned_can_stay_in_a_route(client, project_slug, db_for):
    with db_for(project_slug) as db:
        gone = _script(db, "scenario/gone.ks", live=0, orphaned=2)
        db.commit()
    routes = [{"name": "Nana", "before": [], "scripts": [gone]}]
    assert client.patch(f"/api/projects/{project_slug}", json={"routes": routes}).status_code == 200


def test_suggest_counts_live_lines_and_saves_nothing(client, project_slug, db_for):
    with db_for(project_slug) as db:
        nana_10, nana_9 = _script(db, "scenario/nana_10.ks", live=10), _script(db, "scenario/nana_9.ks", live=10)
        prologue = _script(db, "scenario/prologue.ks", live=20)
        _script(db, "scenario/ran_01.ks", live=19, orphaned=5)
        db.commit()
    url = f"/api/projects/{project_slug}"
    assert client.get(f"{url}/routes/suggest").json() == {"routes": [
        {"name": "Prologue", "before": [], "scripts": [prologue]},
        {"name": "Nana", "before": ["Prologue"], "scripts": [nana_9, nana_10]},
    ]}
    assert client.get(url).json()["routes"] == []


def test_suggest_for_an_unknown_project_is_404(client):
    assert client.get("/api/projects/nope/routes/suggest").status_code == 404
