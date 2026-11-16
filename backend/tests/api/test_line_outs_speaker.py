from app.db.models import Character, GlossaryEntry, Line, Revision


def _items(client, slug, file_id=None):
    return client.get(f"/api/projects/{slug}/lines", params={"file_id": file_id} if file_id else {}).json()["items"]


def test_speaker_en_uses_the_exports_rule(client, project_slug, db_for):
    item = _items(client, project_slug)[0]
    with db_for(project_slug) as db:
        db.add(Character(name_jp="セイバー", speaker_en="Saber"))
        db.get(Line, item["id"]).speaker_raw = " セイバー "
        db.commit()
    assert _items(client, project_slug, item["file_id"])[0]["speaker_en"] == "Saber"


def test_a_glossary_entry_wins_over_the_character_as_in_the_export(client, project_slug, db_for):
    item = _items(client, project_slug)[0]
    with db_for(project_slug) as db:
        db.add(Character(name_jp="セイバー", speaker_en="Saber"))
        db.add(GlossaryEntry(source_term="セイバー", target_term="Knight"))
        db.get(Line, item["id"]).speaker_raw = "セイバー"
        db.commit()
    assert _items(client, project_slug, item["file_id"])[0]["speaker_en"] == "Knight"


def test_a_speaker_without_english_has_no_speaker_en(client, project_slug, db_for):
    items = _items(client, project_slug)
    with db_for(project_slug) as db:
        db.add(Character(name_jp="名無し"))
        db.get(Line, items[0]["id"]).speaker_raw = "名無し"
        db.get(Line, items[1]["id"]).speaker_raw = None
        db.commit()
    result = _items(client, project_slug, items[0]["file_id"])
    assert result[0]["speaker_en"] is None
    assert result[1]["speaker_en"] is None


def test_last_stage_is_the_latest_revisions_stage(client, project_slug, db_for):
    item = _items(client, project_slug)[0]
    with db_for(project_slug) as db:
        db.add_all([Revision(line_id=item["id"], stage="review", author="t", text="x"),
                    Revision(line_id=item["id"], stage="fluency", author="t", text="y")])
        db.commit()
    assert _items(client, project_slug, item["file_id"])[0]["last_stage"] == "fluency"


def test_a_line_without_revisions_has_no_last_stage(client, project_slug):
    item = _items(client, project_slug)[0]
    assert _items(client, project_slug, item["file_id"])[0]["last_stage"] is None
