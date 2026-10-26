import pytest
from sqlalchemy.orm import Session

from app.characters import mark_edited
from app.db.models import Character, Project, Proposal
from app.proposals import (
    STYLE_GUIDE_KEY,
    ProposalConflict,
    ProposalInvalid,
    accept,
    accept_all,
    reject,
    restore,
)
from app.vndb_import import VndbCharacter, import_characters
from tests.prepare_helpers import (
    add_character,
    add_speaker_lines,
    glossary_proposal,
)


def character_proposal(
    db: Session,
    key: str,
    *,
    is_new: bool = False,
    name: str = "",
    style: str = "Brisk and teasing.",
) -> Proposal:
    payload = {
        "name": name,
        "is_new": is_new,
        "style": style,
        "held": {
            "name_en": "",
            "gender": "",
            "notes": "",
        },
        "line_count": 1,
        "sample_line_ids": [],
    }
    p = Proposal(
        kind="character",
        key=key,
        payload=payload,
        status="pending",
        note="Agent note",
    )
    db.add(p)
    db.flush()
    return p


def style_proposal(db: Session, text: str = "Guide B", based_on: str = "Guide A") -> Proposal:
    payload = {
        "text": text,
        "based_on": based_on,
        "sample_line_ids": [],
    }
    p = Proposal(
        kind="style_guide",
        key=STYLE_GUIDE_KEY,
        payload=payload,
        status="pending",
        note="Agent note",
    )
    db.add(p)
    db.flush()
    return p


def test_accept_writes_the_style_to_an_existing_character_and_marks_it_edited(db):
    c = add_character(db, "愛乃亜", name_en="Menoa", user_edited_fields=["gender"])
    p = character_proposal(db, "愛乃亜")
    accept(db, p, {"style": " Brisk, teasing. "})
    assert (c.personality_prompt, c.name_en, c.user_edited_fields) == (
        "Brisk, teasing.",
        "Menoa",
        ["gender", "personality_prompt"],
    )
    assert (p.status, p.payload["style"]) == ("accepted", "Brisk, teasing.")


def test_accept_creates_the_character_for_a_label_and_links_its_lines(db):
    lines = add_speaker_lines(db, "少女", 3)
    p = character_proposal(db, "少女", is_new=True, name="Girl")
    accept(db, p, {"name": " The Girl ", "style": "Shy."})
    db.expire_all()  # resolve_speakers updates the lines in bulk
    c = db.query(Character).one()
    assert (c.name_jp, c.name_en, c.given_en, c.family_en, c.personality_prompt, c.auto_named) == (
        "少女",
        "The Girl",
        "The Girl",
        "",
        "Shy.",
        False,
    )
    assert c.user_edited_fields == ["name_en", "family_en", "given_en", "personality_prompt"]
    assert {line.character_id for line in lines} == {c.id} and p.payload["name"] == "The Girl"


def test_an_accepted_name_survives_a_vndb_import(db):
    add_speaker_lines(db, "少女", 3)
    accept(db, character_proposal(db, "少女", is_new=True, name="Girl"))
    import_characters(db, [VndbCharacter(id="c1", name="Shoujo", original="少女", aliases=(), description="", gender="")])
    assert db.query(Character).one().name_en == "Girl"


def test_character_accept_refuses_when_the_data_changed_and_writes_nothing(db):
    styled = add_character(db, "蒼")
    p1 = character_proposal(db, "蒼")
    styled.personality_prompt = "Gruff."
    with pytest.raises(ProposalConflict, match='"蒼" already has a speaking style'):
        accept(db, p1)
    p2 = character_proposal(db, "杉並")  # no such character
    with pytest.raises(ProposalConflict, match='"杉並" is no longer a character'):
        accept(db, p2)
    p3 = character_proposal(db, "少女", is_new=True, name="Girl")
    add_character(db, "少女")
    with pytest.raises(ProposalConflict, match="already held by 少女"):
        accept(db, p3)
    assert [p.status for p in (p1, p2, p3)] == ["pending"] * 3 and styled.personality_prompt == "Gruff."


def test_a_character_taken_between_the_check_and_the_write_is_refused_without_a_made_up_owner(db, monkeypatch):
    p = character_proposal(db, "少女", is_new=True, name="Girl")
    add_character(db, "少女")
    monkeypatch.setattr("app.proposals.check_keys", lambda db, keys: None)  # the other write landed after the check
    with pytest.raises(ProposalConflict, match='"少女" is already held by another character'):
        accept(db, p)
    assert p.status == "pending"


def test_character_accept_refuses_unusable_edits(db):
    add_character(db, "蒼")
    p = character_proposal(db, "蒼")
    with pytest.raises(ProposalInvalid, match="speaking style must not be empty"):
        accept(db, p, {"style": "  "})
    q = character_proposal(db, "少女", is_new=True, name="Girl")
    for bad in ("  ", "[Girl]", "Gi\nrl"):
        with pytest.raises(ProposalInvalid):
            accept(db, q, {"name": bad})
    assert (p.status, q.status, db.query(Character).count()) == ("pending", "pending", 1)


def test_style_guide_accept_writes_the_owners_text_while_the_guide_is_unchanged(db):
    project = db.query(Project).one()
    project.style_guide = "Guide A"
    p = style_proposal(db, text="Guide B", based_on="Guide A")
    accept(db, p, {"text": "Guide B2\nSecond line."})
    assert (project.style_guide, p.status, p.payload["text"]) == (
        "Guide B2\nSecond line.",
        "accepted",
        "Guide B2\nSecond line.",
    )


def test_style_guide_accept_refuses_a_changed_guide_and_an_empty_text(db):
    project = db.query(Project).one()
    project.style_guide = "Guide A edited"
    p = style_proposal(db, based_on="Guide A")
    with pytest.raises(ProposalConflict, match="the style guide changed since this was proposed"):
        accept(db, p)
    project.style_guide = "Guide A"
    with pytest.raises(ProposalInvalid, match="style guide text must not be empty"):
        accept(db, p, {"text": " "})
    assert p.status == "pending" and project.style_guide == "Guide A"


def test_accept_all_takes_glossary_and_characters_and_leaves_the_style_guide(db):
    glossary_proposal(db, "甲")
    add_character(db, "愛乃亜")
    character_proposal(db, "愛乃亜")
    style_proposal(db)
    assert accept_all(db) == (2, 0)
    assert {p.kind: p.status for p in db.query(Proposal)} == {
        "glossary": "accepted",
        "character": "accepted",
        "style_guide": "pending",
    }


def test_accept_all_counts_a_refused_character_as_skipped(db):
    add_character(db, "蒼", personality_prompt="Gruff.")
    character_proposal(db, "蒼")
    glossary_proposal(db, "甲")
    assert accept_all(db) == (1, 1)


def test_reject_and_restore_work_for_every_kind(db):
    for p in (character_proposal(db, "蒼"), style_proposal(db)):
        reject(db, p)
        assert p.status == "rejected"
        restore(db, p)
        assert p.status == "pending"


def test_mark_edited_appends_fields_in_order_and_leaves_unknown_fields_last():
    c = Character(name_jp="test", user_edited_fields=["gender"])
    mark_edited(c, ["custom_field", "name_en", "personality_prompt"])
    assert c.user_edited_fields == ["name_en", "gender", "personality_prompt", "custom_field"]
