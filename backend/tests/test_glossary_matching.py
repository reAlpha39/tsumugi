import pytest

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
