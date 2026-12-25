"""Writing English into a `.ybn`: only what was translated changes, and the result is checked against its source."""

import struct

import pytest

from app.engines.yuris import script
from app.engines.yuris.script_write import check, unnamed_names, write
from tests.helpers.ybn import (
    KEY, NAMES, build_ybn, const, jump, number, own_jump, rowbreak, text, var, xor,
)

CODE = "KOH_strt_010000000100_15"
CODE_00 = "KOH_strt_010000000100_00"


def read(commands):
    return script.read(build_ybn(commands), NAMES)


def line(*pieces):
    """One story line stored in several attributes, then its `RETURNCODE`."""
    commands = [("_" if isinstance(p, tuple) else "WORD", [p if isinstance(p, tuple) else text(p)]) for p in pieces]
    return [*commands, ("RETURNCODE", [number(1)])]


def written(source, texts, shown=None, listed=()):
    """What was written, and every attribute of it."""
    done = write(source, texts, shown or {}, listed)
    return done, [a.value for a in script.read(done.blob, NAMES).attrs]


def gosub(*args):
    return ("GOSUB", [const(a) for a in args])


def test_nothing_changed_gives_the_same_bytes():
    source = read([
        ("IF", [var(), jump(8), own_jump(8)]), ("WORD", [text("一")]), ("_", [rowbreak()]), ("WORD", [text("二")]),
        ("RETURNCODE", [number(9)]), ("ELSE", [var(), jump(7)]), ("LET", [var(), const("確認")]), ("IFEND", []),
        ("LOOP", [var(), number(0)]), gosub("ES.SEL.SET", "はい"), ("CG", [const("絵")]), ("RETURN", []),
    ])
    done = write(source, {}, {}, ())
    assert done == (source.blob, (), (), ())


@pytest.mark.parametrize("original,english,listed,expected", [
    ("【脩平】『やだ』", "No.", (), "【脩平】『No.』"),
    ("【脩平】「「え」と言った」", "I said 'huh'.", (), "【脩平】「I said 'huh'.」"),
    ("【脩平】（……）", "(Hmm.)", (), "【脩平】（Hmm.）"),
    ("【脩平】（……）", "（Hmm.）", (), "【脩平】（Hmm.）"),
    ("【脩平】（……）", "(a) and (b)", (), "【脩平】（(a) and (b)）"),
    ("【脩平】「うん」", '"Yes."', (), "【脩平】「Yes.」"),
    ("【脩平】『うん』", "“Yes.”", (), "【脩平】『Yes.』"),
    ("【脩平】「うん」", '"A" and "B"', (), '【脩平】「"A" and "B"」'),
    ("【脩平】（うん）", '"Yes."', (), '【脩平】（"Yes."）'),
    ("朝だ。", "Morning.", (), "Morning."),
    ("（朝か。）", "(Morning?)", (), "(Morning?)"),
    ("脩平「うん」", "Yeah.", (), "脩平「Yeah.」"),
    ("よちよち（泣）", "(There, there.)", ("【脩平】",), "よちよち（There, there.）"),
    ("　「うん」", "Yeah.", ("【脩平】",), "　「Yeah.」"),
])
def test_only_the_sentence_changes(original, english, listed, expected):
    _, values = written(read(line(original)), {0: english}, listed=listed)
    assert values[0] == text(expected)


@pytest.mark.parametrize("english,first", [("One.", "「One.」"), ("A\r\nB\r\nC", "「A\r\nB\r\nC」")])
def test_two_rows_become_one_and_three(english, first):
    source = read(line("【脩平】", "「一", rowbreak(), "二」"))
    _, values = written(source, {0: english})
    assert values[:4] == [text("【脩平】"), text(first), b"", b""]


@pytest.mark.parametrize("pieces,dropped", [
    (("【", var(), "】「うん」"), ()),
    (("【", var(), "】「あ", var(2), "い」"), (0,)),
])
def test_a_variable_speaker_keeps_its_tag(pieces, dropped):
    done, values = written(read(line(*pieces)), {0: "Yeah."}, listed=("【脩平】",))
    assert values[:2] == [text("【"), var()[1]]
    assert values[2] == text("】「Yeah.」")
    assert all(v == b"" for v in values[3:len(pieces)])
    assert done.dropped == dropped


@pytest.mark.parametrize("pieces,expected", [
    ((var(), "は席に着いた"), [b"", text("Sits down.")]),
    (("そして", var(), "は座った"), [text("Sits down."), b"", b""]),
    (("待って、", var()), [text("Sits down."), b""]),
    ((var(), var(2), "は座った"), [b"", b"", text("Sits down.")]),
])
def test_a_variable_in_the_sentence_is_dropped(pieces, expected):
    done, values = written(read(line(*pieces)), {0: "Sits down."})
    assert values[:len(pieces)] == expected
    assert done.dropped == (0,)


def test_a_variable_outside_the_marks_stays():
    source = read(line("【脩平】「うん」", var()))
    done, values = written(source, {0: "Yeah."})
    assert values[:2] == [text("【脩平】「Yeah.」"), var()[1]]
    assert done.dropped == ()


@pytest.mark.parametrize("name,listed", [("", ()), ("【こはる】", ("【こはる】",))])
def test_a_voice_code_keeps_its_file_and_loses_its_length(name, listed):
    source = read([("LET", [var(), const(f"{CODE}{name}「うん」")])])
    _, values = written(source, {0: "A\r\nB"}, listed=listed)
    assert values[1][4:-1] == f"{CODE_00}{name}「".encode("cp932") + b"A\xef\xf0B" + "」".encode("cp932")


def test_a_voice_code_in_its_own_piece():
    source = read(line(CODE, "【こはる】「うん」"))
    _, values = written(source, {0: CODE + "Yeah."})
    assert values[:2] == [text(CODE_00), text("【こはる】「Yeah.」")]


@pytest.mark.parametrize("command", [
    gosub("ES.SEL.SET", "はい"),
    ("LET", [var(), const("確認")]),
])
def test_a_choice_takes_a_space_for_a_break(command):
    source = read([command])
    _, values = written(source, {0: "Are you\r\nsure?"})
    assert values[1] == const("Are you sure?")[1]


@pytest.mark.parametrize("value", ["《", "ＭＳ ゴシック", "游明朝", "ユイ", "ＡＢ", "こはる", "【ユイ】"])
def test_settings_are_not_written(value):
    source = read([("LET", [var(), const(value)]), ("LET", [var(), const("確認")])])
    done, values = written(source, {0: "x", 1: "Check"}, listed=("【ユイ】", "こはる"))
    assert values[1] == const(value)[1] and values[3] == const("Check")[1]
    assert done.skipped == (0,)


@pytest.mark.parametrize("commands", [
    [("_", [var()]), ("_", [rowbreak()]), ("_", [var(2)])],
    line("【脩平】「　」"),
    line(CODE),
])
def test_a_blank_entry_is_not_written(commands):
    source = read(commands)
    done = write(source, {0: "x"}, {}, ())
    assert done.blob == source.blob
    assert done.skipped == (0,)


def test_a_name_entry_is_not_written():
    source = read([gosub("ES.CHAR.NAME", "【脩平】", "【脩平】")])
    done = write(source, {0: "a", 1: "b"}, {}, ())
    assert done.blob == source.blob
    assert done.skipped == (0, 1)


@pytest.mark.parametrize("key", ["【脩平】", "脩平"])
def test_the_shown_name_is_english(key):
    source = read([
        gosub("es.CHAR.NAME", "【脩平】", "【脩平】", ""),
        gosub("ES.CHAR.NAME", "【男の子】", "男の子"),
        gosub("ES.CHAR.NAME", "こはる", "こはる"),
        gosub("ES.CHAR.NAME", "？？？", "？？？"),
    ])
    done, values = written(source, {}, {key: "Shuhei", "こはる": "Koharu"})
    assert values[1:3] == [const("【脩平】")[1], const("【Shuhei】")[1]]
    assert values[9] == const("Koharu")[1]
    assert unnamed_names(source, {key: "Shuhei", "こはる": "Koharu"}) == ["【男の子】"]


def test_the_first_value_can_be_translated():
    source = read([("LET", [const("確認"), var()])])
    _, values = written(source, {0: "A much longer check"})
    assert values[0] == const("A much longer check")[1]


def test_jumps_follow_their_command():
    source = read([
        ("IF", [var(), jump(4), own_jump(4)]), ("WORD", [text("一")]), ("RETURNCODE", [number(1)]),
        ("ELSE", [var(), jump(6)]), ("LOOP", [var(), number(0)]), ("WORD", [text("二")]), ("RETURNCODE", [number(2)]),
    ])
    done, _ = written(source, {0: "A much longer line than before."})
    after = script.read(done.blob, NAMES).attrs
    starts, at = [], 0
    for command in script.read(done.blob, NAMES).commands:
        starts.append(at)
        at += sum(after[i].size for i in command.attrs if after[i].value is not None)
    assert [(after[i].size, after[i].offset) for i in (1, 2, 6, 8)] == [
        (4, starts[4]), (4, starts[1]), (6, starts[6]), (0, 0),
    ]
    assert after[1].offset != source.attrs[1].offset


def test_a_message_number_past_the_last_command_is_kept():
    source = read([*line("一"), *line("二"), ("RETURNCODE", [number(9999)])])
    done, _ = written(source, {0: "A longer first line."})
    assert script.read(done.blob, NAMES).attrs[-1] == source.attrs[-1]


def test_values_out_of_order_are_not_written():
    blob = build_ybn([("WORD", [text("一")]), ("WORD", [text("二")])])
    second = 32 + 8 + 12 + 8  # header, commands, one descriptor, then the offset
    broken = blob[:second] + xor(struct.pack("<I", 0), KEY) + blob[second + 4:]
    with pytest.raises(script.ScriptError, match="cannot be written back unchanged"):
        write(script.read(broken, NAMES), {}, {}, ())


@pytest.mark.parametrize("english,expected", [
    ('C:\\x\\ "y"', 'C:\\x\\ "y"'),
    ("say \"a\" 'b'", "say \"a\" 'b'"),
    ("\"a\" 'b' `c`", "\"a\" 'b' 'c'"),  # no sign is free, so the backticks give way
    ("ソ表チ", "ソ表チ"),  # their second bytes are a backslash and a backtick
])
def test_a_backslash_and_quotes_survive_in_a_constant(english, expected):
    source = read([("LET", [var(), const("【チソ】「うん」")])])
    done, _ = written(source, {0: english})
    assert [e.message for e in script.entries(script.read(done.blob, NAMES))] == [expected]
    assert [e.name for e in script.entries(script.read(done.blob, NAMES))] == ["【チソ】"]


def test_a_letter_cp932_cannot_store_is_named():
    with pytest.raises(script.ScriptError, match="é"):
        write(read(line("一")), {0: "Café"}, {}, ())


SOURCE = [("IF", [var(), jump(3)]), *line("一"), ("LET", [var(), const("確認")])]


def patched(blob, at, delta=1):
    """`blob` with one clear byte, `at` bytes into the file, changed."""
    ends, start = [], 32
    for size in struct.unpack_from("<4I", blob, 12):
        ends.append((start, start + size))
        start += size
    begin, end = next((b, e) for b, e in ends if b <= at < e)
    clear = bytearray(xor(blob[begin:end], KEY))
    clear[at - begin] += delta
    return blob[:begin] + xor(bytes(clear), KEY) + blob[end:]


def places(blob):
    """Where the commands, descriptors, values and line numbers start."""
    at, found = 32, []
    for size in struct.unpack_from("<4I", blob, 12):
        found.append(at)
        at += size
    return found


@pytest.mark.parametrize("section,offset", [
    (2, 0),  # a value nobody changed
    (0, 2),  # a command
    (3, 0),  # a line number
    (1, 12 + 8),  # the jump's offset, off by one
], ids=["value", "command", "line number", "jump"])
def test_check_refuses(section, offset):
    source = read(SOURCE)
    blob = build_ybn(SOURCE)
    check(source, blob, {})
    with pytest.raises(script.ScriptError):
        check(source, patched(blob, places(blob)[section] + offset), {})


def test_check_refuses_plain_text_in_an_expression():
    plain = [*SOURCE[:-1], ("LET", [var(), (3, b"Check")])]
    with pytest.raises(script.ScriptError):
        check(read(SOURCE), build_ybn(plain), {5: b"Check"})


def test_an_empty_piece_holds_no_text():
    source = read([
        ("IF", [var(), jump(2)]), ("IFEND", []), ("WORD", [b""]), ("WORD", [text("一")]), ("RETURNCODE", [number(4)]),
    ])
    _, values = written(source, {0: "Morning."})
    assert values[2:4] == [b"", text("Morning.")]


def test_check_refuses_two_strings_in_one_expression():
    two = b'"a"b"'
    value = b"M" + struct.pack("<H", len(two)) + two
    with pytest.raises(script.ScriptError, match="not one string"):
        check(read(SOURCE), build_ybn([*SOURCE[:-1], ("LET", [var(), (3, value)])]), {5: value})


def raw_const(body):
    """A string constant holding bytes `const` cannot spell."""
    quoted = b'"' + body + b'"'
    return 3, b"M" + struct.pack("<H", len(quoted)) + quoted


def test_a_tag_that_cannot_be_placed_leaves_the_line():
    source = read(line("【脩平】ため息"))
    done = write(source, {0: "Yes."}, {}, ("【脩平】",))
    assert done.blob == source.blob
    assert done.skipped == (0,)


@pytest.mark.parametrize("original,expected", [
    ("通行人「こんにちは」", "通行人「Hello.」"),
    ("【脩平】（ため息）「はい」", "【脩平】（ため息）「Hello.」"),
    ("【脩平】「え」（笑）", "【脩平】「え」（Hello.）"),
    (f"{CODE}【脩平】（ため息）「はい」", f"{CODE_00}【脩平】（ため息）「Hello.」"),
    ("　【脩平】（ため息）「はい」", "　【脩平】（ため息）「Hello.」"),
    ("　【脩平】「はい」", "　【脩平】「Hello.」"),
])
def test_ordinary_text_before_the_marks_stays_and_is_listed(original, expected):
    done, values = written(read(line(original)), {0: "Hello."}, listed=("【脩平】",))
    assert values[0] == text(expected)
    assert (done.skipped, done.kept) == ((), (0,))


@pytest.mark.parametrize("command,english,expected", [
    (gosub("ES.SEL.SET", "一緒に帰る（好感度が上がる）"), "(Affection up)", "一緒に帰る（Affection up）"),
    (("LET", [var(), const("削除しますか「はい」")]), "Yes", "削除しますか「Yes」"),
])
def test_only_the_marked_part_of_a_choice_or_string_is_replaced(command, english, expected):
    done, values = written(read([command]), {0: english}, listed=("【脩平】",))
    assert values[1] == const(expected)[1]
    assert done.kept == (0,)


@pytest.mark.parametrize("original", ["【脩平】「うん」", "　「うん」", f"{CODE}「うん」"])
def test_a_speaker_a_blank_or_a_voice_code_is_not_listed(original):
    done, _ = written(read(line(original)), {0: "Yeah."}, listed=("【脩平】",))
    assert done.kept == ()


@pytest.mark.parametrize("original,listed,expected", [
    ("【脩平】（ため息）「はい」", (), "【脩平】（ため息）「Yes.」"),
    ("脩平「【注】だ」", ("脩平",), "脩平「Yes.」"),
])
def test_a_line_whose_speaker_is_placed_is_written(original, listed, expected):
    _, values = written(read(line(original)), {0: "Yes."}, listed=listed)
    assert values[0] == text(expected)


@pytest.mark.parametrize("commands", [
    [("WORD", [text("一") + b"\xef\xf2" + text("二")])],
    [("LET", [var(), raw_const(text("確認") + b"\xef\xf3")])],
    [("WORD", [text("一")]), ("_", [rowbreak(0xF5)]), ("WORD", [text("二")])],
    [("WORD", [text("一") + b"\x82 "])],
    [("LET", [var(), raw_const(text("確認") + b"\x82 ")])],
], ids=["mark in a WORD", "mark in a constant", "spelled mark", "broken WORD", "broken constant"])
def test_what_cannot_be_written_faithfully_is_left(commands):
    source = read(commands)
    done = write(source, {0: "x"}, {}, ())
    assert done.blob == source.blob
    assert done.skipped == (0,)


@pytest.mark.parametrize("value", [const("C:\\users\\確認"), raw_const(text("確認\r\n次"))],
                         ids=["backslash", "row break"])
def test_a_backslash_or_a_row_break_is_no_control_mark(value):
    source = read([("LET", [var(), value])])
    _, values = written(source, {0: "Check"})
    assert values[1] == const("Check")[1]


def test_a_full_width_number_is_no_voice_code():
    original = "KOH_strt_0100_１５「うん」"
    _, values = written(read(line(original)), {0: "Yeah."})
    assert values[0] == text("KOH_strt_0100_１５「Yeah.」")


def test_a_string_too_long_for_its_size_field_is_refused():
    with pytest.raises(script.ScriptError, match="too long"):
        write(read([("LET", [var(), const("確認")])]), {0: "a" * 70000}, {}, ())


def test_a_spelled_mark_with_an_unknown_code_is_left_alone():
    """It reads as U+FFFD, so writing it again would lose it."""
    source = read(line("【脩平】「あ", rowbreak(0xF1), "い」"))
    done, _ = written(source, {0: "Ah."})
    assert (done.blob, done.skipped) == (source.blob, (0,))


@pytest.mark.parametrize("pieces,english,expected", [
    ((var(), "「やあ」"), "Hi.", "「Hi.」"),
    ((var(), "「やあ」"), "「Hi.」", "「Hi.」"),
    ((var(), "『やあ』"), "『Hi.』", "『Hi.』"),
    ((var(), "（やあ）"), "(Hi.)", "（Hi.）"),
])
def test_a_variable_before_the_marks_is_the_speaker(pieces, english, expected):
    done, values = written(read(line(*pieces)), {0: english}, listed=("【脩平】",))
    assert values[:2] == [var()[1], text(expected)]
    assert (done.dropped, done.skipped, done.kept) == ((), (), ())


def test_a_variable_before_a_quote_that_ends_early_is_in_the_sentence():
    done, values = written(read(line(var(), "「あ」だ")), {0: "Ah."})
    assert values[:2] == [b"", text("Ah.")]
    assert done.dropped == (0,)


@pytest.mark.parametrize("shown", [var()[1], const("Yui")[1], const("？？？")[1], const("BGM\\name")[1],
                                   const("立ち絵\\脩平.png")[1]],
                         ids=["a variable", "plain English", "marks", "a path", "a Japanese path"])
def test_a_shown_name_that_is_no_japanese_constant_is_not_written(shown):
    source = read([("GOSUB", [const("ES.CHAR.NAME"), const("【脩平】"), (3, shown)])])
    done = write(source, {}, {"脩平": "Shuhei"}, ())
    assert done.blob == source.blob
    assert unnamed_names(source, {"脩平": "Shuhei"}) == ["【脩平】"]


@pytest.mark.parametrize("value", ["BGM\\日常.ogg", "立ち絵/ユイ.png", "動画.mp4", "明朝", "メイリオ", "游明朝"])
def test_a_file_name_or_a_font_is_a_setting(value):
    source = read([("LET", [var(), const(value)])])
    done = write(source, {0: "x"}, {}, ())
    assert done.blob == source.blob
    assert done.skipped == (0,)


@pytest.mark.parametrize("value", ["明朝は早いぞ", "版は1.0です"])
def test_a_sentence_that_looks_like_a_setting_is_written(value):
    _, values = written(read([("LET", [var(), const(value)])]), {0: "Early."})
    assert values[1] == const("Early.")[1]


@pytest.mark.parametrize("original,expected", [
    ("「彼は『夢』を見た」", "「彼は『X」"),
    ("「あ「い」」", "「あ「X」"),
    ("（あ（い））", "（あ（X）"),
    ("「「え」と言った」", "「「X」"),
])
@pytest.mark.parametrize("listed", [(), ("【脩平】",)], ids=["no name list", "name list"])
def test_a_variable_speakers_line_keeps_the_text_around_its_inner_marks(original, expected, listed):
    done, values = written(read(line(var(), original)), {0: "X"}, listed=listed)
    assert values[:2] == [var()[1], text(expected)]
    assert (done.dropped, done.skipped) == ((), ())
    assert done.kept == ((0,) if listed else ())


@pytest.mark.parametrize("commands", [
    line("朝だ。"), line("脩平「うん」"), line("【脩平】「うん」"), line("【脩平】『うん』"), line("【脩平】（うん）"),
    line("（朝か。）"), line("【脩平】「「え」と言った」"), line("【脩平】「彼は『夢』を見た」"), line("【脩平】「「え」」"),
    line("通行人「こんにちは」"), line("【脩平】（ため息）「はい」"), line("【脩平】「え」（笑）"), line("　「うん」"),
    line(f"{CODE_00}【脩平】「うん」"), line(f"{CODE_00}「うん」"), line(CODE_00, "【脩平】「うん」"),
    line(f"{CODE_00}朝だ。"), line("【", var(), "】「うん」"), line("【脩平】「一", rowbreak(), "二」"),
    line(var(), "「やあ」"), line(var(), "『やあ』"), line(var(), "（やあ）"), line(var(), f"{CODE_00}「やあ」"),
    line(CODE_00, var(), "「やあ」"), line(var(), "「「え」と言った」"), line(var(), "「彼は『夢』を見た」"),
    line(var(), "「あ「い」」"), line(var(), "（あ（い））"), line(var(), "「あ」と「い」"), line(var(), "は席に着いた"),
    [gosub("ES.SEL.SET", "はい")], [gosub("ES.SEL.SET", "一緒に帰る（好感度が上がる）")],
    [("LET", [var(), const("確認")])], [("LET", [var(), const("削除しますか「はい」")])],
])
def test_only_what_the_entry_shows_is_replaced(commands):
    """What the translator saw is what goes: the message, apart from a voice code and the line's own outer marks."""
    source = read(commands)
    (entry,) = script.entries(source)

    def whole(values):
        return "".join(script.shown_text(source.attrs[i]._replace(value=values[i])) or "" for i in entry.slots)

    old = whole([a.value for a in source.attrs])
    seen = entry.message.removeprefix(CODE_00)
    done, values = written(source, {0: "X"}, listed=("【脩平】",))
    assert done.skipped == ()
    before, after = whole(values).split("X")
    replaced = old[len(before):len(old) - len(after)]
    assert before + replaced + after == old
    assert replaced == seen or seen[:1] in ("「", "『", "（") and replaced == seen[1:-1]  # the marks may stay
