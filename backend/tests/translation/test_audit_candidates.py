import pytest

from app.db.models import GlossaryEntry
from app.translation.audit import (
    AUDIT_SAMPLES,
    AuditSample,
    ContextLine,
    audit_candidates,
    audit_terms,
)
from app.translation.candidates import CAP, find_candidates, pick_samples
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_lines


def NO_NAMES(_term: str) -> bool:
    return False


def cands(ctx, rows, entries=(), skip=frozenset(), names=()):
    with ctx.Session() as db:
        lines = add_lines(db, rows)
        db.commit()
        found, _ = audit_candidates(lines, SAMPLE_CONFIG, lambda t: any(n in t for n in names), entries, set(skip))
        return {c.term: c.count for c in found}


def test_a_katakana_term_in_two_translated_lines_is_a_candidate(project_ctx):
    assert cands(project_ctx, [("a.ks", "ハネヤスミだ", "Haneyasumi.")] * 2) == {"ハネヤスミ": 2}


def test_a_kanji_name_with_a_suffix_in_two_lines_is_a_candidate(project_ctx):
    assert "羽休山" in cands(project_ctx, [("a.ks", "羽休山へ行く", "Go.")] * 2)


def test_a_kanji_run_without_a_suffix_needs_five_lines(project_ctx):
    assert "定期考査" not in cands(project_ctx, [("a.ks", "定期考査の話", "Talk.")] * 4)


def test_a_kanji_run_without_a_suffix_is_a_candidate_at_five_lines(project_ctx):
    assert "定期考査" in cands(project_ctx, [("a.ks", "定期考査の話", "Talk.")] * 5)


def test_a_two_character_kanji_run_without_a_suffix_is_never_a_candidate(project_ctx):
    assert "秤事" not in cands(project_ctx, [("a.ks", "秤事の話", "Talk.")] * 9)


def test_a_suffix_alone_is_not_a_name(project_ctx):
    assert "学園" not in cands(project_ctx, [("a.ks", "学園へ", "To school.")] * 2)


@pytest.mark.parametrize("translation", [None, "", "   "])
def test_untranslated_lines_do_not_count(project_ctx, translation):
    rows = [("a.ks", "ハネヤスミだ", "Haneyasumi."), ("a.ks", "ハネヤスミだ", translation)]
    assert "ハネヤスミ" not in cands(project_ctx, rows)


def test_orphaned_lines_do_not_count(project_ctx):
    with project_ctx.Session() as db:
        lines = add_lines(db, [("a.ks", "ハネヤスミだ", "Haneyasumi.")] * 2)
        lines[1].status = "orphaned"
        found, _ = audit_candidates(lines, SAMPLE_CONFIG, NO_NAMES, [], set())
    assert found == []


@pytest.mark.parametrize(
    "entry_source,exclusions",
    [("羽休山", []), ("羽休", []), ("羽休山の麓", []), ("当主", ["羽休山の当主"])],
)
def test_a_term_an_entry_covers_is_skipped(project_ctx, entry_source, exclusions):
    entry = GlossaryEntry(source_term=entry_source, source_exclusions=exclusions)
    assert "羽休山" not in cands(project_ctx, [("a.ks", "羽休山へ", "Go.")] * 2, entries=[entry])


def test_a_skipped_key_is_not_a_candidate(project_ctx):
    assert cands(project_ctx, [("a.ks", "ハネヤスミだ", "H.")] * 2, skip={"ハネヤスミ"}) == {}


def test_a_character_name_is_not_a_candidate(project_ctx):
    assert cands(project_ctx, [("a.ks", "ハネヤスミだ", "H.")] * 2, names={"ハネヤスミ"}) == {}


def test_the_audit_has_no_cap_by_default(project_ctx):
    n = CAP + 10
    terms = [chr(0x30A1 + i % 80) + chr(0x30A1 + i // 80) + "ヴ" for i in range(n)]
    rows = [("a.ks", t, "T.") for t in terms for _ in range(2)]
    with project_ctx.Session() as db:
        lines = add_lines(db, rows)
        found, total = audit_candidates(lines, SAMPLE_CONFIG, NO_NAMES, [], set())
    assert len(found) == total == n


def test_find_candidates_defaults_are_unchanged(project_ctx):
    with project_ctx.Session() as db:
        lines = add_lines(db, [("a.ks", "ハネヤスミだ", None)] * 4 + [("a.ks", "別件の話", None)] * 5)
        found, total = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())
    assert [c.term for c in found] == ["別件"] and total == 1


def terms_for(ctx, rows):
    with ctx.Session() as db:
        lines = add_lines(db, rows)
        db.commit()
        found, _ = audit_candidates(lines, SAMPLE_CONFIG, NO_NAMES, [], set())
        return audit_terms(found, lines, SAMPLE_CONFIG)


def test_term_lines_are_every_translated_line_whose_source_holds_the_term(project_ctx):
    rows = [("a.ks", "ハネヤスミだ", "H.")] * 2 + [("a.ks", "ハネヤスミヤマへ", "To H.")] + [("a.ks", "ハネヤスミだ", None)]
    [t] = [t for t in terms_for(project_ctx, rows) if t.term == "ハネヤスミ"]
    assert len(t.line_ids) == 3


def test_samples_are_at_most_twelve_spread_across_files(project_ctx):
    rows = [("a.ks", "ハネヤスミだ", "H.")] * 10 + [("b.ks", "ハネヤスミだ", "H.")] * 4
    [t] = terms_for(project_ctx, rows)
    assert len(t.samples) == AUDIT_SAMPLES == 12
    assert len({s.line_id for s in t.samples}) == 12
    assert {s.line_id for s in t.samples} & {11, 12, 13, 14}  # b.ks holds ids 11-14


def test_a_sample_carries_full_text_and_its_neighbours(project_ctx):
    long_en = "Haneyasumi " + "x" * 200
    rows = [
        ("a.ks", "前の行", "Before."),
        ("a.ks", "ハネヤスミだ", long_en),
        ("a.ks", "後の行", None),
        ("a.ks", "ハネヤスミだ", "H."),
    ]
    [t] = terms_for(project_ctx, rows)
    s = t.samples[0]
    assert isinstance(s, AuditSample)
    assert s.english == long_en and s.source == "ハネヤスミだ"
    assert s.before == ContextLine("前の行", "Before.") and s.after == ContextLine("後の行", "")


def test_the_first_and_last_lines_of_a_file_have_no_neighbour_on_that_side(project_ctx):
    rows = [("a.ks", "ハネヤスミだ", "H.")] + [("a.ks", "あ", "A.")] + [("a.ks", "ハネヤスミだ", "H.")]
    [t] = terms_for(project_ctx, rows)
    first, last = t.samples[0], t.samples[1]
    assert first.before is None and first.after == ContextLine("あ", "A.")
    assert last.after is None and last.before == ContextLine("あ", "A.")


def test_pick_samples_output_is_unchanged(project_ctx):
    with project_ctx.Session() as db:
        rows = [("a.ks", "秤事だ", None)] * 2 + [("b.ks", "秤事だ", "Hyouji")] * 3 + [("c.ks", "秤事だ", None)] * 4
        lines = add_lines(db, rows)
        cand = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0][0]
        by_id = {l.id: l for l in lines}
        picked = pick_samples(cand, by_id, SAMPLE_CONFIG, 4)
    # round-robin in file order: a, b, c, then a again
    assert [s.line_id for s in picked] == [lines[0].id, lines[2].id, lines[5].id, lines[1].id]


def test_a_joined_term_holding_an_existing_entry_is_skipped_as_covered(project_ctx):
    rows = [("a.ks", "クリーニング・フェアリーだ", "Cleaning Fairy.")] * 2
    entry = GlossaryEntry(source_term="フェアリー")
    assert "クリーニング・フェアリー" in cands(project_ctx, rows)
    assert "クリーニング・フェアリー" not in cands(project_ctx, rows, entries=[entry])
