import pytest

from app.glossary_matching import target_mentioned
from app.qc.rules import GLOSSARY_CONSISTENCY, GlossaryTerm, QcEnv, run_qc
from tests.fixtures import SAMPLE_CONFIG


@pytest.mark.parametrize("text,expected", [
    ("A catastrophe.", True), ("A cat.", False), ("The cat's tail.", False),
    ("A CAT!", False), ("A bobcat.", True),
])
def test_english_glossary_requires_a_whole_term(text, expected):
    issues = run_qc("猫だ", text, SAMPLE_CONFIG, [], QcEnv(glossary=(GlossaryTerm("猫", "cat"),)))
    assert any(i.rule == GLOSSARY_CONSISTENCY for i in issues) is expected


@pytest.mark.parametrize("source,warning", [
    ("プリントを配る", False), ("プリンセスです", False),
    ("プリントとプリン", True), ("プリンは眠る", True),
])
def test_exclusions_only_cover_their_occurrences(source, warning):
    term = GlossaryTerm("プリン", "Purin", source_exclusions=("プリント", "プリンセス"))
    issues = run_qc(source, "Hand them out.", SAMPLE_CONFIG, [], QcEnv(glossary=(term,)))
    assert any(i.rule == GLOSSARY_CONSISTENCY for i in issues) is warning


def test_overlapping_exclusions_cover_each_occurrence():
    from app.glossary_matching import source_mentioned
    assert not source_mentioned("あああ", "あ", ("ああ",))
    assert source_mentioned("ああいあ", "あ", ("ああ",))


def test_longer_glossary_terms_only_cover_their_occurrences():
    from app.glossary_matching import source_mentioned
    assert not source_mentioned("魔法使", "魔法", longer_terms=("魔法使",))
    assert source_mentioned("魔法使と魔法", "魔法", longer_terms=("魔法使",))


def test_prompt_and_qc_share_exclusions(db):
    from app.db.models import GlossaryEntry
    from app.translation.chunker import ChunkContext, ContextLine
    from app.translation.names import glossary_block
    from app.translation.fluency import _fluency_glossary_block
    db.add(GlossaryEntry(source_term="プリン", target_term="Purin", source_exclusions=["プリント"]))
    db.flush()
    def context(source):
        return ChunkContext([], [ContextLine(1, None, source, "Purin")], [])
    assert glossary_block(db, context("プリント")) == "(none)"
    assert _fluency_glossary_block(db, context("プリント")) == "(none)"
    assert "Purin" in glossary_block(db, context("プリントとプリン"))
    assert "Purin" in _fluency_glossary_block(db, context("プリントとプリン"))


def test_old_database_gains_empty_source_exclusions(tmp_path):
    import sqlite3
    from app.db.session import open_db
    from app.db.models import GlossaryEntry
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE glossary_entry (id INTEGER PRIMARY KEY, source_term TEXT, target_term TEXT, category TEXT, notes TEXT)")
        db.execute("INSERT INTO glossary_entry VALUES (1, 'プリン', 'Purin', 'other', 'cat')")
    with open_db(path)() as db:
        entry = db.get(GlossaryEntry, 1)
        assert entry.source_exclusions == []
        assert entry.notes == "cat" and entry.target_term == "Purin"


@pytest.mark.parametrize("text,target,expected", [
    ("Repairing magical tools again.", "magical tool", True),
    ("The heads of the family met.", "head of the family", True),
    ("Two boxes.", "box", True),
    ("Old families.", "family", True),
    ("Long days.", "day", True),
    ("The Classes begin.", "class", True),
    ("The tool's edge.", "tool", True),
    ("Nii-san!", "Nii-san", True),
    ("Kōhai, wait.", "Kōhai", True),
    ("Kōhais, wait.", "Kōhai", True),
    ("Tooling up.", "tool", True),
    ("A toolbox.", "tool", False),
    ("A catastrophe.", "cat", False),
    ("Daies.", "day", False),
    ("No term here.", "magical tool", False),
    ("Anything.", "", False),
    ("Mrs. Tanaka arrived.", "Mr. Tanaka", False),
    ("Mr. Tanaka arrived.", "Mr. Tanaka", True),
    ("He uses it.", "us", False),
    ("His turn.", "hi", False),
])
def test_target_mentioned_accepts_a_regular_plural(text, target, expected):
    assert target_mentioned(text, target) is expected


def test_qc_clears_the_glossary_warning_for_a_plural_and_keeps_it_for_a_wrong_term():
    env = QcEnv(glossary=(GlossaryTerm("魔具", "magical tool"),))
    plural = run_qc("魔具だ", "Magical tools.", SAMPLE_CONFIG, [], env)
    wrong = run_qc("魔具だ", "Magic items.", SAMPLE_CONFIG, [], env)
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in plural)
    assert any(i.rule == GLOSSARY_CONSISTENCY for i in wrong)


def test_a_flexible_entrys_forms_take_the_plural_rule_too():
    term = GlossaryTerm("店長さん", "Manager", forms=("shop manager",))
    issues = run_qc("店長さん", "The shop managers.", SAMPLE_CONFIG, [], QcEnv(glossary=(term,)))
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in issues)


@pytest.mark.parametrize("text,target,expected", [
    ("They hijacked the bus.", "hijack", True),
    ("A hijacking.", "hijack", True),
    ("The hijacker ran.", "hijack", True),
    ("The hijackers ran.", "hijack", True),
    ("The presidential race.", "president", True),
    ("The student council presidential election.", "student council president", True),
    ("A reversible coat.", "reverse", True),
    ("Reversing now.", "reverse", True),
    ("He reversed it.", "reverse", True),
    ("A readable sign.", "read", True),
    ("Quickly done.", "quick", True),
    ("He stopped.", "stop", True),
    ("Stopping here.", "stop", True),
    ("HIJACKED!", "hijack", True),
    ("A headache.", "head", False),
    ("Mikagamisaurus roars.", "Mikagami", False),
    ("Presidentialism.", "president", False),
    ("He used it.", "use", False),
    ("An artist.", "art", False),
    ("He lookked.", "look", False),
    ("Showwed.", "show", False),
    ("Hijackedly.", "hijack", False),
])
def test_target_mentioned_accepts_a_derived_form(text, target, expected):
    assert target_mentioned(text, target) is expected


def test_qc_clears_the_glossary_warning_for_a_derived_form():
    env = QcEnv(glossary=(GlossaryTerm("乗っ取り", "hijack"),))
    issues = run_qc("乗っ取りだ", "They hijacked it.", SAMPLE_CONFIG, [], env)
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in issues)


@pytest.mark.parametrize("text,target", [
    ("He wandered off.", "wand"),
    ("The former head.", "form"),
    ("A signal fire.", "sign"),
    ("See you later.", "late"),
    ("The team leader.", "lead"),
    ("A partial answer.", "part"),
])
def test_a_short_word_takes_no_er_al_or_ly_suffix(text, target):
    assert target_mentioned(text, target) is False


@pytest.mark.parametrize("text,target,expected", [
    ("Before a sports or culture festival.", "sports festival", True),
    ("The culture and sports festivals are near.", "culture festival", True),
    ("The cultural and sports festivals are near.", "culture festival", True),
    ("Sports and culture night festivals.", "sports festival", True),
    ("SPORTS OR CULTURE FESTIVAL!", "sports festival", True),
    ("The sports festivals.", "sports festival", True),
    ("A sports, culture festival.", "sports festival", False),
    ("Sports and the very long culture night festival.", "sports festival", False),
    ("The festival and sports.", "sports festival", False),
    ("Sports and festivals.", "sports festival", False),
    ("Transports or culture festival.", "sports festival", False),
    ("Sports or culture festivalgoers.", "sports festival", False),
    ("Nii and big san.", "Nii-san", False),
])
def test_target_mentioned_reads_a_coordinated_phrase(text, target, expected):
    assert target_mentioned(text, target) is expected


def test_qc_clears_the_glossary_warning_for_a_coordinated_phrase():
    env = QcEnv(glossary=(GlossaryTerm("体育祭", "sports festival"),))
    issues = run_qc("体育祭と文化祭", "Before a sports or culture festival.", SAMPLE_CONFIG, [], env)
    assert not any(i.rule == GLOSSARY_CONSISTENCY for i in issues)


def test_a_hyphenated_target_matches_its_joined_spelling_when_asked():
    assert target_mentioned("tsukiko-oneesan said so", "Onee-san", hyphen_optional=True)
    assert target_mentioned("thanks, oneesan", "Onee-san", hyphen_optional=True)
    assert target_mentioned("thanks, onee-san", "Onee-san", hyphen_optional=True)


def test_the_joined_spelling_takes_no_plural_or_derived_form():
    for text in ("oneessan", "oneedsan", "onee"):
        assert not target_mentioned(text, "Onee-san", hyphen_optional=True)


def test_matching_stays_strict_by_default():
    assert not target_mentioned("tsukiko-oneesan", "Onee-san")
    assert target_mentioned("the cats", "cat", hyphen_optional=True) == target_mentioned("the cats", "cat")


def test_a_target_of_only_hyphens_does_not_match_everything_when_hyphens_are_optional():
    assert not target_mentioned("thanks, oneesan", "-", hyphen_optional=True)


def test_a_suffix_target_matches_after_the_name_it_hangs_on():
    for text in ("touko-nee-san, it's been a while", "-nee-san", "touko neesan"):
        assert target_mentioned(text, "-nee-san", hyphen_optional=True), text
    assert target_mentioned("menoa-chan", "-chan")


def test_a_suffix_target_still_ends_where_it_ends_and_its_joined_spelling_is_a_whole_word():
    assert not target_mentioned("touko-nee-sandal", "-nee-san", hyphen_optional=True)
    assert not target_mentioned("thanks, oneesan", "-nee-san", hyphen_optional=True)
    assert not target_mentioned("touko-nee", "-nee-san", hyphen_optional=True)
