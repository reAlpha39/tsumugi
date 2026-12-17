from app.characters import resolve_speakers
from app.db.models import Character, Line, Project
from app.importer import ORPHANED
from app.translation.candidates import Sample
from app.translation.prepare_characters import (
    CHARACTER_BATCH,
    CHARACTERS_PREFIX,
    CharacterReply,
    SpeakerCandidate,
    character_request,
    find_speaker_candidates,
    parse_character_reply,
    SPEAKER_SAMPLES,
)
import pytest

from app.translation.runners import Reply
from app.translation.speakers import NAME_CUT
from tests.prepare_helpers import add_character, add_speaker_lines


def candidates(db, skip=(), **kw):
    db.expire_all()
    return find_speaker_candidates(db.query(Line).all(), db.query(Character).all(), set(skip), **kw)


def test_a_character_with_no_style_and_twenty_lines_is_a_candidate(db):
    add_character(db, "愛乃亜", name_en="Menoa", gender="female", notes="Club leader.")
    add_character(db, "蒼"); add_character(db, "杉並", personality_prompt="Gruff.")
    for tag, n in (("愛乃亜", 20), ("蒼", 19), ("杉並", 25)): add_speaker_lines(db, tag, n)
    resolve_speakers(db)
    [c] = candidates(db)
    assert (c.term, c.is_new, c.count, c.name_en, c.gender, c.notes) == ("愛乃亜", False, 20, "Menoa", "female", "Club leader.")


def test_a_tag_with_no_character_needs_twenty_lines(db):
    add_speaker_lines(db, "少女", 19); add_speaker_lines(db, "少年", 20); resolve_speakers(db)
    assert [c.term for c in candidates(db)] == ["少年"]


def test_group_and_mask_tags_are_not_candidates(db):
    add_character(db, "ちゃみ"); add_character(db, "リンダ")
    for tag in ("ちゃみ・リンダ", "？？？"): add_speaker_lines(db, tag, 30)
    resolve_speakers(db)
    assert candidates(db) == []


def test_narration_choice_and_orphaned_lines_are_not_speaker_lines(db):
    lines = add_speaker_lines(db, "少女", 23)
    lines[0].speaker_raw = None; lines[1].line_type = "choice"; lines[2].status = ORPHANED
    resolve_speakers(db)
    [c] = candidates(db)
    assert c.count == 20


def test_a_tag_is_trimmed_before_it_is_matched(db):
    add_speaker_lines(db, "少女", 10); add_speaker_lines(db, "　少女 ", 10); resolve_speakers(db)
    [c] = candidates(db)
    assert (c.term, c.count) == ("少女", 20)


def test_skipped_keys_are_left_out_and_the_rest_ordered_by_lines_then_key_and_capped(db):
    for tag, n in (("乙", 20), ("甲", 24), ("丙", 20), ("丁", 22)): add_speaker_lines(db, tag, n)
    resolve_speakers(db)
    assert [c.term for c in candidates(db, skip={"丁"})] == ["甲", "丙", "乙"]
    assert [c.term for c in candidates(db, skip={"丁"}, cap=2)] == ["甲", "丙"]


def test_request_carries_style_guide_held_facts_new_label_and_numbered_samples():
    project = Project(id="p", title="t", game_path="g", style_guide="Keep honorifics.", source_lang="ja", target_lang="en")
    batch = [SpeakerCandidate("愛乃亜", ("speaker",), (1, 2), character_id=7, name_en="Menoa", gender="female", notes="Club leader."),
             SpeakerCandidate("少女", ("speaker",), (3,))]
    samples = {"愛乃亜": [Sample(1, "行くわよ", "Let's go")], "少女": [Sample(3, "こんにちは", None)]}
    req = character_request(project, batch, samples)
    assert req.system.startswith(CHARACTERS_PREFIX) and req.line_ids == (1, 2)
    for part in ("Keep honorifics.", "1. 愛乃亜 (in 2 lines)", "Holds: English name Menoa; gender female; notes Club leader.",
                 "行くわよ | Let's go", "2. 少女 (in 1 line)", "No character yet: also give its English name"):
        assert part in req.user
    assert "こんにちは |" not in req.user


def test_the_holds_line_adds_no_period_of_its_own():
    project = Project(id="p", title="t", game_path="g", source_lang="ja", target_lang="en")
    held = SpeakerCandidate("愛乃亜", ("speaker",), (1,), character_id=7, name_en="Menoa", notes="Club leader.")
    req = character_request(project, [held], {"愛乃亜": [Sample(1, "行くわよ", None)]})
    assert "   Holds: English name Menoa; notes Club leader.\n" in req.user and "leader.." not in req.user
    bare = SpeakerCandidate("蒼", ("speaker",), (2,), character_id=8)
    assert "   Holds: English name none yet\n" in character_request(project, [bare], {"蒼": [Sample(2, "うん", None)]}).user


def test_a_full_batch_fits_the_agy_limit():
    project = Project(id="p", title="t", game_path="g", style_guide="あ" * 8000)
    batch = [SpeakerCandidate(f"人{i}", ("speaker",), (i,), character_id=i, name_en="N", notes="x" * 400) for i in range(CHARACTER_BATCH)]
    samples = {c.term: [Sample(1, "あ" * 70, "x" * 70)] * SPEAKER_SAMPLES for c in batch}
    assert character_request(project, batch, samples).prompt_chars < 30_000


def test_parse_a_proposed_style_and_a_name_for_a_new_label():
    r = parse_character_reply(Reply("Brisk,\n teasing.", "Plays pranks.", {"name": " Girl "}), key="少女", is_new=True)
    assert r == CharacterReply("Brisk, teasing.", "Plays pranks.", "Girl")
    assert parse_character_reply(Reply("Calm.", "why", {"name": "Girl"}), key="愛乃亜", is_new=False).name == ""
    assert parse_character_reply(Reply("Calm.", "x", {"name": "？？？"}), key="少女", is_new=True).name == "???"


def test_a_dash_is_declined_and_a_missing_reply_is_unusable():
    assert parse_character_reply(Reply("-", "no distinct voice", {}), key="蒼", is_new=False).style is None
    assert parse_character_reply(None, key="蒼", is_new=False) is None


def test_unusable_replies_are_dropped():
    cases = [(Reply("a" * 301, "x", {}), False), (Reply("Calm.", "x", {}), True),            # too long; a label with no name
             (Reply("Calm.", "x", {"name": "[]"}), True), (Reply("Calm.", "x", {"name": "少女"}), True),  # cleans to nothing; echoes the tag
             (Reply("Calm.", "x", {"name": 7}), True)]                                          # wrong type
    for reply, is_new in cases:
        assert parse_character_reply(reply, key="少女", is_new=is_new) is None


def test_a_dash_is_declined_for_a_label_whatever_the_name():
    for extra in ({}, {"name": "Girl"}, {"name": 7}, {"name": ""}):
        reply = parse_character_reply(Reply("-", "no voice", extra), key="少女", is_new=True)
        assert reply == CharacterReply(None, "no voice", "")
    assert parse_character_reply(Reply("-", "no voice", {}), key="蒼", is_new=False) == CharacterReply(None, "no voice", "")


@pytest.mark.parametrize("name", ["-", "–", "N/A", "n/a", "None", "null", "TBD", "...", "[]", "?!"])
def test_a_placeholder_label_name_is_unusable(name):
    assert parse_character_reply(Reply("Calm.", "x", {"name": name}), key="少女", is_new=True) is None


@pytest.mark.parametrize("style", ["N/A", "None", "–", "...", "tbd"])
def test_a_placeholder_speaking_style_is_unusable(style):
    for is_new in (True, False):
        assert parse_character_reply(Reply(style, "x", {"name": "Girl"}), key="少女", is_new=is_new) is None


def test_a_question_mark_name_stays_valid_and_a_bracketed_name_is_cleaned():
    for raw, expected in (("？？？", "???"), ("???", "???"), ("？", "?"), ("[Girl]", "Girl")):
        assert parse_character_reply(Reply("Calm.", "x", {"name": raw}), key="少女", is_new=True).name == expected


def test_a_label_name_over_the_cut_is_dropped_not_truncated():
    assert parse_character_reply(Reply("Calm.", "x", {"name": "a" * (NAME_CUT + 1)}), key="少女", is_new=True) is None
    assert parse_character_reply(Reply("Calm.", "x", {"name": "a " * 21}), key="少女", is_new=True) is None  # 41 flat
    assert parse_character_reply(Reply("Calm.", "x", {"name": "a" * NAME_CUT}), key="少女", is_new=True).name == "a" * NAME_CUT
