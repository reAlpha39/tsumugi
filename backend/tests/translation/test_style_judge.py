import re

import pytest

from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, JobEvent, Line, Proposal
from app.translation.runners import RunnerError
from app.translation.runners import Reply
from app.translation.style_scope import MIN_SPEAKER_LINES
from app.translation.style_judge import (
    JUDGE_STYLE_SYSTEM,
    UNKNOWN_NAME,
    is_known,
    label_sample,
    quoted_names,
    settle_style,
    unknown_name,
)
from tests.fakes import PrepareRunner
from tests.prepare_helpers import add_character, add_lines, add_speaker_lines, by_kind, glossary_proposal, proposals, run_prepare_job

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


def tagged_lines(db, rows):
    """Lines (tag, source, translation), tagged and resolved onto the characters, in this order."""
    lines = add_lines(db, [("file1.ks", source, translation) for _, source, translation in rows])
    for line, (tag, _, _) in zip(lines, rows, strict=True):
        line.speaker_raw = tag
    db.flush()
    resolve_speakers(db)
    return lines


def seed(*, characters=((ARISU, ARISU_FIELDS),), key=ARISU, style="Brisk and teasing.", is_new=False, have_style="", sample_lines=None):
    def setup(db):
        for name_jp, fields in characters:
            add_character(db, name_jp, **fields)
        if have_style:
            db.query(Character).filter_by(name_jp=key).one().personality_prompt = have_style
        lines = tagged_lines(db, sample_lines) if sample_lines else add_lines(db, [("file1.ks", "はい。", "Yes.")])
        line = lines[0]
        if any(name_jp == key for name_jp, _ in characters):
            add_speaker_lines(db, key, MIN_SPEAKER_LINES)  # enough lines that the walk-on rule keeps its style
            resolve_speakers(db)
        db.add(
            Proposal(
                kind="character", key=key, status="pending", note="Agent note",
                payload={"name": "", "is_new": is_new, "style": style, "held": {}, "line_count": 5, "sample_line_ids": [ln.id for ln in lines]},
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
    assert p.payload["judged"] == {"verdict": "accept", "reason": "fine", "runner": "judge", "labeled": True}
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
    known = [Character(name_jp="一登", name_en="Ichito Tokisaka", family_en="Tokisaka", given_en="Ichito")]
    entries = [GlossaryEntry(source_term="あ", target_term="Atashi-chan-sama")]
    assert unknown_name("Calls him ICHITO-kun, never Tokisaka-senpai's.", known, entries) is None
    assert unknown_name("Says Atashi-chan-sama.", known, entries) is None
    assert unknown_name("Says Atashi-chan-sama.", known, []) is None  # a self-reference is generic
    assert unknown_name("Teases Kazuto-kun.", known, entries) == "Kazuto-kun"
    assert unknown_name("Calls him Kazuto without a suffix.", known, entries) is None


def test_generic_address_forms_pass_the_gate():
    for form in ("Onii-chan", "Onee-san", "Nii-san", "Oji-san", "Okaa-san", "Otou-san", "Ojou-sama", "Ojō-sama",
                 "Ore-sama", "Senpai-kun", "Atashi-chan", "Sensei-san"):
        assert unknown_name(f"Calls her {form}.", [], []) is None, form
    assert unknown_name("Calls her Kazuto-kun.", [], []) == "Kazuto-kun"


def test_a_known_name_split_on_hyphens_and_a_truncated_nickname_pass_the_gate():
    known = [Character(name_jp="一登", name_en="Ichito Tokisaka"), Character(name_jp="美", name_en="Mi-chan")]
    assert unknown_name("Says Mi-chan-san.", known, []) is None
    assert unknown_name("Says Ichi-chan.", known, []) is None  # three letters or more, a prefix of Ichito
    assert unknown_name("Says Kazu-chan.", known, []) == "Kazu-chan"
    assert unknown_name("Says Ic-chan.", known, []) == "Ic-chan"


FAMILY = [Character(name_jp="花", name_en="Hana Mori", family_en="Mori", given_en="Hana"), Character(name_jp="健太", name_en="Kenta")]
SISTERS = [GlossaryEntry(source_term="おねーちゃん", target_term="Onee-chan"), GlossaryEntry(source_term="ゆず姉", target_term="Yuzu-nee"),
           GlossaryEntry(source_term="たまちゃん", target_term="Tama-chan")]


@pytest.mark.parametrize("form", [
    "Hana-onee-chan", "Kenta-onii-chan", "Kenta-nii-chan", "Mori-nee-san", "HANA-ONEE-CHAN", "Hana-chan-sensei", "Hana-nee-sensei",
    "Hana-senpai-san", "Yuzu-nee-san", "Anee-chan", "Anee-chan-sensei",
])
def test_a_known_name_before_a_sibling_word_or_two_suffixes_passes_the_gate(form):
    assert unknown_name(f"Calls out {form}!", FAMILY, SISTERS) is None


@pytest.mark.parametrize("form", ["Kazuto-onii-chan", "Kazuto-chan-sensei", "Hana-Kazuto-chan", "Kazuto-nii-Hana-chan"])
def test_an_unknown_name_before_a_sibling_word_or_two_suffixes_is_refused(form):
    assert unknown_name(f"Calls out {form}!", FAMILY, SISTERS) == form


def test_an_edit_that_puts_a_sibling_word_on_a_known_name_is_kept(project_ctx):
    style = 'Calls out "Arisu-onee-chan" before every request.'
    go(project_ctx, judge_of({ARISU: {"text": "'Arisu-nee' is too short.", "verdict": "edit", "style": style}}))
    p = proposals(project_ctx, "character")[ARISU]
    assert p.status == "accepted" and p.payload["judged"]["verdict"] == "edit" and style_of(project_ctx)[0] == style


def test_the_style_request_lists_the_glossary_english(project_ctx):
    def setup(db):
        db.add(GlossaryEntry(source_term="あたしちゃん様", target_term="Atashi-chan-sama"))
        seed()(db)

    judge = judge_of()
    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge, setup=setup)
    (req,) = style_requests(judge)
    assert "あたしちゃん様 = Atashi-chan-sama" in req.user


def test_a_character_a_style_names_is_listed_even_past_the_cap(project_ctx):
    def setup(db):
        for i in range(45):
            add_character(db, f"甲{i}", name_en=f"Filler{i}")
        add_character(db, "常坂 一登", **TOKISAKA)
        seed(style="Calls him Tokisaka-senpai.")(db)

    judge = judge_of()
    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge, setup=setup)
    (req,) = style_requests(judge)
    assert "常坂 一登 = Ichito Tokisaka" in req.user
    assert proposals(project_ctx, "character")[ARISU].status == "accepted"


def test_a_new_speaker_proposal_is_not_settled_even_with_a_holder():
    holder = Character(name_jp=ARISU, personality_prompt="")
    prop = Proposal(kind="character", key=ARISU, status="pending", payload={"is_new": True, "style": "Brisk."})
    assert settle_style(prop, Reply("fine", None, {"verdict": "accept"}), [holder], []) is None
    prop.payload = {"is_new": False, "style": "Brisk."}
    assert settle_style(prop, Reply("fine", None, {"verdict": "accept"}), [holder], []).verdict == "accept"


def test_a_pending_proposal_the_judge_already_judged_is_not_asked(project_ctx):
    def setup(db):
        seed()(db)
        prop = db.query(Proposal).one()
        prop.payload = {**prop.payload, "judged": {"verdict": "flag", "reason": "unsure", "runner": "judge"}}  # restored

    judge = judge_of()
    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge, setup=setup)
    assert not style_requests(judge) and proposals(project_ctx, "character")[ARISU].status == "pending"


def test_a_failed_style_call_names_the_style_judge(project_ctx):
    judge = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    judge.name = "judge"
    job = run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge, setup=seed())
    with project_ctx.Session() as db:
        warnings = [e.message for e in db.query(JobEvent).filter_by(job_id=job.id, kind="warning")]
    assert any(m.startswith("Style judge left 1 proposals pending") for m in warnings)
    assert job.summary["style_judge"]["failed"] == 1


def test_the_error_cut_is_defined_once():
    from app.translation import name_job, prepare, speakers

    assert name_job.ERROR_CUT is speakers.ERROR_CUT is prepare.ERROR_CUT


MIXED = [("有里栖", "はい。", "Yes."), ("月子", "うん。", None), (None, "風が吹く。", None)]


def test_label_sample_marks_own_and_context_lines():
    assert label_sample("はい。", "有里栖", True) == "[有里栖] はい。"
    assert label_sample("うん。", "月子", False) == "(context) [月子] うん。"
    assert label_sample("風が吹く。", None, False) == "(context) [narration] 風が吹く。"


def test_style_samples_mark_other_speakers_as_context(project_ctx):
    judge = judge_of()
    go(project_ctx, judge, characters=((ARISU, {**ARISU_FIELDS, "aliases": ["有里栖"]}),), sample_lines=MIXED)
    [req] = style_requests(judge)
    assert "- [有里栖] はい。 | Yes." in req.user
    assert "- (context) [月子] うん。" in req.user
    assert "- (context) [narration] 風が吹く。" in req.user


def test_an_alias_line_is_the_characters_own(project_ctx):
    judge = judge_of()
    go(project_ctx, judge, characters=((ARISU, {**ARISU_FIELDS, "aliases": ["有里栖"]}),), sample_lines=MIXED)
    assert "(context) [有里栖]" not in style_requests(judge)[0].user


def test_the_glossary_judge_request_has_no_speaker_labels(project_ctx):
    judge = judge_of()

    def setup(db):
        seed(characters=((ARISU, {**ARISU_FIELDS, "aliases": ["有里栖"]}),), sample_lines=MIXED)(db)
        ids = [line.id for line in db.query(Line)]
        glossary_proposal(db, "表示", sample_line_ids=ids)

    run_prepare_job(project_ctx, [], PrepareRunner(by_kind()), judge=judge, setup=setup)
    glossary = [r for r in judge.requests if not r.system.startswith(STYLE_OPENING)]
    assert glossary and all("(context)" not in r.user and "[narration]" not in r.user for r in glossary)


def test_the_style_judge_prompt_explains_context_and_quoting():
    assert "(context)" in JUDGE_STYLE_SYSTEM
    assert "single quotes" in JUDGE_STYLE_SYSTEM


def judged_of(ctx, **kw):
    go_kw = {k: v for k, v in kw.items() if k != "judge"}
    go(ctx, kw["judge"], **go_kw)
    return proposals(ctx, "character")[ARISU].payload["judged"]


def test_quoted_names_ignore_apostrophes():
    assert quoted_names("Nana's style names 'Okura' and 'Cleaning Fairy-san'.") == ["Okura", "Cleaning Fairy-san"]


def test_is_known_is_whole_name_only(db):
    chars = [add_character(db, "倉嶋 蘭", name_en="Ran Kurashima", given_en="Ran", family_en="Kurashima")]
    fairy = GlossaryEntry(source_term="フェアリー", target_term="Fairy")
    assert is_known("Ran-chan", chars, [fairy])
    assert not is_known("Cleaning Fairy-san", chars, [fairy])
    cleaning = GlossaryEntry(source_term="クリーニング・フェアリー", target_term="Cleaning Fairy")
    assert is_known("Cleaning Fairy-san", chars, [fairy, cleaning])
    assert not is_known("Okura", chars, [fairy])


def test_is_known_reads_through_sibling_words_and_two_suffixes():
    for name in ("Hana-onee-chan", "Hana-nee", "Hana-chan-sensei", "Kenta-onii-chan"):
        assert is_known(name, FAMILY, SISTERS), name
    for name in ("Kazuto-nee", "Kazuto-onii-chan", "Hana-Kazuto-chan", "-chan", ""):
        assert not is_known(name, FAMILY, SISTERS), name


def test_is_known_finds_english_that_itself_ends_in_a_suffix():
    for name in ("Yuzu-nee", "Yuzu-nee-san", "Tama-chan", "Onee-chan"):
        assert is_known(name, FAMILY, SISTERS), name


def test_a_name_that_is_known_always_passes_the_gate():
    """Else a flag that waits for it is asked in every run and refused again."""
    names = ["Hana", "Mori", "Kenta", "Kazuto", "Yuzu", "Yuzu-nee", "Tama", "Tama-chan", "Onee", "Onee-chan", "Ken"]
    endings = ["", "-chan", "-nee", "-nee-san", "-onii-chan", "-chan-sama", "-anee-sensei"]
    known = [n + e for n in names for e in endings if is_known(n + e, FAMILY, SISTERS)]
    assert len(known) > 30
    assert [name for name in known if unknown_name(f"Says {name}.", FAMILY, SISTERS)] == []


def test_a_flag_records_the_names_it_waits_for(project_ctx):
    flag = {"text": "Uses the unlisted nickname 'Okura'.", "verdict": "flag"}
    judged = judged_of(project_ctx, judge=judge_of({ARISU: flag}))
    assert judged["waiting"] == ["Okura"] and judged["labeled"] is True


def test_a_flag_quoting_only_known_names_waits_for_nothing(project_ctx):
    flag = {"text": "Calls her 'Arisu' oddly.", "verdict": "flag"}
    judged = judged_of(project_ctx, judge=judge_of({ARISU: flag}))
    assert judged["waiting"] == []


def test_a_gate_flag_records_its_name(project_ctx):
    characters = ((ARISU, ARISU_FIELDS), ("一登", {"name_en": "Ichito", "given_en": "Ichito"}))
    judged = judged_of(project_ctx, judge=judge_of(), characters=characters, style="Calls him Kazuto-kun.")
    assert judged["gate_name"] == "Kazuto-kun" and judged["waiting"] == ["Kazuto-kun"]


def test_an_accepted_style_is_labeled(project_ctx):
    judged = judged_of(project_ctx, judge=judge_of())
    assert judged["labeled"] is True and "waiting" not in judged
