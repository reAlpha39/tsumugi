import pytest

from app.characters import FORBIDDEN_IN_NAME
from app.db.models import Character, GlossaryEntry, Line, Proposal, ScriptFile
from app.translation.speakers import (
    EXAMPLE_CUT,
    KNOWN_NAMES,
    MAX_SPEAKERS,
    NAME_CUT,
    SYSTEM_PREFIX,
    TAG_CUT,
    Naming,
    clean_speaker_name,
    is_placeholder,
    name_speakers,
    naming_request,
    unnamed_tags,
)
from app.translation.style_scope import MIN_SPEAKER_LINES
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


def test_the_empty_tag_is_never_asked_about(db, project):
    lines = add_lines(db, ("【】", "a"), ("「　」", "b"), ("【少女】", "c"))
    assert list(unnamed_tags(lines)) == ["【少女】"]
    runner = FakeRunner()
    assert name_speakers(db, runner, project, SAMPLE_CONFIG, lines[:2]) is None
    assert runner.naming_requests == []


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
    assert "ASCII question marks" in request.system  # what a label of only question marks is answered with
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


def test_known_names_a_label_refers_to_come_first(db, project):
    lines = add_lines(db, ("放送の杉並", "a"))
    people = [Character(name_jp=f"人{i:02d}", name_en=f"Person{i:02d}") for i in range(KNOWN_NAMES + 21)]
    people += [
        Character(name_jp="杉並", name_en="Suginami"),  # its name_jp occurs in the tag
        Character(name_jp="先生", name_en="Teacher", aliases=["杉並"]),  # an alias occurs in the tag
        Character(name_jp="並", name_en="Nami"),  # one character is too common to count as a mention
    ]
    db.add_all(people)
    db.flush()

    user = naming_request(project, SAMPLE_CONFIG, people, unnamed_tags(lines)).user

    assert "杉並 = Suginami" in user and "先生 = Teacher" in user and "並 = Nami" not in user
    assert user.count(" = ") - 1 == KNOWN_NAMES  # the heading has one; the two matches, then the first 38 by id
    assert "人37 = " in user and "人38 = " not in user

    lines[0].speaker_raw = "少女"  # a label that mentions nobody: the first 40 by id
    other = naming_request(project, SAMPLE_CONFIG, people, unnamed_tags(lines)).user
    assert "杉並 = " not in other and f"人{KNOWN_NAMES - 1:02d} = " in other and f"人{KNOWN_NAMES:02d} = " not in other


def test_a_name_in_an_example_line_counts_as_a_mention(db, project):
    lines = add_lines(db, ("少女", "杉並へ行こう"))
    people = [Character(name_jp=f"人{i:02d}", name_en=f"Person{i:02d}") for i in range(KNOWN_NAMES)]
    people.append(Character(name_jp="杉並", name_en="Suginami"))
    db.add_all(people)
    db.flush()
    assert "杉並 = Suginami" in naming_request(project, SAMPLE_CONFIG, people, unnamed_tags(lines)).user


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


@pytest.mark.parametrize("text", ["", " ", "-", "–", "—", "...", "[]", "???", "N/A", "n/a", "None", "NULL", "TBD", " tbd ", "none\n"])
def test_a_text_without_a_letter_or_digit_or_a_placeholder_word_is_a_placeholder(text):
    assert is_placeholder(text)


@pytest.mark.parametrize("text", ["Girl", "A", "7", "少女", "None of them", "Nana", "R2-D2"])
def test_a_text_with_a_letter_or_digit_is_not_a_placeholder(text):
    assert not is_placeholder(text)


def test_name_speakers_creates_characters_and_resolves_lines(db, project):
    lines = add_lines(db, ("少女", "a"), ("？？？", "b"), ("少女", "c"), (None, "d"))
    runner = FakeRunner(names={1: "Girl", 2: "???"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    assert result == Naming({"少女": "Girl", "？？？": "???"}, 0, 100, 20, 5, asked=("少女", "？？？"))
    assert len(runner.naming_requests) == 1 and runner.requests == []  # one call, no chunk
    girl, unknown = db.query(Character).order_by(Character.id).all()
    for character, tag, name in ((girl, "少女", "Girl"), (unknown, "？？？", "???")):
        assert (character.name_jp, character.given_en, character.name_en) == (tag, name, name)
        assert (character.family_en, character.speaker_en, character.auto_named) == ("", "", True)
        assert character.user_edited_fields == [] and character.aliases == []
    db.expire_all()
    assert [line.character_id for line in lines] == [girl.id, unknown.id, girl.id, None]


def test_name_speakers_carries_the_reply_cost(db, project):
    lines = add_lines(db, ("少女", "a"))
    runner = FakeRunner(names={1: "Girl"}, naming_cost=0.002)

    assert name_speakers(db, runner, project, SAMPLE_CONFIG, lines).cost == 0.002
    assert Naming({}, 0, 1, 2, 3).cost is None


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


def test_the_tags_with_the_most_lines_are_asked_first_and_skipped_tags_are_not_asked(db, project):
    lines = add_lines(db, ("店員", "a"), ("リンダ", "b"), ("リンダ", "c"), ("マコ", "d"), ("リンダ", "e"), ("マコ", "f"))
    runner = FakeRunner(names={1: "Linda", 2: "Mako"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines, skip={"店員"})

    (request,) = runner.naming_requests
    assert request.user.index("リンダ") < request.user.index("マコ") and "店員" not in request.user
    assert result.named == {"リンダ": "Linda", "マコ": "Mako"} and result.asked == ("リンダ", "マコ")
    assert name_speakers(db, runner, project, SAMPLE_CONFIG, lines, skip={"店員", *result.asked}) is None


def test_more_than_the_cap_are_left_for_settings(db, project):
    count = MAX_SPEAKERS + 5
    lines = add_lines(db, *((f"人{i:02d}", "x") for i in range(count)))
    runner = FakeRunner(names={i: f"P{i}" for i in range(1, count + 1)})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    (request,) = runner.naming_requests
    assert request.line_ids == tuple(range(1, MAX_SPEAKERS + 1)) and "人40" not in request.user
    assert len(result.named) == MAX_SPEAKERS and result.skipped >= 5
    assert db.query(Character).count() == MAX_SPEAKERS


@pytest.mark.parametrize(
    ("tag", "reply", "name"),
    [
        ("？？？", "？？？", "???"),  # a full-width echo is written with ASCII marks, so it differs from the tag
        ("？？？", "???", "???"),
        ("？", "？", "?"),
        ("???", "???", None),  # the same as the tag: nobody is named
    ],
)
def test_a_reply_of_question_marks_is_written_with_ascii_marks(db, project, tag, reply, name):
    lines = add_lines(db, (tag, "x"))
    result = name_speakers(db, FakeRunner(names={1: reply}), project, SAMPLE_CONFIG, lines)
    if name is None:
        assert result.named == {} and result.skipped == 1 and db.query(Character).count() == 0
    else:
        assert result.named == {tag: name}
        character = db.query(Character).one()
        assert (character.name_jp, character.given_en, character.name_en) == (tag, name, name)


def test_a_long_tag_is_cut_in_the_request_only(db, project):
    tag = "あ" * 300
    lines = add_lines(db, (tag, "x"))
    runner = FakeRunner(names={1: "Long"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    (request,) = runner.naming_requests
    assert f"1. {'あ' * TAG_CUT}\n" in request.user and "あ" * (TAG_CUT + 1) not in request.user
    assert result.named == {tag: "Long"} and db.query(Character).one().name_jp == tag  # the whole tag is the key
    db.expire_all()
    assert lines[0].character_id == db.query(Character).one().id


def test_the_retries_of_the_naming_call_reach_the_hook(db, project):
    lines = add_lines(db, ("少女", "a"))
    calls = []
    runner = FakeRunner(retries=2, names={1: "Girl"})
    name_speakers(db, runner, project, SAMPLE_CONFIG, lines, lambda *args: calls.append(args))
    assert calls == [(1, 1, "429"), (2, 1, "429")]


def glossary(db, **entries: str) -> None:
    db.add_all(GlossaryEntry(source_term=k, target_term=v) for k, v in entries.items())
    db.flush()


class NoCall(FakeRunner):
    def translate(self, req, on_retry=None):
        raise AssertionError("the runner must not be called")


def test_a_glossary_key_tag_takes_the_entry_english(db, project):
    glossary(db, 一登="Ichito")
    lines = add_lines(db, ("一登", "a"), ("少女", "b"))
    runner = FakeRunner(names={1: "Girl"})  # a guess for 一登 would be number 1 only if it were asked

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    assert result.named == {"一登": "Ichito", "少女": "Girl"}
    character = db.query(Character).filter_by(name_jp="一登").one()
    assert (character.name_en, character.given_en, character.auto_named) == ("Ichito", "Ichito", True)
    (request,) = runner.naming_requests
    assert "1. 少女" in request.user and "一登" not in request.user.split("Labels to name")[1]
    assert request.line_ids == (1,)


def test_no_call_when_the_glossary_names_every_tag(db, project):
    glossary(db, 一登="Ichito")
    lines = add_lines(db, ("一登", "a"))

    result = name_speakers(db, NoCall(), project, SAMPLE_CONFIG, lines)

    assert result.named == {"一登": "Ichito"} and result.skipped == 0
    assert (result.tokens_in, result.tokens_out, result.latency_ms, result.cost) == (None, None, 0, None)
    db.expire_all()
    assert lines[0].character_id == db.query(Character).one().id


def test_a_blank_glossary_english_does_not_name_a_tag(db, project):
    glossary(db, 一登="")
    lines = add_lines(db, ("一登", "a"))
    runner = FakeRunner(names={1: "Kazuto"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    assert len(runner.naming_requests) == 1 and result.named == {"一登": "Kazuto"}


def test_reply_numbers_follow_the_asked_tags_only(db, project):
    glossary(db, 一登="Ichito")
    lines = add_lines(db, ("一登", "a"), ("創眞", "b"))

    result = name_speakers(db, FakeRunner(names={1: "Souma"}), project, SAMPLE_CONFIG, lines)

    assert result.named == {"一登": "Ichito", "創眞": "Souma"}


def test_the_request_lists_related_glossary_names(db, project):
    glossary(db, 創眞さん="Souma-san", 魔具="magic tool")
    lines = add_lines(db, ("創眞", "a"))
    runner = FakeRunner(names={1: "Souma"})

    name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    (request,) = runner.naming_requests
    assert "Glossary (Japanese = English):" in request.user
    assert "創眞さん = Souma-san" in request.user and "魔具" not in request.user


def test_a_conflicting_guess_is_not_created(db, project):
    # the check fires on a glossary entry too: the shorter side is the guess (a name reading), the longer any reading
    glossary(db, 創眞さん="Souma-san")
    lines = add_lines(db, ("創眞", "a"), ("少女", "b"))

    result = name_speakers(db, FakeRunner(names={1: "Soma", 2: "Girl"}), project, SAMPLE_CONFIG, lines)

    assert result.named == {"少女": "Girl"} and result.skipped == 1
    assert [c.name_jp for c in db.query(Character)] == ["少女"]
    assert result.conflicts["創眞"].startswith("name reading conflicts with 創眞さん = Souma-san")
    assert list(result.conflicts) == ["創眞"]


def test_a_stale_new_speaker_proposal_does_not_block_a_longer_tag(db, project):
    glossary(db, 一登="Ichito")
    db.add(Proposal(kind="character", key="一登", status="pending", payload={"is_new": True, "name": "Kazuto"}))
    db.flush()
    lines = add_lines(db, ("一登", "a"), ("常坂一登", "b"))

    result = name_speakers(db, FakeRunner(names={1: "Tokisaka Ichito"}), project, SAMPLE_CONFIG, lines)

    assert result.named == {"一登": "Ichito", "常坂一登": "Tokisaka Ichito"} and result.conflicts == {}


def test_a_glossary_english_with_a_forbidden_character_is_asked_of_the_model(db, project):
    glossary(db, 一登="[Ichito]")
    lines = add_lines(db, ("一登", "a"))
    runner = FakeRunner(names={1: "Ichito"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    assert "1. 一登" in runner.naming_requests[0].user and result.named == {"一登": "Ichito"}
    assert db.query(GlossaryEntry).one().target_term == "[Ichito]"  # the owner's text is untouched


def test_naming_a_tag_turns_its_open_new_speaker_proposal_into_that_character_s_style(db, project):
    glossary(db, 一登="Ichito")
    lines = add_lines(db, *[("一登", "a")] * MIN_SPEAKER_LINES)  # a walk-on's proposal would be declined, not re-keyed
    db.add(Proposal(
        kind="character",
        key="一登",
        status="flagged",
        note="Calm. (Flagged by the name check: name reading conflicts with 女の子 = Girl)",
        payload={"is_new": True, "name": "Guess", "style": "Calm.", "held": {"name_en": "", "gender": "", "notes": ""},
                 "line_count": 1, "sample_line_ids": [1]},
    ))
    db.flush()

    result = name_speakers(db, NoCall(), project, SAMPLE_CONFIG, lines)

    prop = db.query(Proposal).one()
    assert (prop.key, prop.status, prop.payload["is_new"]) == ("一登", "pending", False)
    assert "Flagged" not in prop.note
    assert result.merged == [("一登", "rekeyed", "一登")]


def _nicola(db) -> Character:
    nicola = Character(name_jp="ニコラ・ケフェウス", name_en="Nicola Cepheus", aliases=[], user_edited_fields=[])
    db.add(nicola)
    db.flush()
    return nicola


def test_a_name_part_tag_attaches_and_is_not_asked(db, project):
    nicola = _nicola(db)
    lines = add_lines(db, ("ニコラ", "a"), ("少女", "b"))
    runner = FakeRunner(names={1: "Girl"})

    result = name_speakers(db, runner, project, SAMPLE_CONFIG, lines)

    assert result.named == {"少女": "Girl"} and result.skipped == 0
    (request,) = runner.naming_requests
    assert "ニコラ" not in request.user.split("Labels to name")[1] and request.line_ids == (1,)
    assert nicola.aliases == ["ニコラ"]
    db.expire_all()
    assert lines[0].character_id == nicola.id


def test_name_speakers_returns_none_when_every_tag_attaches(db, project):
    nicola = _nicola(db)
    lines = add_lines(db, ("ニコラ", "a"), ("ニコラ", "b"))
    runner = FakeRunner(names={1: "Nicola"})

    assert name_speakers(db, runner, project, SAMPLE_CONFIG, lines) is None
    assert runner.naming_requests == [] and db.query(Character).count() == 1
    db.expire_all()
    assert [line.character_id for line in lines] == [nicola.id, nicola.id]


def described(db, tag, english, **over):
    """A character speaker naming made from a description tag, as `_create` writes it."""
    fields = {"name_jp": tag, "given_en": english, "name_en": english, "auto_named": True, **over}
    db.add(Character(**fields))
    db.flush()


@pytest.mark.parametrize(
    ("held", "held_en", "tag", "guess"),
    [
        ("レストラン店員", "Restaurant Staff", "店員", "Clerk"),  # the guess sits inside the description
        ("客Ａ", "Customer A", "乗客Ａ", "Passenger A"),  # the description sits inside the guess
        ("通りすがりの女の子A", "Passing Girl A", "女の子", "Young Girl"),
    ],
)
def test_a_description_character_does_not_block_a_guess(db, project, held, held_en, tag, guess):
    described(db, held, held_en)
    lines = add_lines(db, (tag, "a"))

    result = name_speakers(db, FakeRunner(names={1: guess}), project, SAMPLE_CONFIG, lines)

    assert result.named == {tag: guess} and result.conflicts == {}


@pytest.mark.parametrize(
    "over",
    [
        {"family_en": "Tokisaka", "given_en": "Ichito"},  # a family name: a person's
        {"name_jp": "常坂一登", "user_edited_fields": ["name_en"]},  # the owner's
        {"name_jp": "常坂一登", "auto_named": False},  # from VNDB or by hand
    ],
)
def test_a_name_character_still_blocks_a_contradicting_guess(db, project, over):
    described(db, "常坂一登", "Tokisaka Ichito", **over)
    lines = add_lines(db, ("一登", "a"))

    result = name_speakers(db, FakeRunner(names={1: "Kazuto"}), project, SAMPLE_CONFIG, lines)

    assert result.named == {} and list(result.conflicts) == ["一登"]
