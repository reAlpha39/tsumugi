from collections import Counter

from app.engines.kirikiri.ks_parser import ParserConfig, parse
from app.engines.kirikiri.tags import (
    Masked,
    classify,
    keep_tags,
    mask,
    mask_translation,
    stray_placeholders,
    unmask,
)
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS


def test_mask_sample_bodies():
    r = parse(SAMPLE_KS, SAMPLE_CONFIG)
    m0 = mask(r[0].body_raw, SAMPLE_CONFIG)
    assert m0 == Masked('[[T0]]「シロウ、下がって！」', ('[voice storage="s01"]',))
    assert mask(r[1].body_raw, SAMPLE_CONFIG).view == "夜の聖《せい》杯戦争が始まる。もう戻れない。"
    assert mask(r[6].body_raw, SAMPLE_CONFIG).view == "「[括弧]」"


def test_classify_defaults_and_unknown():
    assert [classify(n, SAMPLE_CONFIG) for n in ("voice", "r", "ruby", "mystery")] == ["keep", "reflow", "ruby", "keep"]


def test_unmask_uses_configured_reflow_names():
    config = ParserConfig.from_dict({"tag_classes": {"reflow": ["br"]}})
    m = mask("a[br]b", config)
    assert m.view == "ab" and unmask("x[br]y", m) == "x y"


def test_mask_ruby_without_following_text_is_dropped():
    assert mask('a[ruby text="x"][l]', SAMPLE_CONFIG) == Masked("a[[T0]]", ("[l]",))


def test_unmask_restores_tags_and_escapes_brackets():
    m = Masked('[[T0]]「x」', ('[voice storage="s01"]',))
    assert unmask('[[T0]]"Shirou [sic], get back!"', m) == '[voice storage="s01"]"Shirou [[sic], get back!"'


def test_unmask_keeps_unknown_placeholder_literal():
    m = Masked("[[T0]]x", ("[voice a]",))
    raw = unmask("[[T0]]hi [[T5]]", m)
    assert raw == "[voice a]hi [[[[T5]]" and stray_placeholders(raw) == ["[[T5]]"]
    assert mask_translation(raw, m) == "[[T0]]hi [[T5]]"


def test_unmask_cleans_llm_line_breaks():  # Review Focus 1
    m = Masked("x", ())
    assert unmask("The war\nbegins.[r]  No  turning back. ", m) == "The war begins. No turning back."


def test_unmask_does_not_collapse_spaces_inside_tags():
    m = Masked("[[T0]]x", ('[font face="a  b"]',))
    assert unmask("[[T0]]  hi", m) == '[font face="a  b"] hi'


def test_mask_translation_round_trip():
    m = Masked('[[T0]]x', ('[voice storage="s01"]',))
    raw = unmask('[[T0]]"Hi [there]"', m)
    assert mask_translation(raw, m) == '[[T0]]"Hi [there]"'


def test_mask_translation_does_not_match_a_tag_inside_an_escaped_bracket():
    m = Masked("[[T0]]", ("[sic]",))
    assert mask_translation("[[sic] [sic]", m) == "[sic] [[T0]]"


def test_mask_translation_unescapes_brackets_when_the_source_has_no_tags():
    assert mask_translation("「[[括弧]」", Masked("「[括弧]」", ())) == "「[括弧]」"


def test_mask_translation_duplicate_tags_keep_their_indices():
    m = Masked("[[T0]]a[[T1]]", ("[l]", "[l]"))
    assert mask_translation(unmask(m.view, m), m) == m.view


def test_keep_tags_normalizes_cmd_to_inline():
    assert keep_tags('@voice storage="s01"\r\n「x」[r]', SAMPLE_CONFIG) == Counter({'[voice storage="s01"]': 1})


def test_keep_tags_translation_at_sign_is_text():
    assert keep_tags("@home is here", SAMPLE_CONFIG, at_line_start=False) == Counter()
