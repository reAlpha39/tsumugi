import pytest
from app.db.models import Job, Line, Project


def test_read_save_validation(client, project_slug):
    url = f"/api/projects/{project_slug}/prompts"
    stages = client.get(url).json()["stages"]
    assert set(stages) == {"draft", "review", "fluency", "autofix", "escalate", "escalate_group", "judge", "rereview_check", "rereview_check_group"}
    assert all(x["is_default"] for x in stages.values())
    body = {"system": "edited", "user": "{{lines}}"}
    assert not client.put(f"{url}/review", json=body).json()["is_default"]
    assert client.get(url).json()["stages"]["review"]["system"] == "edited"
    for system, user, detail in [("x", "{{box}} {{lines}}", "unknown variable for review: box"), ("x", "{{bad}} {{lines}}", "unknown variable for review: bad"), ("x", "none", "user template must contain {{lines}}"), ("", "{{lines}}", "system prompt is empty"), ("x", "", "user template is empty")]:
        r = client.put(f"{url}/review", json={"system": system, "user": user})
        assert (r.status_code, r.json()["detail"]) == (422, detail)
    r = client.put(f"{url}/bogus", json=body)
    assert (r.status_code, r.json()["detail"]) == (404, "unknown stage")


def test_judge_prompt_studio_exposes_saves_and_renders_the_style_guide_variable(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/prompts"
    guide = '下僕ちゃん is "little servant"; keep Yuuto-kun and Senpai.'
    with db_for(project_slug) as db:
        db.get(Project, project_slug).style_guide = guide
        line = db.query(Line).first()
        line.translation = "Little servant, wait."
        line_id = line.id
        db.commit()
    judge = client.get(url).json()["stages"]["judge"]
    assert "style_guide" in judge["variables"]
    assert judge["user"].startswith("Style guide:\n{{style_guide}}\n\n")
    body = {"system": "Guide: {{style_guide}}", "user": "{{style_guide}}\n{{lines}}"}
    saved = client.put(f"{url}/judge", json=body)
    assert saved.status_code == 200
    assert "style_guide" in saved.json()["variables"]
    result = client.post(f"{url}/judge/render", json={**body, "line_id": line_id})
    assert result.status_code == 200
    assert result.json()["system"] == f"Guide: {guide}"
    assert result.json()["user"].startswith(guide + "\n")


@pytest.mark.parametrize("status", ["queued", "running", "paused"])
def test_save_refused(client, project_slug, db_for, status):
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", options={"pipeline": True}, status=status))
        db.commit()
    r = client.put(f"/api/projects/{project_slug}/prompts/draft", json={"system": "x", "user": "{{lines}}"})
    assert (r.status_code, r.json()["detail"]) == (409, "a run is in progress; wait for it to finish")


def test_render_random(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/prompts"
    with db_for(project_slug) as db:
        line_id = db.query(Line).first().id
    before = client.get(url).json()
    body = {"line_id": line_id, "system": "edit", "user": "{{lines}}", "runner": None}
    r = client.post(f"{url}/draft/render", json=body)
    assert r.status_code == 200 and r.json()["system"] == "edit"
    assert r.json()["chars"] > 4 and r.json()["limit"] is None
    assert client.get(url).json() == before
    r = client.post(f"{url}/review/render", json=body)
    assert (r.status_code, r.json()["detail"]) == (409, "line has no translation")
    assert client.post(f"{url}/draft/render", json={**body, "line_id": 999999}).status_code == 404
    assert client.post(f"{url}/review/render", json={**body, "user": "{{box}} {{lines}}"}).status_code == 422
    assert client.post(f"{url}/draft/render", json={**body, "runner": "missing"}).status_code == 422
    assert client.get(f"{url}/autofix/random-lines").json() == {"line_ids": []}
    assert client.get(f"{url}/bad/random-lines").status_code == 404
    client.put("/api/settings/runners", json=[{"name": "agy", "type": "agy", "base_url": None, "model": "gemini"}])
    assert client.post(f"{url}/draft/render", json={**body, "runner": "agy"}).json()["limit"] == 30000


def test_render_leaves_session_clean_and_never_calls_runner(client, project_slug, db_for, monkeypatch):
    from app.api import prompts

    original = prompts.build_studio_request
    def inspect(db, *args):
        result = original(db, *args)
        assert not db.dirty and not db.new
        return result
    monkeypatch.setattr(prompts, "build_studio_request", inspect)
    with db_for(project_slug) as db:
        line_id = db.query(Line).first().id
    r = client.post(f"/api/projects/{project_slug}/prompts/draft/render", json={"line_id": line_id, "system": "x", "user": "{{lines}}"})
    assert r.status_code == 200


@pytest.mark.parametrize("line_id", [0, 2**63])
def test_render_refuses_an_id_outside_the_line_range(client, project_slug, line_id):
    body = {"line_id": line_id, "system": "x", "user": "{{lines}}"}
    assert client.post(f"/api/projects/{project_slug}/prompts/draft/render", json=body).status_code == 422


def test_studio_lists_and_renders_rereview_check(client, project_slug, db_for):
    from app.db.models import Revision

    url = f"/api/projects/{project_slug}/prompts"
    stage = client.get(url).json()["stages"]["rereview_check"]
    assert stage["variables"] == ["characters", "glossary", "recall", "scene", "lines"]
    with db_for(project_slug) as db:
        plain, changed = db.query(Line).order_by(Line.id).limit(2).all()
        plain.translation = "Plain."
        changed.translation = "My aunt arrived."
        db.add_all([Revision(line_id=changed.id, stage="draft", author="test", text="Aunt came."),
                    Revision(line_id=changed.id, stage="fluency", author="test", text="My aunt arrived.")])
        db.commit()
        plain_id, changed_id = plain.id, changed.id
    body = {"system": stage["system"], "user": stage["user"], "runner": None}
    ok = client.post(f"{url}/rereview_check/render", json={**body, "line_id": changed_id})
    assert ok.status_code == 200
    assert "Earlier English: Aunt came." in ok.json()["user"] and "Fluency rewrite: My aunt arrived." in ok.json()["user"]
    refused = client.post(f"{url}/rereview_check/render", json={**body, "line_id": plain_id})
    assert refused.status_code == 422 and "Fluency-changed line" in refused.json()["detail"]
    assert client.get(f"{url}/rereview_check/random-lines").json() == {"line_ids": [changed_id]}


def test_studio_lists_and_renders_grouped_rereview_check(client, project_slug, db_for):
    from app.db.models import Revision

    url = f"/api/projects/{project_slug}/prompts"
    stage = client.get(url).json()["stages"]["rereview_check_group"]
    assert stage["variables"] == ["characters", "glossary", "recall", "scene", "lines"]
    with db_for(project_slug) as db:
        first, second = db.query(Line).order_by(Line.id).limit(2).all()
        for line, before, after in ((first, "Aunt came.", "My aunt arrived."), (second, "He left.", "He took off.")):
            line.translation = after
            db.add_all([Revision(line_id=line.id, stage="draft", author="test", text=before),
                        Revision(line_id=line.id, stage="fluency", author="test", text=after)])
        db.commit()
        ids = [first.id, second.id]
    body = {"system": stage["system"], "user": stage["user"], "runner": None}
    ok = client.post(f"{url}/rereview_check_group/render", json={**body, "line_id": ids[0]})
    assert ok.status_code == 200
    assert "Earlier English: Aunt came." in ok.json()["user"] and "Earlier English: He left." in ok.json()["user"]
    assert sorted(client.get(f"{url}/rereview_check_group/random-lines").json()["line_ids"]) == ids


def test_prompts_api_lists_escalate_group(client, project_slug):
    from app.translation.prompt import DEFAULT_TEMPLATES
    url = f"/api/projects/{project_slug}/prompts"
    entry = client.get(url).json()["stages"]["escalate_group"]
    _, system, user = DEFAULT_TEMPLATES["escalate_group"]
    assert (entry["system"], entry["user"], entry["is_default"]) == (system, user, True)
    assert "span" in entry["variables"]
    saved = client.put(f"{url}/escalate_group", json={"system": "edited", "user": "{{span}} {{lines}}"})
    assert saved.status_code == 200 and not saved.json()["is_default"]
    assert client.get(url).json()["stages"]["escalate_group"]["system"] == "edited"


def _grouped_pair(db_for, project_slug):
    from app.db.models import ScriptFile
    with db_for(project_slug) as db:
        script = ScriptFile(relative_path="g.ks", source_sha256="x")
        db.add(script)
        db.flush()
        lines = [Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"行{i:03d}", source_hash=f"g{i}",
                      status="drafted", translation=f"T{i:03d}", flags=[{"stage": "review"}] if i in (10, 15) else [])
                 for i in range(30)]
        db.add_all(lines)
        db.commit()
        return lines[10].id, lines[15].id


def test_render_escalate_group_uses_the_edited_template(client, project_slug, db_for):
    first, second = _grouped_pair(db_for, project_slug)
    body = {"line_id": first, "system": "GROUPMARK", "user": "{{span}}\n{{lines}}", "runner": None}
    r = client.post(f"/api/projects/{project_slug}/prompts/escalate_group/render", json=body)
    assert r.status_code == 200 and r.json()["system"] == "GROUPMARK"
    assert f"[#{first}]" in r.json()["user"] and f"[#{second}]" in r.json()["user"]


def test_render_escalate_group_refuses_a_lone_line(client, project_slug, db_for):
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.status, line.translation, line.flags = "drafted", "x", [{"stage": "review"}]
        db.commit()
        line_id = line.id
    body = {"line_id": line_id, "system": "s", "user": "{{span}} {{lines}}", "runner": None}
    r = client.post(f"/api/projects/{project_slug}/prompts/escalate_group/render", json=body)
    assert (r.status_code, r.json()["detail"]) == (409, "No other Escalate line within 20 lines.")


@pytest.mark.parametrize("runner_type, expected", [("agy", True), ("api", False), (None, True)])
def test_escalate_group_is_capped_unless_the_escalate_runner_has_no_cap(app, runner_type, expected, project_slug):
    from app.api.prompts import _escalate_capped
    from app.core.config import RunnerConfig
    app.state.settings.runners = [RunnerConfig(name="a", type="agy", model="m"),
                                  RunnerConfig(name="b", base_url="https://example.org", model="m")]
    slot = {None: {}, "agy": {"escalate": "a"}, "api": {"escalate": "b"}}[runner_type]
    assert _escalate_capped(app.state.settings, Project(stage_runners=slot)) is expected
    assert _escalate_capped(app.state.settings, Project(stage_runners={"escalate": "gone"})) is True


def _wide_pair(db_for, project_slug):
    from app.db.models import ScriptFile
    with db_for(project_slug) as db:
        script = ScriptFile(relative_path="w.ks", source_sha256="x")
        db.add(script)
        db.flush()
        lines = [Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"行{i:03d}" + "あ" * 194,
                      source_hash=f"w{i}", status="drafted", translation=f"T{i:03d}" + "x" * 194,
                      flags=[{"stage": "review"}] if i in (200, 204, 208) else []) for i in range(400)]
        db.add_all(lines)
        db.commit()
        return lines[200].id


@pytest.mark.parametrize("slot, picked, capped", [("open", "cap", True), ("cap", "open", False)])
def test_render_escalate_group_is_capped_by_the_picked_runner_not_the_slot(
        app, client, project_slug, db_for, slot, picked, capped):
    from app.core.config import RunnerConfig
    from app.translation.escalate import ESCALATE_PROMPT_BUDGET
    from app.translation.prompt import DEFAULT_TEMPLATES
    app.state.settings.runners = [RunnerConfig(name="cap", type="agy", model="m"),
                                  RunnerConfig(name="open", base_url="https://example.org", model="m")]
    line_id = _wide_pair(db_for, project_slug)
    with db_for(project_slug) as db:
        db.get(Project, project_slug).stage_runners = {"escalate": slot}
        db.commit()
    _, system, user = DEFAULT_TEMPLATES["escalate_group"]
    body = {"line_id": line_id, "system": system, "user": user, "runner": picked}
    r = client.post(f"/api/projects/{project_slug}/prompts/escalate_group/render", json=body)
    assert r.status_code == 200
    assert (r.json()["chars"] <= ESCALATE_PROMPT_BUDGET) is capped
