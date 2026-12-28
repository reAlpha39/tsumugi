from app.translation.explicit import H_FILE, guard_error, is_explicit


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
