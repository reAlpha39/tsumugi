from app.db.models import Character, GlossaryEntry, GlossaryForm, Line, Proposal, ScriptFile
from app.reference_counts import reference_counts, reference_in_use, reference_waiting


def _proposal(db, kind, key, status):
    db.add(Proposal(kind=kind, key=key, status=status, payload={}))
    db.flush()


def _entry(db, source):
    entry = GlossaryEntry(source_term=source, target_term="x", category="other")
    db.add(entry)
    db.flush()
    return entry


def _form(db, entry, status):
    db.add(GlossaryForm(entry_id=entry.id, text="y", status=status, origin="fluency"))
    db.flush()


def _lines(db, speakers):
    file = ScriptFile(relative_path="a.ks", source_sha256="h")
    db.add(file)
    db.flush()
    for i, speaker in enumerate(speakers):
        db.add(Line(file_id=file.id, ordinal=i, line_type="dialogue", speaker_raw=speaker, source_raw="s", source_hash=f"h{i}"))
    db.flush()


def test_each_tab_counts_what_waits_on_it(db):
    _proposal(db, "glossary", "常連", "pending"); _proposal(db, "glossary", "主", "flagged")
    _proposal(db, "glossary", "猫", "accepted"); _proposal(db, "style_guide", "style_guide", "pending")
    _proposal(db, "audit", "看板", "flagged"); _proposal(db, "audit", "店", "declined")
    entry = _entry(db, "叔母さん"); _form(db, entry, "pending"); _form(db, entry, "flagged"); _form(db, entry, "listed")
    counts = reference_counts(db)
    assert (counts["glossary"], counts["style_guide"], counts["audit"]) == (4, 1, 1)


def test_an_unnamed_tag_with_a_new_character_proposal_counts_once(db):
    _lines(db, speakers=["店長", "店長", "客"])
    _proposal(db, "character", "店長", "pending")
    assert reference_counts(db)["characters"] == 2  # the proposal, and 客


def test_reference_counts_skip_a_tag_with_only_orphaned_lines(db):
    _lines(db, speakers=["店長", "客"])
    db.query(Line).filter(Line.speaker_raw == "店長").one().status = "orphaned"
    db.flush()
    assert reference_counts(db)["characters"] == 1  # 客 only


def test_accept_all_reject_all_and_declined(db):
    _proposal(db, "glossary", "a", "pending"); _proposal(db, "glossary", "b", "flagged")
    _proposal(db, "character", "c", "pending"); _proposal(db, "style_guide", "style_guide", "flagged")
    _proposal(db, "glossary", "d", "declined"); _proposal(db, "character", "e", "declined"); _proposal(db, "audit", "f", "declined")
    counts = reference_counts(db)
    assert (counts["accept_all"], counts["reject_all"], counts["declined"]) == (2, 4, 2)


def test_waiting_gives_one_count_per_page(db):
    _proposal(db, "glossary", "a", "pending"); _proposal(db, "audit", "b", "flagged")
    assert reference_waiting(db) == {"glossary": 1, "characters": 0, "style_guide": 0, "audit": 1}


def test_counts_have_exactly_the_documented_keys(db):
    assert set(reference_counts(db)) == {"glossary", "characters", "style_guide", "audit", "accept_all", "reject_all", "declined"}


def test_an_open_family_name_counts_on_characters_and_reject_all_only(db):
    _proposal(db, "family_name", "常坂一登", "pending"); _proposal(db, "family_name", "八坂一登", "flagged")
    _proposal(db, "family_name", "鷺澤一登", "accepted"); _proposal(db, "family_name", "月一登", "rejected")
    counts = reference_counts(db)
    assert (counts["characters"], counts["reject_all"], counts["accept_all"]) == (2, 2, 0)
    assert sum(reference_waiting(db).values()) == 2


def test_bulk_counts_leave_person_proposals_out(db):
    _proposal(db, "glossary", "a", "pending"); _proposal(db, "character", "c", "pending")
    db.add_all([
        Proposal(kind="glossary", key="常坂", status="pending", payload={"category": "person"}),
        Proposal(kind="glossary", key="八坂", status="flagged", payload={"category": "person"}),
    ])
    db.flush()
    counts = reference_counts(db)
    assert (counts["accept_all"], counts["reject_all"], counts["characters"]) == (2, 2, 3)


def test_an_open_identity_counts_on_characters_and_reject_all_only(db):
    _proposal(db, "identity", "1-2", "pending"); _proposal(db, "identity", "3-4", "accepted")
    counts = reference_counts(db)
    assert counts["characters"] == 1 and counts["reject_all"] == 1 and counts["accept_all"] == 0


def test_context_proposal_counts_in_style_tab_and_reject_all_but_not_accept_all(db):
    _proposal(db, "context", "context", "pending"); _proposal(db, "style_guide", "style_guide", "pending")
    counts = reference_counts(db)
    assert (counts["style_guide"], counts["reject_all"], counts["accept_all"]) == (2, 2, 0)


def test_in_use_counts_what_the_pages_list(db, project):
    script = ScriptFile(relative_path="a.ks", source_sha256="x")
    db.add_all([script, Character(name_jp="a", auto_named=True), Character(name_jp="b"),
                GlossaryEntry(source_term="s", target_term="t"),
                GlossaryEntry(source_term="p", target_term="q", category="person")])
    db.flush()
    project.style_guide = "12345"
    project.routes = [{"name": "Common", "before": [], "scripts": [script.id, 9999]}]  # 9999 left the project
    db.flush()
    assert reference_in_use(db) == {"glossary": 1, "characters": 2, "auto_named": 1, "style_guide_chars": 5,
                                    "style_guide_max": 10500, "routes": 1, "route_scripts": 1}


def test_in_use_is_all_zero_but_the_limit_in_a_new_project(db):
    assert reference_in_use(db) == {"glossary": 0, "characters": 0, "auto_named": 0, "style_guide_chars": 0,
                                    "style_guide_max": 10500, "routes": 0, "route_scripts": 0}
