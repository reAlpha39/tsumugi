from app.characters import resolve_speakers
from app.db.models import Character, Line
from app.translation.prepare_characters import find_speaker_candidates
from app.importer import ORPHANED
from app.translation.style_scope import (
    MIN_SPEAKER_LINES,
    WALK_ON_NOTE,
    is_mask_tag,
    speaker_line_counts,
    wants_style,
)
from tests.prepare_helpers import add_character, add_speaker_lines


def test_a_mask_tag():
    assert is_mask_tag("？？？") and is_mask_tag("…") and not is_mask_tag("ＡＢＣ？")


def test_the_constants():
    assert MIN_SPEAKER_LINES == 20
    assert WALK_ON_NOTE == "No speaking style for a walk-on, group or mask tag"


def test_wants_style_needs_twenty_lines(db):
    assert not wants_style("女の子", 19, []) and wants_style("女の子", 20, [])


def test_a_group_of_known_characters_wants_no_style(db):
    chars = [add_character(db, "ちゃみ"), add_character(db, "リンダ")]
    assert not wants_style("ちゃみ・リンダ", 50, chars)


def test_a_dotted_name_of_one_person_wants_a_style(db):
    assert wants_style("ニコラ・ケフェウス", 50, [add_character(db, "ニコラ・ケフェウス")])


def test_a_mask_tag_never_wants_a_style():
    assert not wants_style("？？？", 500, [])


def test_speaker_line_counts_skip_narration_choices_and_orphans(db):
    char = add_character(db, "少女")
    lines = add_speaker_lines(db, "少女", 5)
    lines[0].speaker_raw = None
    lines[1].line_type = "choice"
    lines[2].line_type = "narration"
    lines[3].status = ORPHANED
    resolve_speakers(db)
    db.flush()
    assert speaker_line_counts(db) == {char.id: 1}


def test_the_counts_match_the_ones_find_speaker_candidates_uses(db):
    ids = []
    for name, valid in (("太郎", 22), ("花子", 25)):
        ids.append(add_character(db, name).id)
        add_speaker_lines(db, name, valid)
        junk = add_speaker_lines(db, name, 6)
        junk[0].line_type, junk[1].line_type = "narration", "choice"
        junk[2].status = ORPHANED
        junk[3].speaker_raw, junk[4].speaker_raw, junk[5].speaker_raw = " ", "\u3000", ""
    add_speaker_lines(db, None, 5)
    resolve_speakers(db)
    for line in db.query(Line).filter(Line.speaker_raw.in_((" ", "\u3000", ""))):
        line.character_id = ids[0]  # a blank tag some character was bound to
    db.flush()
    used = {c.character_id: c.count for c in find_speaker_candidates(db.query(Line).all(), db.query(Character).all(), set())}
    assert used == {ids[0]: 22, ids[1]: 25} == speaker_line_counts(db)
