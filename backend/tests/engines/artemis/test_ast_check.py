"""The check of a written `.ast` against its source: every kind of damage is refused. All text here is invented."""

import pytest

from app.engines.artemis.ast_check import check
from app.engines.artemis.ast_script import AstError, parse
from app.engines.artemis.ast_text import Tag, Wanted
from app.engines.artemis.ast_write import font_tags, write
from tests.engines.artemis.helpers import ast_bytes

# entry 1 is the first block's message; entries 2 and 3 are the choices and entry 4 the message of the second.
SOURCE = "\r\n".join(
    [
        "astver = 2.0",
        "ast = {",
        'b0={text={ja={{vo={{file="v1"}},name={"鈴芽"},{"exfont", size="f4"},"大",{"exfont"},{"rt2"},"二",{"rt2"}}}}},',
        'b1={select={ja={"行く","帰る"}},text={ja={{name={"玲那"},"三"}}}},',
        'label={top={block="b0",id=5}},',
        "}",
        "",
    ]
).encode("utf-8")


def wanted() -> dict:
    big, plain = font_tags(parse(SOURCE), 0)
    return {
        0: Wanted(((Tag(big), "BIG", Tag(plain)), ("two",)), "Suzume"),
        2: Wanted((("Leave",),)),
    }


def good() -> bytes:
    return write(parse(SOURCE), wanted())


def test_what_write_gives_passes():
    check(parse(SOURCE), good(), wanted())


def test_nothing_wanted_passes():
    check(parse(SOURCE), SOURCE, {})


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ('"三"', '"四"', "line 3:"),
        ('"行く"', '"残る"', "line 1:"),
        ('"two"', '{"two"}', "line 0:"),
        ('"BIG"', '"big"', "line 0:"),
        ('size="f4"', 'size="f5"', "line 0:"),
        ('{"鈴芽","Suzume"}', '{"雀","Suzume"}', "line 0:"),
        ('{"鈴芽","Suzume"}', '{"Suzume","鈴芽"}', "line 0:"),
        ('{"玲那"}', '{"玲奈"}', "line 3:"),
        ('"Leave"', '"Stay"', "line 2:"),
        ('"two",\r\n{"rt2"},\r\n', '"two",\r\n', "line 0:"),
        ('file="v1"', 'file="v2"', "line 0:"),
        ('vo={{file="v1"}},name={"鈴芽","Suzume"}', 'name={"鈴芽","Suzume"},vo={{file="v1"}}', "line 0:"),
        ('label={top={block="b0",id=5}},', "", "outside the translated lines"),
        ("id=5", 'id="5"', "outside the translated lines"),
        ('block="b0"', 'block="b1"', "outside the translated lines"),
        ("astver = 2.0", "astver = 2", "outside the translated lines"),
        ('b1={select={ja={"行く","Leave"}},text={ja={{name={"玲那"},"三"}}}},\r\n', "", "outside the translated"),
        ('"two"', '"two', "line "),
    ],
)
def test_damage_is_refused(old, new, reason):
    bad = good().replace(old.encode(), new.encode(), 1)
    assert bad != good()
    with pytest.raises(AstError, match=reason):
        check(parse(SOURCE), bad, wanted())


@pytest.mark.parametrize("want", [Wanted(()), Wanted(((),)), Wanted((("", " "),)), Wanted(((Tag('{"exfont"}'),),))])
def test_a_translation_without_text_is_refused(want):
    with pytest.raises(AstError, match="line 0: no text to write"):
        check(parse(SOURCE), SOURCE, {0: want})


@pytest.mark.parametrize(
    ("source", "index"),
    [
        (SOURCE, 1),  # a choice
        (b'astver = 2.0\r\nast = {b0={text={ja={{"x"}}}}}', 0),  # no name table
        (b'astver = 2.0\r\nast = {b0={text={ja={{name={},"x"}}}}}', 0),
    ],
)
def test_a_second_name_without_a_first_one_is_refused(source, index):
    with pytest.raises(AstError, match=f"line {index}: a second name without a first one"):
        check(parse(source), source, {index: Wanted((("y",),), "Suzume")})


def test_a_script_nested_too_deeply_to_compare_is_refused():
    data = b"astver = 2.0\r\nast = {}\r\nx = " + b"{" * 400 + b"}" * 400
    parse(data)  # the reader accepts it
    with pytest.raises(AstError, match="nested too deeply"):
        check(parse(data), data, {})


@pytest.mark.parametrize("end_break", [True, False])
def test_a_message_without_its_last_break_gets_none(end_break):
    data = ast_bytes([{"message": "一"}], end_break=end_break)
    want = {0: Wanted((("One",),))}
    out = write(parse(data), want)
    assert out.count(b'{"rt2"}') == int(end_break)
    check(parse(data), out, want)
    if not end_break:
        added = out.replace(b'"One",\r\n', b'"One",\r\n{"rt2"},\r\n')
        with pytest.raises(AstError, match="line 0:"):
            check(parse(data), added, want)


def test_a_third_name_stays():
    data = ast_bytes([{"names": ["A", "B", "C"], "message": "一"}])
    want = {0: Wanted((("One",),), "Bee")}
    out = write(parse(data), want)
    assert parse(out).entries() == [{"names": ["A", "Bee", "C"], "message": "One"}]
    check(parse(data), out, want)


@pytest.mark.parametrize(
    "want",
    [Wanted((("$5",),)), Wanted(((Tag('{"exfont"}'), "$5"),)), Wanted((("a",),), "$5")],
)
def test_a_string_that_starts_with_a_dollar_is_refused_even_when_the_bytes_match(want):
    data = write(parse(SOURCE), {0: want})
    with pytest.raises(AstError, match=r"line 0: .*\$"):
        check(parse(SOURCE), data, {0: want})
