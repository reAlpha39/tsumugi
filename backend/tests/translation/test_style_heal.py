from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, JobEvent, Proposal
from app.translation.runners import Reply
from app.translation.style_heal import decline_walk_on_styles, heal_inputs, heal_reason
from app.translation.style_scope import MIN_SPEAKER_LINES, WALK_ON_NOTE
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_character, add_speaker_lines, by_kind, run_prepare_job
from app.translation.style_judge import UNKNOWN_NAME
from tests.translation.test_style_judge import STYLE_OPENING, judge_of, style_requests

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


# ---- the heal after the style judge (items 1 and 2) ----

OKURA_FLAG = {"reason": "Uses the unlisted nickname 'Okura'.", "verdict": "flag", "runner": "judge", "labeled": True, "waiting": ["Okura"]}
ACCEPTED = {"verdict": "accept", "reason": "fits", "runner": "judge"}
OKURA = ("オクラ", "Okura")
BIG_FIELDS = {"name_en": "Arisu Sagisawa", "given_en": "Arisu", "family_en": "Sagisawa"}


def heal_setup(*, status="flagged", judged=None, have_style="", edited=(), glossary=(), mixed=False, key=BIG, **payload):
    """One big character with one style proposal; `mixed` puts another speaker's line among its samples."""

    def setup(db):
        char = add_character(db, key, personality_prompt=have_style, user_edited_fields=list(edited), **BIG_FIELDS)
        own = add_speaker_lines(db, key, MIN_SPEAKER_LINES)
        resolve_speakers(db)
        ids = [own[0].id]
        if mixed:
            ids.append(add_speaker_lines(db, "他人", 1)[0].id)
        for source, target in glossary:
            db.add(GlossaryEntry(source_term=source, target_term=target))
        note = "Agent note" + (" (Flagged by the judge: old)" if status == "flagged" else " (Accepted by the judge: old)" if status == "accepted" else "")
        p = character_proposal(db, key, status=status, note=note, sample_line_ids=ids, **payload)
        if judged is not None:
            p.payload = {**p.payload, "judged": judged}
        assert char.id

    return setup


def heal(ctx, judge, **kw):
    return run_prepare_job(ctx, [], PrepareRunner(by_kind()), judge=judge, setup=heal_setup(**kw))


def again(ctx, judge):
    return run_prepare_job(ctx, [], PrepareRunner(by_kind()), judge=judge)


def prop_of(ctx, key=BIG):
    with ctx.Session() as db:
        p = db.query(Proposal).filter_by(kind="character", key=key).one()
        db.expunge(p)
        return p


def holds(ctx, key=BIG):
    with ctx.Session() as db:
        return db.query(Character).filter_by(name_jp=key).one().personality_prompt


def test_a_flag_waiting_for_okura_is_asked_once_okura_is_known(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[OKURA])
    assert len(style_requests(judge)) == 1
    p = prop_of(project_ctx)
    assert p.status == "accepted" and holds(project_ctx) == STYLE
    assert "Flagged by" not in p.note and p.note.endswith("(Accepted by the judge: fine)")
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_flag_waiting_for_an_unknown_name_is_not_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged=OKURA_FLAG)
    assert style_requests(judge) == [] and prop_of(project_ctx).status == "flagged"


def test_a_flag_that_waits_for_nothing_and_is_labeled_is_never_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged={**OKURA_FLAG, "reason": "Two voices; 'Okura' is fine.", "waiting": []}, glossary=[OKURA], mixed=True)
    assert style_requests(judge) == []


def test_a_flag_again_quoting_only_known_names_is_not_asked_again(project_ctx):
    flag_again = {"text": "Two voices; 'Okura' is fine.", "verdict": "flag"}
    judge = judge_of({BIG: flag_again})
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[OKURA])
    p = prop_of(project_ctx)
    assert p.status == "flagged" and p.payload["judged"]["waiting"] == [] and p.note.count("(Flagged by") == 1
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_cleaning_fairy_waits_for_the_whole_name(project_ctx):
    flag = {**OKURA_FLAG, "reason": "Names 'Cleaning Fairy-san'.", "waiting": ["Cleaning Fairy-san"]}
    judge = judge_of()
    heal(project_ctx, judge, judged=flag, glossary=[("フェアリー", "Fairy")])
    assert style_requests(judge) == []
    with project_ctx.Session() as db:
        db.add(GlossaryEntry(source_term="クリーニング・フェアリー", target_term="Cleaning Fairy"))
        db.commit()
    second = judge_of()
    again(project_ctx, second)
    assert len(style_requests(second)) == 1


def test_an_old_gate_flag_is_asked_once_the_name_is_known(project_ctx):
    old = {"verdict": "flag", "reason": "doubt", "runner": "judge", "gate": f"{UNKNOWN_NAME}: Kazuto-kun"}
    judge = judge_of()
    heal(project_ctx, judge, judged=old, glossary=[("一登", "Kazuto")])
    assert len(style_requests(judge)) == 1


def gated(name, *quoted):
    return {**OKURA_FLAG, "reason": "Too short.", "gate": f"{UNKNOWN_NAME}: {name}", "gate_name": name, "waiting": [name, *quoted]}


def test_a_gate_flag_on_a_known_name_with_a_sibling_word_is_asked_once(project_ctx):
    style = 'Calls out "Arisu-onee-chan".'
    judge = judge_of({BIG: {"text": "Keeps the full form.", "verdict": "edit", "style": style}})
    heal(project_ctx, judge, judged=gated("Arisu-onee-chan", "Arisu-nee"))
    assert len(style_requests(judge)) == 1
    assert prop_of(project_ctx).status == "accepted" and holds(project_ctx) == style
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_gate_flag_waits_only_for_the_name_the_gate_refused(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged=gated("Arisu-onee-chan", "Kazuto-kun", "his"))
    assert len(style_requests(judge)) == 1 and prop_of(project_ctx).status == "accepted"


def test_a_re_ask_that_names_an_unknown_brother_stays_flagged_and_is_not_asked_again(project_ctx):
    edit = {"text": "x", "verdict": "edit", "style": "Calls out Kazuto-onii-chan."}
    heal(project_ctx, judge_of({BIG: edit}), judged=gated("Arisu-onee-chan"))
    p = prop_of(project_ctx)
    assert p.status == "flagged" and p.payload["judged"]["waiting"] == ["Kazuto-onii-chan"]
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_flag_waiting_for_a_nickname_is_asked_once_the_glossary_has_it_whole(project_ctx):
    flag = {**OKURA_FLAG, "reason": "Uses 'Tama-chan'.", "waiting": ["Tama-chan"]}
    judge = judge_of()
    heal(project_ctx, judge, judged=flag)
    assert style_requests(judge) == []
    with project_ctx.Session() as db:
        db.add(GlossaryEntry(source_term="たまちゃん", target_term="Tama-chan"))
        db.commit()
    second = judge_of()
    again(project_ctx, second)
    assert len(style_requests(second)) == 1


def test_an_old_flag_with_no_names_is_not_asked_for_names(project_ctx):
    old = {"verdict": "flag", "reason": "doubt", "runner": "judge", "labeled": True}
    judge = judge_of()
    heal(project_ctx, judge, judged=old, glossary=[OKURA])
    assert style_requests(judge) == []


def test_a_judge_accepted_style_with_a_neighbour_line_is_asked_once(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    assert len(style_requests(judge)) == 1
    assert prop_of(project_ctx).payload["judged"]["labeled"] is True
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_judge_accepted_style_with_only_its_own_lines_is_not_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE)
    assert style_requests(judge) == []


def test_a_flag_reply_rolls_back_a_judge_accepted_style(project_ctx):
    judge = judge_of({BIG: {"text": "Two voices fit.", "verdict": "flag"}})
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    p = prop_of(project_ctx)
    assert holds(project_ctx) == "" and p.status == "flagged"
    assert p.note.count("(Flagged by") == 1 and "Accepted by" not in p.note


def test_an_edit_reply_updates_style_and_payload_and_roll_back_still_works(project_ctx, db):
    judge = judge_of({BIG: {"text": "Curter.", "verdict": "edit", "style": "Curt."}})
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    p = prop_of(project_ctx)
    assert holds(project_ctx) == "Curt." and p.payload["style"] == "Curt." and p.status == "accepted"
    assert p.note.count("Accepted by the judge") == 1 and p.note.endswith("(Accepted by the judge: Curter.)")
    with project_ctx.Session() as s:
        from app.proposals import rollback

        rollback(s, s.get(Proposal, p.id))
        s.commit()
    assert holds(project_ctx) == ""


def test_heal_accept_leaves_no_flag_part_in_the_note(project_ctx):
    heal(project_ctx, judge_of(), judged=OKURA_FLAG, glossary=[OKURA])
    assert "(Flagged by" not in prop_of(project_ctx).note


def test_a_flag_to_flag_answer_leaves_one_flag_part(project_ctx):
    judge = judge_of({BIG: {"text": "Still unsure.", "verdict": "flag"}})
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[OKURA])
    assert prop_of(project_ctx).note.count("(Flagged by") == 1


def test_owner_decisions_are_never_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, edited=["personality_prompt"], mixed=True)
    assert style_requests(judge) == []


def test_rejected_and_new_proposals_are_never_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="rejected", judged=OKURA_FLAG, glossary=[OKURA])
    assert style_requests(judge) == []


def test_an_is_new_flag_is_never_asked(db):
    character(db, BIG, MIN_SPEAKER_LINES)
    prop = character_proposal(db, BIG, status="flagged", is_new=True, judged=OKURA_FLAG)
    db.add(GlossaryEntry(source_term=OKURA[0], target_term=OKURA[1]))
    db.flush()
    characters, glossary, counts, lines = heal_inputs(db, [prop])
    holder = characters[0]
    assert heal_reason(prop, holder, characters, glossary, counts, lines) is None
    prop.payload = {**prop.payload, "is_new": False}
    assert heal_reason(prop, holder, characters, glossary, counts, lines) == "names"


def test_an_owner_edited_accepted_style_that_differs_from_the_payload_is_never_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style="Owner rewrote it.", mixed=True)
    assert style_requests(judge) == []


def test_a_name_check_flag_is_never_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged={**OKURA_FLAG, "runner": "name check"}, glossary=[OKURA])
    assert style_requests(judge) == []


def test_a_proposal_the_owner_accepted_mid_run_is_not_written(project_ctx):
    def owner_accepts(req):
        with project_ctx.Session() as db:
            p = db.query(Proposal).filter_by(kind="character", key=BIG).one()
            p.status = "accepted"
            db.query(Character).filter_by(name_jp=BIG).one().personality_prompt = "Owner's own."
            db.query(Character).filter_by(name_jp=BIG).one().user_edited_fields = ["personality_prompt"]
            db.commit()

    judge = judge_of()
    real = judge.translate
    judge.translate = lambda req, **kw: (owner_accepts(req), real(req, **kw))[1] if req.system.startswith(STYLE_OPENING) else real(req, **kw)
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[OKURA])
    p = prop_of(project_ctx)
    assert holds(project_ctx) == "Owner's own." and p.payload["judged"] == OKURA_FLAG


def test_heal_counts_add_to_the_first_pass(project_ctx):
    def setup(db):
        heal_setup(judged=OKURA_FLAG, glossary=[OKURA])(db)
        add_character(db, "倉嶋 蘭", name_en="Ran Kurashima", given_en="Ran", family_en="Kurashima")
        add_speaker_lines(db, "倉嶋 蘭", MIN_SPEAKER_LINES)
        resolve_speakers(db)
        character_proposal(db, "倉嶋 蘭")

    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge_of(), setup=setup)
    assert job.summary["style_judge"]["asked"] == 2 and job.summary["style_judge"]["accepted"] == 2
    with project_ctx.Session() as db:
        messages = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id)]
    assert f'Judge re-checked the style of "{BIG}" (\'Okura\' is now known): accepted: fine' in messages


def test_the_heal_request_carries_the_speaker_labels(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    assert "(context) [" in style_requests(judge)[0].user


def test_no_heal_without_a_judge_runner(project_ctx):
    heal(project_ctx, None, judged=OKURA_FLAG, glossary=[OKURA])
    assert prop_of(project_ctx).status == "flagged"


def test_the_owner_editing_the_style_mid_run_leaves_it_alone_with_a_warning(project_ctx):
    def owner_edits(req):
        with project_ctx.Session() as db:
            char = db.query(Character).filter_by(name_jp=BIG).one()
            char.personality_prompt = "Owner's own."
            char.user_edited_fields = ["personality_prompt"]
            db.commit()

    judge = judge_of({BIG: {"text": "Two voices fit.", "verdict": "flag"}})
    real = judge.translate
    judge.translate = lambda req, **kw: (owner_edits(req), real(req, **kw))[1] if req.system.startswith(STYLE_OPENING) else real(req, **kw)
    job = heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    p = prop_of(project_ctx)
    assert holds(project_ctx) == "Owner's own." and p.status == "accepted" and p.payload["judged"] == ACCEPTED
    with project_ctx.Session() as db:
        events = [(e.kind, e.message) for e in db.query(JobEvent).filter_by(job_id=job.id)]
    assert ("warning", f'Judge left the style of "{BIG}" alone: it changed since it was chosen') in events


def test_the_glossary_name_a_flag_waits_for_is_listed_past_the_cap(project_ctx):
    fillers = [(f"甲{i}", f"Filler{i}") for i in range(45)]
    judge = judge_of()
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[*fillers, OKURA])  # Okura has the highest id
    (req,) = style_requests(judge)
    assert "オクラ = Okura" in req.user


def test_a_glossary_name_a_style_uses_is_listed_past_the_cap(project_ctx):
    fillers = [(f"甲{i}", f"Filler{i}") for i in range(45)]
    judge = judge_of()
    run_prepare_job(
        project_ctx, [], PrepareRunner(by_kind()), judge=judge,
        setup=lambda db: (
            [db.add(GlossaryEntry(source_term=s, target_term=t)) for s, t in [*fillers, OKURA]],
            heal_setup(key=BIG, status="pending", style="Calls her Okura.")(db),
        ),
    )
    (req,) = style_requests(judge)
    assert "オクラ = Okura" in req.user


def test_the_heal_request_does_not_show_the_judges_earlier_verdict(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[OKURA])
    (req,) = style_requests(judge)
    assert "Reason: Agent note" in req.user and "Flagged by" not in req.user


def test_the_heal_request_does_not_show_the_judges_earlier_accept(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    (req,) = style_requests(judge)
    assert "Reason: Agent note" in req.user and "Accepted by" not in req.user


def test_a_flagged_style_decided_on_mixed_samples_is_asked_once(project_ctx):
    no_label = {k: v for k, v in OKURA_FLAG.items() if k != "labeled"}
    judge = judge_of({BIG: {"text": "Two voices fit.", "verdict": "flag"}})
    heal(project_ctx, judge, judged={**no_label, "waiting": ["Unknown"]}, mixed=True)
    assert len(style_requests(judge)) == 1
    p = prop_of(project_ctx)
    assert p.status == "flagged" and p.payload["judged"]["labeled"] is True
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


# ---- a re-ask flag that quotes only names the project knows (one-night-after field check) ----


def test_a_flag_quoting_only_a_known_given_name_keeps_an_accepted_style(project_ctx):
    judge = judge_of({BIG: {"text": "Uses the unlisted name 'Arisu-chan'.", "verdict": "flag"}})
    job = heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    p = prop_of(project_ctx)
    assert holds(project_ctx) == STYLE and p.status == "accepted"
    assert "Flagged by" not in p.note and p.note.endswith("(Accepted by the judge: old)")
    judged = p.payload["judged"]
    assert judged["verdict"] == "accept" and judged["labeled"] is True and "waiting" not in judged
    assert judged["overrode"] == "Uses the unlisted name 'Arisu-chan'."
    assert job.summary["style_judge"]["accepted"] == 1 and job.summary["style_judge"]["flagged"] == 0
    assert any(KNOWN_REASON.format("'Arisu-chan'") in m for m in logs_of(project_ctx, job))
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_flag_quoting_a_known_family_name_keeps_an_accepted_style(project_ctx):
    judge = judge_of({BIG: {"text": "'Sagisawa-san' is not listed.", "verdict": "flag"}})
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    assert holds(project_ctx) == STYLE and prop_of(project_ctx).status == "accepted"


def test_a_flag_quoting_an_unknown_name_still_rolls_back_an_accepted_style(project_ctx):
    judge = judge_of({BIG: {"text": "Names 'Okura', who is not listed.", "verdict": "flag"}})
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    p = prop_of(project_ctx)
    assert holds(project_ctx) == "" and p.status == "flagged" and p.payload["judged"]["waiting"] == ["Okura"]


def test_the_style_judge_prompt_counts_a_name_part_as_listed():
    from app.translation.style_judge import JUDGE_STYLE_SYSTEM

    assert "given or family name" in JUDGE_STYLE_SYSTEM and "Nana-chan" in JUDGE_STYLE_SYSTEM


def test_a_two_voices_flag_quoting_known_names_still_rolls_back_an_accepted_style(project_ctx):
    judge = judge_of({BIG: {"text": "Two voices; 'Arisu' and 'Sagisawa' both speak.", "verdict": "flag"}})
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    assert holds(project_ctx) == "" and prop_of(project_ctx).status == "flagged"


def test_the_field_check_reasons_count_as_known_name_flags():
    from app.translation.style_judge import known_names_only

    nana = Character(name_jp="深山 ナナ", name_en="Nana Miyama", given_en="Nana", family_en="Miyama")
    tsukiko = Character(name_jp="久保寺 月子", name_en="Tsukiko Kubodera", given_en="Tsukiko", family_en="Kubodera")
    chars = [nana, tsukiko]
    assert known_names_only("The address form 'Nana-chan' is absent from Known characters and Glossary.", chars, []) == ["Nana-chan"]
    assert known_names_only("The register shift fits, but 'Miyama-san' is absent from the approved names and glossary.", chars, []) == ["Miyama-san"]
    assert known_names_only("'Kubodera-san' is not listed.", chars, []) == ["Kubodera-san"]
    assert known_names_only("'Okura' is not listed.", chars, []) == []


def test_the_style_request_lists_given_and_family_english(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, status="accepted", judged=ACCEPTED, have_style=STYLE, mixed=True)
    assert f"{BIG} = Arisu Sagisawa (given Arisu, family Sagisawa)" in style_requests(judge)[0].user


# ---- old flags that named only known people: the `known_names` heal ----

KNOWN_REASON = "Its only objection named known names ({})."
JOB10 = "The address form 'Arisu-chan' is absent from Known characters and Glossary."
KN_FLAG = {"verdict": "flag", "reason": JOB10, "runner": "judge", "labeled": True, "waiting": []}


def logs_of(ctx, job):
    with ctx.Session() as db:
        return [e.message for e in db.query(JobEvent).filter_by(job_id=job.id)]


def test_a_known_names_flag_is_asked_once_and_an_accept_restores_the_style(project_ctx):
    judge = judge_of()
    job = heal(project_ctx, judge, judged=KN_FLAG)
    assert len(style_requests(judge)) == 1
    p = prop_of(project_ctx)
    assert p.status == "accepted" and holds(project_ctx) == STYLE
    assert f'Judge re-checked the style of "{BIG}" (\'Arisu-chan\' is known): accepted: fine' in logs_of(project_ctx, job)
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_second_known_names_flag_is_overridden(project_ctx):
    judge = judge_of({BIG: {"text": JOB10, "verdict": "flag"}})
    job = heal(project_ctx, judge, judged=KN_FLAG)
    p = prop_of(project_ctx)
    assert p.status == "accepted" and holds(project_ctx) == STYLE
    assert p.note.endswith(f"(Accepted by the judge: {KNOWN_REASON.format(chr(39) + 'Arisu-chan' + chr(39))})")
    assert "absent" not in p.note and p.payload["judged"]["overrode"] == JOB10
    judged = p.payload["judged"]
    assert judged["verdict"] == "accept" and judged["labeled"] is True and "waiting" not in judged
    assert job.summary["style_judge"]["accepted"] == 1 and job.summary["style_judge"]["flagged"] == 0
    reason = KNOWN_REASON.format("'Arisu-chan'")
    assert f'Judge re-checked the style of "{BIG}" (\'Arisu-chan\' is known): accepted: {reason}' in logs_of(project_ctx, job)


def test_a_known_names_re_ask_edit_is_applied(project_ctx):
    heal(project_ctx, judge_of({BIG: {"text": "Curter.", "verdict": "edit", "style": "Curt."}}), judged=KN_FLAG)
    assert prop_of(project_ctx).status == "accepted" and holds(project_ctx) == "Curt."


def test_a_known_names_re_ask_flagged_for_two_voices_stays_flagged_and_is_not_asked_again(project_ctx):
    judge = judge_of({BIG: {"text": "Two voices; 'Arisu' and 'Sagisawa' both speak.", "verdict": "flag"}})
    heal(project_ctx, judge, judged=KN_FLAG)
    assert prop_of(project_ctx).status == "flagged" and holds(project_ctx) == ""
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_mixed_objection_in_another_sentence_is_not_overridden(project_ctx):
    judge = judge_of({BIG: {"text": "The heroine's warmth is absent; she calls him 'Arisu-chan'.", "verdict": "flag"}})
    heal(project_ctx, judge, judged=KN_FLAG)
    assert prop_of(project_ctx).status == "flagged"


def test_a_known_names_flag_on_a_style_naming_an_unknown_person_gets_the_gate(project_ctx):
    style = "Brisk; calls him Foo-kun."
    judge = judge_of({BIG: {"text": JOB10, "verdict": "flag"}})
    heal(project_ctx, judge, judged=KN_FLAG, style=style)
    p = prop_of(project_ctx)
    assert p.status == "flagged" and p.payload["judged"]["gate"] == f"{UNKNOWN_NAME}: Foo-kun"
    second = judge_of()
    again(project_ctx, second)
    assert style_requests(second) == []


def test_a_first_pass_known_names_flag_is_accepted_without_a_heal_call(project_ctx):
    judge = judge_of({BIG: {"text": JOB10, "verdict": "flag"}})
    heal(project_ctx, judge, status="pending")
    assert len(style_requests(judge)) == 1
    p = prop_of(project_ctx)
    assert p.status == "accepted" and holds(project_ctx) == STYLE and p.payload["judged"]["overrode"] == JOB10


def test_a_names_re_ask_answered_with_a_known_names_flag_is_accepted(project_ctx):
    judge = judge_of({BIG: {"text": "'Okura' is not listed.", "verdict": "flag"}})
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[OKURA])
    assert prop_of(project_ctx).status == "accepted" and holds(project_ctx) == STYLE


def test_an_unusable_reply_leaves_a_known_names_flag_flagged(project_ctx):
    heal(project_ctx, judge_of({BIG: {"text": "?", "verdict": "maybe"}}), judged=KN_FLAG)
    assert prop_of(project_ctx).status == "flagged"


def test_an_owner_cleared_style_is_never_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged=KN_FLAG, edited=("personality_prompt",))
    assert style_requests(judge) == []


def test_a_gate_flag_with_a_known_names_reason_is_not_asked(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged={**KN_FLAG, "gate": f"{UNKNOWN_NAME}: Foo-kun", "gate_name": "Foo-kun", "waiting": ["Foo-kun"]})
    assert style_requests(judge) == []


def test_an_unlabeled_known_names_flag_with_mixed_samples_is_asked_once_for_its_names(project_ctx):
    judge = judge_of()
    unlabeled = {k: v for k, v in KN_FLAG.items() if k != "labeled"}
    job = heal(project_ctx, judge, judged=unlabeled, mixed=True)
    assert len(style_requests(judge)) == 1
    assert any("('Arisu-chan' is known)" in m for m in logs_of(project_ctx, job))


def test_known_names_only_is_per_sentence():
    from app.translation.style_judge import known_names_only

    arisu = Character(name_jp=BIG, name_en="Arisu Sagisawa", given_en="Arisu", family_en="Sagisawa")
    assert known_names_only(JOB10, [arisu], []) == ["Arisu-chan"]
    assert known_names_only("The heroine's warmth is absent; she calls him 'Arisu-chan'.", [arisu], []) == []
    assert known_names_only("Tone unknown; 'Arisu-chan' fits.", [arisu], []) == []
    assert known_names_only("'Arisu-chan' is missing from the list.", [arisu], []) == ["Arisu-chan"]


def test_a_gate_flag_from_a_heal_logs_the_gate(project_ctx):
    judge = judge_of({BIG: {"text": JOB10, "verdict": "flag"}})
    job = heal(project_ctx, judge, judged=KN_FLAG, style="Brisk; calls him Foo-kun.")
    assert f'Judge re-checked the style of "{BIG}" (\'Arisu-chan\' is known): flagged: {UNKNOWN_NAME}: Foo-kun (judge: {JOB10})' in logs_of(project_ctx, job)


def test_an_owner_cleared_style_blocks_the_names_path(project_ctx):
    judge = judge_of()
    heal(project_ctx, judge, judged=OKURA_FLAG, glossary=[OKURA], edited=("personality_prompt",))
    assert style_requests(judge) == []


def test_known_names_only_edges():
    from app.translation.style_judge import known_names_only

    arisu = [Character(name_jp=BIG, name_en="Arisu Sagisawa", given_en="Arisu", family_en="Sagisawa")]
    assert known_names_only("'Arisu-chan' is missing.", arisu, []) == []
    assert known_names_only("'Arisu-chan' is unknown.", arisu, []) == []
    assert known_names_only("She calls him 'Arisu-chan.' Also 'Sagisawa-san' is absent.", arisu, []) == []
    assert known_names_only("She uses 'Arisu-chan', which is not in the character's register.", arisu, []) == []
    assert known_names_only("'Arisu-chan' is not in the known names.", arisu, []) == ["Arisu-chan"]
    assert known_names_only("Uses 'Arisu-nee', which is not in Known characters or Glossary.", arisu, []) == ["Arisu-nee"]
    assert known_names_only("Uses 'Kazuto-nee', which is not in Known characters or Glossary.", arisu, []) == []
    assert known_names_only("\u2018Arisu-chan\u2019 is absent from Known characters.", arisu, []) == ["Arisu-chan"]
    assert known_names_only("'Arisu-chan' isn\u2019t listed.", arisu, []) == ["Arisu-chan"]
    assert known_names_only("'Arisu-chan' is absent", arisu, []) == ["Arisu-chan"]
