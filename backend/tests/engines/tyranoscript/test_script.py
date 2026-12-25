import time

import pytest

from app.engines.tyranoscript.script import (
    ScriptError,
    decode,
    read_macros,
    read_messages,
    read_tokens,
    tag_attrs,
)


def kinds(text):
    return [(t.kind, t.value) for t in read_tokens(text)]


def raws(text, macros=None):
    return [(m.kind, m.name, m.raw) for m in read_messages(read_tokens(text), macros or {})]


@pytest.mark.parametrize(
    "line, expected",
    [
        ("; comment", []),
        ("", []),
        ("　", []),
        ("#zi", [("name", "zi")]),
        ("#zi:angry", [("name", "zi")]),
        ("#", [("name", "")]),
        ("# zi ", [("name", "zi")]),
        ("*start|タイトル", [("label", "start")]),
        ("@wait time=10", [("tag", "wait time=10")]),
        ("　あ[r]い ", [("text", "あ"), ("tag", "r"), ("text", "い")]),
        ("_#あ", [("text", "#あ")]),
        ("__あ", [("text", "_あ")]),
        ("// あ", [("text", "// あ")]),
        ('[eval exp="f.a[0]"]あ', [("tag", 'eval exp="f.a[0]"'), ("text", "あ")]),
        ("あ[r", [("text", "あ")]),  # the engine drops a tag that is never closed
        ("い[[x]]う", [("text", "い"), ("tag", "[x]"), ("text", "う")]),
        ("い[[x]う[l]", [("text", "い")]),  # brackets count, so this one is never closed either
    ],
)
def test_each_kind_of_line(line, expected):
    assert kinds(line) == expected


def test_comments_and_code_are_not_text():
    text = "/*\nあ\n*/ い\n*/\nう\n[iscript]\nf.a = 'え[0]'\n[endscript]\nお"
    assert kinds(text) == [
        ("text", "う"),
        ("tag", "iscript"),
        ("code", "f.a = 'え[0]'"),
        ("tag", "endscript"),
        ("text", "お"),
    ]


def test_code_may_share_a_line_with_its_tags():
    assert kinds("@iscript\nx[0]\n@endscript") == [("tag", "iscript"), ("code", "x[0]"), ("tag", "endscript")]
    assert kinds("[iscript]x[0]") == [("tag", "iscript"), ("code", "x[0]")]
    assert raws("[iscript]\nx=1[endscript]\nあ[l]") == [("message", "", "あ")]


def test_tokens_say_where_they_stand():
    text = "#zi\r\n\tあ[r]い\r\n@wait time=1\r\n"
    assert [text[t.start : t.end] for t in read_tokens(text)] == ["#zi", "あ", "[r]", "い", "@wait time=1"]
    text = "　_#あ\n*start|x\n#zi:angry\n"
    tokens = read_tokens(text)
    assert [text[t.start : t.end] for t in tokens] == ["#あ", "*start|x", "#zi:angry"]
    assert [t.line for t in tokens] == [0, 1, 2]


@pytest.mark.parametrize(
    "tag, expected",
    [
        ('[chara_new name="akane" jname="あかね"]', {"name": "akane", "jname": "あかね"}),
        ("[chara_new  name = akane  jname='あ か' ]", {"name": "akane", "jname": "あ か"}),
        ('[x a="" b=1]', {"a": "", "b": "1"}),
        ('[eval exp="f.a=1"]', {"exp": "f.a=1"}),
        ("あ\n@wait time=1", {"time": "1"}),
        ("[l]", {}),
        ("[x jname=あ　い b=1]", {"jname": "あ　い", "b": "1"}),  # only an ASCII space ends a value
        ("[x text=あ　]", {"text": "あ"}),
    ],
)
def test_attributes(tag, expected):  # "あ か" on purpose: the value as written, though the engine drops the space
    token = read_tokens(tag)[-1]
    attrs = tag_attrs(token)
    assert {key: attr.value for key, attr in attrs.items()} == expected
    assert all(tag[attr.start : attr.end] == attr.value for attr in attrs.values())


def test_a_message_runs_to_the_click():
    assert raws("#zi\nあ[r]\nい\n[l][cm]\nう[p]\n#\nえ[l]お[s]") == [
        ("message", "zi", "あ[r]い"),
        ("message", "zi", "う"),
        ("message", "", "え"),
        ("message", "", "お"),
    ]


def test_tags_around_a_message_are_not_part_of_it():
    assert raws('[font size=30]あ[emb exp="f.n"]い[r][wait time=1][l]') == [("message", "", 'あ[emb exp="f.n"]い')]
    assert raws('[quake][ruby text="かん"]漢字[l]') == [("message", "", '[ruby text="かん"]漢字')]
    assert raws("あ\n@wait time=1\nい[l]") == [("message", "", "あ[wait time=1]い")]


def test_a_message_says_where_it_stands():
    tokens = read_tokens('[cm]\n[ruby text="a"]漢\n@r\n字[l]\n[glink text="x"]\n[link]y[r]z[endlink]')
    message, button, link = read_messages(tokens, {})
    assert (message.pieces, message.line, message.first, message.last) == (
        ('[ruby text="a"]', "漢", "[r]", "字"), 1, 1, 4,
    )
    assert (button.pieces, button.line, button.first, button.last, button.font_size) == (("x",), 4, 6, 6, None)
    assert (link.pieces, link.line, link.first, link.last) == (("y", "[r]", "z"), 5, 8, 10)


def test_a_macro_that_waits_ends_a_message():
    macros = read_macros(
        read_tokens(
            '[macro name="lr"][l][r][endmacro][macro name="both"][lr][cm][endmacro]'
            '[macro name="red"][font color=red][endmacro]'
        )
    )
    assert macros == {"lr": {"l", "r"}, "both": {"l", "r", "lr", "cm"}, "red": {"font"}}
    assert [raw for _, _, raw in raws("あ[lr]い[both]う[red]え[l]", macros)] == ["あ", "い", "う[red]え"]


def test_a_macro_that_holds_itself_does_not_loop():
    text = '[macro name="a"][b][endmacro][macro name="b"][a][l][endmacro]'
    assert read_macros(read_tokens(text)) == {"a": {"a", "b", "l"}, "b": {"a", "b", "l"}}


def test_choices():
    text = (
        '#zi\nどれ？[l]\n[glink text="はい" target="*a"][glink target=*b text=いいえ][s]\n'
        '[link target=*c]【１】うん[endlink][r]\n[glink text=""]'
    )
    assert raws(text) == [
        ("message", "zi", "どれ？"),
        ("choice", "", "はい"),
        ("choice", "", "いいえ"),
        ("choice", "", "【１】うん"),
    ]


def test_text_in_macros_and_html_is_not_a_message():
    assert raws('[macro name="a"]あ[l][endmacro][html]い[endhtml]う[l]') == [("message", "", "う")]


def test_a_macro_body_changes_neither_speaker_nor_size():
    text = '#zi\n[macro name="a"]\n#other\n[font size=60]\n[endmacro]\nあ[l]'
    (message,) = read_messages(read_tokens(text), {})
    assert (message.name, message.font_size) == ("zi", None)


def test_the_font_size_lasts_until_the_box_is_cleared():
    text = '[font size=30]あ[l]い[cm]う[font size="45" bold=true]え[l][resetfont]お[font color=red]か[l]'
    assert [(m.raw, m.font_size) for m in read_messages(read_tokens(text), {})] == [
        ("あ", 30),
        ("い", 30),
        ('う[font size="45" bold=true]え', None),
        ("お[font color=red]か", None),
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_the_encodings_the_game_reads(encoding):
    data = b"\xff\xfe" + "あ\r\n".encode("utf-16-le") if encoding == "utf-16" else "あ\r\n".encode(encoding)
    assert decode(data) == ("あ\r\n", encoding)


@pytest.mark.parametrize("data", ["あいう".encode("cp932"), b"\x00\x01\x02"])
def test_other_encodings_are_refused(data):
    with pytest.raises(ScriptError, match="neither UTF-8 nor UTF-16"):
        decode(data)


@pytest.mark.parametrize("size", [pytest.param("9" * 5000, id="5000 digits"), "12345", "６０", "²", "big"])
def test_a_size_that_cannot_be_real_is_ignored(size):
    text = f"[font size=30][font size={size}]あ[l]"
    assert [m.font_size for m in read_messages(read_tokens(text), {})] == [30]


@pytest.mark.parametrize(
    "text, raw, size",
    [
        ("[l] [font size=60]わあ[l]", "わあ", 60),
        ('[l]　[ruby text="かん"]漢字[l]', '[ruby text="かん"]漢字', None),
        ("わあ[font size=60]　[r][l]", "わあ", None),
        ("あ[r]　[r]い[l]", "あ[r]　[r]い", None),
    ],
)
def test_a_blank_piece_is_neither_first_nor_last(text, raw, size):
    assert [(m.raw, m.font_size) for m in read_messages(read_tokens(text), {})] == [(raw, size)]


@pytest.mark.parametrize(
    "text, expected",
    [
        ('[emb exp="f.name"]さん、おはよう[p]', ['[emb exp="f.name"]さん、おはよう']),
        ('おはよう、[emb exp="f.name"][p]', ['おはよう、[emb exp="f.name"]']),
        ('[r][emb exp="f.a"]と[emb exp="f.b"][r][l]', ['[emb exp="f.a"]と[emb exp="f.b"]']),
        ('[macro name="pl"][emb exp="f.name"][endmacro][pl]さん[l]', ["[pl]さん"]),
        ('[macro name="pl"][emb exp="f.name"][endmacro]やあ、[pl][l]', ["やあ、[pl]"]),
        ('[emb exp="f.x"][p]', []),
        ('[emb exp="f.x"]　[p]', []),
        ('[macro name="el"][emb exp="f.x"][l][endmacro]あ[el]い[l]', ["あ", "い"]),
    ],
)
def test_an_emb_at_the_edge_belongs_to_the_message(text, expected):
    tokens = read_tokens(text)
    assert [m.raw for m in read_messages(tokens, read_macros(tokens))] == expected


def test_the_font_size_is_the_one_at_a_leading_emb():
    text = '[emb exp="f.name"][font size=30]さん[l]'
    assert [m.font_size for m in read_messages(read_tokens(text), {})] == [None]


def test_a_long_run_of_junk_in_a_tag_is_read_quickly():
    token_text = "[font " + "a" * 300_000 + " size=30]あ[l]"
    start = time.perf_counter()
    assert [m.font_size for m in read_messages(read_tokens(token_text), {})] == [30]
    assert time.perf_counter() - start < 5
