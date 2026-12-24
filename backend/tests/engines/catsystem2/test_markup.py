import pytest

from app.engines.catsystem2.markup import UnknownMarkup, to_plain


@pytest.mark.parametrize("raw, view, tokens", [
    ("「はい。」\\@", "「はい。」", ()),
    ("前半。\\n後半", "前半。\n後半", ()),
    ("まだ\\@\\n", "まだ", ()),                                   # an outer break is dropped
    ("[渚沙/なぎさ]が来た", "渚沙《なぎさ》が来た", ()),
    ("[渚沙/]が来た", "渚沙が来た", ()),
    ("俺は$str10$str20です", "俺は[T0][T1]です", ("$str10", "$str20")),
    ("$str20２人", "[T0]２人", ("$str20",)),                       # full-width digits are text
    ("\\fll\\c0xff9875ef;忘れて！\\fn」", "[T0][T1]忘れて！[T2]」", ("\\fll", "\\c0xff9875ef;", "\\fn")),
    ("\\f35「み」", "[T0]「み」", ("\\f35",)),
    ("「Ａ」\\n\\w0;「Ｂ」", "「Ａ」[T0]「Ｂ」", ("\\n\\w0;",)),
    ("ください……♪]", "ください……♪]", ()),                         # a bracket with no partner is text
    ("あ[い", "あ[[い", ()),                                       # the app stores a literal [ as [[
    ("\u3000地の文", "\u3000地の文", ()),                          # an indent is text
])
def test_codes_become_the_source_text(raw, view, tokens):
    assert to_plain(raw) == (view, tokens)


@pytest.mark.parametrize("raw", ["\\x1;あ", "\\$39;あ", "[word]", "あ《い》", "あ》"])
def test_unknown_markup_is_refused_with_the_text(raw):
    with pytest.raises(UnknownMarkup) as error:
        to_plain(raw)
    assert repr(raw) in str(error.value)


def test_the_refusal_shows_only_the_start_of_a_long_text():
    with pytest.raises(UnknownMarkup) as error:
        to_plain("\\x1;" + "あ" * 500)
    assert len(str(error.value)) < 100
