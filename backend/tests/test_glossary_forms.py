import sqlite3

from app.db.models import Character, GlossaryEntry, GlossaryForm, TermNote
from app.db.session import open_db
from app.glossary_forms import (
    delete_entry_children, form_count, forms_of, note_for, notes_for_lines,
    write_term_notes, drop_term_notes, parse_term_notes, NewForm, parse_new_form, check_new_form, add_pending_form,
    ENTRY_ACTIONS, JudgeWrite, judge_write, entry_hints,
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


def test_parse_new_form_ignores_bad_shapes():
    assert parse_new_form({"new_form": "x"}) is None
    assert parse_new_form({"new_form": {"entry": "a", "form": "x", "reason": "why"}}) is None
    assert parse_new_form({"new_form": {"entry": 1, "reason": "why"}}) is None


def test_new_form_needs_draft_note_and_copies_it(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="あたし", target_term="Atashi-chan-sama", kind="flexible")
        db.add(entry); db.flush()
        line = db.get(type(lines[0]), lines[0].id)
        new = NewForm(entry.id, "the great me", "a boast")
        assert check_new_form(db, line, new, "I am the great me") == "no Draft note on this line backs it"
        from app.glossary_forms import write_term_notes
        write_term_notes(db, line.id, {entry.id: "boasting"}); db.flush()
        assert check_new_form(db, line, new, "I am the great me") is None
        form = add_pending_form(db, line, new, "fluency")
        assert (form.status, form.origin, form.line_id, form.draft_note) == ("pending", "fluency", line.id, "boasting")


def test_new_form_requires_note_for_that_entry_even_if_another_entry_has_one(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        one, two = [GlossaryEntry(source_term=f"term{i}", target_term=f"Term{i}", kind="flexible") for i in range(2)]
        db.add_all([one, two]); db.flush()
        line = db.get(type(lines[0]), lines[0].id)
        from app.glossary_forms import write_term_notes
        write_term_notes(db, line.id, {one.id: "some note"}); db.flush()
        assert check_new_form(db, line, NewForm(two.id, "New Form", "reason"), "New Form") == "no Draft note on this line backs it"


def test_new_form_at_cap_is_refused_including_pending_forms(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = GlossaryEntry(source_term="term", target_term="Term", kind="flexible")
        db.add(entry); db.flush()
        db.add_all([
            GlossaryForm(entry_id=entry.id, text="Listed A", status="listed", origin="owner"),
            GlossaryForm(entry_id=entry.id, text="Listed B", status="listed", origin="owner"),
            GlossaryForm(entry_id=entry.id, text="Pending", status="pending", origin="fluency"),
        ])
        line = db.get(type(lines[0]), lines[0].id)
        from app.glossary_forms import write_term_notes
        write_term_notes(db, line.id, {entry.id: "note"}); db.flush()
        assert check_new_form(db, line, NewForm(entry.id, "Fourth", "reason"), "Fourth") == f"entry {entry.id} already has 4 forms"


def _new_form_case(db, line, *, kind="flexible", note=True, forms=()):
    index = db.query(GlossaryEntry).count()
    entry = GlossaryEntry(source_term=f"term{index}", target_term=f"Term{index}", kind=kind)
    db.add(entry); db.flush()
    db.add_all(GlossaryForm(entry_id=entry.id, text=form, status=status, origin="test") for form, status in forms)
    if note:
        from app.glossary_forms import write_term_notes
        write_term_notes(db, line.id, {entry.id: "backs it"})
    db.flush()
    return entry


def test_new_form_refusal_reasons(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        missing = check_new_form(db, line, NewForm(919191, "Form", "reason"), "Form")
        assert missing == "entry 919191 does not exist"
        fixed = _new_form_case(db, line, kind="fixed")
        assert check_new_form(db, line, NewForm(fixed.id, "Form", "reason"), "Form") == f"entry {fixed.id} is fixed"
        empty = _new_form_case(db, line)
        assert check_new_form(db, line, NewForm(empty.id, "  ", "reason"), "  ") == "the form is empty"
        absent = _new_form_case(db, line)
        assert check_new_form(db, line, NewForm(absent.id, "Form", "reason"), "Else") == "the form is not in the rewrite"
        no_reason = _new_form_case(db, line)
        assert check_new_form(db, line, NewForm(no_reason.id, "Form", " "), "Form") == "no reason given"


def test_adding_same_form_in_another_case_does_not_add_a_duplicate(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _new_form_case(db, line)
        first = NewForm(entry.id, "The Great Me", "a boast")
        second = NewForm(entry.id, "the great me", "same form")
        from app.glossary_forms import write_term_notes
        write_term_notes(db, line.id, {entry.id: "boasting"}); db.flush()
        assert check_new_form(db, line, first, "The Great Me") is None
        assert add_pending_form(db, line, first, "fluency") is not None
        assert check_new_form(db, line, second, "the great me") is None
        assert add_pending_form(db, line, second, "escalate") is None
        assert db.query(GlossaryForm).filter_by(entry_id=entry.id).count() == 1


def test_parse_new_form_rejects_ids_outside_sqlite_integer_range():
    from app.glossary_forms import parse_new_form
    for entry in (2**63, -(2**63)-1):
        assert parse_new_form({'new_form': {'entry': entry, 'form': 'x', 'reason': 'x'}}) is None


def _judge_entry(db, *, kind="flexible", source=None, forms=()):
    index = db.query(GlossaryEntry).count()
    entry = GlossaryEntry(source_term=source or f"jterm{index}", target_term=f"JTerm{index}", kind=kind)
    db.add(entry); db.flush()
    db.add_all(GlossaryForm(entry_id=entry.id, text=text, status=status, origin="test") for text, status in forms)
    db.flush()
    return entry


def _judge_rows(db, entry, status):
    return db.query(GlossaryForm).filter_by(entry_id=entry.id, status=status).order_by(GlossaryForm.id).all()


def test_entry_actions_are_the_four_the_judge_may_name():
    assert ENTRY_ACTIONS == ("add", "make_flexible", "suggest", "none")


def test_judge_add_lists_the_form_with_its_when_note(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db)
        result = judge_write(db, line, entry.id, "add", "the great me", "boasting", "a boast")
        assert result == JudgeWrite(True, "")
        (row,) = _judge_rows(db, entry, "listed")
        assert (row.text, row.origin, row.when_note, row.reason, row.line_id) == ("the great me", "judge", "boasting", "a boast", line.id)
        assert forms_of(db, entry) == (entry.target_term, "the great me")


def test_judge_add_of_a_form_already_there_is_ok_and_writes_nothing(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db, forms=(("Listed", "listed"), ("Waiting", "pending")))
        for form in ("LISTED", "waiting", entry.target_term.upper()):
            assert judge_write(db, line, entry.id, "add", form, "", "r") == JudgeWrite(True, "")
        assert db.query(GlossaryForm).filter_by(entry_id=entry.id).count() == 2


def test_judge_make_flexible_switches_a_fixed_entry_and_adds_the_form(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db, kind="fixed")
        result = judge_write(db, line, entry.id, "make_flexible", "Other", "when sarcastic", "why")
        assert result == JudgeWrite(True, "")
        assert entry.kind == "flexible"
        (row,) = _judge_rows(db, entry, "listed")
        assert (row.text, row.origin, row.when_note) == ("Other", "judge", "when sarcastic")


def test_judge_make_flexible_on_a_characters_name_is_refused_and_flagged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        db.add(Character(name_jp="花子", aliases=["はなちゃん"])); db.flush()
        for source in ("花子", "はなちゃん"):
            entry = _judge_entry(db, kind="fixed", source=source)
            result = judge_write(db, line, entry.id, "make_flexible", "Hana-chan", "", "reading")
            assert result == JudgeWrite(False, "a character's name stays fixed")
            assert entry.kind == "fixed"
            assert _judge_rows(db, entry, "listed") == []
            (flag,) = _judge_rows(db, entry, "flagged")
            assert (flag.origin, flag.text, flag.reason, flag.line_id) == ("judge", "Hana-chan", "a character's name stays fixed", line.id)


def test_judge_make_flexible_on_a_flexible_entry_that_is_not_a_character_works(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        db.add(Character(name_jp="花子", aliases=[])); db.flush()
        entry = _judge_entry(db, kind="fixed", source="太郎")
        assert judge_write(db, line, entry.id, "make_flexible", "Taro-kun", "", "r").ok


def test_judge_add_at_the_cap_is_refused_and_flagged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db, forms=(("A", "listed"), ("B", "listed"), ("C", "pending")))
        result = judge_write(db, line, entry.id, "add", "Fourth", "", "r")
        assert result == JudgeWrite(False, "entry already has 4 forms")
        (flag,) = _judge_rows(db, entry, "flagged")
        assert (flag.origin, flag.text, flag.reason, flag.line_id) == ("judge", "Fourth", "entry already has 4 forms", line.id)
        assert form_count(db, entry) == 4


def test_the_same_refusal_flags_an_entry_once(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        first, second = (db.get(type(line), line.id) for line in lines[:2])
        entry = _judge_entry(db, forms=(("A", "listed"), ("B", "listed"), ("C", "pending")))
        assert judge_write(db, first, entry.id, "add", "Fourth", "", "r").wrote == "flagged"
        db.flush()
        again = judge_write(db, second, entry.id, "add", "fourth", "", "r")
        assert again == JudgeWrite(False, "entry already has 4 forms") and again.wrote == ""
        db.flush()
        assert len(_judge_rows(db, entry, "flagged")) == 1
        assert judge_write(db, second, entry.id, "add", "Fifth", "", "r").wrote == "flagged"  # another form is a new flag


def test_judge_suggest_stores_a_hint_that_is_not_a_form(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db, forms=(("Known", "listed"),))
        before = (forms_of(db, entry), form_count(db, entry))
        assert judge_write(db, line, entry.id, "suggest", "Maybe This", "", "an idea") == JudgeWrite(True, "")
        assert judge_write(db, line, entry.id, "suggest", "maybe this", "", "again") == JudgeWrite(True, "")
        assert judge_write(db, line, entry.id, "suggest", "KNOWN", "", "dup") == JudgeWrite(True, "")
        assert judge_write(db, line, entry.id, "suggest", "Second", "", "idea") == JudgeWrite(True, "")
        assert (forms_of(db, entry), form_count(db, entry)) == before
        assert entry_hints(db, entry) == ("Maybe This", "Second")
        (first, _) = _judge_rows(db, entry, "suggested")
        assert (first.origin, first.reason, first.line_id) == ("judge", "an idea", line.id)


def test_flagged_rows_stay_out_of_forms_and_hints(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        entry = _judge_entry(db, forms=(("Flagged", "flagged"),))
        assert forms_of(db, entry) == (entry.target_term,)
        assert form_count(db, entry) == 1
        assert entry_hints(db, entry) == ()


def test_judge_none_is_ok_and_writes_nothing(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db)
        assert judge_write(db, line, entry.id, "none", "", "", "") == JudgeWrite(True, "")
        assert db.query(GlossaryForm).count() == 0


def test_judge_write_on_a_missing_entry_is_refused(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        assert judge_write(db, line, 919191, "add", "Form", "", "r") == JudgeWrite(False, "entry 919191 does not exist")
        assert judge_write(db, line, 919191, "none", "", "", "") == JudgeWrite(False, "entry 919191 does not exist")
        assert db.query(GlossaryForm).count() == 0


def test_add_on_a_fixed_entry_is_refused(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db, kind="fixed")
        assert judge_write(db, line, entry.id, "add", "Form", "", "r") == JudgeWrite(False, f"entry {entry.id} is fixed")
        assert db.query(GlossaryForm).count() == 0


def test_judge_write_refuses_an_empty_form_and_an_unknown_action(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db, kind="fixed")
        assert judge_write(db, line, entry.id, "make_flexible", "  ", "", "r") == JudgeWrite(False, "the form is empty")
        assert entry.kind == "fixed"
        assert judge_write(db, line, entry.id, "frobnicate", "x", "", "r") == JudgeWrite(False, "unknown action frobnicate")
        assert db.query(GlossaryForm).count() == 0


def test_judge_write_says_which_row_it_wrote(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(type(lines[0]), lines[0].id)
        entry = _judge_entry(db, forms=(("A", "listed"), ("B", "listed"), ("C", "pending")))
        fixed = _judge_entry(db, kind="fixed", source="太郎")
        assert judge_write(db, line, entry.id, "suggest", "Idea", "", "r").wrote == "suggested"
        assert judge_write(db, line, entry.id, "suggest", "idea", "", "r").wrote == ""  # already a hint
        assert judge_write(db, line, entry.id, "add", "A", "", "r").wrote == ""  # already listed
        assert judge_write(db, line, entry.id, "add", "Fourth", "", "r").wrote == "flagged"  # the cap
        assert judge_write(db, line, fixed.id, "add", "Taro", "", "r").wrote == ""  # refused, no flag row
        assert judge_write(db, line, fixed.id, "make_flexible", "Taro", "", "r").wrote == "listed"
