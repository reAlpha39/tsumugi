from app.db.models import Character, GlossaryEntry, JobEvent, Proposal
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_character, add_lines, by_kind, glossary_proposal, proposals, run_prepare_job
from tests.translation.test_prepare_judge import judge_of
from app.translation.candidates import Candidate
from app.translation.prepare import _glossary_proposal, parse_glossary_reply
from app.translation.runners import Reply

NAME = "桜来 瑞花"


def proposal_for(key, note="Recurring.", **english):
    """The Scan's proposal for `key` when the model answered "Mizuka", beside a character named NAME."""
    character = Character(name_jp=NAME, aliases=["瑞花"], **english)
    parsed = parse_glossary_reply(Reply("Mizuka", note, {"category": "name", "kind": "flexible"}))
    return _glossary_proposal(1, Candidate(key, ("kanji",), (1,)), parsed, [], {}, [character])


FULL = {"family_en": "Sakuragi", "given_en": "Mizuha", "name_en": "Sakuragi Mizuha"}


def test_a_character_key_takes_the_character_english():
    p = proposal_for("瑞花", **FULL)
    assert p.payload["english"] == "Mizuha"
    assert p.payload["kind"] == "fixed"
    assert p.note == f"Recurring. (English from character {NAME})"


def test_the_family_part_takes_the_family_english():
    assert proposal_for("桜来", **FULL).payload["english"] == "Sakuragi"


def test_an_empty_note_becomes_just_the_source_of_the_english():
    assert proposal_for("瑞花", note="", **FULL).note == f"English from character {NAME}"


def test_a_character_without_english_keeps_the_model_english():
    p = proposal_for("瑞花")
    assert p.payload["english"] == "Mizuka"
    assert p.note == "Recurring."


def test_a_term_that_is_no_character_key_keeps_the_model_english():
    assert proposal_for("別人", **FULL).payload["english"] == "Mizuka"


def seed_older_proposal(status="pending", english="Mizuka"):
    def setup(db):
        add_character(db, NAME, family_en="Sakuragi", given_en="Mizuha", name_en="Sakuragi Mizuha")
        add_lines(db, [("file1.ks", "瑞花の話", "Mizuha's story")])
        glossary_proposal(db, "瑞花", english=english, sample_line_ids=[1]).status = status

    return setup


def rescan(ctx, status="pending", **kw):
    run_prepare_job(ctx, [], PrepareRunner(by_kind()), setup=seed_older_proposal(status), **kw)
    return proposals(ctx)["瑞花"]


def test_an_older_pending_proposal_takes_the_character_english(project_ctx):
    p = rescan(project_ctx)
    assert p.payload["english"] == "Mizuha" and p.payload["kind"] == "fixed"
    assert p.payload["evidence"] == {"term_lines": 1, "form_lines": 1}
    assert p.note == f"Agent note (English from character {NAME})"


def test_an_accepted_proposal_is_never_realigned(project_ctx):
    p = rescan(project_ctx, status="accepted")
    assert p.payload["english"] == "Mizuka" and p.note == "Agent note"


def test_realigned_proposal_is_judged_with_the_character_english(project_ctx):
    p = rescan(project_ctx, judge=judge_of())
    assert p.status == "accepted" and p.payload["english"] == "Mizuha"


def test_a_realigned_given_name_proposal_is_accepted_by_the_judge(project_ctx):
    def setup(db):
        add_character(
            db, NAME, family_en="Sakuragi", given_en="Mizuha", name_en="Sakuragi Mizuha", aliases=["瑞花"],
        )
        add_lines(db, [("file1.ks", "瑞花の話", "Mizuha's story")])
        glossary_proposal(db, "瑞花", english="Mizuka", sample_line_ids=[1])

    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge_of(), setup=setup)
    p = proposals(project_ctx)["瑞花"]
    assert p.status == "accepted" and p.payload["english"] == "Mizuha"


# --- name reading conflicts (Task 4) ---

FLAGGED = "(Flagged by the name check: name reading conflicts with"


def seed_conflict(db, *, with_other=False):
    """A new speaker 一登 proposed as Kazuto beside the glossary proposal 常坂一登 = Ichito Tokisaka."""
    (line,) = add_lines(db, [("file1.ks", "常坂一登の話", "Ichito Tokisaka's story")])
    db.add(Proposal(kind="character", key="一登", status="pending", note="Speaker.", payload={
        "name": "Kazuto", "is_new": True, "style": "Brisk.", "held": {}, "line_count": 20, "sample_line_ids": [line.id]}))
    glossary_proposal(db, "常坂一登", english="Ichito Tokisaka", sample_line_ids=[line.id])
    if with_other:
        (other_line,) = add_lines(db, [("file1.ks", "別語の話", "Betsugo's story")])
        glossary_proposal(db, "別語", english="Betsugo", sample_line_ids=[other_line.id])


def scan(ctx, setup, **kw):
    run_prepare_job(ctx, [], PrepareRunner(by_kind()), setup=setup, **kw)
    return proposals(ctx, None)


def test_a_new_character_name_conflicting_with_a_full_name_proposal_is_flagged(project_ctx):
    props = scan(project_ctx, seed_conflict)
    character = proposals(project_ctx, "character")["一登"]
    glossary = props["常坂一登"]
    assert character.status == glossary.status == "flagged"
    assert character.note.endswith(f"{FLAGGED} 常坂一登 = Ichito Tokisaka)")
    assert "一登 = Kazuto" in glossary.note


def test_owner_data_is_never_flagged(project_ctx):
    def setup(db):
        add_lines(db, [("file1.ks", "常坂一登の話", "Ichito Tokisaka's story")])
        add_character(db, "一登", name_en="Kazuto")
        db.add(GlossaryEntry(source_term="常坂一登", target_term="Ichito Tokisaka"))

    scan(project_ctx, setup)
    with project_ctx.Session() as db:
        assert db.query(Proposal).filter(Proposal.status == "flagged").count() == 0
        assert db.query(JobEvent).filter(JobEvent.kind == "judged").count() == 0
        character, entry = db.query(Character).one(), db.query(GlossaryEntry).one()
        assert (character.name_jp, character.name_en) == ("一登", "Kazuto")
        assert (entry.source_term, entry.target_term) == ("常坂一登", "Ichito Tokisaka")


def test_a_pending_proposal_against_owner_data_is_flagged(project_ctx):
    def setup(db):
        (line,) = add_lines(db, [("file1.ks", "常坂一登の話", "Ichito Tokisaka's story")])
        add_character(db, "一登", name_en="Kazuto")
        glossary_proposal(db, "常坂一登", english="Ichito Tokisaka", sample_line_ids=[line.id])

    p = scan(project_ctx, setup)["常坂一登"]
    assert p.status == "flagged" and "一登 = Kazuto" in p.note
    with project_ctx.Session() as db:
        character = db.query(Character).one()
        assert (character.name_jp, character.name_en, character.aliases) == ("一登", "Kazuto", [])


def test_a_name_part_reading_conflicts_with_a_pending_address(project_ctx):
    def setup(db):
        (line,) = add_lines(db, [("file1.ks", "一登君の話", "Kazuto-kun's story")])
        add_character(db, "常坂 一登", family_en="Tokisaka", given_en="Ichito", name_en="Tokisaka Ichito")
        glossary_proposal(db, "一登君", english="Kazuto-kun", sample_line_ids=[line.id])

    p = scan(project_ctx, setup)["一登君"]
    assert p.status == "flagged" and p.note.endswith(f"{FLAGGED} 一登 = Ichito)")


def test_the_judge_is_not_asked_about_a_name_flagged_proposal(project_ctx):
    judge = judge_of()
    props = scan(project_ctx, lambda db: seed_conflict(db, with_other=True), judge=judge)
    assert props["常坂一登"].status == "flagged"
    assert proposals(project_ctx, "character")["一登"].status == "flagged"
    assert judge.requests and "常坂一登" not in judge.requests[0].user  # the glossary judge reads pending ones only
    judged = props["常坂一登"].payload["judged"]  # the later suggestion pass may add advice, never change the flag
    assert judged["suggest_asked"] is True and judged["runner"] == "name check" and judged["verdict"] == "flag"


def test_a_second_scan_does_not_flag_again(project_ctx):
    scan(project_ctx, seed_conflict)
    props = scan(project_ctx, seed_conflict)
    assert props["常坂一登"].note.count("(Flagged by the name check") == 1
    assert proposals(project_ctx, "character")["一登"].note.count("(Flagged by the name check") == 1


def test_a_judge_edit_that_conflicts_is_flagged(project_ctx):
    def setup(db):
        (line,) = add_lines(db, [("file1.ks", "二乃ちゃんの話", "Nyno-chan's story")])
        add_character(db, "二乃", name_en="Nino")
        glossary_proposal(db, "二乃ちゃん", english="Nino-chan", sample_line_ids=[line.id])

    judge = judge_of({"二乃ちゃん": {"text": "Spelling.", "verdict": "edit", "english": "Nyno-chan"}})
    p = scan(project_ctx, setup, judge=judge)["二乃ちゃん"]
    assert p.status == "flagged"
    assert p.payload["judged"]["gate"] == "name reading conflicts with 二乃 = Nino"


def test_a_pending_glossary_key_of_a_pending_new_speaker_is_a_name_reading(project_ctx):
    def setup(db):
        seed_conflict(db)
        (line,) = add_lines(db, [("file1.ks", "一登の話", "Kazuto's story")])
        glossary_proposal(db, "一登", english="Kazuto", sample_line_ids=[line.id])

    judge = judge_of()
    scan(project_ctx, setup, judge=judge)
    p = proposals(project_ctx, "glossary")["一登"]
    assert p.status == "flagged" and "常坂一登 = Ichito Tokisaka" in p.note
    with project_ctx.Session() as db:
        assert db.query(GlossaryEntry).filter_by(source_term="一登").count() == 0


def test_an_accepted_proposal_payload_is_not_a_reading(project_ctx):
    def setup(db):
        add_lines(db, [("file1.ks", "一登さんの話", "Ichito-san's story")])
        add_character(db, "一登", name_en="Ichito")
        db.add(GlossaryEntry(source_term="一登", target_term="Ichito"))
        glossary_proposal(db, "一登", english="Kazuto").status = "accepted"
        glossary_proposal(db, "一登さん", english="Ichito-san")

    p = scan(project_ctx, setup)["一登さん"]
    assert p.status == "pending"


def test_aligning_does_not_depend_on_the_plan_time_characters(project_ctx):
    from types import SimpleNamespace

    from app.db.models import Job
    from app.translation.prepare import _align_proposals

    with project_ctx.Session() as db:
        seed_older_proposal()(db)
        job = Job(stage="prepare", status="running")
        db.add(job)
        db.commit()
        job_id = job.id
    _align_proposals(SimpleNamespace(ctx=project_ctx, job_id=job_id, characters=[]))  # a snapshot without the character
    with project_ctx.Session() as db:
        assert db.query(Proposal).one().payload["english"] == "Mizuha"
        event = db.query(JobEvent).one()
        assert f"English from character {NAME}" in event.message
