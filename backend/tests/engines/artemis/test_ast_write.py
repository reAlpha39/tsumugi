"""The `.ast` writer: only the translated pieces change, compared as exact bytes. All text here is invented."""

import pytest

from app.engines.artemis.ast_script import parse
from app.engines.artemis.ast_text import Tag, Wanted
from app.engines.artemis.ast_write import font_tags, write
from tests.engines.artemis.helpers import SCENE_A, ast_bytes


def rows(*texts: str) -> tuple:
    return tuple((text,) for text in texts)


def script(*blocks: str) -> bytes:
    lines = ["astver = 2.0", "ast = {", *(f"b{i}={{{body}}}," for i, body in enumerate(blocks)), "}", ""]
    return "\r\n".join(lines).encode("utf-8")


def message(body: str) -> bytes:
    return script("text={ja={{" + body + "}}}")


def written(data: bytes, wanted: dict) -> bytes:
    return write(parse(data), wanted)


def swapped(data: bytes, old: str, new: str) -> bytes:
    """`data` with one piece of text replaced."""
    assert data.count(old.encode()) == 1
    return data.replace(old.encode(), new.encode())


@pytest.mark.parametrize("newline", ["\r\n", "\n"])
def test_nothing_wanted_gives_the_same_bytes(newline):
    data = ast_bytes(SCENE_A, newline=newline)
    assert written(data, {}) == data


def test_one_message_changes_only_its_own_pieces():
    data = ast_bytes(SCENE_A)
    want = swapped(
        data,
        '"屋上は風が強かった。",\r\n{"rt2"},\r\n"遠くでチャイムが鳴っている。",\r\n',
        '"Windy.",\r\n{"rt2"},\r\n"A chime.",\r\n{"rt2"},\r\n"Far off.",\r\n',
    )
    assert written(data, {0: Wanted(rows("Windy.", "A chime.", "Far off."))}) == want


@pytest.mark.parametrize("end_break", [True, False])
def test_the_last_break_is_kept_and_never_added(end_break):
    data = ast_bytes([{"message": "一\r\n二"}], end_break=end_break)
    assert written(data, {0: Wanted(rows("One."))}) == ast_bytes([{"message": "One."}], end_break=end_break)


def test_strings_are_escaped():
    out = written(ast_bytes([{"message": "一"}]), {0: Wanted(rows('say "hi" C:\\new\\'))})
    assert b'"say \\"hi\\" C:\\\\new\\\\"' in out
    assert parse(out).entries() == [{"message": 'say "hi" C:\\new\\'}]


def test_a_bracket_word_is_text():
    assert b'\r\n"[world]",\r\n' in written(ast_bytes([{"message": "一"}]), {0: Wanted(rows("[world]"))})


@pytest.mark.parametrize(
    ("names", "new"),
    [
        ('name={"鈴芽"},', 'name={"鈴芽","Suzume \\"Ace\\""},'),
        ('name={"鈴芽",},', 'name={"鈴芽","Suzume \\"Ace\\"",},'),
    ],
)
def test_a_second_name_is_added(names, new):
    data = message(names + '"x",')
    want = swapped(message(new + '"x",'), '"x",', '"y",\r\n')
    assert written(data, {0: Wanted(rows("y"), 'Suzume "Ace"')}) == want


def test_a_second_name_is_replaced():
    data = message('name={"鈴芽", [[少女]]},"x",')
    want = message('name={"鈴芽", "Girl"},"y",\r\n')
    assert written(data, {0: Wanted(rows("y"), "Girl")}) == want


def test_a_font_tag_is_copied_from_the_source():
    data = message('{"exfont", size = "f4"},"大",{"exfont"},')
    tags = font_tags(parse(data), 0)
    assert tags == ('{"exfont", size = "f4"}', '{"exfont"}')
    want = message('{"exfont", size = "f4"},\r\n"BIG",\r\n{"exfont"},\r\n')
    assert written(data, {0: Wanted(((Tag(tags[0]), "BIG", Tag(tags[1])),))}) == want


def test_only_exfont_commands_are_font_tags_and_a_choice_has_none():
    data = script('select={ja={"二"}},text={ja={{{"txruby",text="a"},"x",{"txruby"},{"rt2"}}}}')
    assert font_tags(parse(data), 0) == ()
    assert font_tags(parse(data), 1) == ()


def test_a_choice():
    data = script('select={ja={"二","三"}}')
    assert written(data, {1: Wanted(rows('the "other"'))}) == script('select={ja={"二","the \\"other\\""}}')


def test_text_before_select_in_the_file():
    data = script('text={ja={{"一"}}},select={ja={"二"}}')
    want = script('text={ja={{"One",\r\n}}},select={ja={"Two"}}')
    assert written(data, {0: Wanted(rows("Two")), 1: Wanted(rows("One"))}) == want


@pytest.mark.parametrize(
    ("body", "new"),
    [
        ('name={"A"}', 'name={"A"},"y",\r\n'),
        ('name={"A"},\r\n', 'name={"A"},\r\n"y",\r\n'),
        ("", '"y",\r\n'),
        ('{"rt2"},', '"y",\r\n{"rt2"},\r\n'),
    ],
)
def test_a_message_without_text_still_loads(body, new):
    out = written(message(body), {0: Wanted(rows("y"))})
    assert out == message(new)
    assert parse(out).places


def test_a_newline_script_keeps_its_line_ending():
    data = ast_bytes([{"message": "一\r\n二"}], newline="\n")
    assert written(data, {0: Wanted(rows("a", "b"))}) == ast_bytes([{"message": "a\r\nb"}], newline="\n")


def test_two_tables_in_ja_stay_as_they_are():
    data = script('text={ja={{"x"},{"y"}}}', 'text={ja={{"z",}}}')
    assert written(data, {0: Wanted(rows("w"))}) == script('text={ja={{"x"},{"y"}}}', 'text={ja={{"w",\r\n}}}')
