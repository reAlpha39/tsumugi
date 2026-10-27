import pytest

from app.translation.fluency_guard import (
    HONORIFIC_SUFFIXES,
    STANDALONE_HONORIFICS,
    GuardResult,
    check_rewrite,
)


def test_constants():
    assert HONORIFIC_SUFFIXES == (
        "san",
        "kun",
        "chan",
        "sama",
        "senpai",
        "sensei",
        "dono",
        "nee",
        "nii",
    )
    assert STANDALONE_HONORIFICS == (
        "senpai",
        "sensei",
        "sama",
        "dono",
    )


def test_dropped_placeholder_fails_and_moved_placeholder_passes():
    dropped = check_rewrite("Look at [[T0]]", "Look at", [], standalone_honorifics=True)
    assert not dropped.ok
    assert dropped.dropped == ("placeholder [[T0]]",)

    moved = check_rewrite("Look at [[T0]]", "[[T0]] Look at", [], standalone_honorifics=True)
    assert moved.ok
    assert moved.dropped == ()


def test_dropped_glossary_term_fails():
    res = check_rewrite("Touko arrived today.", "She arrived today.", ["Touko"], standalone_honorifics=True)
    assert not res.ok
    assert res.dropped == ("glossary term Touko",)


def test_capitalised_glossary_term_is_case_sensitive():
    # Target "Ran" is capitalized, so it matches case-sensitively.
    # "she ran off" does not contain "Ran", so the term was not in the draft.
    # Therefore, rewriting to "she dashed off" passes.
    res = check_rewrite("she ran off", "she dashed off", ["Ran"], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()


def test_lowercase_glossary_term_is_case_insensitive():
    # Target "ran" is lowercase, so it matches case-insensitively.
    # Draft "she ran off" has "ran", rewrite "she dashed off" drops it -> fails.
    res = check_rewrite("she ran off", "she dashed off", ["ran"], standalone_honorifics=True)
    assert not res.ok
    assert res.dropped == ("glossary term ran",)

    # Rewrite keeping "ran" in different casing ("Ran") passes.
    res_kept = check_rewrite("she ran off", "she Ran off", ["ran"], standalone_honorifics=True)
    assert res_kept.ok
    assert res_kept.dropped == ()


def test_mr_is_protected_by_boundary_rule():
    # Boundary (?<!\w)term(?!\w) correctly protects trailing punctuation like "Mr."
    res_dropped = check_rewrite("Hello, Mr. Smith.", "Hello, Smith.", ["Mr."], standalone_honorifics=True)
    assert not res_dropped.ok
    assert res_dropped.dropped == ("glossary term Mr.",)

    res_kept = check_rewrite("Hello, Mr. Smith.", "Greetings, Mr. Smith.", ["Mr."], standalone_honorifics=True)
    assert res_kept.ok
    assert res_kept.dropped == ()


def test_empty_glossary_target_is_skipped():
    res = check_rewrite("Hello world.", "Hi world.", ["", "   "], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()


def test_dropped_mika_san_fails():
    res = check_rewrite("Mika-san was here", "Mika was here", [], standalone_honorifics=True)
    assert not res.ok
    assert res.dropped == ("honorific Mika-san",)


def test_repeated_aya_san_reduced_passes():
    res = check_rewrite(
        "Aya-san said Aya-san would come",
        "Aya-san said she would come",
        [],
        standalone_honorifics=True,
    )
    assert res.ok
    assert res.dropped == ()


def test_swapped_honorifics_fail():
    res = check_rewrite(
        "Aya-san and Mika-chan",
        "Aya-chan and Mika-san",
        [],
        standalone_honorifics=True,
    )
    assert not res.ok
    assert set(res.dropped) == {"honorific Aya-san", "honorific Mika-chan"}


def test_stutter_host_ignored_and_dropped_nii_san_fails():
    # "N-Nii-san": host "N" has 1 letter so ("n", "nii") is ignored; host "Nii" has 3 letters so ("nii", "san") is kept.
    res_pass = check_rewrite("N-Nii-san, wait", "Nii-san, wait", [], standalone_honorifics=True)
    assert res_pass.ok
    assert res_pass.dropped == ()

    # Dropping "Nii-san" altogether fails
    res_fail = check_rewrite("N-Nii-san, wait", "Wait!", [], standalone_honorifics=True)
    assert not res_fail.ok
    assert res_fail.dropped == ("honorific Nii-san",)

    # 1-letter host like "N-san" is ignored entirely
    res_single = check_rewrite("N-san, wait", "Wait!", [], standalone_honorifics=True)
    assert res_single.ok
    assert res_single.dropped == ()


def test_u2011_hyphen_in_draft_matches_ascii_hyphen():
    # Non-breaking hyphen \u2011 normalized to -
    res1 = check_rewrite("Mika\u2011san, wait!", "Mika-san, wait!", [], standalone_honorifics=True)
    assert res1.ok
    assert res1.dropped == ()

    # Hyphen \u2010 normalized to -
    res2 = check_rewrite("Mika\u2010san, wait!", "Mika-san, wait!", [], standalone_honorifics=True)
    assert res2.ok
    assert res2.dropped == ()


def test_extra_honorifics_in_rewrite_pass():
    res = check_rewrite(
        "Aya-san went home.",
        "Aya-san and Mika-chan went home.",
        [],
        standalone_honorifics=True,
    )
    assert res.ok
    assert res.dropped == ()


def test_case_only_changes_pass():
    res = check_rewrite("aya-san, wait!", "Aya-San, wait!", [], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()


def test_draft_with_nothing_to_protect_passes():
    res = check_rewrite("The weather is nice.", "The weather feels great.", [], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()


def test_standalone_honorific_senpai_fails_on_and_passes_off():
    # Fails when standalone_honorifics=True
    res_on = check_rewrite("Senpai, wait!", "Hey, wait!", [], standalone_honorifics=True)
    assert not res_on.ok
    assert res_on.dropped == ("standalone honorific Senpai",)

    # Passes when standalone_honorifics=False
    res_off = check_rewrite("Senpai, wait!", "Hey, wait!", [], standalone_honorifics=False)
    assert res_off.ok
    assert res_off.dropped == ()


def test_repeated_standalone_senpai_reduced_passes():
    res = check_rewrite("Senpai! Senpai!", "Senpai!", [], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()


def test_hyphenated_senpai_is_pair_not_standalone():
    # "Aya-senpai" is a pair (aya, senpai), not a standalone bare word
    res_pass = check_rewrite("Aya-senpai, hi", "Aya-senpai, hello", [], standalone_honorifics=True)
    assert res_pass.ok
    assert res_pass.dropped == ()

    # When rewritten to "Aya, hello", it fails as the pair (aya, senpai)
    res_fail = check_rewrite("Aya-senpai, hi", "Aya, hello", [], standalone_honorifics=True)
    assert not res_fail.ok
    assert res_fail.dropped == ("honorific Aya-senpai",)
