import pytest

from app.characters import FORBIDDEN_IN_NAME
from app.db.models import Character, Line, ScriptFile
from app.translation.speakers import (
    EXAMPLE_CUT,
    KNOWN_NAMES,
    MAX_SPEAKERS,
    NAME_CUT,
    SYSTEM_PREFIX,
    Naming,
    clean_speaker_name,
    name_speakers,
    naming_request,
    unnamed_tags,
)
from tests.fakes import FakeRunner
from tests.fixtures import SAMPLE_CONFIG


def add_lines(db, *rows: tuple[str | None, str]) -> list[Line]:
    """Lines of one file from (speaker, source) pairs."""
    script = ScriptFile(relative_path="s.ks", source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(file_id=script.id, ordinal=i, line_type="dialogue", speaker_raw=speaker, source_raw=source, source_hash=f"h{i}")
        for i, (speaker, source) in enumerate(rows)
    ]
    db.add_all(lines)
    db.flush()
    return lines


def test_unnamed_tags_skips_held_and_blank_tags(db):
    lines = add_lines(
        db, ("リン", "a"), ("  ", "b"), (None, "c"), ("少女　", "d"), ("少女", "e"), ("？？？", "f"), ("\t", "g")
    )
    lines[0].character_id = 1  # a character holds this one
    tags = unnamed_tags(lines)
    assert list(tags) == ["少女", "？？？"]  # trimmed, in order of first appearance
    assert tags["少女"] == [lines[3], lines[4]] and tags["？？？"] == [lines[5]]


def test_the_naming_request_lists_each_tag_with_examples_and_ids(db, project):
    long_line = "あ" * (EXAMPLE_CUT + 20)
    lines = add_lines(
        db,
        ("少女", '[ruby text="すぎ"]杉並の話をしよう。'),
        ("少女", long_line),
        ("少女", "third example"),
        ("？？？", "who"),
    )
    db.add(Character(name_jp="杉並", name_en="Suginami"))
    db.flush()
    known = db.query(Character).all()

    request = naming_request(project, SAMPLE_CONFIG, known, unnamed_tags(lines))

    assert request.line_ids == (1, 2) and request.system.startswith(SYSTEM_PREFIX)
    assert "JSON" in request.system and '{"1": "Girl"' in request.system  # the number to name form, with an example
    user = request.user
    assert "1. 少女" in user and "2. ？？？" in user
    assert "杉並の話をしよう。" in user and "《" not in user  # plain source: the ruby hint is gone
    assert "あ" * EXAMPLE_CUT in user and "あ" * (EXAMPLE_CUT + 1) not in user
    assert "third example" not in user and "who" in user  # two examples at most per tag
    assert "Japanese" in user and "English" in user
    assert "Style guide" not in user  # set only when the project has one
    assert "杉並 = Suginami" in user

    project.style_guide = "Keep it plain."
    assert "Keep it plain." in naming_request(project, SAMPLE_CONFIG, known, unnamed_tags(lines)).user


def test_only_the_first_forty_known_names_go_in_the_request(db, project):
    lines = add_lines(db, ("少女", "a"))
    known = [Character(name_jp=f"人{i:02d}", name_en=f"Person{i:02d}") for i in range(KNOWN_NAMES + 5)]
    known.append(Character(name_jp="無名"))  # no English name: nothing to follow
    db.add_all(known)
    db.flush()
    user = naming_request(project, SAMPLE_CONFIG, known, unnamed_tags(lines)).user
    assert f"人{KNOWN_NAMES - 1:02d} = " in user and f"人{KNOWN_NAMES:02d} = " not in user and "無名" not in user


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Girl", "Girl"),
        ("  Young \t  Girl \n", "Young Girl"),
        ("Young\nGirl", "YoungGirl"),  # a line break is forbidden, so it goes
        ("【Girl】", "Girl"),
        ("[Girl]", "Girl"),
        ("Gi rl\r\x0b\x0c\x85 ", "Girl"),
        ("Young   \t Girl", "Young Girl"),
        ("a" * (NAME_CUT + 10), "a" * NAME_CUT),
        ("a" * (NAME_CUT - 1) + " b", "a" * (NAME_CUT - 1)),  # the cut leaves no trailing space
        (FORBIDDEN_IN_NAME, ""),
        ("   ", ""),
    ],
)
def test_clean_speaker_name(text, expected):
    assert clean_speaker_name(text) == expected


def test_name_speakers_creates_characters_and_resolves_lines(db, project):
    lines = add_lines(db, ("少女", "a"), ("？？？", "b"), ("少女", "c"), (None, "d"))
    runner = FakeRunner(names={1: "Girl", 2: "???"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    assert result == Naming({"少女": "Girl", "？？？": "???"}, 0, 100, 20, 5)
    assert len(runner.naming_requests) == 1 and runner.requests == []  # one call, no chunk
    girl, unknown = db.query(Character).order_by(Character.id).all()
    for character, tag, name in ((girl, "少女", "Girl"), (unknown, "？？？", "???")):
        assert (character.name_jp, character.given_en, character.name_en) == (tag, name, name)
        assert (character.family_en, character.speaker_en, character.auto_named) == ("", "", True)
        assert character.user_edited_fields == [] and character.aliases == []
    db.expire_all()
    assert [line.character_id for line in lines] == [girl.id, unknown.id, girl.id, None]


def test_nothing_to_name_makes_no_call(db, project):
    lines = add_lines(db, ("リン", "a"), (None, "b"), (" ", "c"))
    lines[0].character_id = 1
    runner = FakeRunner(names={1: "Rin"})
    assert name_speakers(db, runner, project, SAMPLE_CONFIG, lines) is None
    assert runner.naming_requests == [] and db.query(Character).count() == 0


def test_replies_that_name_nobody_create_nothing(db, project):
    tags = ["missing", "blank", "same", "forbidden", "good"]
    lines = add_lines(db, *((tag, "x") for tag in tags))
    runner = FakeRunner(names={2: "   ", 3: "same", 4: "【】[]", 5: "Fine"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    assert result.named == {"good": "Fine"} and result.skipped == 4
    assert [c.name_jp for c in db.query(Character)] == ["good"]


def test_a_tag_that_got_a_character_meanwhile_is_skipped(db, project):
    lines = add_lines(db, ("少女", "a"), ("？？？", "b"))

    class Races(FakeRunner):  # someone gives 少女 to a character while the runner works
        def translate(self, req, on_retry=None):
            db.add(Character(name_jp="別名", name_en="Other", aliases=["少女"]))
            db.flush()
            return super().translate(req, on_retry)

    result = name_speakers(db, Races(names={1: "Girl", 2: "Unknown"}), project, SAMPLE_CONFIG, lines)

    assert result.named == {"？？？": "Unknown"} and result.skipped == 1
    assert [(c.name_jp, c.name_en) for c in db.query(Character).order_by(Character.id)] == [
        ("別名", "Other"),
        ("？？？", "Unknown"),
    ]


def test_more_than_the_cap_waits_for_the_next_run(db, project):
    count = MAX_SPEAKERS + 5
    lines = add_lines(db, *((f"人{i:02d}", "x") for i in range(count)))
    runner = FakeRunner(names={i: f"P{i}" for i in range(1, count + 1)})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    (request,) = runner.naming_requests
    assert request.line_ids == tuple(range(1, MAX_SPEAKERS + 1)) and "人40" not in request.user
    assert len(result.named) == MAX_SPEAKERS and result.skipped >= 5
    assert db.query(Character).count() == MAX_SPEAKERS
