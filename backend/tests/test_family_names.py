import pytest

from app.characters import resolve_speakers
from app.db.models import GlossaryEntry, Proposal
from app.proposals import (
    ProposalConflict,
    ProposalInvalid,
    accept,
    accept_all,
    reject,
    reject_remaining,
    restore,
    rollback,
)
from app.translation.family_detect import FAMILY_KIND
from tests.prepare_helpers import add_character, add_lines
from tests.test_proposals_setup import character_proposal


def _setup(db, **fields):
    c = add_character(db, "一登", given_en="Ichito", name_en="Ichito", **fields)
    p = Proposal(
        kind=FAMILY_KIND,
        key="常坂一登",
        status="pending",
        payload={"character_id": c.id, "name_jp": "一登", "family_jp": "常坂", "family_en": "Tokisaka",
                 "line_count": 5, "sample_line_ids": []},
    )
    db.add(p)
    db.flush()
    return c, p


def _row(db, term, category="other"):
    entry = GlossaryEntry(source_term=term, target_term="Tokisaka Ichito", category=category)
    db.add(entry)
    db.flush()
    return entry


def test_accept_renames_keeps_alias_and_sets_family(db):
    c, p = _setup(db)
    accept(db, p)
    assert c.name_jp == "常坂 一登" and "一登" in c.aliases
    assert c.family_en == "Tokisaka" and c.name_en == "Tokisaka Ichito"
    assert not c.user_edited_fields
    assert p.status == "accepted" and p.payload["family_en"] == "Tokisaka" and p.payload["name_jp"] == "常坂 一登"


def test_accept_moves_full_name_rows(db):
    c, p = _setup(db)
    full, honorific, family = _row(db, "常坂一登"), _row(db, "常坂一登君"), _row(db, "常坂")
    accept(db, p)
    assert (full.category, full.character_id) == ("person", c.id)
    assert (honorific.category, honorific.character_id) == ("person", c.id)
    assert (family.category, family.character_id) == ("other", None)
    assert p.payload["entry_ids"] == [full.id, honorific.id]
    assert full.target_term == "Tokisaka Ichito"


def test_lines_with_old_tag_still_resolve(db):
    c, p = _setup(db)
    (line,) = add_lines(db, [("f.ks", "x", None)])
    line.speaker_raw = "一登"
    resolve_speakers(db)
    db.refresh(line)
    assert line.character_id == c.id
    accept(db, p)
    db.refresh(line)
    assert line.character_id == c.id


def test_accept_rekeys_open_style_proposal(db):
    c, p = _setup(db)
    style = character_proposal(db, "一登")
    accept(db, p)
    assert style.key == "常坂 一登"
    accept(db, style)
    assert c.personality_prompt == "Brisk and teasing."


def test_given_name_edit_does_not_block(db):
    c, p = _setup(db, user_edited_fields=["given_en"])
    c.given_en = "Kazuto"
    accept(db, p)
    assert c.name_en == "Tokisaka Kazuto" and c.user_edited_fields == ["given_en"]


def test_character_gone(db):
    c, p = _setup(db)
    db.delete(c)
    db.flush()
    with pytest.raises(ProposalConflict, match='"一登" is no longer a character'):
        accept(db, p)
    assert p.status == "pending"


def test_name_changed(db):
    c, p = _setup(db)
    c.name_jp = "登"
    row = _row(db, "常坂一登")
    with pytest.raises(ProposalConflict, match='"一登" changed since the proposal'):
        accept(db, p)
    assert (c.name_jp, c.family_en, p.status, row.category) == ("登", "", "pending", "other")


def test_family_already_set(db):
    c, p = _setup(db, family_en="Other")
    row = _row(db, "常坂一登")
    with pytest.raises(ProposalConflict, match='"一登" already has a family name'):
        accept(db, p)
    assert (c.name_jp, c.family_en, p.status, row.category) == ("一登", "Other", "pending", "other")


def test_family_edited_by_owner(db):
    c, p = _setup(db, user_edited_fields=["family_en"])
    with pytest.raises(ProposalConflict, match='"一登" changed since the proposal'):
        accept(db, p)
    assert c.name_jp == "一登" and c.family_en == ""


def test_name_edited_by_owner(db):
    c, p = _setup(db, user_edited_fields=["name_jp"])
    with pytest.raises(ProposalConflict):
        accept(db, p)
    assert c.name_jp == "一登"


def test_new_name_held_by_another_character(db):
    c, p = _setup(db)
    add_character(db, "常坂 一登")
    with pytest.raises(ProposalConflict, match="already held"):
        accept(db, p)
    assert c.name_jp == "一登" and p.status == "pending"


def test_edit_overrides_family_en(db):
    c, p = _setup(db)
    accept(db, p, {"family_en": "  Tokizaka "})
    assert c.family_en == "Tokizaka" and c.name_en == "Tokizaka Ichito" and p.payload["family_en"] == "Tokizaka"


def test_empty_family_edit_is_invalid(db):
    c, p = _setup(db)
    with pytest.raises(ProposalInvalid, match="family name must not be empty"):
        accept(db, p, {"family_en": " "})
    assert c.name_jp == "一登" and p.status == "pending"


def test_reject_then_restore(db):
    c, p = _setup(db)
    reject(db, p)
    assert p.status == "rejected" and p.decided_at is not None
    restore(db, p)
    assert p.status == "pending"
    accept(db, p)
    assert c.name_jp == "常坂 一登"


def test_rollback_refused(db):
    c, p = _setup(db)
    accept(db, p)
    with pytest.raises(ProposalConflict, match="a family name is undone on the character"):
        rollback(db, p)
    assert p.status == "accepted"


def test_accept_all_leaves_family_names_pending(db):
    c, p = _setup(db)
    accept_all(db)
    accept_all(db, ("glossary", "character"))
    assert p.status == "pending" and c.name_jp == "一登"


def test_reject_remaining_rejects_them(db):
    c, p = _setup(db)
    reject_remaining(db)
    assert p.status == "rejected"
