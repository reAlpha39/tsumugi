from app.characters import resolve_speakers
from app.db.models import Character, JobEvent, Proposal
from app.proposals import accept
from app.translation.speaker_merge import WALK_ON, merge_held_speakers, merge_message
from app.translation.style_scope import MIN_SPEAKER_LINES, WALK_ON_NOTE
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_character, add_speaker_lines, by_kind, run_prepare_job

KEY = "鷺澤 有里栖"
TAG = "有里栖"


def character_proposal(db, key, *, is_new, status="pending", **extra):
    payload = {
        "is_new": is_new,
        "style": "Soft-spoken.",
        "held": {"name_en": "", "gender": "", "notes": ""},
        "line_count": 679,
        "sample_line_ids": [1, 2],
        **({"name": "Arisu"} if is_new else {}),
        **extra,
    }
    p = Proposal(kind="character", key=key, payload=payload, status=status, note="Agent note")
    db.add(p)
    db.flush()
    return p


def holder(db, **fields):
    char = add_character(db, KEY, aliases=[TAG], name_en="Arisu Sagisawa", gender="female", notes="Quiet.", **fields)
    big_holder_lines(db, KEY)
    return char


def big_holder_lines(db, tag):
    """A holder with enough lines to want a speaking style."""
    add_speaker_lines(db, tag, MIN_SPEAKER_LINES)
    resolve_speakers(db)


def by_key(db, key):
    db.expire_all()
    return db.query(Proposal).filter_by(kind="character", key=key).one()


def test_a_stale_new_speaker_merges_into_the_existing_proposal(db):
    holder(db)
    character_proposal(db, TAG, is_new=True)
    existing = character_proposal(db, KEY, is_new=False)
    before = dict(existing.payload)

    [(prop, action, name, old_key)] = merge_held_speakers(db)

    assert (prop.key, action, name, old_key) == (TAG, "merged", KEY, TAG)
    assert prop.status == "declined"
    assert prop.note.endswith(f" (Merged into {KEY}: the speaker is that character now)")
    assert (existing.status, existing.payload) == ("pending", before)


def test_a_stale_new_speaker_becomes_the_character_style_proposal(db):
    holder(db)
    character_proposal(db, TAG, is_new=True, judged={"verdict": "flag", "gate": "x", "runner": "name check"})

    [(prop, action, name, old_key)] = merge_held_speakers(db)

    assert (prop.key, action, name, old_key, prop.status) == (KEY, "rekeyed", KEY, TAG, "pending")
    assert prop.payload["is_new"] is False
    assert "name" not in prop.payload and "judged" not in prop.payload
    assert prop.payload["held"] == {"name_en": "Arisu Sagisawa", "gender": "female", "notes": "Quiet."}
    assert (prop.payload["style"], prop.payload["sample_line_ids"]) == ("Soft-spoken.", [1, 2])
    assert prop.note.endswith(f" (Now the speaking style for {KEY})")


def test_a_character_with_a_style_closes_the_stale_proposal(db):
    holder(db, personality_prompt="Already written.")
    character_proposal(db, TAG, is_new=True)

    [(prop, action, _, _)] = merge_held_speakers(db)

    assert (prop.key, action, prop.status) == (TAG, "merged", "declined")


def test_a_target_key_already_proposed_closes_instead(db):
    holder(db)
    character_proposal(db, TAG, is_new=True)
    rejected = character_proposal(db, KEY, is_new=False, status="rejected")

    [(prop, action, _, _)] = merge_held_speakers(db)

    assert (prop.key, action, prop.status) == (TAG, "merged", "declined")
    assert rejected.status == "rejected"


def test_a_flagged_stale_proposal_is_merged(db):
    holder(db)
    flagged = character_proposal(
        db, TAG, is_new=True, status="flagged", judged={"verdict": "flag", "gate": "x", "runner": "name check"}
    )
    flagged.note = "Agent note (Flagged by the name check: reads like Yukina)"

    [(prop, action, _, _)] = merge_held_speakers(db)

    assert (prop.key, action, prop.status) == (KEY, "rekeyed", "pending")
    assert "Flagged by" not in prop.note and prop.note.endswith(f"Agent note (Now the speaking style for {KEY})")
    assert "judged" not in prop.payload


def test_two_stale_tags_of_one_character_yield_one_proposal(db):
    holder(db)
    db.query(Character).one().aliases = [TAG, "有里"]
    character_proposal(db, TAG, is_new=True)
    character_proposal(db, "有里", is_new=True)

    actions = sorted(action for _, action, _, _ in merge_held_speakers(db))

    assert actions == ["merged", "rekeyed"]
    db.flush()


def test_an_unheld_new_speaker_is_untouched(db):
    holder(db)
    stale = character_proposal(db, "一登", is_new=True)
    before = dict(stale.payload)

    assert merge_held_speakers(db) == []
    assert (stale.key, stale.status, stale.payload) == ("一登", "pending", before)


def test_accepted_and_rejected_stale_proposals_are_untouched(db):
    holder(db)
    character_proposal(db, TAG, is_new=True, status="accepted")
    character_proposal(db, "有里", is_new=True, status="rejected")
    db.query(Character).one().aliases = [TAG, "有里"]

    assert merge_held_speakers(db) == []


def test_a_second_scan_changes_nothing(db):
    holder(db)
    character_proposal(db, TAG, is_new=True)

    assert len(merge_held_speakers(db)) == 1
    assert merge_held_speakers(db) == []


def test_a_rekeyed_proposal_accepts_onto_the_character(db):
    holder(db)
    character_proposal(db, TAG, is_new=True)
    [(prop, _, _, _)] = merge_held_speakers(db)

    accept(db, prop)

    db.expire_all()
    assert db.query(Character).one().personality_prompt == "Soft-spoken."


def test_the_scan_logs_each_merge(project_ctx):
    def setup(db):
        holder(db)
        character_proposal(db, TAG, is_new=True)
        character_proposal(db, KEY, is_new=False)

    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), setup=setup)

    with project_ctx.Session() as db:
        events = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id, kind="judged")]
        assert by_key(db, TAG).status == "declined"
    [message] = [m for m in events if TAG in m]
    assert KEY in message


def test_a_new_speaker_key_equal_to_the_holder_name_rekeys_onto_itself(db):
    holder(db)
    character_proposal(db, KEY, is_new=True)

    [(prop, action, name, old_key)] = merge_held_speakers(db)

    assert (prop.key, action, name, old_key, prop.status) == (KEY, "rekeyed", KEY, KEY, "pending")
    assert prop.payload["is_new"] is False and "name" not in prop.payload


def test_the_scan_logs_the_old_tag_of_a_rekey(project_ctx):
    def setup(db):
        add_character(db, "常坂 雪那", aliases=["雪那"])
        big_holder_lines(db, "常坂 雪那")
        character_proposal(db, "雪那", is_new=True)

    # the holder has 20 lines, so the batches would propose its style themselves; answer none so only the stale tag is left
    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind(character=lambda req: {})), setup=setup)

    with project_ctx.Session() as db:
        events = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id, kind="judged")]
    assert '"雪那": now the speaking style for 常坂 雪那' in events


def test_a_held_proposal_for_a_walk_on_holder_is_declined(db):
    add_character(db, "女の子", aliases=["少女"])
    add_speaker_lines(db, "女の子", 2)
    resolve_speakers(db)
    character_proposal(db, "少女", is_new=True)

    [(prop, action, name, old_key)] = merge_held_speakers(db)

    assert (action, name, old_key) == (WALK_ON, "女の子", "少女")
    assert prop.key == "少女" and prop.status == "declined" and WALK_ON_NOTE in prop.note


def test_a_walk_on_holder_is_declined_even_when_it_has_a_style(db):
    add_character(db, "女の子", aliases=["少女"], personality_prompt="Written.")
    character_proposal(db, "少女", is_new=True)

    [(_, action, _, _)] = merge_held_speakers(db)

    assert action == WALK_ON


def test_a_walk_on_decline_drops_the_flag_reason_from_the_note(db):
    add_character(db, "女の子", aliases=["少女"])
    flagged = character_proposal(db, "少女", is_new=True, status="flagged")
    flagged.note = "Agent note (Flagged by the name check: reads like Yukina)"

    merge_held_speakers(db)

    assert flagged.note == f"Agent note ({WALK_ON_NOTE})"


def test_a_held_proposal_for_a_big_holder_rekeys_as_before(db):
    holder(db)
    character_proposal(db, TAG, is_new=True)

    [(prop, action, _, _)] = merge_held_speakers(db)

    assert (prop.key, action, prop.status) == (KEY, "rekeyed", "pending")


def test_a_walk_on_message_names_the_tag_and_holder():
    assert merge_message("少女", WALK_ON, "女の子") == f'"少女": {WALK_ON_NOTE.lower()} (女の子)'
