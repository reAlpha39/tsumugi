"""Reading the other wordings a flexible entry's note allows: the request, and what code keeps of a reply."""

import pytest

from app.db.models import Character, GlossaryEntry
from app.glossary_forms import FORM_CAP
from app.translation.note_forms import NoteForm, english_names, kept_forms, note_request
from app.translation.runners import Reply, parse_reply


def _entry(term="夜学", english="night school", notes="", kind="flexible", **fields):
    return GlossaryEntry(source_term=term, target_term=english, notes=notes, kind=kind, **fields)


def _kept(entry, *forms, listed=(), names=frozenset(), entries=()):
    extra = {"forms": [{"form": form, "when": "as a plain noun"} for form in forms]}
    found = kept_forms(entry, Reply("ok", None, extra), listed=listed, names=names, entries=entries)
    return None if found is None else [f.text for f in found]


def test_a_wording_the_note_gives_is_kept_with_its_when():
    entry = _entry("姉ちゃん", "Nee-chan", "Nee-chan in address. Use 'big sister' for a plain noun.")
    reply = Reply("ok", None, {"forms": [{"form": "big sister", "when": " a plain\nnoun "}]})
    assert kept_forms(entry, reply, listed=(), names=frozenset(), entries=()) == [NoteForm("big sister", "a plain noun")]


def test_a_wording_that_is_not_in_the_note_is_dropped():
    entry = _entry(notes="night school. Use “evening classes” for the lessons.")
    assert _kept(entry, "evening classes", "evening class", "cram school") == ["evening classes"]


@pytest.mark.parametrize("note", [
    "Never 'evening school', 'cram school' or 'college'.",
    "Keep the English, never 'evening school'.",
    "Do not use 'evening school' for the address form.",
    "Use it everywhere (not evening school).",
    "Use the main wording rather than 'evening school', or 'college'.",
    "Never 'cram school' (too narrow) or 'evening school'.",
    "Never use 'Mr.' or 'evening school'.",
    "Do not use a free wording, e.g. 'evening school' or 'college'.",
    "Never use: 'college'; 'evening school'.",
    "You cannot use 'evening school' here.",
    "It isn't 'evening school'.",
    "Keep the English, without 'evening school'.",
    "Prefer the main wording over 'evening school'.",
    "'Evening school' is not allowed.",
    "'Evening school' is wrong here.",
    "'Evening school' should be avoided.",
    "Use 'evening school' never.",
])
def test_a_wording_the_note_forbids_is_dropped(note):
    assert _kept(_entry(notes=note), "evening school", "college") == []


def test_a_ban_ends_with_its_sentence_or_bracket():
    entry = _entry(notes="Never 'cram school'. Use 'evening classes' for lessons (not 'lectures') and 'the school' for the building.")
    assert _kept(entry, "cram school", "evening classes", "lectures", "the school") == ["evening classes", "the school"]


@pytest.mark.parametrize("note", [
    "Use 'evening classes', not 'cram school'.",
    "Use 'evening classes' (never 'cram school').",
    "Never 'cram school'; use 'evening classes' for the lessons.",
    "Without a teacher's name, use 'evening classes'.",
    "Never 'cram school'. 'Evening classes' is fine for the lessons.",
])
def test_a_ban_on_one_wording_leaves_the_allowed_one(note):
    assert _kept(_entry(notes=note), "evening classes", "cram school") == ["evening classes"]


def test_a_pronoun_is_dropped():
    entry = _entry("お兄さん", "Onii-san", "Use 'you' when it stands for the listener, or 'that man' in reference.")
    assert _kept(entry, "you", "that man") == ["that man"]


def test_a_wording_the_check_accepts_already_is_dropped():
    entry = _entry("親父", "Dad", "Use 'my dad' in reference and 'the old man' in anger.")
    assert _kept(entry, "my dad", "the old man") == ["old man"]
    assert _kept(entry, "the old man", listed=("old man",)) == []


@pytest.mark.parametrize("given, kept", [
    ("a teacher", "teacher"),
    ("an evening class", "evening class"),
    ("The teacher", "teacher"),
    ("my teacher", "teacher"),
    ("their teacher", "teacher"),
    ("his or her teacher", "teacher"),
    ("our teacher", "teacher"),
    ("the Professor", "Professor"),
    ("a lady", "lady"),
    ("another teacher", "another teacher"),
    ("that teacher", "that teacher"),
    ("theatre", "theatre"),
    ("my lady", "my lady"),  # a form of address is not "lady"
    ("Your Highness", "Your Highness"),
    ("your grace", "your grace"),
    ("my or our teacher", "my or our teacher"),
    ("A rank", "A rank"),  # a grade
])
def test_a_leading_article_or_possessive_is_cut(given, kept):
    assert _kept(_entry("先生", "Sensei", f"Sensei in address. Use '{given}' as a plain noun."), given) == [kept]


def test_wordings_that_differ_only_in_their_article_are_one():
    entry = _entry("先生", "Sensei", "Use 'a teacher', 'the teacher' or 'your teacher' as a plain noun.")
    assert _kept(entry, "a teacher", "the teacher", "your teacher") == ["teacher"]


@pytest.mark.parametrize("note", [
    "Use 'my teacher' in reference, never 'teacher' alone.",
    "Use 'my teacher' in reference and 'teacher' for 教師.",
    "Use 'my teacher' in reference, never 'old teacher'.",
    "Use 'my teacher' in reference, never 'Teacher-san'.",
    "Use 'my teacher' in reference. 'teacher' alone is too blunt.",
    "Use 'my teacher' in reference. 'Teacher' is kept for 教師.",
    "Use 'my teacher' in reference; 教師 is 'a teacher'.",
    "Use 'my teacher' in reference; 教師 = the teacher.",
])
def test_the_article_stays_when_the_note_does_not_allow_the_bare_word(note):
    assert _kept(_entry("先生", "Sensei", note), "my teacher") == ["my teacher"]


def test_a_bare_word_the_model_lists_too_is_listed_once():
    entry = _entry("先生", "Sensei", "Use 'my teacher' or 'teacher' in reference.")
    assert _kept(entry, "my teacher", "teacher") == ["teacher"]


@pytest.mark.parametrize("english", ["teacher", "the Teacher"])
def test_the_article_stays_when_the_bare_word_is_the_english_of_a_longer_term(english):
    entry = _entry("先生", "Sensei", "Use 'my teacher' in reference.")
    assert _kept(entry, "my teacher", entries=(entry, _entry("女先生", english))) == ["my teacher"]


def test_the_article_stays_when_the_rest_says_nothing_of_the_term():
    entry = _entry("本人", "Honnin", "Use 'the one', 'his or her own' or 'the other' where it reads better.")
    assert _kept(entry, "the one", "his or her own", "the other") == ["the one", "his or her own", "the other"]


def test_a_wording_with_a_characters_name_is_dropped():
    entry = _entry("にいちゃん", "Nii-chan", "Use Mio-onii-chan for 澪おにいちゃん and 'mister' for a stranger.")
    assert _kept(entry, "Mio-onii-chan", "mister", names=frozenset({"mio"})) == ["mister"]
    assert _kept(entry, "onii-chan") == []  # cut out of a longer word


def test_a_role_in_lower_case_is_no_name():
    entry = _entry("弟さん", "Otouto-san", "Use 'the cook's little brother' in reference, Cook-otouto-san in address.")
    assert _kept(entry, "the cook's little brother", "Cook-otouto-san", names=frozenset({"cook"})) == ["cook's little brother"]


def test_a_role_tag_is_no_name():
    people = [
        Character(name_jp="灯子", name_en="Touko Asai", family_en="Asai", given_en="Touko", auto_named=False, user_edited_fields=[]),
        Character(name_jp="店長", name_en="Manager", auto_named=True, user_edited_fields=[]),
    ]
    assert english_names(people) == {"touko", "asai"}


def test_a_wording_for_another_japanese_word_is_dropped():
    entry = _entry("お母さん", "Mom", "Use Mom for お母さん; use Dad for お父さん.")
    assert _kept(entry, "Dad") == []
    inside = _entry("この夜学", "Yagaku", "Keep Yagaku (with 'this' for この: 'this Yagaku').")
    assert _kept(inside, "this") == []
    longer = _entry("兄さん", "Nii-san", "Use Onii-san for お兄さん.")
    assert _kept(longer, "Onii-san") == ["Onii-san"]
    own = _entry("お兄さん", "Onii-san")
    assert _kept(longer, "Onii-san", entries=(longer, own)) == []  # the longer word has its own entry
    joined = _entry("兄さん", "Nii-san", "After a name, -nii-san or -onii-san as written.")
    assert _kept(joined, "-onii-san", entries=(joined, own)) == []


@pytest.mark.parametrize("given", [
    "Use 'Dad' for 「お父さん」.", "Use 'Dad' for 'お父さん'.", "Dad (お父さん) stays.", "Dad = お父さん.", "'Dad' is for お父さん.",
    "お父さん is Dad.", "「お父さん」 = 'Dad'.", "Translate お父さん as 'Dad'.",
])
def test_a_wording_for_another_japanese_word_is_dropped_however_it_is_written(given):
    assert _kept(_entry("お母さん", "Mom", f"Mom in address. {given}"), "Dad") == []


@pytest.mark.parametrize("given", ["'Mother' (お母さん) in reference.", "お母さん = 'mother' in reference.", "Render 「お母さん」 as 'mother'."])
def test_a_wording_given_for_the_term_itself_is_kept(given):
    assert _kept(_entry("お母さん", "Mom", given), "mother") == ["mother"]


def test_no_more_wordings_than_an_entry_may_hold():
    entry = _entry(notes="Use 'aa', 'bb', 'cc' or 'dd'.")
    assert _kept(entry, "aa", "AA", "bb", "cc", "dd") == ["aa", "bb", "cc"] and FORM_CAP == 4
    assert _kept(entry, "aa", "bb", listed=("x", "y")) == ["aa"]


@pytest.mark.parametrize("extra, found", [
    ({}, None), ({"forms": "big sister"}, None), ({"forms": []}, []),
    ({"forms": ["cram school", 3, {"form": 4}, {"form": " "}, {"form": "evening classes"}]}, ["evening classes"]),
])
def test_an_unusable_reply_is_told_from_an_empty_one(extra, found):
    entry = _entry(notes="Use 'evening classes' or 'cram school'.")
    got = kept_forms(entry, Reply("ok", None, extra), listed=(), names=frozenset(), entries=())
    assert (None if got is None else [f.text for f in got]) == found


def test_the_request_numbers_the_entries_and_shows_their_notes():
    entries = [_entry(notes="Use 'evening\nclasses'."), _entry("澪", "Mio", "Keep.")]
    request = note_request(entries)
    assert request.line_ids == (1, 2)
    assert "1. 夜学 = night school\n   Note: Use 'evening classes'." in request.user and "2. 澪 = Mio" in request.user


def test_an_answer_without_wordings_still_counts_as_an_answer():
    replies = parse_reply('{"1": {"text": "none", "forms": []}}', (1,))
    assert kept_forms(_entry(notes="Keep."), replies[1], listed=(), names=frozenset(), entries=()) == []
