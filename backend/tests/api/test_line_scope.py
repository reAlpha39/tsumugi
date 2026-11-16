from app.db.models import Line, Revision, ScriptFile


def test_agent_filter_keeps_lines_whose_latest_revision_is_an_agent_stage(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/lines"
    ids = [item["id"] for item in client.get(url).json()["items"][:3]]
    with db_for(project_slug) as db:
        for line_id, stage in ((ids[0], "draft"), (ids[0], "fluency"),
                               (ids[1], "fluency"), (ids[1], "human")):
            db.add(Revision(line_id=line_id, stage=stage, author="t", text="x"))
        db.commit()
    body = client.get(url, params={"agent": "true"}).json()
    assert [item["id"] for item in body["items"]] == [ids[0]]


def test_agent_filter_combines_with_file_and_status(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/lines"
    items = client.get(url).json()["items"]
    with db_for(project_slug) as db:
        first = db.get(Line, items[0]["id"])
        first.status = "accepted"
        db.add(Revision(line_id=first.id, stage="review", author="t", text="x"))
        db.add(Revision(line_id=items[1]["id"], stage="autofix", author="t", text="x"))
        other = ScriptFile(relative_path="scenario/second.ks", source_sha256="x")
        db.add(other)
        db.flush()
        line = Line(file_id=other.id, ordinal=0, line_type="narration", source_raw="別", source_hash="h", status="accepted")
        db.add(line)
        db.flush()
        db.add(Revision(line_id=line.id, stage="escalate", author="t", text="x"))
        db.commit()
    body = client.get(url, params={"agent": "true", "status": "accepted", "file_id": items[0]["file_id"]}).json()
    assert body["total"] == 1
    assert [item["id"] for item in body["items"]] == [items[0]["id"]]


def test_scope_query_matches_window_for_every_existing_filter(client, project_slug, db_for):
    from app.api.line_scope import scope_query

    url = f"/api/projects/{project_slug}/lines"
    items = client.get(url).json()["items"]
    with db_for(project_slug) as db:
        db.get(Line, items[-1]["id"]).status = "orphaned"
        db.commit()
        for params in ({}, {"q": "聖杯"}, {"speaker": "リン"}, {"status": "orphaned"},
                       {"q": f"#{items[0]['id']}"}, {"qc": "clean"}, {"file_id": items[0]["file_id"]}):
            expected = {item["id"] for item in client.get(url, params=params).json()["items"]}
            assert {line.id for line in scope_query(db, **params).all()} == expected


def test_scope_search_and_orphan_filters_have_independent_expected_results(client, project_slug, db_for):
    from app.api.line_scope import scope_query

    url = f"/api/projects/{project_slug}/lines"
    ids = [item["id"] for item in client.get(url).json()["items"][:4]]
    with db_for(project_slug) as db:
        speaker, source, translation, orphan = [db.get(Line, line_id) for line_id in ids]
        speaker.speaker_raw = "UniqueSpeaker"
        source.source_raw = "UniqueSource 100% literal_under"
        translation.translation = "UniqueTranslation"
        orphan.source_raw = "UniqueOrphan"
        orphan.status = "orphaned"
        db.commit()

        cases = [
            ({"q": "uniquespeaker"}, {ids[0]}),
            ({"q": "uniquesource"}, {ids[1]}),
            ({"q": "uniquetranslation"}, {ids[2]}),
            ({"speaker": "UniqueSpeaker"}, {ids[0]}),
            ({"speaker": "uniquespeaker"}, set()),
            ({"q": "%"}, {ids[1]}),
            ({"q": "_"}, {ids[1]}),
            ({"q": f"#{ids[2]}"}, {ids[2]}),
            ({"q": "UniqueMissing"}, set()),
            ({"q": "UniqueOrphan"}, set()),
            ({"q": f"#{ids[3]}"}, set()),
            ({"q": "UniqueOrphan", "status": "orphaned"}, {ids[3]}),
            ({"q": f"#{ids[3]}", "status": "orphaned"}, {ids[3]}),
        ]
        for params, expected in cases:
            assert {line.id for line in scope_query(db, **params).all()} == expected
            assert {item["id"] for item in client.get(url, params=params).json()["items"]} == expected


def test_scope_can_include_orphans(client, project_slug, db_for):
    from app.api.line_scope import scope_query

    first = client.get(f"/api/projects/{project_slug}/lines").json()["items"][0]
    with db_for(project_slug) as db:
        db.get(Line, first["id"]).status = "orphaned"
        db.commit()
        assert scope_query(db, q=f"#{first['id']}").count() == 0
        assert [line.id for line in scope_query(db, q=f"#{first['id']}", include_orphans=True)] == [first["id"]]
