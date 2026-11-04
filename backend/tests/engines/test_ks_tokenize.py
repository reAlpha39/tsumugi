import pytest

from app.engines.kirikiri.ks_parser import (
    NotText,
    ParseError,
    ParserConfig,
    decode_script,
    encode_utf16,
    tokenize,
)
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes


def test_decode_utf16_cp932_and_reject_binary():
    assert decode_script(ks_bytes(SAMPLE_KS, "utf-16")) == (SAMPLE_KS, "utf-16")
    assert decode_script(ks_bytes(SAMPLE_KS, "cp932")) == (SAMPLE_KS, "cp932")
    with pytest.raises(NotText):
        decode_script(bytes(range(256)) * 4)


def test_decode_utf8_bom():  # spec 11: UTF-8 input
    assert decode_script(b"\xef\xbb\xbf" + "あ[p]\r\n".encode("utf-8")) == ("あ[p]\r\n", "utf-8-sig")
    assert decode_script("イベントボイス[p]\r\n".encode("utf-8")) == ("イベントボイス[p]\r\n", "utf-8")


def test_decode_rejects_control_chars_that_cp932_accepts():
    with pytest.raises(NotText):
        decode_script(b"abc\x01\x02def")


def test_decode_rejects_invalid_utf16():
    with pytest.raises(NotText):
        decode_script(b"\xff\xfe\x00\xd8")  # lone high surrogate


def test_encode_utf16_has_bom():
    assert encode_utf16("a") == b"\xff\xfea\x00"


def test_from_dict_defaults_and_validation():
    assert ParserConfig.from_dict({}) == ParserConfig()
    assert ParserConfig.from_dict(SAMPLE_CONFIG.to_dict()) == SAMPLE_CONFIG
    for bad in [
        {"boundary_tags": 5},
        {"boundary_tags": ["p", 3]},
        {"speaker_pattern": "("},
        {"unknown": 1},
        {"skip_blocks": [["a"]]},
        {"speaker_tag": 3},
        {"tag_classes": {"bogus": []}},
        {"tag_classes": {"keep": "p"}},
    ]:
        with pytest.raises(ValueError):
            ParserConfig.from_dict(bad)


@pytest.mark.parametrize("bad", [["boundary_tags"], "speaker_tag", None])
def test_from_dict_rejects_non_dict(bad):
    with pytest.raises(ValueError):
        ParserConfig.from_dict(bad)


def test_from_dict_requires_speaker_capture_group():  # Decision 3 uses group 1
    with pytest.raises(ValueError, match="speaker_pattern"):
        ParserConfig.from_dict({"speaker_pattern": "^【.+?】"})
    assert ParserConfig.from_dict({"speaker_pattern": "^【(.+?)】"}) == ParserConfig()


def test_from_dict_error_names_key():
    with pytest.raises(ValueError, match="boundary_tags"):
        ParserConfig.from_dict({"boundary_tags": 5})
    with pytest.raises(ValueError, match="unknown"):
        ParserConfig.from_dict({"unknown": 1})


def kinds(text, **cfg):
    return [(t.kind, t.name or t.value) for t in tokenize(text, ParserConfig.from_dict(cfg)) if t.kind != "newline"]


def test_line_kinds_and_escape():
    assert kinds(';c\n//cpp comment\n*lab|t\n@voice storage="s"\n\t「[[x]」') == [
        ("comment", ""), ("comment", ""), ("label", ""), ("cmd", "voice"), ("text", "「[x]」")]


def test_tag_attrs_quotes_and_bracket_in_quotes():
    tag = tokenize('[link target=*a hint="a]b" flag]', ParserConfig())[0]
    assert tag.name == "link"
    assert [(a.name, a.value, a.quote) for a in tag.attrs] == [("target", "*a", None), ("hint", "a]b", '"'), ("flag", "", None)]


def test_attr_spans_include_quotes():
    src = '[ruby text="せい" x=y]'
    tag = tokenize(src, ParserConfig())[0]
    text, x = tag.attrs
    assert src[text.start:text.end] == '"せい"' and text.value == "せい"
    assert src[x.start:x.end] == "y"


def test_single_quoted_attr():
    tag = tokenize("[a b='c d']", ParserConfig())[0]
    assert (tag.attrs[0].value, tag.attrs[0].quote) == ("c d", "'")


def test_cmd_attrs_have_absolute_spans():
    src = 'あ\n@voice storage="s01"'
    cmd = tokenize(src, ParserConfig())[2]
    assert cmd.kind == "cmd" and cmd.name == "voice"
    a = cmd.attrs[0]
    assert src[a.start:a.end] == '"s01"' and cmd.end == len(src)


def test_skip_block_is_one_token():
    toks = tokenize('[iscript]\nvar x = "[p";\n[endscript]\nあ', ParserConfig())
    assert [t.kind for t in toks if t.kind != "newline"] == ["skip", "text"]


def test_skip_block_with_at_end_command():
    src = "@iscript\nvar a;\n@endscript\nあ"
    toks = [t for t in tokenize(src, ParserConfig()) if t.kind != "newline"]
    assert [t.kind for t in toks] == ["skip", "text"]
    assert src[toks[0].start:toks[0].end] == "@iscript\nvar a;\n@endscript"


def test_unclosed_skip_block():
    with pytest.raises(ParseError, match="unclosed iscript block"):
        tokenize("[iscript]\nvar a;\n", ParserConfig())


def test_unclosed_tag_reports_line():
    with pytest.raises(ParseError) as e:
        tokenize("あ\nい[voice storage=x\nう", ParserConfig())
    assert e.value.line_no == 2 and "unclosed tag" in e.value.reason


def test_unclosed_tag_at_eof():
    with pytest.raises(ParseError, match="unclosed tag"):
        tokenize("あ[p", ParserConfig())


def test_at_line_start_false_treats_at_as_text():
    assert tokenize("@mail", ParserConfig(), at_line_start=False)[0].kind == "text"


def test_tokens_tile_the_input_with_crlf():
    toks = tokenize(SAMPLE_KS, SAMPLE_CONFIG)
    assert toks[0].start == 0 and toks[-1].end == len(SAMPLE_KS)
    # the only gaps between tokens are leading tabs
    gaps = [SAMPLE_KS[a.end:b.start] for a, b in zip(toks, toks[1:])]
    assert set(gaps) == {"", "\t"}
    # the 2 line breaks inside the [iscript] block belong to the skip token
    assert [SAMPLE_KS[t.start:t.end] for t in toks if t.kind == "newline"] == ["\r\n"] * (SAMPLE_KS.count("\r\n") - 2)


def test_newline_variants_are_single_tokens():
    toks = tokenize("a\r\nb\nc\rd", ParserConfig())
    assert [t.kind for t in toks] == ["text", "newline", "text", "newline", "text", "newline", "text"]


def test_sample_tokens():
    toks = tokenize(SAMPLE_KS, SAMPLE_CONFIG)
    named = {(t.kind, t.name) for t in toks if t.kind in ("tag", "cmd", "skip")}
    assert {("cmd", "voice"), ("tag", "ruby"), ("tag", "select")} <= named
    assert sum(t.kind == "skip" for t in toks) == 1
    last_text = [t for t in toks if t.kind == "text"][-1]
    assert last_text.value == "「[括弧]」"
    assert SAMPLE_KS[last_text.start:last_text.end] == "「[[括弧]」"


def test_leading_tab_before_comment_label_and_text_span():
    src = "\t;c\n\t*l\n\tあ"
    toks = [t for t in tokenize(src, ParserConfig()) if t.kind != "newline"]
    assert [t.kind for t in toks] == ["comment", "label", "text"]
    assert src[toks[2].start:toks[2].end] == "あ"  # leading tab is not part of the text span


def test_escaped_bracket_is_one_text_token():
    src = "a[[b"
    (t,) = tokenize(src, ParserConfig())
    assert (t.kind, t.value, t.start, t.end) == ("text", "a[b", 0, 4)
