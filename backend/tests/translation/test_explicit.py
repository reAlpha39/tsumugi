from app.translation.explicit import guard_error, is_explicit


def test_is_explicit_matches_words_and_hearts():
    assert is_explicit("「あっ♥」")
    assert is_explicit("中出しして")
    assert not is_explicit("おはよう、先輩。")


def test_guard_error_is_a_guarded_block():
    e = guard_error("codex")
    assert (e.reason, e.guarded, str(e)) == ("blocked", True, "kept from codex by the content guard")
