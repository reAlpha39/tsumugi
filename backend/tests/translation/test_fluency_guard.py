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


@pytest.mark.parametrize("hyphen", ["\u2010", "\u2011"])
def test_unicode_hyphen_reads_as_ascii_hyphen(hyphen):
    # A pair spelled with U+2010 or U+2011 in the draft is still protected: dropping it fails
    dropped = check_rewrite(f"Mika{hyphen}san is late.", "Mika is late.", [], standalone_honorifics=True)
    assert not dropped.ok
    assert dropped.dropped == ("honorific Mika-san",)

    # ...and a rewrite that spells the pair with the odd hyphen keeps an ASCII-hyphen pair
    kept = check_rewrite("Mika-san is late.", f"Mika{hyphen}san is late.", [], standalone_honorifics=True)
    assert kept.ok
    assert kept.dropped == ()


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


@pytest.mark.parametrize("apostrophe", ["'", "’", "‘"])
def test_apostrophe_does_not_break_honorific_or_standalone_words(apostrophe):
    # "Mika-san's" is still the pair (mika, san), not a suffix "san's"
    res = check_rewrite("Mika-san is late.", f"Mika-san{apostrophe}s late.", [], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()

    # "Senpai's" is still the bare word senpai
    res = check_rewrite("Senpai is late.", f"Senpai{apostrophe}s late.", [], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()

    # dropping the honorific from a possessive fails
    res = check_rewrite(
        f"Mika-san{apostrophe}s room", f"Mika{apostrophe}s place", [], standalone_honorifics=True
    )
    assert not res.ok
    assert res.dropped == ("honorific Mika-san",)

    # dropping a possessive bare word fails with the setting on and passes with it off
    res = check_rewrite(f"Senpai{apostrophe}s room", "My room", [], standalone_honorifics=True)
    assert not res.ok
    assert res.dropped == ("standalone honorific Senpai",)
    assert check_rewrite(f"Senpai{apostrophe}s room", "My room", [], standalone_honorifics=False).ok

    # keeping the pair in the possessive passes
    res = check_rewrite(
        f"Mika-san{apostrophe}s room", f"Mika-san{apostrophe}s place", [], standalone_honorifics=True
    )
    assert res.ok


def test_curly_apostrophe_matches_ascii_in_glossary_target():
    # A target spelled with ' protects a draft that spells it with U+2019
    res = check_rewrite("Saber’s sword shone.", "The blade shone.", ["Saber's"], standalone_honorifics=True)
    assert not res.ok
    assert res.dropped == ("glossary term Saber's",)

    kept = check_rewrite("Saber's sword shone.", "Saber’s blade shone.", ["Saber's"], standalone_honorifics=True)
    assert kept.ok


@pytest.mark.parametrize(
    ("draft", "rewrite", "dropped"),
    [
        ("S-Senpai! Wait!", "Upperclassman! Wait!", "standalone honorific Senpai"),
        ("Wait--Senpai!", "Wait--Upperclassman!", "standalone honorific Senpai"),
        ("Senpai--wait", "Upperclassman--wait", "standalone honorific Senpai"),
        ("Senpai-tachi, hello", "Upperclassmen, hello", "standalone honorific Senpai"),
    ],
)
def test_standalone_word_next_to_hyphen_is_protected(draft, rewrite, dropped):
    res_on = check_rewrite(draft, rewrite, [], standalone_honorifics=True)
    assert not res_on.ok
    assert res_on.dropped == (dropped,)

    res_off = check_rewrite(draft, rewrite, [], standalone_honorifics=False)
    assert res_off.ok
    assert res_off.dropped == ()


def test_standalone_word_next_to_hyphen_kept_passes_and_stutter_pair_still_ignored():
    assert check_rewrite("S-Senpai! Wait!", "Senpai! Wait!", [], standalone_honorifics=True).ok
    assert check_rewrite("Wait--Senpai!", "Hey--Senpai!", [], standalone_honorifics=True).ok
    assert check_rewrite("Senpai-tachi, hello", "Senpai-tachi, hi", [], standalone_honorifics=True).ok
    # the stutter rule for the suffix pair stays: "N-Nii-san" polished to "Nii-san" passes
    assert check_rewrite("N-Nii-san, wait", "Nii-san, wait", [], standalone_honorifics=True).ok


def test_suffix_consumed_by_a_pair_is_not_also_a_bare_word():
    # "Aya-senpai" is one pair match: the same text with the pair kept passes even though
    # no bare "Senpai" is left, and a rewrite that keeps only a bare "Senpai" still fails the pair
    kept = check_rewrite("Aya-senpai, hi", "Aya-senpai, hello", [], standalone_honorifics=True)
    assert kept.ok
    bare_only = check_rewrite("Aya-senpai, hi", "Senpai, hello", [], standalone_honorifics=True)
    assert not bare_only.ok
    assert bare_only.dropped == ("honorific Aya-senpai",)


def test_repeated_placeholder_dropped_to_one_fails_and_both_kept_passes():
    # placeholders are compared by count, unlike honorific pairs
    dropped = check_rewrite("[[T0]]Hi [[T0]]", "[[T0]] hi", [], standalone_honorifics=True)
    assert not dropped.ok
    assert dropped.dropped == ("placeholder [[T0]]",)

    kept = check_rewrite("[[T0]]Hi [[T0]]", "[[T0]]Hello [[T0]]", [], standalone_honorifics=True)
    assert kept.ok


def test_glossary_term_is_not_matched_inside_a_longer_word():
    # Trailing boundary: "Mr" is not inside "Mrs.", so the term was not in the draft
    res = check_rewrite("Mrs. Tanaka is here.", "She is here.", ["Mr"], standalone_honorifics=True)
    assert res.ok
    assert res.dropped == ()

    # ...while a real "Mr." is still protected
    res = check_rewrite("Mr. Tanaka is here.", "Mister Tanaka is here.", ["Mr"], standalone_honorifics=True)
    assert not res.ok
    assert res.dropped == ("glossary term Mr",)

    # Leading boundary: "ann" is not inside "Joann", so the term was not in the draft
    res = check_rewrite("Joann is here.", "She is here.", ["ann"], standalone_honorifics=True)
    assert res.ok


def test_a_swap_between_forms_of_one_entry_passes():
    group = ("Atashi-chan-sama", "the great me")
    result = check_rewrite(
        "That's why Atashi-chan-sama got asked.",
        "That's why the great me got dragged into this.",
        [], standalone_honorifics=True, form_groups=[group],
    )
    assert result.ok


def test_dropping_every_form_of_a_group_is_refused():
    group = ("Atashi-chan-sama", "the great me")
    result = check_rewrite(
        "That's why Atashi-chan-sama got asked.",
        "That's why I got dragged into this.",
        [], standalone_honorifics=True, form_groups=[group],
    )
    assert set(result.dropped) == {"glossary term Atashi-chan-sama", "honorific Atashi-chan", "honorific chan-sama"}


def test_an_honorific_outside_the_swapped_form_is_still_protected():
    group = ("Atashi-chan-sama", "the great me")
    result = check_rewrite(
        "Atashi-chan-sama told Kiriko-san.", "The great me told Kiriko.",
        [], standalone_honorifics=True, form_groups=[group],
    )
    assert not result.ok
    assert "honorific Kiriko-san" in result.dropped


def test_without_groups_the_swap_is_refused_as_today():
    result = check_rewrite(
        "That's why Atashi-chan-sama got asked.",
        "That's why the great me got dragged into this.",
        ["Atashi-chan-sama"], standalone_honorifics=True, form_groups=(),
    )
    assert not result.ok


def test_a_group_absent_from_the_draft_asks_nothing():
    result = check_rewrite(
        "The day is sunny.", "It is bright outside.", [],
        standalone_honorifics=True,
        form_groups=[("Atashi-chan-sama", "the great me")],
    )
    assert result.ok


def test_same_honorific_outside_swapped_form_is_protected():
    result = check_rewrite(
        "Kiriko-san the leader met Kiriko-san.", "The chief met Kiriko.", [],
        standalone_honorifics=True, form_groups=[("Kiriko-san the leader", "the chief")],
    )
    assert "honorific Kiriko-san" in result.dropped


def test_standalone_honorific_outside_swapped_form_is_protected():
    result = check_rewrite(
        "Senpai the leader met Senpai.", "The chief met her.", [],
        standalone_honorifics=True, form_groups=[("Senpai the leader", "the chief")],
    )
    assert "standalone honorific Senpai" in result.dropped


def test_honorific_extending_beyond_swapped_form_is_protected():
    result = check_rewrite(
        "Kiriko-san spoke.", "The chief spoke.", [],
        standalone_honorifics=True, form_groups=[("Kiriko", "the chief")],
    )
    assert "honorific Kiriko-san" in result.dropped


def test_honorifics_inside_swapped_form_with_hyphenated_continuation_are_exempt():
    result = check_rewrite(
        "Atashi-chan-sama-like behavior", "the great me-like behavior", [],
        standalone_honorifics=True, form_groups=[("Atashi-chan-sama", "the great me")],
    )
    assert result.ok


def test_a_flexible_form_matches_in_any_case():
    # The form was recorded from a sentence-initial use; a mid-sentence use is still that form.
    result = check_rewrite(
        "The great me is here.", "And the great me is here.",
        [], standalone_honorifics=False, form_groups=[("Atashi-chan-sama", "The great me")],
    )
    assert result.ok


def test_a_fixed_target_with_a_capital_stays_case_sensitive():
    result = check_rewrite("Kiriko is here.", "kiriko is here.", ["Kiriko"], standalone_honorifics=False)
    assert result.dropped == ("glossary term Kiriko",)
