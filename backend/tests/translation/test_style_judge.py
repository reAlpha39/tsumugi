import re

from app.db.models import Character, GlossaryEntry, Proposal
from app.translation.runners import Reply
from app.translation.style_judge import JUDGE_STYLE_SYSTEM, UNKNOWN_NAME
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_character, add_lines, by_kind, glossary_proposal, proposals, run_prepare_job

STYLE_OPENING = JUDGE_STYLE_SYSTEM.split(".")[0]
NUMBERED = re.compile(r"^(\d+)\. (.+)$", re.M)
ARISU = "鷺澤 有里栖"
ARISU_FIELDS = {"name_en": "Arisu Sagisawa", "family_en": "Sagisawa", "given_en": "Arisu"}
TOKISAKA = {"name_en": "Ichito Tokisaka", "family_en": "Tokisaka", "given_en": "Ichito"}


def judge_of(verdicts=None, *, default=None):
    """The style judge: each key answered from `verdicts` (key -> verdict fields, "text" is the reason), else `default`.
    A glossary request, when one comes, is accepted."""
    default = default or {"text": "fine", "verdict": "accept"}

    def answer(req):
        out = {}
        for n, key in NUMBERED.findall(req.user):
            fields = dict((verdicts or {}).get(key, default)) if req.system.startswith(STYLE_OPENING) else {"text": "ok", "verdict": "accept"}
            out[int(n)] = Reply(fields.pop("text"), None, fields)
        return out

    runner = PrepareRunner(answer)
    runner.name = "judge"
    return runner


def style_requests(judge):
    return [r for r in judge.requests if r.system.startswith(STYLE_OPENING)]


def seed(*, characters=((ARISU, ARISU_FIELDS),), key=ARISU, style="Brisk and teasing.", is_new=False, have_style=""):
    def setup(db):
        for name_jp, fields in characters:
            add_character(db, name_jp, **fields)
        if have_style:
            db.query(Character).filter_by(name_jp=key).one().personality_prompt = have_style
        line = add_lines(db, [("file1.ks", "はい。", "Yes.")])[0]
        db.add(
            Proposal(
                kind="character", key=key, status="pending", note="Agent note",
                payload={"name": "", "is_new": is_new, "style": style, "held": {}, "line_count": 5, "sample_line_ids": [line.id]},
            )
        )

    return setup


def go(ctx, judge, **kw):
    return run_prepare_job(ctx, [], PrepareRunner(by_kind()), judge=judge, setup=seed(**kw))


def style_of(ctx, key=ARISU):
    with ctx.Session() as db:
        c = db.query(Character).filter_by(name_jp=key).one()
        return c.personality_prompt, list(c.user_edited_fields or [])


def test_the_judge_accepts_a_style(project_ctx):
    judge = judge_of()
    job = go(project_ctx, judge)
    p = proposals(project_ctx, "character")[ARISU]
    assert p.status == "accepted" and p.note.endswith(" (Accepted by the judge: fine)")
    assert p.payload["judged"] == {"verdict": "accept", "reason": "fine", "runner": "judge"}
    style, edited = style_of(project_ctx)
    assert style == "Brisk and teasing." and "personality_prompt" not in edited
    assert job.summary["style_judge"] == {"asked": 1, "accepted": 1, "edited": 0, "flagged": 0, "failed": 0}
    (req,) = style_requests(judge)
    assert req.system == JUDGE_STYLE_SYSTEM and "Brisk and teasing." in req.user and "はい。 | Yes." in req.user


def test_the_judge_edits_a_style(project_ctx):
    job = go(project_ctx, judge_of({ARISU: {"text": "tighter", "verdict": "edit", "style": "Teasing, short sentences."}}))
    p = proposals(project_ctx, "character")[ARISU]
    assert p.status == "accepted" and p.payload["style"] == "Teasing, short sentences."
    style, edited = style_of(project_ctx)
    assert style == "Teasing, short sentences." and "personality_prompt" not in edited
    assert job.summary["style_judge"]["edited"] == 1 and job.summary["style_judge"]["accepted"] == 0


def test_an_edit_with_a_blank_style_is_unusable(project_ctx):
    job = go(project_ctx, judge_of({ARISU: {"text": "x", "verdict": "edit", "style": "  "}}))
    assert proposals(project_ctx, "character")[ARISU].status == "pending"
    assert style_of(project_ctx)[0] in ("", None) and job.summary["style_judge"]["failed"] == 1


def test_the_judge_flags_a_style(project_ctx):
    job = go(project_ctx, judge_of({ARISU: {"text": "two voices fit", "verdict": "flag"}}))
    p = proposals(project_ctx, "character")[ARISU]
    assert p.status == "flagged" and p.note.endswith("(Flagged by the judge: two voices fit)")
    assert style_of(project_ctx)[0] in ("", None) and job.summary["style_judge"]["flagged"] == 1


def test_a_style_with_an_unknown_name_is_flagged(project_ctx):
    characters = ((ARISU, ARISU_FIELDS), ("一登", {"name_en": "Ichito", "given_en": "Ichito"}))
    go(project_ctx, judge_of(), characters=characters, style="Calls him Kazuto-kun and teases.")
    p = proposals(project_ctx, "character")[ARISU]
    gate = f"{UNKNOWN_NAME}: Kazuto-kun"
    assert gate == "style names someone the project does not know: Kazuto-kun"
    assert p.status == "flagged" and p.payload["judged"]["gate"] == gate and p.payload["judged"]["verdict"] == "flag"
    assert p.note.endswith(f"(Flagged by the judge: {gate})")
    assert style_of(project_ctx)[0] in ("", None)


def test_an_edit_that_names_an_unknown_person_is_flagged(project_ctx):
    edit = {"text": "x", "verdict": "edit", "style": "Teases Kazuto-kun."}
    go(project_ctx, judge_of({ARISU: edit}))
    p = proposals(project_ctx, "character")[ARISU]
    assert p.status == "flagged" and p.payload["judged"]["gate"].endswith("Kazuto-kun")


def test_a_style_with_known_names_passes(project_ctx):
    def setup(db):
        db.add(GlossaryEntry(source_term="あたしちゃん様", target_term="Atashi-chan-sama"))
        seed(characters=((ARISU, ARISU_FIELDS), ("常坂 一登", TOKISAKA)), style="Calls him Tokisaka-senpai, and herself Atashi-chan-sama.")(db)

    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge_of(), setup=setup)
    assert proposals(project_ctx, "character")[ARISU].status == "accepted"


def test_a_new_speaker_proposal_is_never_judged(project_ctx):
    judge = judge_of()
    go(project_ctx, judge, characters=(), key="少女", is_new=True)
    assert proposals(project_ctx, "character")["少女"].status == "pending" and not style_requests(judge)


def test_a_character_that_has_a_style_is_not_overwritten(project_ctx):
    judge = judge_of()
    go(project_ctx, judge, have_style="Written by the owner.")
    assert proposals(project_ctx, "character")[ARISU].status == "pending"
    assert style_of(project_ctx)[0] == "Written by the owner." and not style_requests(judge)


def test_no_style_judge_without_a_judge_runner(project_ctx):
    job = go(project_ctx, None)
    assert proposals(project_ctx, "character")[ARISU].status == "pending" and "style_judge" not in job.summary


def test_a_judged_style_is_not_asked_again(project_ctx):
    go(project_ctx, judge_of({ARISU: {"text": "unsure", "verdict": "flag"}}))
    again = judge_of()
    go(project_ctx, again)
    assert not style_requests(again) and proposals(project_ctx, "character")[ARISU].status == "flagged"


def test_style_judge_counts_apart_from_the_glossary_judge(project_ctx):
    def setup(db):
        seed()(db)
        glossary_proposal(db, "甲乙", english="Kouotsu", sample_line_ids=[1])

    flag = {ARISU: {"text": "unsure", "verdict": "flag"}}
    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge_of(flag), setup=setup)
    assert job.summary["judge"] == {"asked": 1, "accepted": 1, "edited": 0, "flagged": 0, "failed": 0}
    assert job.summary["style_judge"] == {"asked": 1, "accepted": 0, "edited": 0, "flagged": 1, "failed": 0}


def test_the_gate_reads_honorific_names_only():
    from app.translation.style_judge import unknown_name

    known = [Character(name_jp="一登", name_en="Ichito Tokisaka", family_en="Tokisaka", given_en="Ichito")]
    entries = [GlossaryEntry(source_term="あ", target_term="Atashi-chan-sama")]
    assert unknown_name("Calls him ICHITO-kun, never Tokisaka-senpai's.", known, entries) is None
    assert unknown_name("Says Atashi-chan-sama.", known, entries) is None
    assert unknown_name("Says Atashi-chan-sama.", known, []) == "Atashi-chan-sama"
    assert unknown_name("Teases Kazuto-kun.", known, entries) == "Kazuto-kun"
    assert unknown_name("Calls him Kazuto without a suffix.", known, entries) is None
