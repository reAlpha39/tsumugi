"""The `.ast` reader: what it gives for the real layout, and what it refuses. All text here is invented."""

import pytest

from app.engines.artemis.ast_script import AstError, Node, is_break, parse, parse_table, pieces
from tests.engines.artemis.helpers import SCENE_A, SCENE_B, ast_bytes


def script(*lines: str) -> bytes:
    return "\r\n".join(["astver = 2.0", *lines]).encode("utf-8")


def block(body: str) -> bytes:
    return script("ast = {", "b={" + body + "},", "}")


def message(body: str) -> bytes:
    return block("text={ja={{" + body + "}}}")


def shape(node: Node) -> object:
    """A node without its offsets."""
    if node.kind != "table":
        return node.kind, node.value
    return tuple((item.key, item.keyed, shape(item.value)) for item in node.value)


def test_ast_bytes_is_the_real_layout():
    assert ast_bytes([{"name": "鈴芽", "message": "「もう帰るの？」\r\nまだ早いよ"}]).decode("utf-8") == (
        'astver = 2.0\r\nastname = "ast"\r\nast = {\r\n'
        'block_00000={\r\n{"text"},\r\ntext={\r\nja={\r\n{\r\n'
        'name={"鈴芽"},\r\n"「もう帰るの？」",\r\n{"rt2"},\r\n"まだ早いよ",\r\n{"rt2"},\r\n'
        '},\r\n},\r\n},\r\n},\r\n'
        'label = {\r\ntop={block="block_00000",label=1},\r\n},\r\n}\r\n'
    )


@pytest.mark.parametrize("entries", [SCENE_A, SCENE_B, []])
def test_entries_round_trip(entries):
    assert parse(ast_bytes(entries)).entries() == entries


def test_newline_files_are_read():
    assert parse(ast_bytes(SCENE_A, newline="\n")).entries() == SCENE_A


def test_a_message_without_its_last_break_is_the_same_entry():
    assert parse(ast_bytes(SCENE_A, end_break=False)).entries() == SCENE_A


def test_a_message_is_trimmed_and_a_choice_is_not():
    data = block('select={ja={" はい ","いいえ"}}, text={ja={{"　はい　",{"rt2"}}}}')
    assert [e["message"] for e in parse(data).entries()] == [" はい ", "いいえ", "はい"]


def test_choices_come_before_the_message_of_their_block():
    data = script(
        "ast = {",
        'a={text={ja={{name={"A"},"一"}}}, select={ja={"二","三"}}},',
        'label={top={block="a"}},',
        'c={select={ja={"四"}}},',
        "}",
    )
    parsed = parse(data)
    assert parsed.entries() == [
        {"message": "二"},
        {"message": "三"},
        {"name": "A", "message": "一"},
        {"message": "四"},
    ]
    assert [p.kind for p in parsed.places] == ["choice", "choice", "message", "choice"]


def test_two_names_and_their_table():
    parsed = parse(message('name={"A","B"},"x"'))
    assert parsed.entries() == [{"names": ["A", "B"], "message": "x"}]
    assert list(parsed.entries()[0]) == ["names", "message"]
    assert [i.value.value for i in parsed.places[0].names.value] == ["A", "B"]


def test_a_key_before_the_text():
    assert parse(message('vo={{file="a"}},name={"A"},"x"')).entries() == [{"name": "A", "message": "x"}]


def test_a_message_of_only_a_line_break_is_empty():
    assert parse(message('{"rt2"}')).entries() == [{"message": ""}]


@pytest.mark.parametrize("read", [parse, parse_table])
def test_too_deep_is_refused(read):
    deep = "{" * 100_000 + "}" * 100_000
    source = f"ast = {deep}".encode() if read is parse else deep
    with pytest.raises(AstError, match="line 1: nested too deeply"):
        read(source)


def test_ast_bytes_writes_number_arguments():
    entries = [{"message": '[exfont size="f4" n=5]x'}]
    assert parse(ast_bytes(entries)).entries() == entries


def test_a_command_is_written_as_a_tag():
    data = message('{"exfont",size="f\\"4",n=5},"x"')
    assert parse(data).entries() == [{"message": '[exfont size="f\\"4" n=5]x'}]


def test_long_strings_and_words():
    items = parse_table('{[[say "hi"]], [=[a]]b]=], [[\r\nx]], hide=true, x=nil, y=false, n=-1.5}').value
    assert [(i.value.kind, i.value.value) for i in items] == [
        ("string", 'say "hi"'),
        ("string", "a]]b"),
        ("string", "x"),
        ("word", "true"),
        ("word", "nil"),
        ("word", "false"),
        ("number", "-1.5"),
    ]


def test_every_key_form():
    items = parse_table('{a=1, ["b"]=2; [3]=4, "x", "y",}').value
    assert [(i.key, i.keyed) for i in items] == [("a", True), ("b", True), (3, True), (1, False), (2, False)]


def test_a_position_and_the_same_number_as_key_are_allowed_outside_a_message():
    assert parse(block('x={"x",[1]="y"}')).entries() == []


def test_escapes():
    assert parse_table('{"a\\"b\\\\c"}').value[0].value.value == 'a"b\\c'


@pytest.mark.parametrize("body", ['text={ja={{"x"},{"y"}}}', 'text={ja={"x"}}', 'text={ja={a={"x"}}}', 'text="x"'])
def test_anything_else_in_text_is_not_an_entry(body):
    assert parse(block(body)).entries() == []


def test_a_keyed_string_in_select_is_not_a_choice():
    assert parse(block('select={ja={a="x", {"y"}, "z"}}')).entries() == [{"message": "z"}]


def test_the_older_layout_has_no_entries():
    parsed = parse(b'ast = {\r\nb={text={ {ja={ {"x"} }} }},\r\n}\r\n')
    assert parsed.older_layout and parsed.entries() == []
    assert not parse(ast_bytes([])).older_layout


def test_offsets_give_the_source_text():
    parsed = parse(block('select={ja={"二\\"三"}}, text={ja={{name={"A"},"一",{"rt2"}}}}'))
    assert [p.kind for p in parsed.places] == ["choice", "message"]
    for place in parsed.places:
        source = parsed.text[place.node.start : place.node.end]
        if place.kind == "message":
            assert shape(parse_table(source)) == shape(place.node)
        else:
            assert shape(parse_table("{" + source + "}").value[0].value) == shape(place.node)


def test_breaks_and_pieces():
    table = parse_table('{name={"A"},"x",{"rt2"},{"rt2",a=1},{"exfont"}}')
    assert len(pieces(table)) == 4
    assert [is_break(p) for p in pieces(table)] == [False, True, False, False]


@pytest.mark.parametrize("text", ['"x"', "{} x", "{", "", "{}{}"])
def test_parse_table_takes_one_table_and_nothing_else(text):
    with pytest.raises(AstError):
        parse_table(text)


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (script("ast = {", "-- note", "}"), "a comment"),
        (script("ast = {", '"a\\n",', "}"), "unknown escape"),
        (script("ast = {", '"a', '",', "}"), "unclosed string"),
        (script("ast = {", "[[a", "}"), "unclosed string"),
        (script("", "ast = {1,"), "unclosed table"),
        (script("ast = {", "a=1, a=2,", "}"), "written twice"),
        (script("ast = {", '[2]=1, [2]=2,', "}"), "written twice"),
        (script("ast = {}", "ast = {}"), "written twice"),
        (script("ast = {", 'a=1,["a"]=2,', "}"), "written twice"),
        (script("ast = {", "'a',", "}"), "unexpected"),
        (script("ast = {", "a=yes,", "}"), "unexpected"),
        (script("ast = {", "1 2,", "}"), "unexpected"),
        (script("ast = {", "[x]=1,", "}"), "unexpected"),
        (script("ast = {}", "return"), "expected an assignment"),
        (script("ast = {}", "x = 2.0y = 1"), "unexpected"),  # not Lua: a number runs into a name
        (script("", "ast = 1"), "`ast` must be a table"),
        (b'ast = {}\r\n\r\nastver = 3.0', "astver"),
        (b'ast = {}\r\n\r\nastver = "2.0"', "astver"),
        (script("ast = {", 'b={select={ja={[1]="x"}}},', "}"), "a number as key"),
        (script("ast = {", 'b={text={ja={[1]={"x"}}}},', "}"), "a number as key"),
        (script("ast = {", 'b={text={ja={{[1]="x"}}}},', "}"), "a number as key"),
        (script("ast = {", 'b={text={ja={{name={[1]="x"},"y"}}}},', "}"), "a number as key"),
        (script("ast = {", 'b={text={ja={{"x",name={"a"}}}}},', "}"), "a key after the text"),
        (script("ast = {", 'b={text={ja={{"x",5}}}},', "}"), "neither a string nor a command"),
        (script("ast = {", "b={text={ja={{true}}}},", "}"), "neither a string nor a command"),
        (script("ast = {", "b={text={ja={{{}}}}},", "}"), "command"),
        (script("ast = {", "b={text={ja={{{5}}}}},", "}"), "command"),
        (script("ast = {", 'b={text={ja={{{a="x"}}}}},', "}"), "command"),
        (script("ast = {", 'b={text={ja={{{"c","d"}}}}},', "}"), "command"),
        (script("ast = {", 'b={text={ja={{{"c",a=true}}}}},', "}"), "command"),
        (script("ast = {", 'b={text={ja={{{"c",[2]=1}}}}},', "}"), "command"),
        (script("ast = {", 'b={text={ja={{name="a","x"}}}},', "}"), "`name`"),
        (script("ast = {", 'b={text={ja={{name={1},"x"}}}},', "}"), "`name`"),
        (script("ast = {", 'b={text={ja={{name={a="b"},"x"}}}},', "}"), "`name`"),
        (script("ast = {", 'b={text={ja={{name={"a",""},"x"}}}},', "}"), "an empty name"),
    ],
)
def test_refusals_name_the_line(source, reason):
    with pytest.raises(AstError) as caught:
        parse(source)
    assert str(caught.value).startswith("line 3: ")
    assert reason in str(caught.value)


@pytest.mark.parametrize(
    ("source", "reason"),
    [(b"\xef\xbb\xbfast = {}", "byte-order mark"), (b'ast = {\r\n"\x82\xa0"}', "not UTF-8")],
)
def test_bytes_that_are_refused_say_line_1(source, reason):
    with pytest.raises(AstError, match=f"line 1: .*{reason}"):
        parse(source)


def test_a_file_without_ast_is_refused():
    with pytest.raises(AstError, match="line 1: `ast` must be a table"):
        parse(b"astver = 2.0")


@pytest.mark.parametrize("number", [".5", "5.", "1e+15", "1e-05", "2E3", "0xff", "0XFF"])
@pytest.mark.parametrize("sign", ["", "-"])
def test_every_form_of_number_keeps_its_text(sign, number):
    node = parse_table("{" + sign + number + ",a=" + sign + number + "}")
    assert [(i.value.kind, i.value.value) for i in node.value] == [("number", sign + number)] * 2


@pytest.mark.parametrize("text", ["2.0ast", "1.2.3", ".", "1e", "0x", "1e+"])
def test_what_is_no_number_is_refused(text):
    with pytest.raises(AstError):
        parse_table("{" + text + "}")


@pytest.mark.parametrize("version", ["0x2", "1e5", "2e0", "-2", "3"])
def test_another_astver_is_refused_by_name(version):
    with pytest.raises(AstError, match="line 1: astver is not 2.0"):
        parse(f"astver = {version}\r\nast = {{}}".encode())


def test_a_script_without_astver_gives_no_entries_from_version_2_blocks():
    data = ast_bytes(SCENE_A).replace(b"astver = 2.0\r\n", b"")
    assert parse(data).entries() == []
    assert parse(data).older_layout and parse(data).unread == 0


@pytest.mark.parametrize(
    ("body", "unread"),
    [
        ('select={ja={"a"}},text={ja={{"x"}}}', 0),
        ('{"text"}', 0),
        ('text={ja={{"x"},{"y"}}}', 1),
        ('text="x"', 1),
        ('text={en={{"x"}}}', 1),
        ('select={ja={a="x"}}', 1),
        ('select={},text={}', 2),
    ],
)
def test_a_part_that_gives_no_place_is_counted(body, unread):
    assert parse(block(body)).unread == unread
