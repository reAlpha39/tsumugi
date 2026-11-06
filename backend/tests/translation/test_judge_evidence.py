from app.db.models import GlossaryEntry, GlossaryForm, Line, ScriptFile
from app.translation.judge_evidence import judge_evidence
from app.translation.names import EMPTY

TERM = "あたしちゃん様"


def _entry(db, kind="flexible"):
    entry = GlossaryEntry(id=12, source_term=TERM, target_term="Atashi-chan-sama", kind=kind)
    db.add(entry)
    db.flush()
    db.add(GlossaryForm(entry_id=entry.id, text="the great me", when_note="boasting", status="listed", origin="owner"))
    return entry


def _files(db, count):
    files = [ScriptFile(relative_path=f"s{i}.ks", source_sha256="x") for i in range(count)]
    db.add_all(files)
    db.flush()
    return [f.id for f in files]


def _line(db, file_id, ordinal, translation, *, status="accepted", source=TERM + "が来た"):
    line = Line(file_id=file_id, ordinal=ordinal, line_type="dialogue", source_raw=source, source_hash="h",
                translation=translation, status=status)
    db.add(line)
    db.flush()
    return line


def _five_and_one(db):
    first, second = _files(db, 2)
    atashi = [_line(db, first, i, f"Atashi-chan-sama {i}") for i in range(3)]
    atashi += [_line(db, second, i, f"Atashi-chan-sama again {i}") for i in range(2)]
    great = _line(db, second, 9, "The great me is here")
    return atashi, great


def test_evidence_counts_each_form_and_shows_three_lines_from_different_scenes(db):
    entry = _entry(db)
    atashi, great = _five_and_one(db)
    text = judge_evidence(db, [entry], [])
    assert text.startswith(f"{TERM} (entry 12, flexible)")
    assert "Atashi-chan-sama: 5 accepted lines" in text
    assert "the great me: 1 accepted line\n" in text + "\n"
    samples = [row for row in text.splitlines() if row.startswith("- #")]
    assert len(samples) == 3
    assert f"- #{atashi[0].id} {TERM}が来た → Atashi-chan-sama 0" in samples
    first_file, second_file = atashi[0].file_id, great.file_id
    assert {int(row.split("#")[1].split()[0]) for row in samples[:2]} == {atashi[0].id, atashi[3].id}
    assert first_file != second_file


def test_evidence_ignores_lines_that_are_not_accepted_or_lack_the_term(db):
    entry = _entry(db)
    (file_id,) = _files(db, 1)
    _line(db, file_id, 0, "Atashi-chan-sama", status="drafted")
    _line(db, file_id, 1, "Atashi-chan-sama", source="別の言葉")
    assert judge_evidence(db, [entry], []).endswith("no accepted lines yet")


def test_evidence_leaves_out_the_lines_being_judged(db):
    entry = _entry(db)
    atashi, great = _five_and_one(db)
    text = judge_evidence(db, [entry], [atashi[0].id, great.id])
    assert "Atashi-chan-sama: 4 accepted lines" in text
    assert "the great me: 0 accepted lines" in text
    assert f"#{atashi[0].id} " not in text and f"#{great.id} " not in text


def test_evidence_on_a_new_term_says_it_is_thin(db):
    entry = _entry(db)
    assert judge_evidence(db, [entry], []) == f"{TERM} (entry 12, flexible)\nno accepted lines yet"


def test_evidence_cuts_each_side_of_a_sample_at_150_characters(db):
    entry = _entry(db, kind="fixed")
    (file_id,) = _files(db, 1)
    _line(db, file_id, 0, "Atashi-chan-sama " + "x" * 300, source=TERM + "あ" * 300)
    (sample,) = [row for row in judge_evidence(db, [entry], []).splitlines() if row.startswith("- #")]
    japanese, english = sample.split(" → ")
    assert len(english) == 150 and len(japanese.split(" ", 2)[2]) == 150


def test_evidence_counts_only_a_flexible_entrys_listed_and_pending_forms(db):
    entry = _entry(db)
    db.add(GlossaryForm(entry_id=entry.id, text="yours truly", status="suggested", origin="judge"))
    _five_and_one(db)
    assert "yours truly" not in judge_evidence(db, [entry], [])


def test_no_entries_is_none(db):
    assert judge_evidence(db, [], []) == EMPTY
