from app.characters import resolve_speakers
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
