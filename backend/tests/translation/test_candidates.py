import pytest

from app.characters import Character
from app.translation.candidates import (
    HONORIFICS,
    Candidate,
    Sample,
    _unshadowed,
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


def test_a_doubled_katakana_sound_word_is_not_a_candidate(db):
    lines = add_lines(db, [("a.ks", "ドキドキする。パンパン。ドキドキワクワクだ。カツカレーだ。", None)] * 5)
    terms = {c.term for c in find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set())[0]}
    assert "ドキドキ" not in terms and "パンパン" not in terms
    assert {"ドキドキワクワク", "カツカレー"} <= terms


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


def _terms_of(db, texts):
    lines = add_lines(db, [("a.ks", text, None) for text, n in texts for _ in range(n)])
    return {c.term for c in find_candidates(lines, SAMPLE_CONFIG, NO_NAMES, set(), cap=None)[0]}


def test_a_particle_head_on_a_frequent_address_is_no_candidate(db):
    terms = _terms_of(db, [("「おにいさん、待って」", 10), ("「でもおにいさん、待って」", 3), ("「ってもおにいさん、待って」", 3)])
    assert "おにいさん" in terms
    assert "もおにいさん" not in terms


def test_the_head_is_dropped_at_the_boundary(db):
    terms = _terms_of(db, [("「おにいさん」", 10), ("「はおにいさん」", 5)])
    assert "はおにいさん" not in terms


def test_no_cut_right_after_o(db):
    assert "おじいちゃん" in _terms_of(db, [("「じいちゃん」", 10), ("「おじいちゃん」", 5)])


def test_a_kanji_tail_is_never_cut(db):
    assert "お兄さん" in _terms_of(db, [("「兄さん」", 10), ("「お兄さん」", 5)])


def test_a_long_vowel_mark_counts_as_hiragana(db):
    assert "あーおじさん" not in _terms_of(db, [("「おじさん」", 10), ("「あーおじさん」", 5)])


def test_a_katakana_stem_ending_in_a_long_vowel_mark_is_never_cut(db):
    assert "リーにいさん" in _terms_of(db, [("「にいさん」", 10), ("「リーにいさん」", 5)])


def test_a_tail_that_starts_fewer_words_keeps_the_head(db):
    assert "はのぶくん" in _terms_of(db, [("「のぶくん」", 6), ("「はのぶくん」", 10)])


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


def _terms(db, rows, *, is_name=NO_NAMES, settled=frozenset()):
    found, _ = find_candidates(add_lines(db, rows), SAMPLE_CONFIG, is_name, set(), settled=settled)
    return {c.term: c.count for c in found}


def _lines(text, n=5):
    return [("a.ks", f"「{text}」", None)] * n


def test_an_o_prefixed_address_is_found_whole_and_without_its_bare_form(db):
    assert _terms(db, _lines("お姉ちゃん")) == {"お姉ちゃん": 5}


def test_the_prefixed_and_the_bare_form_are_counted_on_their_own_lines(db):
    assert _terms(db, _lines("お姉ちゃん") + _lines("姉ちゃん")) == {"お姉ちゃん": 5, "姉ちゃん": 5}
    assert _terms(db, _lines("お姉様") + _lines("姉様")) == {"お姉様": 5, "姉様": 5}


def test_a_word_in_four_prefixed_and_four_bare_lines_is_no_candidate(db):
    assert _terms(db, _lines("お姉ちゃん", 4) + _lines("姉ちゃん", 4)) == {}


def test_a_go_or_o_address_body_is_not_proposed_beside_the_prefixed_form(db):
    assert _terms(db, _lines("ご主人様")) == {"ご主人様": 5}
    assert _terms(db, _lines("お嬢様")) == {"お嬢様": 5}


def test_a_run_longer_than_the_address_keeps_its_kanji_term(db):
    assert set(_terms(db, _lines("お嬢様学校"))) == {"お嬢様", "嬢様学校"}
    assert set(_terms(db, _lines("お姉様方"))) == {"お姉様", "姉様方"}


def test_everyday_o_and_go_words_are_unchanged(db):
    assert _terms(db, _lines("ご飯とお茶")) == {}


def test_the_prefixed_form_is_found_after_a_particle_or_word(db):
    assert _terms(db, _lines("とお姉ちゃん")) == {"お姉ちゃん": 5}
    assert _terms(db, _lines("ねえお姉ちゃん")) == {"お姉ちゃん": 5}


def test_a_hiragana_word_ending_in_o_before_a_kanji_name_is_misread_as_prefixed(db):
    assert _terms(db, _lines("あお田さん")) == {"お田さん": 5}


def test_a_hiragana_o_address_is_found_as_before(db):
    assert _terms(db, _lines("おにいちゃん")) == {"おにいちゃん": 5}


def test_unshadowed_keeps_a_tail_on_other_lines_and_drops_one_on_the_same_lines():
    assert _unshadowed({"お姉ちゃん": [1, 2], "姉ちゃん": [3, 4]}) == {"お姉ちゃん": [1, 2], "姉ちゃん": [3, 4]}
    assert _unshadowed({"お姉ちゃん": [1, 2], "姉ちゃん": [1, 2]}) == {"お姉ちゃん": [1, 2]}


def test_an_o_form_of_a_known_name_is_not_proposed(db):
    from app.person_names import name_term_filter

    for key, text in (("雪", "お雪さん"), ("姉", "お姉ちゃん")):
        drop = name_term_filter([Character(name_jp=key, aliases=[])])
        assert _terms(db, _lines(text), is_name=drop) == {}


def test_an_o_form_is_dropped_when_its_bare_form_is_settled(db):
    assert _terms(db, _lines("お姉ちゃん"), settled={"姉ちゃん"}) == {}
    assert _terms(db, _lines("姉ちゃん"), settled={"お姉ちゃん"}) == {"姉ちゃん": 5}
    assert _terms(db, _lines("おにいちゃん"), settled={"にいちゃん"}) == {"おにいちゃん": 5}


def _kin(db, text, n=5, is_name=NO_NAMES):
    lines = add_lines(db, [("a.ks", text, None)] * n)
    return {c.term: c for c in find_candidates(lines, SAMPLE_CONFIG, is_name, set())[0]}


def test_a_kanji_stem_with_a_kinship_suffix_is_an_address(db):
    found = _kin(db, "「月ねえ、待って」")
    assert "address" in found["月ねえ"].kinds and found["月ねえ"].count == 5


@pytest.mark.parametrize("term", ["月ねぇ", "月ねー"])
def test_the_other_short_kinship_spellings_are_found(db, term):
    assert term in _kin(db, f"「{term}、待って」")


def test_a_kinship_address_before_a_particle_is_found(db):
    assert "月ねえ" in _kin(db, "月ねえに聞く")


def test_a_long_kinship_form_is_found_whole(db):
    found = _kin(db, "「月ねえちゃん」")
    assert "月ねえちゃん" in found and "ねえちゃん" not in found


def test_a_katakana_stem_takes_a_kinship_suffix(db):
    assert "ツキねえ" in _kin(db, "「ツキねえ！」")


def test_a_hiragana_stem_never_takes_a_kinship_suffix(db):
    assert not any(t.endswith("ねえ") for t in _kin(db, "知らねえよ"))


@pytest.mark.parametrize("text", ["家の中にいる", "別にいい", "中にいっぱい", "海にいく", "兄ちゃん、中にいた"])
def test_ni_before_a_verb_of_i_is_no_address(db, text):
    assert not any("にい" in t for t in _kin(db, text))


def test_ni_chan_kinship_is_found(db):
    assert "麦にーちゃん" in _kin(db, "「麦にーちゃん」")


def test_a_noun_before_negative_nee_is_kept_for_the_runner(db):
    assert "関係ねえ" in _kin(db, "関係ねえよ")  # accepted (spec section 1): the runner declines it


def test_is_name_drops_a_covered_kinship_address(db):
    assert "月ねえ" not in _kin(db, "「月ねえ」", is_name=lambda t: t == "月ねえ")
