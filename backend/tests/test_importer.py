import hashlib

from app.db.models import Line, Revision, ScriptFile
from app.engines.base import ExtractedFile, ExtractedMessage, ImportResult
from app.engines.kirikiri.ks_parser import Edit, ParserConfig, decode_script, parse, render_script
from app.importer import ImportSummary, apply_import

from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes


def msg(o, text):
    return ExtractedMessage(o, "narration", None, text, hashlib.sha1(text.encode()).hexdigest())


def run(db, *texts):
    return apply_import(db, ImportResult([ExtractedFile("a.ks", "sha", [msg(i, t) for i, t in enumerate(texts)])], False))


def test_an_import_reports_no_unreadable_scripts_unless_told_so():
    """Kirikiri never skips a script, so its result carries an empty list, not a shared one."""
    a, b = ImportResult([], False), ImportResult([], False)
    assert a.unreadable == []
    a.unreadable.append("x")
    assert b.unreadable == []


def test_first_import_all_new(db):
    assert run(db, "あ", "い") == ImportSummary(0, 0, 2, 0)


def test_reimport_keeps_moves_and_orphans(db):
    run(db, "あ", "い", "う")
    for line in db.query(Line): line.translation, line.status = f"T{line.source_raw}", "approved"
    s = run(db, "新", "あ", "う")  # inserted at front, "い" deleted; "う" keeps ordinal 2
    assert s == ImportSummary(kept=1, moved=1, new=1, orphaned=1)
    live = {l.source_raw: l for l in db.query(Line).filter(Line.status != "orphaned")}
    assert live["あ"].ordinal == 1 and live["あ"].translation == "Tあ"
    orphan = db.query(Line).filter_by(status="orphaned").one()
    assert orphan.source_raw == "い" and orphan.ordinal < 0 and orphan.translation == "Tい"


def test_an_orphaned_line_loses_its_term_notes(db):
    from app.db.models import GlossaryEntry, TermNote

    run(db, "あ", "い")
    entries = [GlossaryEntry(source_term=t, target_term=t) for t in ("あ", "い")]
    db.add_all(entries)
    db.flush()
    lines = {line.source_raw: line for line in db.query(Line)}
    db.add_all(TermNote(entry_id=e.id, line_id=lines[t].id, note="context") for t, e in zip(("あ", "い"), entries))
    db.flush()
    run(db, "あ")
    assert db.query(TermNote).filter_by(line_id=lines["い"].id).count() == 0
    assert db.query(TermNote).filter_by(line_id=lines["あ"].id).one().note == "context"


def test_same_ordinal_same_hash_is_kept(db):
    run(db, "あ"); assert run(db, "あ") == ImportSummary(1, 0, 0, 0)


def extracted(text, config=SAMPLE_CONFIG):
    msgs = [ExtractedMessage(r.ordinal, r.line_type, r.speaker_raw, r.body_raw, r.source_hash) for r in parse(text, config)]
    return ImportResult([ExtractedFile("a.ks", "sha", msgs)], False)


def test_full_translation_round_trip(db):  # spec 11.1: every translation comes back in its own line
    regions = parse(SAMPLE_KS, SAMPLE_CONFIG)
    edits = {r.ordinal: Edit(r.source_hash, "Saber" if r.speaker_raw else None, f"Line {r.ordinal} [[ok]") for r in regions}
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, edits))
    assert apply_import(db, extracted(out)) == ImportSummary(0, 0, 7, 0)
    assert [(l.ordinal, l.source_raw) for l in db.query(Line).order_by(Line.ordinal)] == \
        [(r.ordinal, f"Line {r.ordinal} [[ok]") for r in regions]


def test_changed_speaker_pattern_orphans_nothing(db):  # spec 11
    apply_import(db, extracted(SAMPLE_KS))
    other = ParserConfig.from_dict({**SAMPLE_CONFIG.to_dict(), "speaker_pattern": "^#(.+?)#"})
    assert apply_import(db, extracted(SAMPLE_KS, other)) == ImportSummary(7, 0, 0, 0)
    assert db.query(Line).filter_by(ordinal=0).one().speaker_raw is None


def test_swap_next_to_an_existing_orphan(db):
    # Decisions 10/11: the old orphan sits at -1; the swap's temporary ordinals must not land on it.
    run(db, "あ", "い", "う")
    assert run(db, "い", "う") == ImportSummary(0, 2, 0, 1)
    assert run(db, "う", "い", "あ") == ImportSummary(0, 2, 1, 0)  # orphans are never matched again
    live = [(l.ordinal, l.source_raw) for l in db.query(Line).filter(Line.ordinal >= 0).order_by(Line.ordinal)]
    assert live == [(0, "う"), (1, "い"), (2, "あ")]
    (orphan,) = db.query(Line).filter_by(status="orphaned")
    assert (orphan.source_raw, orphan.ordinal) == ("あ", -orphan.id)
    assert db.query(Revision).count() == 0  # import never touches translation


def test_duplicate_text_moves_to_the_nearest_old_ordinal(db):
    run(db, "あ", "x", "y", "あ")
    first, last = db.query(Line).filter_by(source_raw="あ").order_by(Line.ordinal)
    assert run(db, "x", "y", "あ") == ImportSummary(0, 3, 0, 1)
    assert (last.ordinal, first.status) == (2, "orphaned")


def test_file_moved_to_another_folder_keeps_its_lines(db):  # e.g. patch2.xp3 ships first.ks at the root
    apply_import(db, ImportResult([ExtractedFile("scenario/A.ks", "sha", [msg(0, "あ"), msg(1, "い")])], False))
    for line in db.query(Line): line.translation, line.status = f"T{line.source_raw}", "approved"
    before = {l.id: l.translation for l in db.query(Line)}
    s = apply_import(db, ImportResult([ExtractedFile("a.ks", "sha2", [msg(0, "あ"), msg(1, "い")])], False))
    assert s == ImportSummary(2, 0, 0, 0)
    assert {l.id: l.translation for l in db.query(Line)} == before
    (script,) = db.query(ScriptFile)
    assert (script.relative_path, script.source_sha256) == ("a.ks", "sha2")


def test_file_missing_from_reimport_orphans_its_lines(db):
    run(db, "あ")
    assert apply_import(db, ImportResult([ExtractedFile("b.ks", "sha", [msg(0, "い")])], False)) == ImportSummary(0, 0, 1, 1)


def test_reimport_writes_the_font_size_onto_kept_and_new_lines(db):
    def run_sized(*pairs):
        messages = [
            ExtractedMessage(i, "narration", None, t, hashlib.sha1(t.encode()).hexdigest(), size)
            for i, (t, size) in enumerate(pairs)
        ]
        return apply_import(db, ImportResult([ExtractedFile("a.ks", "sha", messages)], False))

    run_sized(("あ", None))
    assert [l.font_size for l in db.query(Line)] == [None]

    assert run_sized(("あ", 45), ("い", 36)) == ImportSummary(kept=1, moved=0, new=1, orphaned=0)

    assert {l.source_raw: l.font_size for l in db.query(Line)} == {"あ": 45, "い": 36}
