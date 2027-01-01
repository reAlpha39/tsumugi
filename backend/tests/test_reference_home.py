from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import Character, GlossaryEntry, Job, Line, Proposal, ScriptFile
from app.reference_home import added, agent_note, missing_details

STARTED = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)

# The same sentences as in frontend/src/components/reference/notes.test.ts: a new one goes in both files.
APP_SENTENCES = [
    '(Accepted automatically: 5 of 5 lines say "lamp keeper".)', "(Accepted by the judge: Fine.)", "(Flagged by the judge: Two renderings.)",
    "(Flagged by the name check: Unknown name.)", "(Answered by b: a refused it.)", "(Answered with the fallback.)", "(English from character 澪)",
    "(Merged into 澪: the speaker is that character now)", "(Now the speaking style for 澪)",
    "(澪 answers 3 of 4 calls)", "(澪(幼少) answers 3 of 4 calls)",
]


def _job(db, *, audit=False, days=0, **fields):
    job = Job(stage="audit" if audit else "prepare", options={"audit" if audit else "prepare": True},
              started_at=STARTED + timedelta(days=days), **fields)
    db.add(job)
    db.flush()
    return job


@pytest.fixture
def run(db):
    return _job(db)


def _entry(db, source, target, category="place"):
    entry = GlossaryEntry(source_term=source, target_term=target, category=category)
    db.add(entry)
    db.flush()
    return entry


def _character(db, name, **fields):
    character = Character(name_jp=name, **{"aliases": [], **fields})
    db.add(character)
    db.flush()
    return character


def _speaker(db, name, lines, **fields):
    """A character and its lines, as `speaker_line_counts` counts them."""
    character = _character(db, name, **fields)
    script = ScriptFile(relative_path=f"{character.id}.ks", source_sha256="x")
    db.add(script)
    db.flush()
    db.add_all(Line(file_id=script.id, ordinal=i, line_type="dialogue", speaker_raw=name, character_id=character.id,
                    source_raw="x", source_hash="x") for i in range(lines))
    db.flush()
    return character


def _accepted(db, job, kind, key, note="", status="accepted", **payload):
    proposal = Proposal(kind=kind, key=key, note=note, status=status, payload=payload, job_id=job.id if job else None)
    db.add(proposal)
    db.flush()
    return proposal


def _rows(db):
    return [row for group in added(db) for row in group["rows"]]


@pytest.mark.parametrize("sentence", APP_SENTENCES)
def test_the_note_ends_where_the_app_begins(sentence):
    assert agent_note(f"A title (see line 4). {sentence} (Accepted by the judge: Later.)") == "A title (see line 4)."
    assert agent_note("A title (see line 4).") == "A title (see line 4)."


def test_a_source_written_without_brackets_stays():
    # the agent gave no note: this is the one reason there is
    assert agent_note("English from character 澪") == "English from character 澪"
    assert agent_note("English from character 澪 (Accepted by the judge: Fine.)") == "English from character 澪"
    assert agent_note(None) == ""


@pytest.mark.parametrize("sentence", APP_SENTENCES)
def test_a_note_that_is_only_an_app_sentence_gives_what_stands_inside(sentence):
    assert agent_note(sentence) == sentence[1:-1]


@pytest.mark.parametrize("note, why", [
    ("(Accepted by the judge: Same (both lines).)", "Accepted by the judge: Same (both lines)."),
    ("(Answered by b: a refused (twice).) (Accepted by the judge: Fine.)", "Answered by b: a refused (twice)."),
])
def test_with_nothing_of_its_own_a_note_gives_its_first_sentence(note, why):
    assert agent_note(note) == why


def test_a_term_opens_the_page_its_entry_is_on_now(db, run):
    place, person = _entry(db, "星見台", "Hoshimidai"), _entry(db, "澪ちゃん", "Mio-chan", category="person")
    _accepted(db, run, "glossary", "星見台", english="Star Hill", category="place")
    _accepted(db, run, "audit", "澪ちゃん", english="Mio", category="concept")
    [group] = added(db)
    assert [(r["page"], r["item"], r["english"]) for r in group["rows"]] == [
        ("glossary", f"e{place.id}", "Hoshimidai"), ("characters", f"e{person.id}", "Mio-chan")]


def test_the_judges_reason_shows_only_when_the_judge_added_it(db, run):
    judged = {"verdict": "accept", "reason": "All samples agree."}
    _entry(db, "a", "A"); _entry(db, "b", "B"); _entry(db, "c", "C")
    _accepted(db, run, "glossary", "a", note="From the script. (Accepted by the judge: All samples agree.)", judged=judged)
    _accepted(db, run, "glossary", "b", note="From the script.", judged=judged)  # rolled back, then accepted by the owner
    _accepted(db, run, "glossary", "c", note="From the script. (Flagged by the judge: No.)", judged=judged | {"gate": "No."})
    assert {r["japanese"]: r["why"] for r in added(db)[0]["rows"]} == {"a": "All samples agree.", "b": "From the script.", "c": "From the script."}


def test_without_a_stored_verdict_the_judges_reason_is_read_off_the_note(db, run):
    _entry(db, "a", "A")
    _accepted(db, run, "glossary", "a", note="Seen twice. (Accepted by the judge: Same (both lines).)")
    assert _rows(db)[0]["why"] == "Same (both lines)."


def test_the_newest_run_comes_first_with_its_kind_and_start(db, run):
    audit = _job(db, audit=True, days=1, status="running")  # a live run has its group
    unstarted = Job(stage="prepare", options={"prepare": True})
    db.add(unstarted)
    db.flush()
    for job, key in ((run, "a"), (audit, "b"), (unstarted, "c")):
        _entry(db, key, key.upper())
        _accepted(db, job, "glossary", key)
    _accepted(db, _job(db), "glossary", "gone")  # its only term was deleted
    groups = added(db)
    assert [(g["job_id"], g["kind"]) for g in groups] == [(unstarted.id, "prepare"), (audit.id, "audit"), (run.id, "prepare")]
    assert [g["started_at"] for g in groups] == [unstarted.created_at, STARTED + timedelta(days=1), STARTED]


@pytest.mark.parametrize("status", ["pending", "flagged", "declined", "rejected"])
def test_only_accepted_proposals_are_listed(db, run, status):
    _entry(db, "a", "A")
    _accepted(db, run, "glossary", "a", status=status)
    assert added(db) == []


def test_a_proposal_without_a_run_is_left_out(db, run):
    _entry(db, "a", "A")
    _accepted(db, None, "glossary", "a")
    assert added(db) == []


def test_a_term_needs_an_entry_with_exactly_its_text(db, run):
    _entry(db, "星見台公園", "Hoshimidai Park")
    _accepted(db, run, "glossary", "星見台")
    assert added(db) == []


def test_rows_stand_by_page_then_by_how_common_the_term_is(db, run):
    _character(db, "澪", personality_prompt="Calm.")
    _accepted(db, run, "style_guide", "style_guide", text="Keep honorifics.")
    _accepted(db, run, "character", "澪", line_count=900)
    for key, payload in (("rare", {"evidence": {"term_lines": 2}}), ("common", {"term_lines": 50}), ("middle", {"line_count": 9})):
        _entry(db, key, key)
        _accepted(db, run, "audit" if "term_lines" in payload else "glossary", key, **payload)
    assert [r["japanese"] for r in _rows(db)] == ["common", "middle", "rare", "澪", ""]


@pytest.mark.parametrize("key", ["霧島 澪", "澪"])
def test_a_character_is_found_by_name_or_alias_and_shows_what_is_held_now(db, run, key):
    c = _character(db, "霧島 澪", aliases=["澪"], name_en="Mio Kirishima", personality_prompt="Dry wit.")
    proposal = _accepted(db, run, "character", key, note="Teases.", is_new=True, name="Mio", style="Calm.")
    assert _rows(db) == [{"id": proposal.id, "page": "characters", "item": f"c{c.id}", "japanese": key,
                          "english": "Mio Kirishima", "why": "Dry wit."}]


def test_a_character_without_a_style_shows_the_note_unless_only_the_style_was_added(db, run):
    _character(db, "澪")
    _character(db, "店主")
    _accepted(db, run, "character", "澪", note="Runs the shop.", is_new=True)
    _accepted(db, run, "character", "店主", note="Polite.", is_new=False)
    _accepted(db, run, "character", "通行人", is_new=True)  # no character holds it
    assert [(r["japanese"], r["why"]) for r in _rows(db)] == [("澪", "Runs the shop.")]


def test_a_family_name_follows_the_character_it_was_given_to(db, run):
    c = _character(db, "霧島 澪", aliases=["澪"], family_en="Kirishima")
    proposal = _accepted(db, run, "family_name", "霧島澪", note="In the roll call.", character_id=c.id, name_jp="霧島 澪")
    assert _rows(db) == [{"id": proposal.id, "page": "characters", "item": f"c{c.id}", "japanese": "霧島澪",
                          "english": "Kirishima", "why": "In the roll call."}]


@pytest.mark.parametrize("reused", [False, True])
def test_a_family_name_is_left_out_when_its_character_is_gone(db, run, reused):
    if reused:  # SQLite gave the id to another character after a delete
        _character(db, "店主", id=7)
    _accepted(db, run, "family_name", "霧島澪", character_id=7, name_jp="霧島 澪")
    assert added(db) == []


def test_the_same_person_names_both_and_opens_the_first(db, run):
    a = _character(db, "澪")
    b = _character(db, "女将", aliases=["店主"])
    proposal = _accepted(db, run, "identity", "澪|店主", note="Line 12.", character_ids=[a.id, b.id], names=["澪", "店主"])
    assert _rows(db) == [{"id": proposal.id, "page": "characters", "item": f"c{a.id}", "japanese": "澪 = 店主",
                          "english": "", "why": "Line 12."}]


@pytest.mark.parametrize("ids, names", [([1, 99], ["澪", "店主"]), ([99, 2], ["澪", "店主"]), ([1, 2], ["澪", "ハル"]), ([1, 2], ["ハル", "店主"])])
def test_the_same_person_needs_both_to_still_hold_their_names(db, run, ids, names):
    _character(db, "澪", id=1)
    _character(db, "店主", id=2)
    _accepted(db, run, "identity", "pair", character_ids=ids, names=names)
    assert added(db) == []


@pytest.mark.parametrize("kind, english", [("style_guide", "Style guide"), ("context", "Context")])
@pytest.mark.parametrize("note, payload, why", [
    ("Added a rule.", {"rules": ["- Keep honorifics."]}, "Added a rule."),
    ("", {"rules": ["- Keep honorifics.", "- Short lines."]}, "Keep honorifics."),
    ("", {"text": "A school story.\nSet in spring."}, "A school story."),
    ("", {}, ""),
    ("(Answered with the fallback.)", {"rules": ["- Keep honorifics."]}, "Keep honorifics."),
    ("(Answered with the fallback.)", {}, "Answered with the fallback."),
])
def test_the_guide_is_always_there(db, run, kind, english, note, payload, why):
    proposal = _accepted(db, run, kind, kind, note=note, **payload)
    assert _rows(db) == [{"id": proposal.id, "page": "style-guide", "item": None, "japanese": "", "english": english, "why": why}]


def test_the_judges_reason_may_open_like_an_app_sentence(db, run):
    _entry(db, "a", "A")
    reason = "English from character 澪 fits."
    _accepted(db, run, "glossary", "a", note=f"Seen twice. (Accepted by the judge: {reason})", judged={"reason": reason})
    assert _rows(db)[0]["why"] == reason


def test_a_term_two_runs_accepted_stands_in_both_groups(db, run):
    audit = _job(db, audit=True, days=1)
    _entry(db, "a", "A")
    _accepted(db, run, "glossary", "a")
    _accepted(db, audit, "audit", "a")
    assert [(g["job_id"], [r["japanese"] for r in g["rows"]]) for g in added(db)] == [(audit.id, ["a"]), (run.id, ["a"])]


def test_missing_details_follow_the_rule_for_a_speaking_style(db):
    mio = _speaker(db, "澪", 20, name_en="Mio")
    _speaker(db, "凪", 19)                                   # a walk-on
    _speaker(db, "???", 50)                                  # marks
    _speaker(db, "ナレーション（店）", 50)                    # narration
    _speaker(db, "澪・店主", 50)                             # a group
    owner = _speaker(db, "店主", 30, gender="f")             # no style
    _speaker(db, "猫", 40, gender="f", personality_prompt="Short.")
    assert missing_details(db) == [
        {"id": owner.id, "name": "店主", "lacks": ["style"]}, {"id": mio.id, "name": "Mio", "lacks": ["gender", "style"]}]


def test_a_blank_gender_or_style_is_missing(db):
    c = _speaker(db, "澪", 20, gender=" ", personality_prompt="\n ")
    assert missing_details(db) == [{"id": c.id, "name": "澪", "lacks": ["gender", "style"]}]
