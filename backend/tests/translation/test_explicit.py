import pytest

from app.translation.explicit import H_FILE, GuardRow, guard_error, is_explicit, is_sexual, kept_out


def test_is_explicit_matches_words_and_hearts():
    assert is_explicit("「あっ♥」")
    assert is_explicit("中出しして")
    assert not is_explicit("おはよう、先輩。")


def test_guard_error_is_a_guarded_block():
    e = guard_error("codex")
    assert (e.reason, e.guarded, str(e)) == ("blocked", True, "kept from codex by the content guard")


def test_is_explicit_matches_words_the_first_list_missed():
    for text in ("我慢汁が", "ナイズリして", "チンコ", "ちんこ", "カウパー", "オナニー", "淫乱", "痴女"):
        assert is_explicit(text), text


def test_a_switch_is_not_explicit_but_iku_still_is():
    assert not is_explicit("ヅラスイッチが入る")
    assert not is_explicit("壁のスイッチに手を伸ばす")
    assert is_explicit("イッて")


def test_h_file_matches_a_numbered_h_scene_and_no_other_h():
    assert H_FILE.search("nana_a_h01.ks") and H_FILE.search("nana_a_h.ks")
    assert not H_FILE.search("nana_a_01.ks") and not H_FILE.search("ch_hall.ks")


def test_h_file_matches_an_extra_h_scene_and_no_word_that_starts_the_same():
    assert H_FILE.search("ain_EXh.ws2") and H_FILE.search("vin_EX1h.ws2")
    assert not H_FILE.search("ain_EX.ws2") and not H_FILE.search("ain_exhibit.ws2")


@pytest.mark.parametrize("name", ["a01_03h_a.ks", "03_n_06h1_b.lua", "c01_02ゆりh.ks", "b01_04h_a環奈h9.ks", "k01_13b_h(彩愛2).ks",
                                  "mdn004H_ev16.ks", "01愛子_06月h.ks", "a6_17ah2.txt", "h01.ks"])
def test_h_file_matches_an_h_scene_with_more_behind_the_h(name):
    assert H_FILE.search(name)


@pytest.mark.parametrize("name", ["01_k_01h_after.lua", "b01_02h後.ks", "b01_10h後_a.ks", "h01_01.ks", "03_hs01.ks", "hana_01.ks", "01_2ah_after.ks",
                                  "01_oh.ks"])
def test_h_file_leaves_the_scene_after_and_names_that_start_with_h(name):
    assert not H_FILE.search(name)


def scene(**changed):
    """Rows 1 to 60 of a clean scene, with row 20 changed."""
    rows = [GuardRow(i, "あいか", f"おはよう、{i}回目。", f"Morning number {i}.") for i in range(1, 61)]
    return [row._replace(**changed) if row.id == 20 else row for row in rows]


def test_is_sexual_adds_an_english_list_that_todays_guard_does_not_use():
    for text in ("She was naked.", "HIS COCK", "Come inside me", "virginity"):
        assert is_sexual(text) and not is_explicit(text), text
    assert is_sexual("精液が出る")


def test_is_sexual_matches_whole_words_only():
    for text in ("A peacock in the cockpit", "I filed the document.", "Come in, sit down.", "nuipeni", "おはよう",
                 "A cocktail", "Dickens"):
        assert not is_sexual(text), text


@pytest.mark.parametrize("text", ["朝からSEXした", "昨日のSEXは", "彼とSEX", "dickの話", "SEXの話"])
def test_is_sexual_finds_a_latin_word_that_touches_japanese(text):
    assert is_sexual(text) and not is_explicit(text)


@pytest.mark.parametrize("text", ["ＳＥＸ", "朝からＳＥＸした", "彼とｓｅｘ"])
def test_is_sexual_finds_a_fullwidth_word(text):
    assert is_sexual(text) and not is_explicit(text)


@pytest.mark.parametrize("text", [r"She was\nnaked.", r"It got wet\ndown there", r"裸で\nSEXした"])
def test_is_sexual_reads_a_raw_line_break_as_a_space(text):
    assert is_sexual(text) and not is_explicit(text)


@pytest.mark.parametrize("text", ["Dicks", "their cocks", "two blowjobs"])
def test_is_sexual_takes_plurals_the_tested_list_missed(text):
    """On purpose wider than the list the experiments ran with, which had these three in the singular only."""
    assert is_sexual(text) and not is_explicit(text)


@pytest.mark.parametrize("script", ["nana_a_h01.ks", "nana_a_h.ks", "scenario/h_01.ks", "Rio1\\h_01.ws2", "小春_０１ｈ.ks"])
def test_an_h_scene_script_is_kept_out_whole(script):
    assert kept_out(script, scene()) == set(range(1, 61))


@pytest.mark.parametrize("script", ["nana_a_01.ks", "ch_hall.ks", "h_scenes/nana_a_01.ks"])
def test_a_clean_script_with_an_ordinary_name_keeps_out_nothing(script):
    assert kept_out(script, scene()) == set()


@pytest.mark.parametrize("changed", [{"source": "精液が出る"}, {"speaker": "痴女"}, {"translation": "Ah♥"}])
def test_an_explicit_row_keeps_out_fifteen_rows_on_either_side(changed):
    assert kept_out("nana_a_01.ks", scene(**changed)) == set(range(5, 36))


def test_the_rows_around_an_explicit_one_stop_at_the_ends_of_the_script():
    rows = scene(source="精液が出る")[17:23]  # rows 18 to 23
    assert kept_out("nana_a_01.ks", rows) == set(range(18, 24))


def test_the_rows_around_two_explicit_ones_join_where_they_overlap():
    rows = [row._replace(source="精液が出る") if row.id == 30 else row for row in scene(source="精液が出る")]
    assert kept_out("nana_a_01.ks", rows) == set(range(5, 46))


@pytest.mark.parametrize("script", ["nana_a_01.ks", "nana_a_h01.ks"])
def test_a_script_without_rows_keeps_out_nothing(script):
    assert kept_out(script, []) == set()


def test_a_sexual_english_word_keeps_out_its_own_row_only():
    assert kept_out("nana_a_01.ks", scene(translation="She was naked.")) == {20}
    assert kept_out("nana_a_01.ks", scene(source="朝からSEXした", translation=None)) == {20}
    assert kept_out("nana_a_01.ks", scene(translation=None)) == set()


def test_narration_without_a_speaker_is_read_too():
    assert kept_out("nana_a_01.ks", scene(speaker=None)) == set()
    assert kept_out("nana_a_01.ks", scene(speaker=None, source="精液が出る")) == set(range(5, 36))
