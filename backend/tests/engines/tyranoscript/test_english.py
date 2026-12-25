"""A stored translation as TyranoScript text."""

import pytest

from app.engines.tyranoscript.english import choice, message, name

NB = "\u00a0"


@pytest.mark.parametrize(("stored", "pieces"), [
    ("*thud* It's [[one] & two", [("text", "*thud* It's ［one］ & two")]),
    ('A [emb exp="f.a[0]"], B', [("text", "A "), ("tag", 'emb exp="f.a[0]"'), ("text", ", B")]),
    ("C:\\d <b>", [("text", "C:＼d ＜b>")]),
    ("&amp; &lt R&D &copy", [("text", "＆amp; ＆lt R&D ＆copy")]),  # a browser reads some without the `;`
    ("50% & up", [("text", "50% & up")]),
    ("%50", [("text", "％50")]),
    ("& so", [("text", "＆ so")]),
    ("[l]%50[l]& so", [("tag", "l"), ("text", "％50"), ("tag", "l"), ("text", "＆ so")]),
    ("; no\r\nbreak\t// x ", [("text", "; no break // x")]),
    ("「あ」 é ♥", [("text", "「あ」 é ♥")]),
    (" \u3000\n", []),
    ("[l]", []),
    ("[l] [p]", []),
    ("[l]\u3000[p]", []),
])
def test_a_message(stored, pieces):
    assert message(stored) == tuple(pieces)


def test_a_huge_character_reference_is_escaped_not_raised():
    # `html.unescape` raises on a number past Python's int limit
    assert message("&#" + "9" * 5000) == (("text", "＆#" + "9" * 5000),)


@pytest.mark.parametrize(("stored", "expected"), [
    ('He said "go", #2 [[x]', "He&Tab;said&Tab;”go”,&Tab;＃2&Tab;［x］"),
    ("don't = <i>&amp;", "don't&Tab;=&Tab;＜i>＆amp;"),
    ("%5", "％5"), ("&5", "＆5"), (" Yes\nno ", "Yes&Tab;no"), ("\u3000", ""),
])
def test_a_choice(stored, expected):
    assert choice(stored) == expected


@pytest.mark.parametrize(("english", "expected"), [
    ("Young Knight", f"Young{NB}Knight"), ('Al "A" [#2]', f"Al{NB}”A”{NB}［＃2］"),
    ("O'Neil & Co", f"O'Neil{NB}&{NB}Co"), ("%Bug", "％Bug"), (" ", ""),
])
def test_a_name(english, expected):
    assert name(english) == expected
