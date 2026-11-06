import pytest

from app.engines.kirikiri.ks_parser import (
    Edit,
    ParserConfig,
    _parse,
    decode_script,
    encode_utf16,
    parse,
    render_script,
)

TAG_NAME = r"^【(.+?)】$"


def cfg(**kw):
    kw.setdefault("boundary_tags", ["pcms"])
    return ParserConfig(**kw)


def test_tag_name_speaker_is_read():
    (r,) = parse('[vo s="a"][【澪】]「やあ」[pcms]\n', cfg(speaker_tag_pattern=TAG_NAME))
    assert r.speaker_raw == "澪"
    assert r.line_type == "dialogue"
    assert r.speaker_span is None
    assert r.body_raw == "「やあ」"


def test_last_tag_name_speaker_wins():
    (r,) = parse("[【澪】][【香蓮】]「…」[pcms]\n", cfg(speaker_tag_pattern=TAG_NAME))
    assert r.speaker_raw == "香蓮"


def test_text_pattern_and_speaker_tag_win_over_tag_name():
    c = cfg(speaker_tag_pattern=TAG_NAME, speaker_tag="Talk.name")
    (r,) = parse("[【澪】]【忍】「あ」[pcms]\n", c)
    assert r.speaker_raw == "忍"
    (r,) = parse("[【澪】]\n@Talk name=莉愛\n「あ」[pcms]\n", c)
    assert r.speaker_raw == "莉愛"


@pytest.mark.parametrize("script", ["[【澪]「a」[pcms]\n", "[【】]「a」[pcms]\n"])
def test_half_bracket_tag_names_are_not_speakers(script):
    (r,) = parse(script, cfg(speaker_tag_pattern=TAG_NAME))
    assert r.speaker_raw is None


def test_talk_without_name_has_no_speaker():
    c = ParserConfig(boundary_tags=["Hitret"], speaker_tag="Talk.name")
    (r,) = parse("@Talk voice=RIA1\n本文\n@Hitret\n", c)
    assert r.speaker_raw is None


def test_source_hash_ignores_the_speaker_keys():
    text = "[【澪】]「やあ」[pcms]\n"
    with_key = parse(text, cfg(speaker_tag_pattern=TAG_NAME))
    without = parse(text, cfg())
    assert [r.source_hash for r in with_key] == [r.source_hash for r in without]


def test_render_leaves_tag_name_speaker():
    text = "[【澪】]「やあ」[pcms]\n"
    c = cfg(speaker_tag_pattern=TAG_NAME)
    (r,) = parse(text, c)
    out, _ = decode_script(render_script(encode_utf16(text), c, {0: Edit(r.source_hash, "Mio", '"Hi"')}))
    assert out == '[【澪】]"Hi"[pcms]\n'


def test_render_honours_speaker_tag_export_false():
    text = "@Talk name=莉愛\n本文\n@Hitret\n"

    def render(**kw):
        c = ParserConfig(boundary_tags=["Hitret"], speaker_tag="Talk.name", **kw)
        (r,) = parse(text, c)
        return decode_script(render_script(encode_utf16(text), c, {0: Edit(r.source_hash, "Ria", "Body")}))[0]

    assert "name=莉愛" in render(speaker_tag_export=False)
    assert "name=Ria" in render()


def test_config_round_trip_and_checks():
    d = cfg(speaker_tag_pattern=TAG_NAME, speaker_tag_export=False).to_dict()
    assert d["speaker_tag_pattern"] == TAG_NAME and d["speaker_tag_export"] is False
    assert ParserConfig().to_dict()["speaker_tag_pattern"] is None
    assert ParserConfig.from_dict(d).speaker_tag_pattern == TAG_NAME
    with pytest.raises(ValueError):
        ParserConfig.from_dict({"speaker_tag_pattern": "("})
    with pytest.raises(ValueError):
        ParserConfig.from_dict({"speaker_tag_export": "no"})


def test_leads_are_the_tokens_before_each_message():
    text = "@Talk name=莉愛\n一\n@Hitret\n二\n@Hitret\n"
    c = ParserConfig(boundary_tags=["Hitret"], speaker_tag="Talk.name")
    leads: list = []
    parsed = _parse(text, c, leads=leads)
    assert len(leads) == len(parsed) == 2
    assert any(t.kind == "cmd" and t.name == "Talk" for t in leads[0])
    assert not any(t.kind == "cmd" and t.name == "Talk" for t in leads[1])
