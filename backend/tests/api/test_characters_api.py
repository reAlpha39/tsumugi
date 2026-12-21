import pytest

from app.characters import clear_stale_speaker_names
from app.core.config import load_settings
from app.db.models import Character, GlossaryEntry, Line, Project, Proposal
from app.qc.rules import apply_qc
from tests.fixtures import SAMPLE_CONFIG
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.patching import collect_exports
from app.translation.style_scope import MIN_SPEAKER_LINES


def _url(slug, tail=""):
    return f"/api/projects/{slug}/characters{tail}"


def _rin(client, slug, **fields):
    r = client.post(_url(slug), json={"name_jp": "凛", **fields})
    assert r.status_code == 201, r.text
    return r.json()


def test_create_trims_dedupes_and_records_edited_fields(client, project_slug):
    r = client.post(_url(project_slug), json={"name_jp": " 凛 ", "aliases": ["リン", "リン", " ", "りん"], "name_en": "Rin"})

    assert r.status_code == 201
    body = r.json()
    assert body["name_jp"] == "凛"
    assert body["aliases"] == ["リン", "りん"]
    assert body["user_edited_fields"] == ["name_jp", "name_en", "aliases"]
    assert body.keys() == {
        "id", "name_jp", "name_en", "family_en", "given_en", "speaker_en", "aliases", "gender", "notes",
        "personality_prompt", "vndb_char_id", "user_edited_fields", "auto_named", "lines",
    }
    assert body["speaker_en"] == ""
    assert body["vndb_char_id"] is None and body["gender"] == "" and body["lines"] == 1  # the fixture has one リン line


def _mark_auto_named(db_for, slug, character_id):
    with db_for(slug) as db:
        db.get(Character, character_id).auto_named = True
        db.commit()


def test_auto_named_is_false_on_create_and_cleared_by_a_name_edit(client, project_slug, db_for):
    r = client.post(_url(project_slug), json={"name_jp": "凛", "auto_named": True})
    assert r.status_code == 201
    assert r.json()["auto_named"] is False  # the body cannot set it, and an extra field is not an error
    rin = r.json()
    url = _url(project_slug, f"/{rin['id']}")
    _mark_auto_named(db_for, project_slug, rin["id"])
    assert client.get(_url(project_slug)).json()[0]["auto_named"] is True

    r = client.patch(url, json={"auto_named": False, "notes": "Shy."})
    assert r.status_code == 200
    assert r.json()["auto_named"] is True  # a patch cannot set it either; notes is not a name


def test_a_patch_that_changes_no_name_field_leaves_auto_named(client, project_slug, db_for):
    rin = _rin(client, project_slug, family_en="Tohsaka", given_en="Rin", speaker_en="R")
    url = _url(project_slug, f"/{rin['id']}")
    _mark_auto_named(db_for, project_slug, rin["id"])

    for body in (
        {"gender": "female"},
        {"aliases": ["リン"]},
        {"personality_prompt": "Proud."},
        {"name_jp": "凛", "family_en": "Tohsaka", "given_en": "Rin", "speaker_en": "R", "name_en": "Tohsaka Rin"},
        {"given_en": " Rin "},  # trimmed to the stored value
    ):
        out = client.patch(url, json=body).json()
        assert out["auto_named"] is True, body


@pytest.mark.parametrize(
    "body",
    [
        {"given_en": "Sou"},
        {"family_en": "Kujou"},
        {"name_jp": "士郎"},
        {"speaker_en": "Rinrin"},
        {"name_en": "Rin Tohsaka"},  # the server rebuilds both parts from it
    ],
)
def test_a_name_edit_clears_auto_named(client, project_slug, db_for, body):
    rin = _rin(client, project_slug, family_en="Tohsaka", given_en="Rin", speaker_en="R")
    _mark_auto_named(db_for, project_slug, rin["id"])

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json=body).json()

    assert out["auto_named"] is False
    assert client.get(_url(project_slug)).json()[0]["auto_named"] is False  # stored, not only reported


def test_create_resolves_the_lines_and_the_list_counts_them(client, project_slug, db_for):
    rin = _rin(client, project_slug, aliases=["リン"])
    shiro = client.post(_url(project_slug), json={"name_jp": "士郎"}).json()

    listed = client.get(_url(project_slug)).json()

    assert [c["id"] for c in listed] == [rin["id"], shiro["id"]]
    assert [c["lines"] for c in listed] == [1, 0]
    with db_for(project_slug) as db:
        assert db.query(Line).filter(Line.character_id == rin["id"]).count() == 1


def test_a_key_held_by_another_character_is_409(client, project_slug):
    _rin(client, project_slug, aliases=["リン"])

    r = client.post(_url(project_slug), json={"name_jp": "士郎", "aliases": ["リン"]})

    assert r.status_code == 409
    assert r.json()["detail"] == '"リン" is already held by 凛'
    assert len(client.get(_url(project_slug)).json()) == 1


def test_a_patch_adding_a_held_key_is_409_and_changes_nothing(client, project_slug):
    _rin(client, project_slug, aliases=["リン"])
    shiro = client.post(_url(project_slug), json={"name_jp": "士郎"}).json()
    before = client.get(_url(project_slug)).json()

    r = client.patch(_url(project_slug, f"/{shiro['id']}"), json={"aliases": ["リン"], "notes": "x"})

    assert r.status_code == 409 and r.json()["detail"] == '"リン" is already held by 凛'
    assert client.get(_url(project_slug)).json() == before  # not even the notes


def test_a_new_name_jp_equal_to_another_characters_alias_is_409(client, project_slug):
    _rin(client, project_slug, aliases=["リン"])

    r = client.post(_url(project_slug), json={"name_jp": "リン"})

    assert r.status_code == 409 and "凛" in r.json()["detail"]


def test_a_character_may_keep_its_own_keys_on_patch(client, project_slug):
    rin = _rin(client, project_slug, aliases=["リン"])

    r = client.patch(_url(project_slug, f"/{rin['id']}"), json={"aliases": ["リン", "りん"]})

    assert r.status_code == 200 and r.json()["aliases"] == ["リン", "りん"]


@pytest.mark.parametrize("bad", ["Ri[n", "Rin]", "Ri\nn", "Ri\rn", "Ri【n", "Rin】Q", "Ri\u2028n", "Ri\u2029n", "Ri\x85n", "Ri\x0bn", "Ri\x0cn"])
def test_name_en_refuses_brackets_and_line_breaks(client, project_slug, bad):
    assert client.post(_url(project_slug), json={"name_jp": "凛", "name_en": bad}).status_code == 422
    rin = _rin(client, project_slug)
    r = client.patch(_url(project_slug, f"/{rin['id']}"), json={"name_en": bad})
    assert r.status_code == 422
    assert client.get(_url(project_slug)).json()[0]["name_en"] == ""


@pytest.mark.parametrize("ok", ["D'Arc", '"Rin"'])
def test_name_en_accepts_quotes(client, project_slug, ok):
    assert client.post(_url(project_slug), json={"name_jp": "凛", "name_en": ok}).json()["name_en"] == ok


def test_create_with_family_and_given_builds_the_full_name(client, project_slug):
    r = client.post(_url(project_slug), json={"name_jp": "玖星 創眞", "family_en": " Kujou ", "given_en": "Souma"})

    assert r.status_code == 201
    out = r.json()
    assert (out["family_en"], out["given_en"], out["name_en"]) == ("Kujou", "Souma", "Kujou Souma")
    assert out["user_edited_fields"] == ["name_jp", "family_en", "given_en"]  # name_en is derived, not listed


def test_create_with_name_en_only_derives_the_parts(client, project_slug):
    souma = client.post(_url(project_slug), json={"name_jp": "玖星 創眞", "name_en": "Kujou Souma"}).json()
    rin = client.post(_url(project_slug), json={"name_jp": "凛", "name_en": "Rin Tohsaka"}).json()

    assert (souma["family_en"], souma["given_en"], souma["name_en"]) == ("Kujou", "Souma", "Kujou Souma")
    assert (rin["family_en"], rin["given_en"], rin["name_en"]) == ("", "Rin Tohsaka", "Rin Tohsaka")
    assert souma["user_edited_fields"] == rin["user_edited_fields"] == ["name_jp", "name_en"]  # no part is listed


def test_parts_in_the_request_win_over_name_en(client, project_slug):
    out = client.post(
        _url(project_slug),
        json={"name_jp": "玖星 創眞", "name_en": "Wrong Name", "family_en": "Kujou", "given_en": "Souma"},
    ).json()

    assert (out["family_en"], out["given_en"], out["name_en"]) == ("Kujou", "Souma", "Kujou Souma")


def test_patch_given_en_rebuilds_the_full_name(client, project_slug):
    souma = _rin(client, project_slug, name_jp="玖星 創眞", name_en="Kujou Souma")
    assert souma["user_edited_fields"] == ["name_jp", "name_en"]
    url = _url(project_slug, f"/{souma['id']}")

    out = client.patch(url, json={"given_en": "Sou"}).json()

    assert (out["family_en"], out["given_en"], out["name_en"]) == ("Kujou", "Sou", "Kujou Sou")
    assert out["user_edited_fields"] == ["name_jp", "name_en", "given_en"]  # gains given_en only

    out = client.patch(url, json={"family_en": ""}).json()

    assert (out["family_en"], out["given_en"], out["name_en"]) == ("", "Sou", "Sou")
    assert out["user_edited_fields"] == ["name_jp", "name_en", "family_en", "given_en"]
    assert client.get(_url(project_slug)).json()[0]["name_en"] == "Sou"


def test_patch_name_en_equal_to_the_stored_one_changes_nothing(client, project_slug):
    rin = _rin(client, project_slug, family_en="Tohsaka", given_en="Rin")  # name_jp 凛 alone would derive differently
    assert rin["name_en"] == "Tohsaka Rin"

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"name_en": "Tohsaka Rin"}).json()

    assert (out["family_en"], out["given_en"], out["name_en"]) == ("Tohsaka", "Rin", "Tohsaka Rin")
    assert out["user_edited_fields"] == ["name_jp", "family_en", "given_en"]


def test_patch_name_en_alone_derives_new_parts(client, project_slug):
    souma = _rin(client, project_slug, name_jp="玖星 創眞", family_en="Kujou", given_en="Sou")
    url = _url(project_slug, f"/{souma['id']}")

    out = client.patch(url, json={"name_en": "Kujou Souma"}).json()

    assert (out["family_en"], out["given_en"], out["name_en"]) == ("Kujou", "Souma", "Kujou Souma")
    assert out["user_edited_fields"] == ["name_jp", "name_en", "family_en", "given_en"]  # in field order

    out = client.patch(url, json={"name_en": "Souma"}).json()  # one part: the whole name is the given name

    assert (out["family_en"], out["given_en"], out["name_en"]) == ("", "Souma", "Souma")


@pytest.mark.parametrize("spaced", ["Kujou  Souma", "Kujou\tSouma", "Kujou\u3000Souma"])
def test_a_name_en_alone_is_stored_as_the_two_parts_joined_by_one_space(client, project_slug, spaced):
    created = client.post(_url(project_slug), json={"name_jp": "玖星 創眞", "name_en": spaced}).json()

    assert (created["family_en"], created["given_en"], created["name_en"]) == ("Kujou", "Souma", "Kujou Souma")

    other = _rin(client, project_slug, name_jp="士郎 衛宮", name_en="Emiya Shirou")
    out = client.patch(_url(project_slug, f"/{other['id']}"), json={"name_en": spaced.replace("Kujou", "Emiya")}).json()

    assert (out["family_en"], out["given_en"], out["name_en"]) == ("Emiya", "Souma", "Emiya Souma")


@pytest.mark.parametrize("field", ["family_en", "given_en"])
@pytest.mark.parametrize("bad", ["[", "]", "【", "】", "\n", "\r", "\u2028", "\u2029", "\x85", "\x0b", "\x0c"])
def test_family_en_and_given_en_refuse_brackets_and_line_breaks(client, project_slug, field, bad):
    assert client.post(_url(project_slug), json={"name_jp": "凛", field: f"Ri{bad}n"}).status_code == 422
    rin = _rin(client, project_slug)
    r = client.patch(_url(project_slug, f"/{rin['id']}"), json={field: f"Ri{bad}n"})
    assert r.status_code == 422
    assert client.get(_url(project_slug)).json()[0][field] == ""


@pytest.mark.parametrize("field", ["family_en", "given_en"])
def test_family_en_and_given_en_accept_an_apostrophe(client, project_slug, field):
    created = client.post(_url(project_slug), json={"name_jp": "凛", field: "D'Arc"}).json()
    assert created[field] == "D'Arc" and created["name_en"] == "D'Arc"
    rin = _rin(client, project_slug, name_jp="士郎")
    assert client.patch(_url(project_slug, f"/{rin['id']}"), json={field: "D'Arc"}).json()[field] == "D'Arc"


def test_after_the_stale_speaker_name_is_cleared_a_new_given_name_drives_the_export(client, project_slug, db_for):
    souma = _rin(client, project_slug, aliases=["リン"], family_en="Kujou", given_en="Souma")
    with db_for(project_slug) as db:  # the old import filled speaker_en with the given name and did not list it
        character = db.get(Character, souma["id"])
        assert "speaker_en" not in character.user_edited_fields
        character.speaker_en = "Souma"
        line = next(line for line in db.query(Line) if line.speaker_raw == "リン")
        line.translation, line.status = "Wait.", "accepted"
        assert clear_stale_speaker_names(db) == 1
        db.commit()

    out = client.patch(_url(project_slug, f"/{souma['id']}"), json={"given_en": "Soma"}).json()

    assert (out["name_en"], out["speaker_en"]) == ("Kujou Soma", "")
    with db_for(project_slug) as db:
        (message,) = collect_exports(db, db.get_one(Project, project_slug), KirikiriAdapter(load_settings()))["scenario/first.ks"]
        assert message.speaker == "Soma"


def test_speaker_en_is_saved_trimmed_and_recorded(client, project_slug):
    r = client.post(_url(project_slug), json={"name_jp": "凛", "name_en": "Rin Tohsaka", "speaker_en": " Rin "})

    assert r.status_code == 201
    rin = r.json()
    assert rin["speaker_en"] == "Rin"
    assert rin["user_edited_fields"] == ["name_jp", "name_en", "speaker_en"]

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"speaker_en": " Rinny "}).json()
    assert out["speaker_en"] == "Rinny" and out["user_edited_fields"] == ["name_jp", "name_en", "speaker_en"]
    assert client.get(_url(project_slug)).json()[0]["speaker_en"] == "Rinny"


@pytest.mark.parametrize("same", ["", "  "])
def test_a_patch_leaving_speaker_en_as_it_is_records_nothing(client, project_slug, same):
    rin = _rin(client, project_slug, name_en="Rin Tohsaka")  # created without speaker_en, so it is not recorded
    assert rin["user_edited_fields"] == ["name_jp", "name_en"]

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"speaker_en": same}).json()

    assert out["speaker_en"] == "" and out["user_edited_fields"] == ["name_jp", "name_en"]


def test_a_patch_of_speaker_en_alone_records_it(client, project_slug):
    rin = _rin(client, project_slug, name_en="Rin Tohsaka")

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"speaker_en": "Rin"}).json()

    assert out["user_edited_fields"] == ["name_jp", "name_en", "speaker_en"]


@pytest.mark.parametrize("bad", ["[", "]", "【", "】", "\n", "\r", "\u2028", "\u2029", "\x85", "\x0b", "\x0c"])
def test_speaker_en_refuses_brackets_and_line_breaks(client, project_slug, bad):
    assert client.post(_url(project_slug), json={"name_jp": "凛", "speaker_en": f"Ri{bad}n"}).status_code == 422
    rin = _rin(client, project_slug)
    r = client.patch(_url(project_slug, f"/{rin['id']}"), json={"speaker_en": f"Ri{bad}n"})
    assert r.status_code == 422
    assert client.get(_url(project_slug)).json()[0]["speaker_en"] == ""


def test_speaker_en_accepts_an_apostrophe(client, project_slug):
    assert client.post(_url(project_slug), json={"name_jp": "凛", "speaker_en": "D'Arc"}).json()["speaker_en"] == "D'Arc"


@pytest.mark.parametrize("body", [{"name_jp": ""}, {"name_jp": "  　"}, {}, {"name_jp": None}])
def test_an_empty_name_jp_is_422(client, project_slug, body):
    assert client.post(_url(project_slug), json=body).status_code == 422


def test_patch_refuses_an_empty_or_null_name_jp(client, project_slug):
    rin = _rin(client, project_slug)
    for bad in ("", " ", None):
        assert client.patch(_url(project_slug, f"/{rin['id']}"), json={"name_jp": bad}).status_code == 422
    assert client.get(_url(project_slug)).json()[0]["name_jp"] == "凛"


def test_patch_records_only_changed_fields_and_re_resolves(client, project_slug, db_for):
    rin = _rin(client, project_slug)
    assert rin["lines"] == 0

    r = client.patch(_url(project_slug, f"/{rin['id']}"), json={"name_en": "", "aliases": ["リン"]})

    out = r.json()
    assert r.status_code == 200 and out["lines"] == 1
    assert out["user_edited_fields"] == ["name_jp", "aliases"]  # the unchanged name_en is not recorded
    with db_for(project_slug) as db:
        assert db.query(Line).filter(Line.character_id == rin["id"], Line.speaker_raw == "リン").count() == 1


def test_patch_never_drops_an_edited_field_and_keeps_the_order(client, project_slug):
    rin = _rin(client, project_slug, name_en="Rin")

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"gender": "F", "notes": "tsundere"}).json()
    assert out["user_edited_fields"] == ["name_jp", "name_en", "gender", "notes"]

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"name_en": "", "aliases": ["リン"]}).json()
    assert out["user_edited_fields"] == ["name_jp", "name_en", "aliases", "gender", "notes"]
    assert out["name_en"] == ""


def test_patch_trims_and_dedupes(client, project_slug):
    rin = _rin(client, project_slug)

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"aliases": [" リン ", "リン", ""], "notes": " hi "}).json()

    assert out["aliases"] == ["リン"] and out["notes"] == "hi"


def test_changing_an_alias_moves_the_lines(client, project_slug):
    rin = _rin(client, project_slug, aliases=["リン"])
    assert client.get(_url(project_slug)).json()[0]["lines"] == 1

    out = client.patch(_url(project_slug, f"/{rin['id']}"), json={"aliases": ["セイバー"]}).json()

    assert out["lines"] == 1
    assert [s["speaker"] for s in client.get(f"/api/projects/{project_slug}/speakers").json()] == ["リン"]


def test_delete_clears_the_lines(client, project_slug, db_for):
    rin = _rin(client, project_slug, aliases=["リン"])

    r = client.delete(_url(project_slug, f"/{rin['id']}"))

    assert r.status_code == 204 and r.content == b""
    assert client.get(_url(project_slug)).json() == []
    with db_for(project_slug) as db:
        assert db.query(Line).filter(Line.character_id.is_not(None)).count() == 0


def test_speakers_lists_unheld_tags_with_counts(client, project_slug):
    speakers = client.get(f"/api/projects/{project_slug}/speakers").json()
    assert {"speaker": "リン", "lines": 1} in speakers and {"speaker": "セイバー", "lines": 1} in speakers

    _rin(client, project_slug, aliases=["リン"])

    after = client.get(f"/api/projects/{project_slug}/speakers").json()
    assert {"speaker": "リン", "lines": 1} not in after
    assert {"speaker": "セイバー", "lines": 1} in after


def test_speakers_skip_orphaned_lines(client, project_slug, db_for):
    url = f"/api/projects/{project_slug}/speakers"
    with db_for(project_slug) as db:
        saber, rin = (db.query(Line).filter(Line.speaker_raw == t).one() for t in ("セイバー", "リン"))
        saber.status = "orphaned"
        db.add(Line(file_id=rin.file_id, ordinal=9999, line_type=rin.line_type, speaker_raw="リン", source_raw="s", source_hash="orph", status="orphaned"))
        db.commit()
    speakers = client.get(url).json()
    assert {"speaker": "セイバー", "lines": 1} not in speakers and not any(s["speaker"] == "セイバー" for s in speakers)
    assert {"speaker": "リン", "lines": 1} in speakers


def test_a_speaker_tag_with_a_trailing_ideographic_space_can_be_given_a_character(client, project_slug, db_for):
    with db_for(project_slug) as db:
        db.query(Line).filter(Line.speaker_raw == "セイバー").one().speaker_raw = "セイバー\u3000"  # 【セイバー　】
        db.commit()
    speakers_url = f"/api/projects/{project_slug}/speakers"
    assert {"speaker": "セイバー", "lines": 1} in client.get(speakers_url).json()  # listed trimmed

    saber = client.post(_url(project_slug), json={"name_jp": "セイバー"}).json()

    assert saber["lines"] == 1
    assert {"speaker": "セイバー", "lines": 1} not in client.get(speakers_url).json()


def test_unknown_id_is_404(client, project_slug):
    assert client.patch(_url(project_slug, "/999"), json={"notes": "x"}).status_code == 404
    assert client.delete(_url(project_slug, "/999")).status_code == 404
    assert client.get("/api/projects/nope/characters").status_code == 404


def test_any_session_can_edit(lan_client, project_slug):
    r = lan_client.post(_url(project_slug), json={"name_jp": "凛"})
    assert r.status_code == 201
    assert lan_client.patch(_url(project_slug, f"/{r.json()['id']}"), json={"notes": "n"}).status_code == 200
    glossary = lan_client.post(f"/api/projects/{project_slug}/glossary", json={"source_term": "聖杯", "target_term": "Grail"})
    assert glossary.status_code == 201
    assert lan_client.delete(f"/api/projects/{project_slug}/glossary/{glossary.json()['id']}").status_code == 204


def test_the_routes_need_a_session(app, project_slug):
    from fastapi.testclient import TestClient

    anonymous = TestClient(app, base_url="http://127.0.0.1:8765", headers={"Origin": "http://127.0.0.1:8765"})
    assert anonymous.get(_url(project_slug)).status_code == 401
    assert anonymous.get(f"/api/projects/{project_slug}/glossary").status_code == 401


@pytest.mark.parametrize("how", ["create", "alias"])
def test_a_character_taking_a_tag_settles_its_open_new_speaker_proposal(client, project_slug, db_for, how):
    with db_for(project_slug) as db:
        first = db.query(Line).order_by(Line.id).first()
        db.add_all(  # a walk-on holder's proposal would be declined, not re-keyed
            Line(file_id=first.file_id, ordinal=1000 + i, line_type="dialogue", speaker_raw="リン", source_raw=f"話{i}",
                 source_hash=f"rin{i}")
            for i in range(MIN_SPEAKER_LINES)
        )
        db.add(Proposal(
        kind="character",
        key="リン",
        status="flagged",
        note="Calm. (Flagged by the name check: name reading conflicts with 女の子 = Girl)",
        payload={"is_new": True, "name": "Guess", "style": "Calm.", "held": {"name_en": "", "gender": "", "notes": ""},
                 "line_count": 1, "sample_line_ids": [1]},
    ))
        db.commit()

    if how == "create":
        assert client.post(_url(project_slug), json={"name_jp": "リン"}).status_code == 201
        holder = "リン"
    else:
        rin = _rin(client, project_slug)
        assert client.patch(_url(project_slug, f"/{rin['id']}"), json={"aliases": ["リン"]}).status_code == 200
        holder = "凛"

    with db_for(project_slug) as db:
        prop = db.query(Proposal).one()
        assert (prop.key, prop.status, prop.payload["is_new"]) == (holder, "pending", False)


def test_a_characters_line_count_leaves_out_orphaned_lines(client, project_slug, db_for):
    mio = client.post(_url(project_slug), json={"name_jp": "澪"}).json()
    with db_for(project_slug) as db:
        first, second = db.query(Line).order_by(Line.id).limit(2).all()
        first.character_id = second.character_id = mio["id"]
        second.status = "orphaned"
        db.commit()
    listed = {c["id"]: c["lines"] for c in client.get(_url(project_slug)).json()}
    assert listed[mio["id"]] == 1


def test_deleting_a_character_keeps_its_rows_unlinked(client, project_slug):
    ichito = _rin(client, project_slug, name_jp="一登", given_en="Ichito")
    entry = client.post(f"/api/projects/{project_slug}/glossary", json={
        "source_term": "いっくん", "target_term": "Ikkun", "category": "person", "character_id": ichito["id"]}).json()
    assert client.delete(_url(project_slug, f"/{ichito['id']}")).status_code == 204
    row = client.get(f"/api/projects/{project_slug}/glossary").json()[0]
    assert row["id"] == entry["id"] and row["category"] == "person"
    assert row["character_id"] is None and row["owner_ids"] == []


def _glossary(client, slug, term, english, category="person"):
    r = client.post(f"/api/projects/{slug}/glossary", json={"source_term": term, "target_term": english, "category": category})
    assert r.status_code == 201, r.text
    return r.json()


def _rows(client, slug):
    return {e["source_term"]: e for e in client.get(f"/api/projects/{slug}/glossary").json()}


def test_patch_with_update_rows_writes_rows_and_rechecks(client, project_slug, db_for):
    ichito = _rin(client, project_slug, name_jp="一登", given_en="Ichito")
    kun = _glossary(client, project_slug, "一登くん", "Ichito-kun")
    with db_for(project_slug) as db:
        line = db.query(Line).first()
        line.source_raw, line.translation, line.status, line.qc_status = "一登くん、おはよう", "Morning, Ichito-kun.", "accepted", "clean"
        db.commit()
        lid = line.id
    r = client.patch(_url(project_slug, f"/{ichito['id']}"), json={"given_en": "Kazuto", "update_rows": [kun["id"]]})
    assert r.status_code == 200, r.text
    assert _rows(client, project_slug)["一登くん"]["target_term"] == "Kazuto-kun"
    with db_for(project_slug) as db:
        assert db.get(Line, lid).status != "accepted"  # the new English no longer matches the line
    assert "update_rows" not in r.json()


def test_patch_without_update_rows_leaves_rows_and_marks_mismatch(client, project_slug):
    ichito = _rin(client, project_slug, name_jp="一登", given_en="Ichito")
    _glossary(client, project_slug, "一登", "Ichito")
    assert client.patch(_url(project_slug, f"/{ichito['id']}"), json={"given_en": "Kazuto"}).status_code == 200
    row = _rows(client, project_slug)["一登"]
    assert row["target_term"] == "Ichito" and row["mismatch"] is True


def test_rename_preview_route_matches_function(client, project_slug):
    ichito = _rin(client, project_slug, name_jp="常坂 一登", family_en="Tokisaka", given_en="Ichito")
    row = _glossary(client, project_slug, "一登", "Ichito")
    r = client.post(_url(project_slug, f"/{ichito['id']}/rename-preview"), json={"family_en": "Tokisaka", "given_en": "Kazuto"})
    assert r.status_code == 200
    assert r.json() == [{"entry_id": row["id"], "source_term": "一登", "old": "Ichito", "new": "Kazuto", "owners": 1, "ticked": True}]
    assert client.get(_url(project_slug)).json()[0]["given_en"] == "Ichito"  # a preview writes nothing
    assert client.post(_url(project_slug, "/9999/rename-preview"), json={"family_en": "", "given_en": ""}).status_code == 404


def test_deleting_the_holder_sends_a_cleared_line_back(client, project_slug, db_for):
    from tests.fixtures import held_you_project

    with db_for(project_slug) as db:
        _, you_line, _ = held_you_project(db)
        hero_id = db.query(Character).filter(Character.name_jp == "主人公（名）").one().id
        line_id = you_line.id
        db.commit()

    assert client.delete(_url(project_slug, f"/{hero_id}")).status_code == 204

    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == "drafted"
        assert [i["rule"] for i in line.qc_issues] == ["GLOSSARY_CONSISTENCY"]


def test_removing_the_alias_that_names_a_held_term_sends_its_line_back(client, project_slug, db_for):
    from tests.fixtures import held_you_project

    with db_for(project_slug) as db:  # the hero holds おにいさん by an alias, with no link
        _, you_line, _ = held_you_project(db, linked=False, hero_aliases=["おにいさん"])
        hero_id = db.query(Character).filter(Character.name_jp == "主人公（名）").one().id
        line_id = you_line.id
        assert you_line.status == "accepted" and you_line.qc_status == "clean"
        db.commit()

    assert client.patch(_url(project_slug, f"/{hero_id}"), json={"aliases": []}).status_code == 200

    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == "drafted"
        assert [i["rule"] for i in line.qc_issues] == ["GLOSSARY_CONSISTENCY"]


def test_deleting_a_character_that_holds_a_term_by_name_sends_its_line_back(client, project_slug, db_for):
    from tests.fixtures import held_you_project

    with db_for(project_slug) as db:  # held by an alias, with no link: nothing to unlink
        _, you_line, _ = held_you_project(db, linked=False, hero_aliases=["おにいさん"])
        hero_id = db.query(Character).filter(Character.name_jp == "主人公（名）").one().id
        line_id = you_line.id
        assert you_line.status == "accepted" and you_line.qc_status == "clean"
        db.commit()

    assert client.delete(_url(project_slug, f"/{hero_id}")).status_code == 204

    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == "drafted"
        assert [i["rule"] for i in line.qc_issues] == ["GLOSSARY_CONSISTENCY"]


def test_adding_a_character_that_makes_a_nickname_shared_sends_its_line_back(client, project_slug, db_for):
    with db_for(project_slug) as db:  # 月ねえ is 久保寺 月子's by nickname, with no link
        hero_line, you_line = db.query(Line).order_by(Line.ordinal).limit(2).all()
        tuki = Character(name_jp="久保寺 月子", name_en="", aliases=["月子"])
        nana = Character(name_jp="深山 ナナ", name_en="", aliases=["ナナ"])
        db.add_all([tuki, nana])
        db.add(GlossaryEntry(source_term="月ねえ", target_term="Tsuki-nee", category="person"))
        db.flush()
        hero_line.speaker_raw, hero_line.character_id = "月子", tuki.id
        you_line.speaker_raw, you_line.character_id = "ナナ", nana.id
        you_line.source_raw, you_line.line_type = "「月ねえの部屋で」", "dialogue"
        you_line.translation, you_line.status = '"In your room."', "accepted"
        db.flush()
        apply_qc(you_line, SAMPLE_CONFIG)
        assert you_line.status == "accepted" and you_line.qc_issues == []
        line_id = you_line.id
        db.commit()

    assert client.post(_url(project_slug), json={"name_jp": "久保寺 月美"}).status_code == 201  # the nickname is shared now

    with db_for(project_slug) as db:
        line = db.get(Line, line_id)
        assert line.status == "drafted"
        assert [i["rule"] for i in line.qc_issues] == ["GLOSSARY_CONSISTENCY"]
