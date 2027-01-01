"""Hearts a runner dropped and code can place for certain."""

import pytest

from app.db.models import Line, Project
from app.qc.repair import put_hearts, with_hearts
from tests.fixtures import SAMPLE_CONFIG


@pytest.mark.parametrize(("source", "text", "expected"), [
    ("「あぁ……❤」", '"Aah..."', '"Aah...❤"'),
    ("「あぁ❤❤」", '"Aah!"', '"Aah!❤❤"'),
    ("（すき♥）", "(I love you.)", "(I love you.♥)"),  # the heart the Japanese holds, inside the closing mark
    ("あぁ❤\ufe0f", "Aah. ", "Aah.❤ "),
    ("「だめ❤」", '"I\'m comin\'"', '"I\'m comin\'❤"'),  # an apostrophe closes nothing
    ("「だめ❤」", '[voice storage="a.ogg"]"No."', '[voice storage="a.ogg"]"No.❤"'),
])
def test_hearts_at_the_end_go_to_the_end(source, text, expected):
    assert put_hearts(source, text) == expected


@pytest.mark.parametrize(("source", "text", "expected"), [
    ("「あっ❤　だめ！」", '"Ah! No!"', '"Ah!❤ No!"'),
    ("「あっ❤　んっ❤❤　いい……❤」", '"Ah! Mm. So good..."', '"Ah!❤ Mm.❤❤ So good...❤"'),
    ("すき❤もっと。", "I love it. More.", "I love it.❤ More."),
    ("「先生❤　だめです！」", '"Dr. Tanaka! Mrs. Sato, no!"', '"Dr. Tanaka!❤ Mrs. Sato, no!"'),
    # A pause inside a sentence is not its end: two sentences in both languages.
    ("「あ……いい❤　もっと」", '"Ah... so good. More."', '"Ah... so good.❤ More."'),
])
def test_hearts_inside_go_after_the_same_sentence(source, text, expected):
    assert put_hearts(source, text) == expected


@pytest.mark.parametrize(("source", "text"), [
    ("「あっ❤　だめ」", '"Ah, no."'),  # one sentence for two
    ("「あっ❤　だめ」", '"Ah. No. Stop."'),
    ("「先生❤　だめです！」", '"Mr. Tanaka, no!"'),  # the stop of a title ends no sentence
    ("「❤だめ」", '"No."'),  # before the text
    ("「あっ❤」", '"Ah[font color=red]..."'),  # a code inside: the heart may need the font before or after it
    ("「あっ❤」", '"Ah..."[font face=user]'),
    ("「あっ❤」", '""'),
    ("「あっ❤」", " "),
    ("「あっ」", '"Ah."'),
])
def test_an_uncertain_place_is_left_alone(source, text):
    assert put_hearts(source, text) is None


def _line(db, source, **values):
    line = db.query(Line).filter(Line.line_type == "narration").first()
    line.source_raw, line.qc_ignored = source, []
    for key, value in values.items():
        setattr(line, key, value)
    db.commit()
    return line


def test_a_translation_gets_its_hearts_back(imported_lines, db):
    line = _line(db, "あぁ……❤")
    assert with_hearts(db, line, "Aah...", SAMPLE_CONFIG) == "Aah...❤"
    assert with_hearts(db, line, "Aah❤...", SAMPLE_CONFIG) == "Aah❤..."


def test_a_translation_that_kept_some_hearts_is_left_to_the_model(imported_lines, db):
    line = _line(db, "あっ❤　んっ❤")
    assert with_hearts(db, line, "Ah.❤ Mm.", SAMPLE_CONFIG) == "Ah.❤ Mm."


def test_a_heart_in_a_comment_is_not_put_into_the_line(imported_lines, db):
    line = _line(db, "あっ\n;だめ♥")
    assert with_hearts(db, line, "Ah.", SAMPLE_CONFIG) == "Ah."


def test_a_heart_that_brings_another_issue_stays_out(imported_lines, db):
    project = db.query(Project).one()
    line = _line(db, "すごい♥")
    project.chars_per_line, project.lines_per_box = 8, 1
    db.commit()
    assert with_hearts(db, line, "So good.", SAMPLE_CONFIG) == "So good."  # a ninth character needs a second row
    assert with_hearts(db, line, "Amazing", SAMPLE_CONFIG) == "Amazing♥"
    project.chars_per_line, project.engine = 40, "bgi"  # its text encoding holds no heart
    db.commit()
    assert with_hearts(db, line, "Amazing", SAMPLE_CONFIG) == "Amazing"


def test_a_dismissed_warning_puts_nothing_back(imported_lines, db):
    line = _line(db, "すごい♥", qc_ignored=["MISSING_SYMBOL"])
    assert with_hearts(db, line, "Amazing", SAMPLE_CONFIG) == "Amazing"
