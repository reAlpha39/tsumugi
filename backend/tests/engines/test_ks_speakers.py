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


def _render_talk(name: str, speaker: str | None, **kw) -> str:
    text = f"@Talk name={name}\n本文\n@Hitret\n"
    c = ParserConfig(boundary_tags=["Hitret"], speaker_tag="Talk.name", speaker_tag_export=False, **kw)
    (r,) = parse(text, c)
    return decode_script(render_script(encode_utf16(text), c, {0: Edit(r.source_hash, speaker, "Body")}))[0]


@pytest.mark.parametrize(
    ("name", "speaker", "written"),
    [
        ("莉愛", "Ria", "name=莉愛/Ria"),  # the game looks up 莉愛 and shows Ria
        ("女子生徒Ａ", "Female Student A", 'name="女子生徒Ａ/Female Student A"'),  # a space needs quotes
        ("トモコさん/？？？", "Tomoko-san/???", "name=トモコさん/???"),  # the game's own split: the shown part only
        ("無音/莉愛", "Silence/Ria", "name=無音/Ria"),
    ],
)
def test_render_writes_the_english_shown_name_after_a_slash(name, speaker, written):
    out = _render_talk(name, speaker, speaker_tag_shown_after_slash=True)
    assert out == f"@Talk {written}\nBody\n@Hitret\n"


@pytest.mark.parametrize("speaker", [None, "", "Tomoko-san/"])
def test_render_keeps_the_tag_when_there_is_no_english_to_show(speaker):
    assert _render_talk("莉愛", speaker, speaker_tag_shown_after_slash=True) == "@Talk name=莉愛\nBody\n@Hitret\n"


def test_the_slash_name_is_off_by_default_and_round_trips():
    assert _render_talk("莉愛", "Ria") == "@Talk name=莉愛\nBody\n@Hitret\n"
    assert "speaker_tag_shown_after_slash" not in ParserConfig().to_dict()
    on = ParserConfig(speaker_tag_shown_after_slash=True).to_dict()
    assert ParserConfig.from_dict(on).speaker_tag_shown_after_slash is True
    with pytest.raises(ValueError):
        ParserConfig.from_dict({"speaker_tag_shown_after_slash": "yes"})


@pytest.mark.parametrize("shown_after_slash", [True, False])
def test_a_kept_speaker_tag_is_never_written(shown_after_slash):
    text = "@Talk name=心の声\n本文\n@Hitret\n"
    c = ParserConfig(boundary_tags=["Hitret"], speaker_tag="Talk.name", speaker_tag_keep=["心の声"],
                     speaker_tag_shown_after_slash=shown_after_slash)
    (r,) = parse(text, c)
    out = decode_script(render_script(encode_utf16(text), c, {0: Edit(r.source_hash, "Inner Voice", "Body")}))[0]
    assert out == "@Talk name=心の声\nBody\n@Hitret\n"


def test_only_the_kept_speakers_stay_as_they_are():
    out = _render_talk("莉愛", "Ria", speaker_tag_shown_after_slash=True, speaker_tag_keep=["心の声"])
    assert out == "@Talk name=莉愛/Ria\nBody\n@Hitret\n"


def test_the_kept_speakers_round_trip_and_are_checked():
    assert "speaker_tag_keep" not in ParserConfig().to_dict()
    d = ParserConfig(speaker_tag_keep=["心の声"]).to_dict()
    assert ParserConfig.from_dict(d).speaker_tag_keep == ["心の声"]
    with pytest.raises(ValueError):
        ParserConfig.from_dict({"speaker_tag_keep": "心の声"})
