import threading
import time
from pathlib import Path

import pytest

from app.db.models import Character, Line, Project, ScriptFile
from app.importer import ORPHANED
from app.translation.runners import Reply, RunnerError, RunnerResult
from tests.engines.bgi.helpers import END, bgi_script, leave_if, play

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


def test_the_switch_for_explicit_scripts_is_off_until_it_is_saved(client, project_slug):
    url = f"/api/projects/{project_slug}"
    assert client.get(url).json()["route_explicit"] is False
    assert client.patch(url, json={"route_explicit": True}).json()["route_explicit"] is True
    assert client.patch(url, json={"route_review": True}).json()["route_explicit"] is True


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


def test_suggest_lists_the_explicit_scripts_in_their_route(client, project_slug, db_for):
    with db_for(project_slug) as db:
        scripts = [_script(db, f"scenario/{name}.ks", live=20) for name in ("nana_01", "nana_02h", "nana_03")]
        db.commit()
    assert client.get(f"/api/projects/{project_slug}/routes/suggest").json()["routes"][0]["scripts"] == scripts


def test_suggest_follows_the_jumps_in_the_source_of_the_project(client, project_slug, db_for):
    names = {"01_1.ks": "00_1.ks", "00_1.ks": "00_2.ks", "00_2.ks": "01_1.ks 02_1.ks", "02_1.ks": ""}
    with db_for(project_slug) as db:
        ids = {name: _script(db, f"scenario/{name}", live=20) for name in names}
        source = Path(db.get_bind().url.database).parent / "source" / "scenario"
        db.commit()
    source.mkdir(parents=True, exist_ok=True)
    for name, jumps in names.items():
        (source / name).write_text(jumps, encoding="utf-8")
    assert client.get(f"/api/projects/{project_slug}/routes/suggest").json() == {"routes": [
        {"name": "00", "before": [], "scripts": [ids["00_1.ks"], ids["00_2.ks"]]},
        {"name": "01", "before": ["00"], "scripts": [ids["01_1.ks"]]},
        {"name": "02", "before": ["00"], "scripts": [ids["02_1.ks"]]},
    ]}


def test_suggest_names_a_number_after_the_character_who_leads_it(client, project_slug, db_for):
    spoken = {"00_1.ks": ["涼太", "りんか", "渚沙", "陽鞠"], "01_1.ks": ["涼太", "りんか"], "02_1.ks": ["涼太", " 渚沙 "]}
    with db_for(project_slug) as db:
        db.add(Character(id=77, name_jp="りんか", name_en="Hoshino Rinka", given_en="Rinka"))
        source = Path(db.get_bind().url.database).parent / "source" / "scenario"
        for name, people in spoken.items():
            script = _script(db, f"scenario/{name}", live=24)
            for line in db.query(Line).filter_by(file_id=script):
                line.speaker_raw = people[line.ordinal % len(people)]
                line.character_id = 77 if line.speaker_raw == "りんか" else None
        db.commit()
    source.mkdir(parents=True, exist_ok=True)
    (source / "00_1.ks").write_text("01_1.ks 02_1.ks", encoding="utf-8")
    routes = client.get(f"/api/projects/{project_slug}/routes/suggest").json()["routes"]
    assert [(r["name"], r["before"]) for r in routes] == [("00", []), ("Rinka", ["00"]), ("渚沙", ["00"])]


def test_suggest_reads_the_script_names_of_a_yuris_game(client, project_slug, db_for, monkeypatch):
    names = {"yst00001": "common_01.txt", "yst00002": "koharu_01.txt"}
    monkeypatch.setattr("app.explicit_scripts.script_names", lambda source: names)
    with db_for(project_slug) as db:
        db.get(Project, project_slug).engine = "yuris"
        common, koharu = _script(db, "ysbin/yst00001.ybn", live=20), _script(db, "ysbin/yst00002.ybn", live=20)
        db.commit()
    assert client.get(f"/api/projects/{project_slug}/routes/suggest").json() == {"routes": [
        {"name": "Common", "before": [], "scripts": [common]},
        {"name": "Koharu", "before": ["Common"], "scripts": [koharu]},
    ]}


def test_suggest_reads_the_flow_scripts_a_bgi_extraction_kept(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.get(Project, project_slug).engine = "bgi"
        ids = {name: _script(db, f"{name}.bgi", 20) for name in ("com_1", "com_2", "ann_1", "bea_1")}
        folder = Path(db.get_bind().url.database).parent / "dump/flow"
        db.commit()
    folder.mkdir(parents=True)
    ops = *play("com_1"), *leave_if("ann_1", at=12), *leave_if("bea_1", at=40), *play("com_2"), END
    (folder / "root_common.bgi").write_bytes(bgi_script(*ops))
    routes = {r["name"]: r["scripts"] for r in client.get(f"/api/projects/{project_slug}/routes/suggest").json()["routes"]}
    assert routes["Com"] == [ids["com_1"]] and routes["Com End"] == [ids["com_2"]]


def test_suggest_for_an_unknown_project_is_404(client):
    assert client.get("/api/projects/nope/routes/suggest").status_code == 404


class OrderRunner:
    """Answers the reading-order question from a function of the request; remembers what it was asked."""

    author, name, max_concurrency = "fake", "fake", 1

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def translate(self, request, on_retry=None):
        self.asked.append(request)
        return RunnerResult(self.answer(request), 10, 5, 1, "fake")


def _checked(client, slug, routes):
    """Starts a check and follows it to its end, as the page does."""
    url = f"/api/projects/{slug}/routes/order"
    started = client.post(url, json={"routes": routes})
    assert started.status_code == 200
    for _ in range(500):
        state = client.get(f"{url}/{started.json()['id']}").json()
        if state["done"]:
            return state
        time.sleep(0.01)
    raise AssertionError("the check did not end")


def _story(db):
    """Two routes; the second one's only line looks back on the first."""
    main, vin = _script(db, "scenario/main.ks", 1), _script(db, "scenario/vin.ks", 1)
    line = db.query(Line).filter_by(file_id=vin).one()
    line.source_raw = "二つの世界を、この目で見てきた。"
    db.commit()
    return [{"name": "Main", "before": [], "scripts": [main]}, {"name": "Vin", "before": [], "scripts": [vin]}], line.id


def _looks_back(request):
    return {2: Reply("Looks back.", None, {"reads": [{"part": 1, "quote": "二つの世界を、この目で見てきた。"}]})}


def test_the_reading_order_of_unsaved_routes_is_checked_and_nothing_is_saved(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        routes, line_id = _story(db)
    runner = OrderRunner(_looks_back)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: runner)
    assert _checked(client, project_slug, routes) == {
        "done": True, "answers": 3, "error": None, "unproven": [],
        "links": [{"route": "Vin", "reads": "Main", "line_id": line_id, "why": "Looks back.", "quote": "二つの世界を、この目で見てきた。"}],
    }
    assert len(runner.asked) == 3 and client.get(f"/api/projects/{project_slug}").json()["routes"] == []


def test_what_the_runner_names_without_a_line_that_shows_it_is_told(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        routes, _ = _story(db)
    made_up = OrderRunner(lambda request: {2: Reply("Later.", None, {"reads": [{"part": 1, "quote": "どこにもない一行です。"}]})})
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: made_up)
    answer = _checked(client, project_slug, routes)
    assert answer["links"] == [] and answer["unproven"] == [{"route": "Vin", "reads": "Main"}]


def test_a_prompt_the_runner_blocks_is_sent_again_without_its_explicit_lines(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        routes, _ = _story(db)
        db.add(Line(file_id=routes[0]["scripts"][0], ordinal=5, line_type="narration", source_raw="セックスした。", source_hash="h", status="untranslated"))
        db.commit()

    def answer(request):
        if "セックス" in request.user:
            raise RunnerError("blocked by the prompt filter", reason="blocked")
        return _looks_back(request)

    runner = OrderRunner(answer)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: runner)
    assert len(_checked(client, project_slug, routes)["links"]) == 1
    assert len(runner.asked) == 4  # refused, the first read, the second read twice


@pytest.mark.parametrize("engine, path, listed", [
    ("kirikiri", "scenario/main_02h.ks", {}),
    ("yuris", "ysbin/yst00002.ybn", {"yst00002": "main_02h.txt"}),  # only the game's own list says what it is
])
@pytest.mark.parametrize("included", [False, True])
def test_link_routes_sees_an_explicit_script_only_with_the_switch_on(
    client, project_slug, db_for, monkeypatch, engine, path, listed, included,
):
    monkeypatch.setattr("app.explicit_scripts.script_names", lambda source: listed)
    with db_for(project_slug) as db:
        routes, _ = _story(db)
        scene = _script(db, path, 1)
        db.query(Line).filter_by(file_id=scene).one().source_raw = "夜の部屋で二人きり。"
        db.get(Project, project_slug).engine = engine
        db.commit()
    routes[0]["scripts"].append(scene)
    client.patch(f"/api/projects/{project_slug}", json={"route_explicit": included})
    runner = OrderRunner(_looks_back)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: runner)
    assert len(_checked(client, project_slug, routes)["links"]) == 1
    assert any("夜の部屋で二人きり。" in request.user for request in runner.asked) is included


@pytest.mark.parametrize("said", ["セックスした。", "セック[wait time=100]スした。"])  # the second is whole only without its code
def test_a_second_read_the_runner_blocks_starts_over_without_the_explicit_lines(client, project_slug, db_for, monkeypatch, said):
    with db_for(project_slug) as db:
        routes, _ = _story(db)
        vin = routes[1]["scripts"][0]
        db.add_all(Line(file_id=vin, ordinal=n, line_type="narration", source_raw="雪が降り続いていた。" * 5, source_hash="h", status="untranslated") for n in range(5, 505) if n != 300)
        db.add(Line(file_id=vin, ordinal=300, line_type="narration", source_raw=said, source_hash="h", status="untranslated"))  # too deep for the first read
        db.commit()

    def answer(request):
        if "セックス" in request.user:
            raise RunnerError("blocked by the prompt filter", reason="blocked")
        return _looks_back(request)

    runner = OrderRunner(answer)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: runner)
    assert [link["reads"] for link in _checked(client, project_slug, routes)["links"]] == ["Main"]
    assert ["セックス" in request.user for request in runner.asked] == [False, True, False, False, False]


def test_a_check_without_a_runner_or_with_one_that_fails_says_so(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        routes, _ = _story(db)
    url = f"/api/projects/{project_slug}/routes/order"
    assert client.post(url, json={"routes": routes}).status_code == 409

    def fails(request):
        raise RunnerError("quota used up", reason="quota")

    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: OrderRunner(fails))
    failed = _checked(client, project_slug, routes)
    assert "quota used up" in failed["error"] and failed["links"] == []


def test_the_check_asks_the_runner_of_its_own_slot_and_the_reference_runner_without_one(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        routes, _ = _story(db)
    own, reference = OrderRunner(_looks_back), OrderRunner(_looks_back)
    asked_for = []
    monkeypatch.setattr("app.api.setup.runner_for", lambda settings, project, stage: asked_for.append(stage) or own)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: reference)
    patched = client.patch(f"/api/projects/{project_slug}", json={"stage_runners": {"reading_order": "own"}})
    assert patched.status_code == 200
    _checked(client, project_slug, routes)
    assert asked_for == ["reading_order"] and (len(own.asked), len(reference.asked)) == (3, 0)

    client.patch(f"/api/projects/{project_slug}", json={"stage_runners": {"reading_order": ""}})  # Same as Reference
    _checked(client, project_slug, routes)
    assert (len(own.asked), len(reference.asked)) == (3, 3)


def test_a_check_whose_own_runner_is_gone_says_so_and_asks_no_other(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        routes, _ = _story(db)
    reference = OrderRunner(_looks_back)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: reference)
    client.patch(f"/api/projects/{project_slug}", json={"stage_runners": {"reading_order": "gone"}})
    refused = client.post(f"/api/projects/{project_slug}/routes/order", json={"routes": routes})
    assert (refused.status_code, refused.json()["detail"]) == (409, "no Link routes runner") and reference.asked == []


def test_stop_ends_a_check_and_a_new_one_takes_the_place_of_the_last(client, project_slug, db_for, monkeypatch):
    with db_for(project_slug) as db:
        routes, _ = _story(db)
    url, reached, go_on = f"/api/projects/{project_slug}/routes/order", threading.Semaphore(0), threading.Event()

    def waits(request):
        reached.release()
        go_on.wait(5)
        return _looks_back(request)

    runner = OrderRunner(waits)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: runner)
    first = client.post(url, json={"routes": routes}).json()["id"]
    assert reached.acquire(timeout=5) and client.get(f"{url}/{first}").json()["done"] is False
    assert client.delete(f"/api/projects/{project_slug}").status_code == 409
    second = client.post(url, json={"routes": routes}).json()["id"]
    assert reached.acquire(timeout=5) and client.get(f"{url}/{first}").status_code == 404
    assert client.post(f"{url}/{first}/stop").status_code == 404
    assert client.post(f"{url}/{second}/stop").json() == {"stopped": True}
    go_on.set()
    for _ in range(500):
        if (state := client.get(f"{url}/{second}").json())["done"]:
            break
        time.sleep(0.01)
    assert state["done"] and state["links"] == [] and "stopped" in state["error"] and len(runner.asked) == 2


def test_routes_that_wait_for_each_other_are_refused_before_a_runner_is_asked(client, project_slug, monkeypatch):
    runner = OrderRunner(_looks_back)
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: runner)
    routes = [{"name": "A", "before": ["B"]}, {"name": "B", "before": ["A"]}]
    refused = client.post(f"/api/projects/{project_slug}/routes/order", json={"routes": routes})
    assert refused.status_code == 422 and refused.json()["detail"] == '"A" and "B" wait for each other.' and runner.asked == []
