from app.characters import resolve_speakers
from app.db.models import Character, JobEvent, Proposal
from app.translation.runners import Reply
from app.translation.style_heal import decline_walk_on_styles
from app.translation.style_scope import MIN_SPEAKER_LINES, WALK_ON_NOTE
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_character, add_speaker_lines, by_kind, run_prepare_job

SMALL = "小娘"
BIG = "鷺澤 有里栖"
STYLE = "Brisk and teasing."


def character_proposal(db, key, *, status="pending", note="Agent note", **payload):
    p = Proposal(
        kind="character", key=key, status=status, note=note,
        payload={"name": "", "is_new": False, "style": STYLE, "held": {}, "line_count": 5, "sample_line_ids": [], **payload},
    )
    db.add(p)
    db.flush()
    return p


def character(db, name, lines, *, style="", edited=()):
    char = add_character(db, name, name_en="X", personality_prompt=style, user_edited_fields=list(edited))
    add_speaker_lines(db, name, lines)
    resolve_speakers(db)
    return char


def only(db, key):
    db.expire_all()
    return db.query(Proposal).filter_by(kind="character", key=key).one()


def style_of(db, name):
    db.expire_all()
    return db.query(Character).filter_by(name_jp=name).one().personality_prompt


def test_a_flagged_style_for_a_small_character_is_declined_without_a_model_call(db):
    character(db, SMALL, 5)
    character_proposal(db, SMALL, status="flagged", note="Agent note (Flagged by the judge: unsure)")

    [(prop, outcome)] = decline_walk_on_styles(db)

    assert outcome == "declined" and prop.status == "declined"
    assert prop.note == f"Agent note ({WALK_ON_NOTE})"


def test_a_pending_style_for_a_small_character_is_declined(db):
    character(db, SMALL, 5)
    character_proposal(db, SMALL)
    [(prop, outcome)] = decline_walk_on_styles(db)
    assert (outcome, prop.status) == ("declined", "declined") and prop.note.endswith(f" ({WALK_ON_NOTE})")


def test_a_judge_accepted_style_for_a_small_character_is_rolled_back_and_declined(db):
    character(db, SMALL, 5, style=STYLE)
    character_proposal(db, SMALL, status="accepted", note="Agent note (Accepted by the judge: fine)")

    [(prop, outcome)] = decline_walk_on_styles(db)

    assert outcome == "rolled back and declined" and prop.status == "declined"
    assert prop.note.endswith(f" ({WALK_ON_NOTE})") and "Accepted by the judge" not in prop.note
    assert style_of(db, SMALL) == ""


def test_an_owner_accepted_style_for_a_small_character_is_untouched(db):
    character(db, SMALL, 5, style=STYLE, edited=["personality_prompt"])
    character_proposal(db, SMALL, status="accepted")

    assert decline_walk_on_styles(db) == []
    assert only(db, SMALL).status == "accepted" and style_of(db, SMALL) == STYLE


def test_an_edited_style_refuses_the_rollback(db):
    character(db, SMALL, 5, style="Changed afterwards.")
    character_proposal(db, SMALL, status="accepted")

    [(prop, outcome)] = decline_walk_on_styles(db)

    assert outcome.startswith("refused: ") and prop.status == "accepted"
    assert style_of(db, SMALL) == "Changed afterwards."


def test_a_big_characters_proposals_are_untouched(db):
    character(db, BIG, MIN_SPEAKER_LINES)
    character_proposal(db, BIG)
    assert decline_walk_on_styles(db) == [] and only(db, BIG).status == "pending"


def test_a_new_speaker_proposal_is_left_to_the_merge(db):
    character(db, SMALL, 5)
    character_proposal(db, SMALL, is_new=True)
    assert decline_walk_on_styles(db) == [] and only(db, SMALL).status == "pending"


def test_a_proposal_for_a_missing_character_is_left_alone(db):
    character_proposal(db, SMALL)
    assert decline_walk_on_styles(db) == []


def small_setup(db):
    character(db, SMALL, 5)
    character_proposal(db, SMALL)
    character(db, "小僧", 3)
    character_proposal(db, "小僧", status="flagged")


def test_a_pending_style_for_a_small_character_never_reaches_the_judge(project_ctx):
    requests = []

    def answer(req):
        requests.append(req)
        return {1: Reply("ok", None, {"verdict": "accept"})}

    judge = PrepareRunner(answer)
    judge.name = "judge"
    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge, setup=small_setup)
    assert all(SMALL not in r.user and "小僧" not in r.user for r in requests)
    with project_ctx.Session() as db:
        assert only(db, SMALL).status == "declined"


def test_walk_on_declines_run_without_a_judge_runner(project_ctx):
    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), setup=small_setup)
    with project_ctx.Session() as db:
        assert only(db, SMALL).status == "declined" and only(db, "小僧").status == "declined"
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id)]
    assert f'Declined the style of "{SMALL}": no speaking style for a walk-on, group or mask tag' in messages


def test_walk_on_declines_are_counted(project_ctx):
    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), setup=small_setup)
    assert job.summary["walk_on_declined"] == 2


def test_the_count_is_zero_when_nothing_is_declined(project_ctx):
    def setup(db):
        character(db, BIG, MIN_SPEAKER_LINES)
        character_proposal(db, BIG)

    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), setup=setup)
    assert job.summary["walk_on_declined"] == 0
