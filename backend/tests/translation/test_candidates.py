from app.characters import Character
from app.translation.candidates import (
    HONORIFICS,
    Candidate,
    Sample,
    find_candidates,
    form_evidence,
    name_keys,
    pick_samples,
    plain_text,
    sample_limit,
)
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_lines


def NO_NAMES(_term: str) -> bool:
    return False


def test_a_term_in_five_lines_is_a_candidate_and_in_four_is_not(db):
    lines = add_lines(db, [("a.ks", "秤事の話", None)] * 5 + [("a.ks", "別件の話", None)] * 4)
    found, total = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())
    assert [c.term for c in found] == ["秤事"] and found[0].count == 5 and total == 1


def test_u3000_and_ruby_are_removed_before_matching(db):
    lines = add_lines(db, [("a.ks", "秤事と　も言う", None)] * 3 + [("a.ks", "秤《はかり》事です", None)] * 2)
    found, _ = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())
    assert found[0].term == "秤事" and found[0].count == 5


def test_katakana_runs_of_three_and_forms_of_address(db):
    lines = add_lines(db, [("a.ks", "カツカレーだ。あたしちゃん様！", None)] * 5)
    terms = {c.term: c.kinds for c in find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0]}
    assert "katakana" in terms["カツカレー"] and "address" in terms["あたしちゃん様"]


def test_names_skipped_terms_choices_and_orphans_are_left_out(db):
    lines = add_lines(db, [("a.ks", "愛乃亜ちゃんと秤事と学園", None)] * 5)
    lines[0].line_type = "choice"; lines[1].status = "orphaned"   # three lines remain: below the floor
    assert find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0] == []
    lines[0].line_type = "dialogue"; lines[1].status = "accepted"
    found, _ = find_candidates(lines, SAMPLE_CONFIG, lambda t: "愛乃亜" in t, {"学園"})
    assert {c.term for c in found} == {"秤事"}                    # 愛乃亜ちゃん holds a name; 学園 is skipped


def test_cap_orders_by_count_then_term_and_reports_the_total(db):
    rows = [("a.ks", f"{t}の話", None) for t, n in (("春夏", 7), ("秋冬", 5), ("昼夜", 6)) for _ in range(n)]
    found, total = find_candidates(add_lines(db, rows), SAMPLE_CONFIG, NO_NAMES, set(), cap=2)
    assert [c.term for c in found] == ["春夏", "昼夜"] and total == 3


def test_samples_spread_across_files_and_carry_the_translation(db):
    rows = [("a.ks", "秤事だ", None)] * 2 + [("b.ks", "秤事だ", "Hyouji")] * 3 + [("c.ks", "秤事だ", None)] * 4
    lines = add_lines(db, rows)
    cand = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0][0]
    by_id = {l.id: l for l in lines}
    assert sample_limit(cand, by_id) == 8 and sample_limit(cand, by_id, blocked=True) == 3
    picked = pick_samples(cand, by_id, SAMPLE_CONFIG, 3)
    assert sorted(by_id[s.line_id].file_id for s in picked) == sorted({l.file_id for l in lines})  # one from each file
    assert all(len(s.source) <= 70 for s in picked)
    assert all(s.translation is None or len(s.translation) <= 70 for s in picked)


def test_no_translations_means_five_samples_and_none_attached(db):
    lines = add_lines(db, [("a.ks", "秤事だ", None)] * 6)
    cand = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0][0]
    by_id = {l.id: l for l in lines}
    assert sample_limit(cand, by_id) == 5
    assert all(s.translation is None for s in pick_samples(cand, by_id, SAMPLE_CONFIG, 5))


def test_form_evidence_counts_lines_holding_the_english(db):
    lines = add_lines(db, [("a.ks", "秤事", "A Hyouji"), ("a.ks", "秤事", "Hakarigoto")] * 3)
    cand = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0][0]
    assert form_evidence(cand, "Hyouji", {l.id: l for l in lines}) == {"form_lines": 3, "term_lines": 6}


def test_name_keys_splits_and_filters_by_min_length():
    c1 = Character(name_jp="白河　ことり", aliases=["ことり", "白 河"])
    c2 = Character(name_jp="凛", aliases=[])
    keys = name_keys([c1, c2])
    assert keys == {"白河", "ことり", "白河ことり"}


def test_line_with_parse_error_is_skipped(db):
    lines = add_lines(db, [("a.ks", "秤事の話", None)] * 4 + [("a.ks", "[invalid tag秤事", None)])
    found, total = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())
    assert found == [] and total == 0


def test_a_term_with_a_left_particle_is_counted_once_as_its_longest_common_form(db):
    rows = (
        [("a.ks", "あたしちゃん様！", None)] * 3
        + [("a.ks", "だからあたしちゃん様が", None)] * 2
        + [("a.ks", "それはあたしちゃん様の", None)]
    )
    found, _ = find_candidates(add_lines(db, rows), SAMPLE_CONFIG, NO_NAMES, set())
    assert [(c.term, c.kinds, c.count) for c in found] == [("あたしちゃん様", ("address",), 6)]


def test_five_lines_that_hold_only_the_bare_form_give_that_form(db):
    found, _ = find_candidates(add_lines(db, [("a.ks", "「あたしちゃん様」", None)] * 5), SAMPLE_CONFIG, NO_NAMES, set())
    assert [c.term for c in found] == ["あたしちゃん様"]


def test_every_honorific_makes_a_form_of_address(db):
    for honorific in HONORIFICS:
        lines = add_lines(db, [("a.ks", f"「こころ{honorific}」", None)] * 5)
        found, _ = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())
        assert any(f"こころ{honorific}" in c.term and "address" in c.kinds for c in found), honorific


def test_the_honorifics_are_exactly_the_seven_the_spec_lists():
    assert set(HONORIFICS) == {"様", "ちゃん", "さん", "くん", "君", "先輩", "先生"}


def test_a_one_character_kanji_prefix_is_kept_whole(db):
    found, _ = find_candidates(add_lines(db, [("a.ks", "「兄さん」", None)] * 5), SAMPLE_CONFIG, NO_NAMES, set())
    assert [c.term for c in found] == ["兄さん"]


def test_a_translation_with_a_line_break_is_flattened_before_it_is_cut(db):
    translation = "First half of the line\n   - not a sample row\r\n" + "x" * 100
    lines = add_lines(db, [("a.ks", "秤事だ", translation)] * 5)
    cand = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0][0]
    (sample, *_) = pick_samples(cand, {l.id: l for l in lines}, SAMPLE_CONFIG, 1)
    assert sample.translation == ("First half of the line - not a sample row " + "x" * 100)[:70]


def test_form_evidence_compares_case_sensitively(db):
    lines = add_lines(db, [("a.ks", "水鏡湖", "To water mirror lake"), ("a.ks", "水鏡湖", "At Water Mirror Lake")] * 3)
    cand = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0][0]
    assert form_evidence(cand, "Water Mirror Lake", {l.id: l for l in lines}) == {"form_lines": 3, "term_lines": 6}


def test_form_evidence_reads_a_translation_with_a_line_break_as_one_line(db):
    lines = add_lines(db, [("a.ks", "水鏡湖", "Water Mirror\nLake")] * 5)
    cand = find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0][0]
    assert form_evidence(cand, "Water Mirror Lake", {l.id: l for l in lines})["form_lines"] == 5


def test_a_joined_katakana_name_is_one_candidate(db):
    rows = [("a.ks", "クリーニング・フェアリーだ", None)] * 6 + [("a.ks", "フェアリーだ", None)] * 10
    found, _ = find_candidates(add_lines(db, rows), SAMPLE_CONFIG, NO_NAMES, set())
    by_term = {c.term: c.count for c in found}
    assert by_term["クリーニング・フェアリー"] == 6
    assert by_term["フェアリー"] == 16


def test_long_mark_and_short_joins_are_not_terms(db):
    rows = [("a.ks", t, None) for t in ("ー・ー", "ア・イ", "ーー・ーー") for _ in range(5)]
    found, _ = find_candidates(add_lines(db, rows), SAMPLE_CONFIG, NO_NAMES, set())
    assert not {"ー・ー", "ア・イ", "ーー・ーー"} & {c.term for c in found}


def test_a_joined_name_a_character_holds_is_not_a_candidate(db):
    from app.person_names import name_term_filter

    lines = add_lines(db, [("a.ks", "ニコラ・セフェウスだ", None)] * 5)
    drop = name_term_filter([Character(name_jp="ニコラ・セフェウス", aliases=[])])
    found, _ = find_candidates(lines, SAMPLE_CONFIG, drop, set())
    assert "ニコラ・セフェウス" not in {c.term for c in found}
