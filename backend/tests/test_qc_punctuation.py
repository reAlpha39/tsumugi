from app.qc.punctuation import punctuation_chars, to_ascii


def test_to_ascii_cjk_punctuation():
    assert to_ascii("「Hi」、ok。") == ('"Hi",ok.', ['「 to "', '」 to "', '、 to ,', '。 to .'])


def test_to_ascii_fullwidth_forms():
    assert to_ascii("ＡＢ１") == ("AB1", ["Ａ to A", "Ｂ to B", "１ to 1"])


def test_to_ascii_fullwidth_space():
    assert to_ascii("a　b") == ("a b", ["　 to  "])


def test_to_ascii_ellipsis():
    assert to_ascii("wait…") == ("wait...", ["… to ..."])


def test_to_ascii_quotes_and_dashes():
    assert to_ascii("“x” — y") == ('"x" - y', ['“ to "', '” to "', "— to -"])


def test_to_ascii_skips_tags():
    assert to_ascii('[ruby text="あ。"]x。') == ('[ruby text="あ。"]x.', ["。 to ."])


def test_fullwidth_left_bracket_maps_to_the_escaped_form():
    # stored translations escape `[` as `[[`, so a bare `[` would read as the start of a tag
    assert to_ascii("［x］") == ("[[x]", ["［ to [[", "］ to ]"])


def test_unmapped_character_reported_but_not_replaced():
    assert punctuation_chars("a〜b") == ["〜"]
    assert to_ascii("a〜b") == ("a〜b", [])


def test_plain_ascii_no_changes():
    assert punctuation_chars("plain ASCII") == []
    assert to_ascii("plain ASCII") == ("plain ASCII", [])
