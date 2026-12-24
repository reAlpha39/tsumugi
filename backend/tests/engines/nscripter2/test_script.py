import pytest

from app.engines.nscripter2.script import ScriptError, Text, read_box, read_scenes
from tests.engines.nscripter2.helpers import script


def flat(data, stem="02"):
    return [(s.name, t.line, t.kind, t.tag, t.raw, t.answer) for s in read_scenes(stem, data) for t in s.texts]


def test_each_kind_of_line():
    data = script("; メモ", "// メモ", "　はじめ。", "@Start", "bg \"背景.png\"", "[鮎/10000]「はい」", "[音声]「え」",
                  "ｱｱ。", "", 'SELECT "行く",@go,"やめる, 今は", @stop ; メモ', "if %a==1 then goto @go", "@empty", "wait 10")
    assert flat(data) == [
        ("02_top", 2, "message", None, "　はじめ。", 0),
        ("02_Start", 5, "message", "鮎/10000", "「はい」", 0),
        ("02_Start", 6, "message", "音声", "「え」", 0),
        ("02_Start", 7, "message", None, "ｱｱ。", 0),
        ("02_Start", 9, "choice", None, "行く", 0),
        ("02_Start", 9, "choice", None, "やめる, 今は", 1),
    ]


@pytest.mark.parametrize(("tag", "speaker"), [("鮎/10000", "鮎"), ("音声", "音声"), ("/10000", None), ("", None),
                                               (None, None)])
def test_the_speaker_is_the_tag_before_the_slash(tag, speaker):
    assert Text(0, "message", tag, "あ").speaker == speaker


def test_labels_that_differ_only_in_case_are_two_scenes():
    data = script("@s1", "あ", "@S1", "い", "@s1_2", "う", "@top", "え")
    names = [s.name for s in read_scenes("02", b"\x82\xa0\r\n" + data)]
    assert names == ["02_top", "02_s1", "02_S1_2", "02_s1_2_2", "02_top_2"]


def test_a_line_end_of_lf_alone_reads_the_same():
    data = "@a\nあ\nい".encode("cp932")
    assert flat(data) == [("02_a", 1, "message", None, "あ", 0), ("02_a", 2, "message", None, "い", 0)]


def test_bytes_that_are_not_shift_jis_name_their_line():
    with pytest.raises(ScriptError, match="line 2 is not valid Shift-JIS"):
        read_scenes("02", b"@a\r\n\x82\r\n")


@pytest.mark.parametrize(("ui", "box"), [
    ('spputtext "window:text",0,%text,{font="text",w=30,h=5},{font="r"}', (30, 5)),
    ('  SPPUTTEXT "window:text",0,%text,{h=6,wait=1,w=25}', (25, 6)),
    ('spputtext "window:text",0,%text,{font="text",w=_w,h=5}', None),
    (';spputtext "window:text",0,%text,{w=30,h=5}', None),
    ('spputtext "window:text",0,%t,{w=30,h=5}\r\nspputtext "window:text",0,%t,{w=20,h=5}', None),  # two sizes: unknown
    ('spputtext "window:text",0,%t,{w=0,h=5}', None),
    ("", None),
    ('spputtext "window:text",0,%t,{w=999,h=5}', (999, 5)),
    ('spputtext "window:text",0,%t,{w=1000,h=5}', None),
    pytest.param(f'spputtext "window:text",0,%t,{{w={"9" * 5000},h=5}}', None, id="5000-digits"),
])
def test_the_box_of_the_text_window(ui, box):
    assert read_box(ui) == box
