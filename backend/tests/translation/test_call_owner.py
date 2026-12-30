import pytest

from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, JobEvent, Line, Proposal, ScriptFile
from app.proposals import accept, rollback
from app.translation.call_owner import link_call_owners
from app.translation.runners import Reply
from tests.fakes import PrepareRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_character, propose_all, run_prepare_job


def _entry(db, term="いっくん", english="Ikkun", category="other", **fields):
    entry = GlossaryEntry(source_term=term, target_term=english, category=category, **fields)
    db.add(entry)
    db.flush()
    return entry


def _script(db, *rows, path="f.ks"):
    """Each row is (character or None, source[, line type]); a line of None is narration unless it says otherwise."""
    script = ScriptFile(relative_path=path, source_sha256="t")
    db.add(script)
    db.flush()
    for ordinal, (who, source, *kind) in enumerate(rows):
        db.add(Line(file_id=script.id, ordinal=ordinal, line_type=kind[0] if kind else ("dialogue" if who else "narration"),
                    character_id=who.id if who else None, source_raw=source, source_hash=f"{path}{ordinal}"))
    db.flush()


@pytest.fixture
def cast(db):
    return {name: add_character(db, name) for name in ("一登", "二乃", "有里栖")}


def _calls(caller, answerer, n, term="いっくん", start=0):
    return [row for i in range(start, start + n) for row in ((caller, f"「{term}、その{i}」"), (answerer, f"「答え{i}」"))]


def _link(db):
    return link_call_owners(db, SAMPLE_CONFIG)


def test_the_one_who_answers_five_calls_gets_the_entry(db, cast):
    entry = _entry(db)
    _script(db, *_calls(cast["二乃"], cast["一登"], 5))
    (link,) = _link(db)
    assert (link.term, link.name, link.answers, link.calls) == ("いっくん", "一登", 5, 5)
    assert (entry.category, entry.character_id, entry.link_settled) == ("person", cast["一登"].id, True)


def test_four_calls_are_too_few(db, cast):
    entry = _entry(db)
    _script(db, *_calls(cast["二乃"], cast["一登"], 4))
    assert _link(db) == []
    assert (entry.category, entry.character_id, entry.link_settled) == ("other", None, False)


@pytest.mark.parametrize("own, other, linked", [(7, 3, True), (6, 4, False)])
def test_seven_of_ten_answers_are_enough(db, cast, own, other, linked):
    _entry(db)
    _script(db, *_calls(cast["二乃"], cast["一登"], own), *_calls(cast["二乃"], cast["有里栖"], other, start=own))
    assert bool(_link(db)) is linked


def test_who_says_the_term_is_not_its_owner(db, cast):
    _entry(db)
    _script(db, *_calls(cast["二乃"], cast["一登"], 6), (cast["一登"], "「さっきのいっくんの話だけど」"))
    assert _link(db) == []


@pytest.mark.parametrize("line", ["「いっくんは{}だよ」", "（いっくん、{}かな）"])
def test_talk_about_the_person_and_thoughts_are_no_calls(db, cast, line):
    _entry(db)
    rows = [row for i in range(6) for row in ((cast["二乃"], line.format(i)), (cast["一登"], f"「答え{i}」"))]
    _script(db, *rows)
    assert _link(db) == []


def test_an_untagged_answer_is_not_credited_to_the_next_speaker(db, cast):
    _entry(db)
    rows = [row for i in range(6) for row in
            ((cast["二乃"], f"「いっくん、その{i}」"), (None, f"「ん？{i}」"), (cast["有里栖"], f"「わたしも{i}」"))]
    _script(db, *rows)
    assert _link(db) == []


def test_a_mask_tag_and_a_group_answer_for_nobody(db, cast):
    mask, group = add_character(db, "？？？"), add_character(db, "一登・二乃")
    _entry(db)
    _script(db, *_calls(cast["二乃"], mask, 6), *_calls(cast["有里栖"], group, 0), path="mask.ks")
    assert _link(db) == []
    _entry(db, "そう君", "Sou-kun")
    _script(db, *_calls(cast["有里栖"], group, 6, "そう君"), path="group.ks")
    assert _link(db) == []


def test_narration_and_the_caller_going_on_do_not_hide_the_answer(db, cast):
    _entry(db)
    rows = [row for i in range(5) for row in (
        (cast["二乃"], f"「いっくん！{i}」"), (None, "二乃が手を振る。"), (cast["二乃"], "「こっち」"), (cast["一登"], f"「今行く{i}」"))]
    _script(db, *rows)
    assert [link.name for link in _link(db)] == ["一登"]


def test_an_answer_after_the_window_or_in_the_next_file_does_not_count(db, cast):
    _entry(db)
    far = [(None, "風が吹く。")] * 6
    _script(db, *[row for i in range(5) for row in ((cast["二乃"], f"「いっくん、{i}」"), *far, (cast["一登"], f"「答え{i}」"))])
    for i in range(5):
        _script(db, (cast["二乃"], f"「いっくん、終わり{i}」"), path=f"a{i}.ks")
    assert _link(db) == []


def test_a_scene_stored_twice_counts_once(db, cast):
    _entry(db)
    for path in ("a.ks", "b.ks"):
        _script(db, *_calls(cast["二乃"], cast["一登"], 3), path=path)
    assert _link(db) == []


def test_a_surname_the_family_shares_goes_to_the_one_who_is_called(db, cast):
    for given in ("元", "零次"):
        add_character(db, f"常坂 {given}")
    entry = _entry(db, "常坂君", "Tokisaka-kun", "person")
    _script(db, *_calls(cast["有里栖"], cast["一登"], 5, "常坂君"))
    assert [link.term for link in _link(db)] == ["常坂君"]
    assert entry.character_id == cast["一登"].id


@pytest.mark.parametrize("term, category, fields", [
    ("二乃ちゃん", "person", {}),  # one owner by name
    ("いっくん", "other", {"link_settled": True}),  # the owner removed the link
    ("学園", "other", {}),  # no form of address
    ("桜さん", "location", {}),
    ("神様", "concept", {}),
])
def test_entries_that_are_left_alone(db, cast, term, category, fields):
    entry = _entry(db, term, "X", category, **fields)
    _script(db, *_calls(cast["有里栖"], cast["一登"], 6, term))
    assert _link(db) == []
    assert (entry.category, entry.character_id) == (category, None)


def test_a_link_the_owner_set_stays(db, cast):
    entry = _entry(db, category="person", character_id=cast["有里栖"].id)
    _script(db, *_calls(cast["二乃"], cast["一登"], 6))
    assert _link(db) == [] and entry.character_id == cast["有里栖"].id


@pytest.mark.parametrize("status", ["pending", "flagged"])
def test_a_waiting_proposal_gets_the_owner_and_the_reason(db, cast, status):
    prop = Proposal(kind="glossary", key="いっくん", status=status, note="A nickname.",
                    payload={"english": "Ikkun", "category": "other", "kind": "flexible"})
    db.add(prop)
    _script(db, *_calls(cast["二乃"], cast["一登"], 5))
    assert [link.term for link in _link(db)] == ["いっくん"]
    assert prop.payload == {"english": "Ikkun", "category": "person", "kind": "flexible", "character_id": cast["一登"].id}
    assert prop.note == "A nickname. (一登 answers 5 of 5 calls)"
    assert _link(db) == []  # a second run has nothing to add


def test_a_settled_proposal_is_left_alone(db, cast):
    db.add(Proposal(kind="glossary", key="いっくん", status="rejected", payload={"english": "Ikkun", "category": "other"}))
    _script(db, *_calls(cast["二乃"], cast["一登"], 5))
    assert _link(db) == []


def _linked_proposal(db, who, category="person"):
    prop = Proposal(kind="glossary", key="いっくん", status="pending", note="",
                    payload={"english": "Ikkun", "category": category, "kind": "fixed", "character_id": who.id})
    db.add(prop)
    db.flush()
    return prop


def test_accept_writes_the_link_of_the_proposal(db, cast):
    accept(db, _linked_proposal(db, cast["一登"]))
    entry = db.query(GlossaryEntry).one()
    assert (entry.category, entry.character_id, entry.link_settled) == ("person", cast["一登"].id, True)


def test_accept_with_another_category_drops_the_link_for_good(db, cast):
    accept(db, _linked_proposal(db, cast["一登"]), {"category": "other"})
    entry = db.query(GlossaryEntry).one()
    assert (entry.category, entry.character_id, entry.link_settled) == ("other", None, True)


def test_accept_after_the_character_was_deleted_leaves_the_entry_open(db, cast):
    prop = _linked_proposal(db, cast["一登"])
    db.delete(cast["一登"])
    accept(db, prop)
    entry = db.query(GlossaryEntry).one()
    assert (entry.category, entry.character_id, entry.link_settled) == ("person", None, False)


def test_an_accepted_term_can_still_be_rolled_back_after_the_link(db, cast):
    prop = Proposal(kind="glossary", key="いっくん", status="pending", payload={"english": "Ikkun", "category": "other"})
    db.add(prop)
    accept(db, prop)
    _script(db, *_calls(cast["二乃"], cast["一登"], 5))
    assert len(_link(db)) == 1
    rollback(db, prop)
    assert db.query(GlossaryEntry).count() == 0


def test_rolling_back_the_character_opens_its_entries_again(db, cast):
    new = Proposal(kind="character", key="一登", status="accepted", payload={"is_new": True, "name": cast["一登"].name_en, "style": ""})
    db.add(new)
    entry = _entry(db, category="person", character_id=cast["一登"].id, link_settled=True)
    rollback(db, new)
    db.refresh(entry)
    assert (entry.character_id, entry.link_settled) == (None, False)


def _scene_setup(translation, extra=None):
    """Five calls of 二乃 that 一登 answers, the first one translated with "you"."""

    def setup(db):
        for name in ("一登", "二乃"):
            db.add(Character(name_jp=name, name_en=name))
        for line in db.query(Line).order_by(Line.ordinal):
            line.speaker_raw = "一登" if line.ordinal % 2 else "二乃"
        resolve_speakers(db)
        db.query(Line).filter_by(ordinal=0).one().translation = translation
        if extra:
            extra(db)

    return setup


ROWS = [("f.ks", source, None) for i in range(5) for source in (f"「いっくん、その{i}」", f"「答え{i}」")]


def test_a_rescan_links_the_entry_logs_it_and_checks_its_lines_again(project_ctx):
    def stopped(db):
        db.add(GlossaryEntry(source_term="いっくん", target_term="Ikkun"))
        line = db.query(Line).filter_by(ordinal=0).one()
        line.status, line.qc_status = "drafted", "warning"
        line.qc_issues = [{"rule": "GLOSSARY_CONSISTENCY", "message": "old", "severity": "warning", "key": ""}]

    job = run_prepare_job(project_ctx, ROWS, PrepareRunner(propose_all), setup=_scene_setup('"Hey, is that yours?"', stopped))
    with project_ctx.Session() as db:
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id)]
        entry, line = db.query(GlossaryEntry).one(), db.query(Line).filter_by(ordinal=0).one()
        assert job.status == "done" and entry.category == "person"
        assert db.get(Character, entry.character_id).name_jp == "一登"
        assert (line.qc_status, line.qc_issues) == ("clean", [])
    assert 'Linked "いっくん" to 一登, who answers 5 of 5 calls.' in messages


def test_the_judge_cannot_refile_a_term_the_step_linked(project_ctx):
    scan = PrepareRunner(lambda req: {n: Reply("Ikkun", "why", {"category": "other"}) for n in req.line_ids})
    judge = PrepareRunner(lambda req: {n: Reply("a title", "", {"verdict": "edit", "english": "Ikkun", "category": "other"})
                                       for n in req.line_ids})
    run_prepare_job(project_ctx, ROWS, scan, setup=_scene_setup('"Ikkun!"'), judge=judge)
    with project_ctx.Session() as db:
        entry = db.query(GlossaryEntry).filter_by(source_term="いっくん").one()
        assert (entry.target_term, entry.category, entry.link_settled) == ("Ikkun", "person", True)
        assert db.get(Character, entry.character_id).name_jp == "一登"
