from app.db.models import Line, SpotCheckItem
from app.spot_check import SENT_BACK_NOTE


def accept_all(db_for, slug: str, translation: str = "Translated") -> None:
    with db_for(slug) as db:
        for line in db.query(Line):
            line.status = "accepted"
            line.translation = translation
        db.commit()


def test_get_without_a_sample(client, project_slug, db_for):
    res_before = client.get(f"/api/projects/{project_slug}/spot-check")
    assert res_before.status_code == 200
    assert res_before.json() == {"pool": 0, "sample": None}

    accept_all(db_for, project_slug)

    res_after = client.get(f"/api/projects/{project_slug}/spot-check")
    assert res_after.status_code == 200
    assert res_after.json() == {"pool": 7, "sample": None}


def test_start_sample_returns_three_items_in_order(client, project_slug, db_for, monkeypatch):
    accept_all(db_for, project_slug)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)

    res = client.post(f"/api/projects/{project_slug}/spot-check/sample")
    assert res.status_code == 200
    body = res.json()
    assert body["pool"] == 7
    sample = body["sample"]
    assert sample["counts"] == {"to_check": 3, "good": 0, "back": 0}
    items = sample["items"]
    assert len(items) == 3

    ordinals = [it["line"]["ordinal"] for it in items]
    assert ordinals == sorted(ordinals)
    for it in items:
        assert it["verdict"] is None
        assert it["reason"] is None
        assert it["line"]["translation"] == "Translated"


def test_start_sample_with_empty_pool_is_409(client, project_slug):
    res = client.post(f"/api/projects/{project_slug}/spot-check/sample")
    assert res.status_code == 409
    assert res.json()["detail"] == "no accepted lines to sample"


def test_good_verdict(client, project_slug, db_for, monkeypatch):
    accept_all(db_for, project_slug)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)

    sample = client.post(f"/api/projects/{project_slug}/spot-check/sample").json()["sample"]
    target_id = sample["items"][0]["line"]["id"]

    res = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{target_id}/verdict",
        json={"verdict": "good"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["verdict"] == "good"
    assert data["reason"] is None
    assert data["line"]["status"] == "approved"

    follow_up = client.get(f"/api/projects/{project_slug}/spot-check").json()
    assert follow_up["sample"]["counts"] == {"to_check": 2, "good": 1, "back": 0}


def test_back_verdict_lands_in_needs_you(client, project_slug, db_for, monkeypatch):
    accept_all(db_for, project_slug)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)

    sample = client.post(f"/api/projects/{project_slug}/spot-check/sample").json()["sample"]
    target_id = sample["items"][0]["line"]["id"]

    res = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{target_id}/verdict",
        json={"verdict": "back", "reason": "wrong name"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["verdict"] == "back"
    assert data["reason"] == "wrong name"
    assert data["line"]["status"] == "drafted"

    with db_for(project_slug) as db:
        line = db.get(Line, target_id)
        assert len(line.flags) == 1
        assert line.flags[0]["note"] == "wrong name"

    counts = client.get(f"/api/projects/{project_slug}/needs-you/counts").json()
    assert any(g["key"] == "sent-back" and g["label"] == "Sent back" and g["count"] == 1 for g in counts["groups"])

    lines_res = client.get(
        f"/api/projects/{project_slug}/lines",
        params={"needs_you": "true", "reason": "sent-back"},
    ).json()
    assert lines_res["total"] == 1
    assert lines_res["items"][0]["id"] == target_id
    assert lines_res["items"][0]["reasons"] == ["Sent back"]


def test_verdict_changes_back(client, project_slug, db_for, monkeypatch):
    accept_all(db_for, project_slug)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)

    sample = client.post(f"/api/projects/{project_slug}/spot-check/sample").json()["sample"]
    target_id = sample["items"][0]["line"]["id"]

    back_res = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{target_id}/verdict",
        json={"verdict": "back", "reason": "wrong name"},
    )
    assert back_res.status_code == 200

    counts_back = client.get(f"/api/projects/{project_slug}/needs-you/counts").json()
    assert counts_back["total"] == 1

    good_res = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{target_id}/verdict",
        json={"verdict": "good"},
    )
    assert good_res.status_code == 200
    assert good_res.json()["verdict"] == "good"

    with db_for(project_slug) as db:
        line = db.get(Line, target_id)
        assert line.status == "approved"
        assert line.flags == []

    counts_good = client.get(f"/api/projects/{project_slug}/needs-you/counts").json()
    assert counts_good["total"] == 0

    sc = client.get(f"/api/projects/{project_slug}/spot-check").json()
    assert sc["sample"]["counts"] == {"to_check": 2, "good": 1, "back": 0}


def test_unknown_line_is_404_and_changed_line_is_409(client, project_slug, db_for, monkeypatch):
    accept_all(db_for, project_slug)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)

    sample = client.post(f"/api/projects/{project_slug}/spot-check/sample").json()["sample"]
    sampled_ids = {it["line"]["id"] for it in sample["items"]}

    with db_for(project_slug) as db:
        outside_id = next(l.id for l in db.query(Line) if l.id not in sampled_ids)

    res_404 = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{outside_id}/verdict",
        json={"verdict": "good"},
    )
    assert res_404.status_code == 404
    assert res_404.json()["detail"] == "line is not in the sample"

    target_id = sample["items"][0]["line"]["id"]
    patch_res = client.patch(
        f"/api/projects/{project_slug}/lines/{target_id}",
        json={"translation": "edited text"},
    )
    assert patch_res.status_code == 200

    res_409 = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{target_id}/verdict",
        json={"verdict": "good"},
    )
    assert res_409.status_code == 409
    assert res_409.json()["detail"] == "the line changed since the sample was drawn"


def test_dropped_line_leaves_the_sample(client, project_slug, db_for, monkeypatch):
    accept_all(db_for, project_slug)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)

    sample = client.post(f"/api/projects/{project_slug}/spot-check/sample").json()["sample"]
    assert len(sample["items"]) == 3
    assert sample["counts"] == {"to_check": 3, "good": 0, "back": 0}

    target_id = sample["items"][0]["line"]["id"]
    patch_res = client.patch(
        f"/api/projects/{project_slug}/lines/{target_id}",
        json={"translation": "edited text"},
    )
    assert patch_res.status_code == 200

    res = client.get(f"/api/projects/{project_slug}/spot-check").json()
    assert res["sample"]["counts"] == {"to_check": 2, "good": 0, "back": 0}
    assert len(res["sample"]["items"]) == 2
    assert all(it["line"]["id"] != target_id for it in res["sample"]["items"])


def test_reason_is_cleaned(client, project_slug, db_for, monkeypatch):
    accept_all(db_for, project_slug)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)

    sample = client.post(f"/api/projects/{project_slug}/spot-check/sample").json()["sample"]
    first_id = sample["items"][0]["line"]["id"]
    second_id = sample["items"][1]["line"]["id"]

    res_a = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{first_id}/verdict",
        json={"verdict": "back", "reason": "  a\nb "},
    )
    assert res_a.status_code == 200
    assert res_a.json()["reason"] == "a b"
    with db_for(project_slug) as db:
        item_a = db.query(SpotCheckItem).filter_by(line_id=first_id).one()
        assert item_a.reason == "a b"
        line_a = db.get(Line, first_id)
        assert line_a.flags[0]["note"] == "a b"

    res_b = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{second_id}/verdict",
        json={"verdict": "back", "reason": "   "},
    )
    assert res_b.status_code == 200
    assert res_b.json()["reason"] is None
    with db_for(project_slug) as db:
        item_b = db.query(SpotCheckItem).filter_by(line_id=second_id).one()
        assert item_b.reason is None
        line_b = db.get(Line, second_id)
        assert line_b.flags[0]["note"] == SENT_BACK_NOTE

    res_too_long = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{first_id}/verdict",
        json={"verdict": "back", "reason": "x" * 301},
    )
    assert res_too_long.status_code == 422

    res_bad_verdict = client.post(
        f"/api/projects/{project_slug}/spot-check/lines/{first_id}/verdict",
        json={"verdict": "maybe"},
    )
    assert res_bad_verdict.status_code == 422
