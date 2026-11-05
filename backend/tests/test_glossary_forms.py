import sqlite3

from app.db.models import GlossaryEntry, GlossaryForm, TermNote
from app.db.session import open_db
from app.glossary_forms import (
    delete_entry_children, form_count, forms_of, note_for, notes_for_lines,
    write_term_notes, drop_term_notes, parse_term_notes,
)


def test_parse_term_notes_reads_entry_ids():
    assert parse_term_notes({"term_notes": {"12": "a boast"}}) == {12: "a boast"}


def test_parse_term_notes_ignores_bad_shapes():
    assert parse_term_notes({"term_notes": "x"}) == {}
    assert parse_term_notes({"term_notes": {"abc": "x", "3": 4}}) == {}
    assert parse_term_notes({}) == {}


def test_a_new_entry_is_fixed(db):
    entry = GlossaryEntry(source_term="秤事", target_term="Hakarigoto")
    db.add(entry)
    db.commit()
    assert entry.kind == "fixed"


def test_an_old_database_reads_entries_as_fixed(tmp_path):
    path = tmp_path / "old.sqlite"
    with open_db(path)() as db:
        db.add(GlossaryEntry(source_term="秤事", target_term="Hakarigoto"))
        db.commit()
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TABLE glossary_form")
        conn.execute("DROP TABLE term_note")
        conn.execute("ALTER TABLE glossary_entry DROP COLUMN kind")
        conn.execute("INSERT INTO glossary_entry (source_term, target_term, category, notes) VALUES (?, ?, ?, ?)", ("古い", "Old", "other", ""))
    open_db.cache_clear()
    with open_db(path)() as db:
        assert db.query(GlossaryEntry).filter_by(source_term="古い").one().kind == "fixed"
    with sqlite3.connect(path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"glossary_form", "term_note"} <= tables


def test_forms_of_a_fixed_entry_is_its_target(db):
    entry = GlossaryEntry(source_term="秤事", target_term="Hakarigoto", kind="fixed")
    db.add(entry)
    db.flush()
    db.add_all([
        GlossaryForm(entry_id=entry.id, text="other", status="listed", origin="owner"),
        GlossaryForm(entry_id=entry.id, text="pending", status="pending", origin="fluency"),
    ])
    db.flush()
    assert forms_of(db, entry) == ("Hakarigoto",)
    assert form_count(db, entry) == 3


def test_forms_of_a_flexible_entry_lists_main_then_forms(db):
    entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
    db.add(entry)
    db.flush()
    db.add_all([
        GlossaryForm(entry_id=entry.id, text="the great me", status="listed", origin="owner"),
        GlossaryForm(entry_id=entry.id, text="yours truly", status="pending", origin="fluency"),
    ])
    db.flush()
    assert forms_of(db, entry) == ("Atashi-chan-sama", "the great me", "yours truly")
    assert form_count(db, entry) == 3


def test_write_term_notes_replaces_the_lines_notes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        e1, e2 = [GlossaryEntry(source_term=f"term{i}", target_term=f"Term{i}") for i in range(2)]
        db.add_all([e1, e2])
        db.flush()
        write_term_notes(db, lines[1].id, {e1.id: "a boast"})
        write_term_notes(db, lines[1].id, {e2.id: "stiff"})
        assert notes_for_lines(db, [lines[1].id]) == {lines[1].id: [(e2.id, "stiff")]}


def test_write_term_notes_skips_unknown_entries_and_empty_notes_and_cuts(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="term", target_term="Term")
        db.add(entry)
        db.flush()
        write_term_notes(db, lines[1].id, {999: "x", entry.id: ""})
        write_term_notes(db, lines[2].id, {entry.id: "a" * 400})
        assert notes_for_lines(db, [lines[1].id, lines[2].id]) == {
            lines[2].id: [(entry.id, "a" * 300)]
        }


def test_drop_term_notes_removes_only_those_lines(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="term", target_term="Term")
        db.add(entry)
        db.flush()
        write_term_notes(db, lines[1].id, {entry.id: "one"})
        write_term_notes(db, lines[2].id, {entry.id: "two"})
        drop_term_notes(db, [lines[1].id])
        assert note_for(db, entry.id, lines[1].id) is None
        assert note_for(db, entry.id, lines[2].id) == "two"


def test_delete_entry_children_removes_forms_and_notes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="term", target_term="Term")
        db.add(entry)
        db.flush()
        db.add(GlossaryForm(entry_id=entry.id, text="alt", status="listed", origin="owner"))
        write_term_notes(db, lines[1].id, {entry.id: "note"})
        db.flush()
        delete_entry_children(db, entry.id)
        assert db.query(GlossaryForm).filter_by(entry_id=entry.id).count() == 0
        assert db.query(TermNote).filter_by(entry_id=entry.id).count() == 0


def test_write_term_notes_skips_blank_notes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        blank = GlossaryEntry(source_term="blank", target_term="Blank")
        boast = GlossaryEntry(source_term="boast", target_term="Boast")
        db.add_all([blank, boast])
        db.flush()
        write_term_notes(db, lines[1].id, {blank.id: "   ", boast.id: "  a boast  "})
        assert notes_for_lines(db, [lines[1].id]) == {lines[1].id: [(boast.id, "a boast")]}
        write_term_notes(db, lines[1].id, {boast.id: "  " + "a" * 301})
        assert note_for(db, boast.id, lines[1].id) == "a" * 300


def test_drop_term_notes_handles_a_long_id_list(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="term", target_term="Term")
        db.add(entry)
        db.flush()
        write_term_notes(db, lines[1].id, {entry.id: "note"})
        db.flush()
        connection = db.connection().connection.driver_connection
        previous_limit = connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32766)
        try:
            ids = [lines[1].id, *range(100_000, 140_000)]
            assert notes_for_lines(db, ids) == {lines[1].id: [(entry.id, "note")]}
            drop_term_notes(db, ids)
            assert note_for(db, entry.id, lines[1].id) is None
        finally:
            connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, previous_limit)


def test_parse_term_notes_rejects_ids_outside_sqlite_integer_range():
    notes = {str(n): "note" for n in (-(2**63)-1, -(2**63), 2**63-1, 2**63)}
    assert parse_term_notes({"term_notes": notes}) == {-(2**63): "note", 2**63-1: "note"}
