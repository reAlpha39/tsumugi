"""Reference discovery through the normal scan, with a deterministic runner boundary."""

from app.db.models import Character, Line, Project, Proposal
from app.proposals import accept, ProposalConflict
from app.translation.runners import Reply
from tests.fakes import PrepareRunner
from tests.prepare_helpers import by_kind, proposals, run_prepare_job, set_style_guide
import pytest


def decline(req):
    return {k: Reply("-", "No rule needed.", {}) for k in req.line_ids}


def test_character_discovery_reaches_late_family_roles_and_kana_self_reference(project_ctx):
    def setup(db):
        lines = db.query(Line).order_by(Line.ordinal).all()
        for line in lines:
            line.speaker_raw = "花子"
        # A reading in narration supplies a spelling used in the speaker's dialogue.
        lines[0].line_type = "narration"
        lines[0].speaker_raw = None

    rows = [("a.ks", "花子《はなこ》が笑った。", None)]
    rows += [("a.ks", f"今日はいい日ですね{i}。", None) for i in range(20)]
    rows += [("a.ks", s, None) for s in (
        "「お兄ちゃん、遊ぼう」", "「お母さん、見て」", "「お父さん、聞いて！」", "「はなこもやる！」",
    )]
    runner = PrepareRunner(by_kind(glossary=decline, style=decline))
    run_prepare_job(project_ctx, rows, runner, setup=setup)
    prop = proposals(project_ctx, "character")["花子"]
    with project_ctx.Session() as db:
        evidence = [db.get(Line, lid).source_raw for lid in prop.payload["sample_line_ids"]]
    for source in ("「お父さん、聞いて！」", "「お母さん、見て」", "「はなこもやる！」"):
        assert source in evidence
    assert len(evidence) <= 10


def test_company_samples_include_identifying_context_beyond_initial_samples(project_ctx):
    rows = [("a.ks", "葵電機の話。", None) for _ in range(12)]
    rows += [("a.ks", "取引先の株式会社葵電機を訪ねる。", None),
             ("a.ks", "「葵電機さんなら大丈夫」", None),
             ("a.ks", "社員がうなずく。", None)]
    runner = PrepareRunner(by_kind(style=decline))
    run_prepare_job(project_ctx, rows, runner)
    prop = proposals(project_ctx)["葵電機"]
    with project_ctx.Session() as db:
        evidence = [db.get(Line, lid).source_raw for lid in prop.payload["sample_line_ids"]]
    assert "取引先の株式会社葵電機を訪ねる。" in evidence
    assert "「葵電機さんなら大丈夫」" in evidence
    assert len(evidence) <= 8


def test_saved_guide_gets_pending_additions_with_ordered_relationship_context(project_ctx):
    original = "Owner wording.\nKeep honorifics."
    set_style_guide(project_ctx, original)
    rows = [("a.ks", f"普通の台詞{i}。", None) for i in range(25)]
    rows += [("a.ks", source, None) for source in (
        "「おばあちゃん、困った？」", "「荷物が重いの」", "彼女は二人を見た。", "「お孫さんですか？」",
    )]
    runner = PrepareRunner(by_kind(glossary=decline, style=lambda req: {1: Reply(
        "- Preserve a family-address misunderstanding until it is resolved.", "The question depends on the earlier address.", {}
    )}))
    run_prepare_job(project_ctx, rows, runner, ask_style=True)
    prop = proposals(project_ctx, "style_guide")["style_guide"]
    assert prop.status == "pending"
    assert prop.payload["rules"] == ["- Preserve a family-address misunderstanding until it is resolved."]
    assert "text" not in prop.payload
    with project_ctx.Session() as db:
        assert db.get(Project, project_ctx.slug).style_guide == original
        ids = prop.payload["sample_line_ids"]
        source = [db.get(Line, lid).source_raw for lid in ids]
        assert "「おばあちゃん、困った？」" in source
        assert "「お孫さんですか？」" in source
        assert source.index("「おばあちゃん、困った？」") < source.index("「お孫さんですか？」")
        db.get(Project, project_ctx.slug).style_guide = "Later owner edit."
        db.flush()
        accept(db, db.get(Proposal, prop.id))  # the rule goes under Project rules of the guide as it is now
        assert db.get(Project, project_ctx.slug).style_guide == (
            "Later owner edit.\n\nProject rules\n- Preserve a family-address misunderstanding until it is resolved."
        )
    # A pending addition must not be used by downstream glossary/character requests.
    later = [req for req in runner.requests if not req.system.startswith("You review the style guide")]
    assert all("Preserve a family-address misunderstanding" not in req.user for req in later)


def test_character_notes_remain_protected(project_ctx):
    def setup(db):
        char = Character(name_jp="花子", name_en="Hanako", personality_prompt="Owner voice.")
        db.add(char)
        db.flush()
        for line in db.query(Line):
            line.character_id, line.speaker_raw = char.id, char.name_jp
    runner = PrepareRunner(by_kind(glossary=decline, style=decline))
    run_prepare_job(project_ctx, [("a.ks", "「お父さん！」", None)] * 25, runner, setup=setup)
    assert proposals(project_ctx, "character") == {}
    with project_ctx.Session() as db:
        assert db.query(Character).one().personality_prompt == "Owner voice."


def test_context_excludes_orphans_choices_and_other_scenes(db):
    from app.translation.prepare_evidence import ReferenceEvidence
    from tests.fixtures import SAMPLE_CONFIG
    from tests.prepare_helpers import add_lines
    lines = add_lines(db, [
        ("a.ks", "「おばあちゃん！」", None),
        ("a.ks", "CHOICE", None),
        ("a.ks", "ORPHAN", None),
        ("a.ks", "「お孫さんですか？」", None),
        ("b.ks", "OTHER SCENE", None),
    ])
    lines[1].line_type = "choice"
    lines[2].status = "orphaned"
    evidence = ReferenceEvidence({line.id: line for line in lines}, SAMPLE_CONFIG)
    assert [s.line_id for s in evidence.relationship()] == [lines[0].id, lines[3].id]
    assert [s.line_id for s in evidence.relationship(blocked=True)] == [lines[0].id, lines[3].id]


def test_additions_cannot_replace_or_overflow_a_saved_guide():
    from app.translation.prepare_style import STYLE_GUIDE_CUT, parse_style_reply
    assert parse_style_reply(Reply("Replace the owner guide.", "", {}), current="Owner rule.") is None
    assert parse_style_reply(Reply("- New rule.", "", {}), current="x" * (STYLE_GUIDE_CUT - 1)) is None
    assert parse_style_reply(Reply("- A\n- B\n- C", "", {}), current="Owner rule.") is None


def test_already_present_additions_do_not_create_an_identical_pending_proposal():
    from app.translation.prepare_style import parse_style_reply
    parsed = parse_style_reply(Reply("- Keep warmth.", "Already covered.", {}),
                               current="Owner rule.\n\n- Keep warmth.")
    assert parsed is not None and parsed.text is None


@pytest.mark.parametrize("source", ["そこには花子《はなこ》がいた。", 'そこには[ruby text="はなこ"]花子がいた。'])
def test_ruby_reading_after_prose_still_supplies_the_speakers_self_name(db, source):
    from app.translation.prepare_evidence import ReferenceEvidence
    from app.translation.prepare_characters import SpeakerCandidate
    from tests.fixtures import SAMPLE_CONFIG
    from tests.prepare_helpers import add_lines
    lines = add_lines(db, [("a.ks", source, None)] +
                      [("a.ks", "「元気です」", None)] * 20 + [("a.ks", "「はなこも行く」", None)])
    cand = SpeakerCandidate("花子", ("speaker",), tuple(line.id for line in lines[1:]))
    evidence = ReferenceEvidence({line.id: line for line in lines}, SAMPLE_CONFIG)
    assert lines[-1].id in [s.line_id for s in evidence.character(cand, 10)]


def test_company_context_keeps_translated_usage_for_drift_detection(db):
    from app.translation.candidates import Candidate
    from app.translation.prepare_evidence import ReferenceEvidence
    from tests.fixtures import SAMPLE_CONFIG
    from tests.prepare_helpers import add_lines
    lines = add_lines(db, [
        ("a.ks", "葵電機を訪ねた。", "We visited Aoi Electric."),
        ("a.ks", "葵電機に戻った。", "We returned to Aoi Electronics."),
        ("a.ks", "取引先の株式会社葵電機だ。", None),
        ("a.ks", "「葵電機さん！」", None),
        ("a.ks", "社員が来た。", None),
    ])
    cand = Candidate("葵電機", ("kanji",), tuple(line.id for line in lines))
    evidence = ReferenceEvidence({line.id: line for line in lines}, SAMPLE_CONFIG)
    samples = evidence.glossary(cand, 5)
    assert {s.translation for s in samples if s.translation} == {"We visited Aoi Electric.", "We returned to Aoi Electronics."}
    assert {lines[2].id, lines[3].id} <= {s.line_id for s in samples}
    assert len(samples) <= 5


def test_company_evidence_does_not_discard_translation_when_usage_is_also_context(db):
    from app.translation.candidates import Candidate
    from app.translation.prepare_evidence import ReferenceEvidence
    from tests.fixtures import SAMPLE_CONFIG
    from tests.prepare_helpers import add_lines
    lines = add_lines(db, [("a.ks", "株式会社葵電機です。", "This is Aoi Electric."),
                          ("a.ks", "「葵電機さん」", '"Aoi Electronics."')])
    cand = Candidate("葵電機", ("kanji",), tuple(line.id for line in lines))
    samples = ReferenceEvidence({line.id: line for line in lines}, SAMPLE_CONFIG).glossary(cand, 8)
    assert [s.translation for s in samples] == ["This is Aoi Electric.", '"Aoi Electronics."']


def test_proposing_an_addition_preserves_rollback_of_the_current_accepted_guide(project_ctx):
    from app.proposals import reject, rollback
    initial = PrepareRunner(by_kind(glossary=decline, style=lambda req: {1: Reply("Guide A.", "Initial guide.", {})}))
    run_prepare_job(project_ctx, [("a.ks", "普通の話。", None)], initial, ask_style=True)
    with project_ctx.Session() as db:
        original_id = db.query(Proposal).filter_by(kind="style_guide", status="accepted").one().id
    next_run = PrepareRunner(by_kind(glossary=decline, style=lambda req: {1: Reply("- Keep warmth.", "Added a rule.", {})}))
    run_prepare_job(project_ctx, [], next_run, ask_style=True)
    with project_ctx.Session() as db:
        original = db.get(Proposal, original_id)
        assert original is not None and original.status == "accepted"
        addition = db.query(Proposal).filter_by(kind="style_guide", status="pending").one()
        reject(db, addition)
        rollback(db, original)
        assert db.get(Project, project_ctx.slug).style_guide == ""
