import pytest

from app.engines.nscripter2.markup import UnknownMarkup, to_plain


@pytest.mark.parametrize(("raw", "plain"), [
    ("　朝だ。　 ", "朝だ。"), ("　　朝だ。", "　朝だ。"), ("{膣中/なか}と{犬/こ}", "膣中《なか》と犬《こ》"), ("{雨/}", "雨"),
    ("[注]だ", "[[注]だ"), ("a}b", "a}b"), ("　", "　"), ("", ""),
])
def test_the_text_the_pipeline_sees(raw, plain):
    assert to_plain(raw, hearts=False) == plain


def test_a_heart_only_where_the_game_makes_one():
    assert to_plain("好き〓", hearts=True) == "好き♥"
    assert to_plain("好き〓", hearts=False) == "好き〓"


@pytest.mark.parametrize("raw", ["あ\\nい", "《あ", "あ》", "{膣中", "{/なか}", "{あ/い/う}"])
def test_unknown_codes_are_refused(raw):
    with pytest.raises(UnknownMarkup):
        to_plain(raw, hearts=True)
