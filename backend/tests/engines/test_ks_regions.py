import pytest

from app.engines.kirikiri.ks_parser import (
    Edit,
    ParserConfig,
    StaleRegion,
    decode_script,
    encode_utf16,
    parse,
    render_script,
    tokenize,
)
from tests.fixtures import SAMPLE_CONFIG, SAMPLE_KS, ks_bytes


def regions():
    return parse(SAMPLE_KS, SAMPLE_CONFIG)


def test_sample_regions():
    r = regions()
    assert [(x.line_type, x.speaker_raw) for x in r] == [
        ("dialogue", "セイバー"), ("narration", None), ("choice", None), ("choice", None),
        ("dialogue", "リン"), ("choice", None), ("narration", None)]
    assert r[0].raw == '【セイバー】\r\n@voice storage="s01"\r\n「シロウ、下がって！」'
    assert r[0].body_raw == '@voice storage="s01"\r\n「シロウ、下がって！」'
    assert r[1].raw == '夜の[ruby text="せい"]聖杯戦争が始まる。[r]\r\nもう戻れない。'
    assert [r[2].body_raw, r[3].body_raw, r[5].body_raw] == ["戦う", "逃げる", "はい"]
    assert r[4].raw == "「待ちなさい」"
    assert r[6].raw == "「[[括弧]」"


def test_default_config_ignores_name_tag_and_select():
    r = parse(SAMPLE_KS, ParserConfig())
    assert len(r) == 6 and r[4].speaker_raw is None


def test_render_with_every_region_unchanged_reproduces_text():  # spec 11: splice identity
    edits = {x.ordinal: Edit(x.source_hash, x.speaker_raw, x.body_raw) for x in regions()}
    out, enc = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, edits))
    assert enc == "utf-16" and out == SAMPLE_KS


def test_render_preserves_everything_outside_edited_regions():  # spec 11: CRLF preserved outside regions
    r = regions()
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, {2: Edit(r[2].source_hash, None, "Fight")}))
    assert out == SAMPLE_KS.replace("戦う", "Fight")


def test_render_without_edits_returns_original_bytes():
    data = ks_bytes(SAMPLE_KS, "cp932")
    assert render_script(data, SAMPLE_CONFIG, {}) == data


def test_render_replaces_speaker_and_body_only():
    r = regions()
    edits = {0: Edit(r[0].source_hash, "Saber", '[voice storage="s01"]"Shirou, get back!"'),
             1: Edit(r[1].source_hash, None, "The war begins.[r]No turning back.")}
    out, enc = decode_script(render_script(ks_bytes(SAMPLE_KS, "cp932"), SAMPLE_CONFIG, edits))
    assert enc == "utf-16"
    assert '【Saber】\r\n[voice storage="s01"]"Shirou, get back!"[p]' in out
    assert "The war begins.[r]No turning back.[l][p]" in out
    assert out.count("戦う") == 1  # untouched regions unchanged


def test_stale_hash_raises():
    with pytest.raises(StaleRegion):
        render_script(ks_bytes(SAMPLE_KS, "utf-16"), SAMPLE_CONFIG, {0: Edit("0" * 40, None, "x")})


@pytest.mark.parametrize("translation", ['Say "yes"', "It's \"fine\"", "Yes it is"])
def test_attr_choice_requoting_reparses(translation):  # Review Focus 2
    r = regions()
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "utf-16"), SAMPLE_CONFIG, {5: Edit(r[5].source_hash, None, translation)}))
    got = parse(out, SAMPLE_CONFIG)[5].body_raw
    assert got == translation or got == translation.replace('"', "”")


# --- edge cases beyond the brief ------------------------------------------------


def test_spans_and_hash():
    r = regions()
    for x in r:
        assert SAMPLE_KS[x.start:x.end] == x.raw and len(x.source_hash) == 40
    assert [x.ordinal for x in r] == list(range(7))
    assert SAMPLE_KS[slice(*r[0].speaker_span)] == "セイバー"
    assert SAMPLE_KS[slice(*r[4].speaker_span)] == "リン"  # tag form: the value without quotes
    assert (r[5].kind, r[5].raw, r[5].quote) == ("attr", '"はい"', '"')
    assert r[2].kind == "choice_pair" and r[0].kind == "message"


def test_ruby_tag_directly_before_text_opens_region():  # Decision 2
    (r,) = parse('[cm][ruby text="よ"]夜だ[p]', ParserConfig())
    assert r.raw == '[ruby text="よ"]夜だ'


def test_tjs_attr_value_is_not_a_region_but_still_a_boundary():  # Decision 5
    cfg = ParserConfig.from_dict({"text_attrs": ["select.text"]})
    r = parse("あ[select text=&f.x]い[p]", cfg)
    assert [x.raw for x in r] == ["あ", "い"]


def test_unquoted_attr_gets_quotes_when_needed():  # Decision 6
    cfg = ParserConfig.from_dict({"text_attrs": ["select.text"]})
    src = "[select text=はい target=*c]\r\n"
    (r,) = parse(src, cfg)
    edits = {0: Edit(r.source_hash, None, "Yes it is]")}
    out, _ = decode_script(render_script(encode_utf16(src), cfg, edits))
    assert out == '[select text="Yes it is]" target=*c]\r\n'
    assert parse(out, cfg)[0].body_raw == "Yes it is]"


def test_tag_speaker_with_space_is_requoted():
    cfg = ParserConfig.from_dict({"speaker_tag": "name.text"})
    src = "[name text=リン]「待ちなさい」[p]"
    (r,) = parse(src, cfg)
    edits = {0: Edit(r.source_hash, "Old Man", "Wait")}
    out, _ = decode_script(render_script(encode_utf16(src), cfg, edits))
    assert out == '[name text="Old Man"]Wait[p]'


def test_unknown_ordinal_is_stale():
    with pytest.raises(StaleRegion) as e:
        render_script(ks_bytes(SAMPLE_KS, "utf-16"), SAMPLE_CONFIG, {7: Edit("0" * 40, None, "x")})
    assert e.value.ordinal == 7


def test_whitespace_only_text_stays_outside_regions():
    r = parse("「a」[p] \r\n【B】\r\n「c」[l] [p]\r\n", ParserConfig())
    assert [(x.raw, x.speaker_raw) for x in r] == [("「a」", None), ("【B】\r\n「c」", "B")]
    assert parse("[cm]\t\r\n*x\r\n", ParserConfig()) == []


@pytest.mark.parametrize("mark, full", [("*", "＊"), (";", "；"), ("@", "＠"), ("//", "／/")])
def test_changed_body_at_line_start_never_reads_as_label_comment_or_command(mark, full):
    r = regions()  # r[0] body and r[1] start a line; r[2] sits after [link ...] mid-line
    edits = {i: Edit(r[i].source_hash, None, f"{mark}sigh") for i in (0, 1, 2)}
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "utf-16"), SAMPLE_CONFIG, edits))
    got = parse(out, SAMPLE_CONFIG)
    assert [x.body_raw for x in got[:3]] == [f"{full}sigh", f"{full}sigh", f"{mark}sigh"]
    assert got[0].speaker_raw == "セイバー"


def test_changed_prefix_speaker_at_line_start_never_reads_as_label():
    cfg = ParserConfig.from_dict({"speaker_pattern": "^(.+?)「"})
    src = "セイバー「はい」[p]"
    (r,) = parse(src, cfg)
    edits = {0: Edit(r.source_hash, "*S", "Yes」")}
    out, _ = decode_script(render_script(encode_utf16(src), cfg, edits))
    assert out == "＊S「Yes」[p]" and parse(out, cfg)[0].speaker_raw == "＊S"


def test_leading_ampersand_in_attr_or_tag_speaker_is_not_tjs():  # Decision 5
    r = regions()
    edits = {4: Edit(r[4].source_hash, "&Co", "Wait"), 5: Edit(r[5].source_hash, None, "&more")}
    out, _ = decode_script(render_script(ks_bytes(SAMPLE_KS, "utf-16"), SAMPLE_CONFIG, edits))
    got = parse(out, SAMPLE_CONFIG)
    assert (got[4].speaker_raw, got[5].body_raw) == ("＆Co", "＆more")


def test_empty_attr_value_is_quoted():
    cfg = ParserConfig.from_dict({"text_attrs": ["select.text"]})
    src = "[select text=はい target=*c]"
    (r,) = parse(src, cfg)
    out, _ = decode_script(render_script(encode_utf16(src), cfg, {0: Edit(r.source_hash, None, "")}))
    assert out == '[select text="" target=*c]'
    assert [(a.name, a.value) for a in tokenize(out, cfg)[0].attrs] == [("text", ""), ("target", "*c")]


def test_blank_line_ends_a_message_when_on():
    text = "【忍】\r\n「えっと」\r\n\r\n移動教室の最中。\r\n\r\n"
    r = parse(text, ParserConfig(blank_line_ends_message=True))
    assert [(x.speaker_raw, x.body_raw) for x in r] == [("忍", "「えっと」"), (None, "移動教室の最中。")]


def test_blank_line_is_ignored_when_off():
    text = "【忍】\r\n「えっと」\r\n\r\n移動教室の最中。\r\n\r\n"
    assert len(parse(text, ParserConfig())) == 1
    assert ParserConfig().to_dict()["blank_line_ends_message"] is False


def test_two_text_lines_without_a_blank_stay_one_message():
    r = parse("一瞬驚いた。\r\n天咲はそのまま。\r\n\r\n", ParserConfig(blank_line_ends_message=True))
    assert [x.body_raw for x in r] == ["一瞬驚いた。\r\n天咲はそのまま。"]


def test_whitespace_only_line_counts_as_blank():
    r = parse("あ\r\n\u3000 \r\nい", ParserConfig(blank_line_ends_message=True))
    assert [x.body_raw for x in r] == ["あ", "い"]


def test_boundary_tags_still_split_with_blank_lines_on():
    r = parse("あ[p]い\r\n\r\n", ParserConfig(blank_line_ends_message=True))
    assert [x.body_raw for x in r] == ["あ", "い"]


def test_commands_and_comments_between_messages():
    text = "@彩愛 voice=a_1\r\n【彩愛】\r\n「えへへ」\r\n\r\n;comment\r\n\r\n"
    r = parse(text, ParserConfig(blank_line_ends_message=True))
    assert [(x.speaker_raw, x.body_raw) for x in r] == [("彩愛", "「えへへ」")]


def test_from_dict_refuses_a_non_bool_blank_line_flag():
    with pytest.raises(ValueError):
        ParserConfig.from_dict({"blank_line_ends_message": "yes"})
    assert ParserConfig.from_dict({"blank_line_ends_message": True}).to_dict()["blank_line_ends_message"] is True


def test_render_script_round_trips_with_blank_lines_on():
    text = "【忍】\r\n「えっと」\r\n\r\n移動教室の最中。\r\n\r\n"
    data = ks_bytes(text, "cp932")
    config = ParserConfig(blank_line_ends_message=True)
    r = parse(text, config)
    assert render_script(data, config, {}) == data
    result = render_script(data, config, {1: Edit(r[1].source_hash, None, "Changed")})
    assert decode_script(result)[0] == "【忍】\r\n「えっと」\r\n\r\nChanged\r\n\r\n"


def test_eval_choice_regions_and_splicing():
    text = (
        "[select2]\r\n"
        "[eval exp=\"f.target1 = '*c1'\"][eval exp=\"f.sel1 ='『選択肢１』'\"]\r\n"
        "[eval exp=\"f.target2 = '*c2'\"][eval exp=\"f.sel2 ='『選択肢２』'\"]\r\n"
        "[endselect2]"
    )
    config = ParserConfig()
    r = parse(text, config)
    assert len(r) == 2
    assert (r[0].kind, r[0].line_type, r[0].body_raw) == ("eval_choice", "choice", "『選択肢１』")
    assert (r[1].kind, r[1].line_type, r[1].body_raw) == ("eval_choice", "choice", "『選択肢２』")

    data = ks_bytes(text, "cp932")
    edits = {
        0: Edit(r[0].source_hash, None, "Option 1"),
        1: Edit(r[1].source_hash, None, "Option 2's choice"),
    }
    rendered = decode_script(render_script(data, config, edits))[0]
    assert "[eval exp=\"f.sel1 ='Option 1'\"]" in rendered
    assert "[eval exp=\"f.sel2 ='Option 2\\'s choice'\"]" in rendered


@pytest.mark.parametrize("outer,inner", [('"', "'"), ("'", '"'), ("", "'")])
def test_eval_choice_splicing_preserves_expression_syntax(outer, inner):
    text = f"[eval exp={outer}f.sel1={inner}選択{inner}{outer}]\r\n次[p]"
    config = ParserConfig()
    regions = parse(text, config)
    translation = 'Say "A" or Bob\'s \\new\nchoice]'
    result = decode_script(render_script(text.encode(), config, {
        0: Edit(regions[0].source_hash, None, translation),
    }))[0]
    escaped = {
        '\"': r'Say \x0022A\x0022 or Bob\'s \\new\nchoice]',
        "'": r'Say \"A\" or Bob\x0027s \\new\nchoice]',
        "": r'Say\x0020"A"\x0020or\x0020Bob\'s\x0020\\new\nchoice\x005d',
    }[outer]
    assert result == f"[eval exp={outer}f.sel1={inner}{escaped}{inner}{outer}]\r\n次[p]"
    assert len(tokenize(result, config)[0].attrs) == 1
    assert parse(result, config)[1].body_raw == "次"


def test_eval_choice_reads_escaped_quotes_and_preserves_unedited_source():
    text = r'''[eval exp="f.sel1='私\'の選択';f.sel2='別の選択'"]'''
    config = ParserConfig()
    regions = parse(text, config)
    assert [r.body_raw for r in regions] == [r"私\'の選択", "別の選択"]
    assert decode_script(render_script(text.encode(), config, {
        r.ordinal: Edit(r.source_hash, None, r.body_raw) for r in regions
    }))[0] == text
    result = decode_script(render_script(text.encode(), config, {
        1: Edit(regions[1].source_hash, None, "Other"),
    }))[0]
    assert result == text.replace("別の選択", "Other")
    result = decode_script(render_script(text.encode(), config, {
        0: Edit(regions[0].source_hash, None, "My choice"),
    }))[0]
    assert result == text.replace(r"私\'の選択", "My choice")
