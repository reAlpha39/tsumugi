from app.db.models import Character
from app.translation.candidates import Candidate
from app.translation.prepare import _glossary_proposal, parse_glossary_reply
from app.translation.runners import Reply

NAME = "桜来 瑞花"


def proposal_for(key, note="Recurring.", **english):
    """The Scan's proposal for `key` when the model answered "Mizuka", beside a character named NAME."""
    character = Character(name_jp=NAME, aliases=["瑞花"], **english)
    parsed = parse_glossary_reply(Reply("Mizuka", note, {"category": "name", "kind": "flexible"}))
    return _glossary_proposal(1, Candidate(key, ("kanji",), (1,)), parsed, [], {}, [character])


FULL = {"family_en": "Sakuragi", "given_en": "Mizuha", "name_en": "Sakuragi Mizuha"}


def test_a_character_key_takes_the_character_english():
    p = proposal_for("瑞花", **FULL)
    assert p.payload["english"] == "Mizuha"
    assert p.payload["kind"] == "fixed"
    assert p.note == f"Recurring. (English from character {NAME})"


def test_the_family_part_takes_the_family_english():
    assert proposal_for("桜来", **FULL).payload["english"] == "Sakuragi"


def test_an_empty_note_becomes_just_the_source_of_the_english():
    assert proposal_for("瑞花", note="", **FULL).note == f"English from character {NAME}"


def test_a_character_without_english_keeps_the_model_english():
    p = proposal_for("瑞花")
    assert p.payload["english"] == "Mizuka"
    assert p.note == "Recurring."


def test_a_term_that_is_no_character_key_keeps_the_model_english():
    assert proposal_for("別人", **FULL).payload["english"] == "Mizuka"
