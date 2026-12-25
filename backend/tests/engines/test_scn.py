import json

import pytest

from app.core.config import load_settings
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.psb import Psb, PsbError
from app.engines.kirikiri.scn import (
    VNTEXTPATCH,
    entry_hash,
    extract,
    fancy_quotes,
    from_kag,
    insert,
    read,
    to_kag,
    to_psb,
    write,
)
from app.engines.kirikiri.tags import mask, unmask
from tests.fakes import fake_scn, fake_vntextpatch
from tests.helpers.psb import build_psb, everything


def test_to_kag_ruby_and_breaks():
    assert to_kag("　少女は[とう]滔[とう]々と\r\n旋律") == '　少女は[ruby text="とう"]滔[ruby text="とう"]々と[r]旋律'


def test_to_kag_masks_codes_and_ruby():
    msg = "%f明朝;「#ff0000;はい%r」[とう]滔"
    m = mask(to_kag(msg), ParserConfig())
    assert len(m.tags) == 3 and m.view.count("[[T") == 3  # ruby and breaks are never placeholders
    assert "滔《とう》" in m.view


@pytest.mark.parametrize(
    "code",
    [
        r"\x", r"\n", "%f明朝;", "%bx", "%i1", "%s0", "%e1", "%12;", "%B", "%S", "#ff0000;", "%r", "%C", "%R", "%L",
        "%p;", "%p50;", "%d;", "%d20;", "%w;", "%w10;", "%D;", "%D500;", "%D$label;", "$eval(1);", "&img;",
    ],
)
def test_to_kag_turns_each_control_code_into_one_keep_tag(code):  # the list of VNTextPatch's ControlCodeRegex
    m = mask(to_kag(f"あ{code}い"), ParserConfig())
    assert m.view == "あ[[T0]]い" and len(m.tags) == 1


@pytest.mark.parametrize(
    "s",
    ["a\r\nb", "%p50;x%r", "$eval(1);y", "&img;z", "\\nq", '#ff0000;"q"]', "a[b", "a\nb", "a\rb", '%f"a]%b;x', "50%25"],
)
def test_from_kag_round_trip(s):
    assert from_kag(to_kag(s)) == s


def test_from_kag_drops_ruby_and_restores_breaks():
    assert from_kag('A[ruby text="とう"]B[r]C') == "AB\r\nC"


def test_to_psb_writes_a_break_as_the_psbs_own_backslash_n():
    assert to_psb("a\r\nb\r\nc") == "a\\nb\\nc"


@pytest.mark.parametrize("s", ["ab", "", "a\nb", "a\rb", "a\\nb"])  # a lone one, or an escape already there, stays
def test_to_psb_leaves_everything_but_cr_lf_alone(s):
    assert to_psb(s) == s


@pytest.mark.parametrize("s", ["*注", ";x", "@y", "\t字", "\t*z", "a[b", "「%f明朝;」"])
def test_scn_text_survives_the_mask_unmask_round_trip(s):  # a leading `*;@` or tab would parse as KAG syntax
    m = mask(to_kag(s), ParserConfig())
    assert from_kag(unmask(m.view, m)) == s


def test_entry_hash_covers_speaker():
    assert entry_hash("少女", "x") != entry_hash(None, "x")


def test_extract_passes_paths_as_single_arguments(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda settings, name, args: calls.append((name, args)))
    extract(load_settings(), tmp_path / "ゲーム フォルダ", tmp_path / "j")
    assert calls == [(VNTEXTPATCH, ["extractlocal", str(tmp_path / "ゲーム フォルダ"), str(tmp_path / "j")])]


def test_insert_passes_paths_as_single_arguments(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda settings, name, args: calls.append((name, args)))
    scn, js, out = tmp_path / "ゲーム フォルダ", tmp_path / "j", tmp_path / "o ut"
    insert(load_settings(), scn, js, out)
    assert calls == [(VNTEXTPATCH, ["insertlocal", str(scn), str(js), str(out)])]


def test_extract_and_insert_create_the_folders_vntextpatch_writes_to(tmp_path, monkeypatch):  # it fails without them
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda settings, name, args: None)
    extract(load_settings(), tmp_path / "s", tmp_path / "j")
    insert(load_settings(), tmp_path / "s", tmp_path / "j", tmp_path / "o")
    assert (tmp_path / "j").is_dir() and (tmp_path / "o").is_dir()


def test_fake_vntextpatch_extracts_and_inserts(tmp_path):
    entries = [{"message": "a"}, {"name": "少女", "message": "「え？」"}]
    scn, js, out = tmp_path / "scn", tmp_path / "json", tmp_path / "out"
    for folder in (scn, js, out):
        folder.mkdir()
    (scn / "a.ks.scn").write_bytes(fake_scn(entries))
    (scn / "empty.scn").write_bytes(fake_scn([]))
    settings = load_settings()

    fake_vntextpatch(settings, VNTEXTPATCH, ["extractlocal", str(scn), str(js)])
    assert [p.name for p in js.iterdir()] == ["a.ks.json"]  # a script without strings gets no JSON, like the real tool
    assert json.loads((js / "a.ks.json").read_text("utf-8")) == entries

    fake_vntextpatch(settings, VNTEXTPATCH, ["insertlocal", str(scn), str(js), str(out)])
    assert (out / "a.ks.scn").read_bytes() == fake_scn(entries)
    assert (out / "empty.scn").read_bytes() == fake_scn([])  # an input script with no JSON is copied unchanged


def scn_file(texts=(), selects=(), info=()):  # one scene; `info` becomes selectInfo.select
    scene = {"texts": list(texts), "selects": list(selects), "selectInfo": {"select": list(info)}}
    return build_psb({"scenes": [scene]})


def shown(data):
    return [(e.name, e.message) for e in read(data)]


def first_scene(data):
    return everything(Psb(data))["scenes"][0]


@pytest.mark.parametrize(
    "text, expected, name_at",
    [
        (["創眞", [["ソーマ", "あ\\nい", 3, "あい", "あい"]], None], ("ソーマ", "あ\r\nい"), (1, 0, 0)),  # its own name
        (["創眞", [[None, "あ", 1, "あ", "あ"]], None], ("創眞", "あ"), (0,)),  # none there: the internal name
        ([None, [[None, "あ", 1, "あ", "あ"]], None], (None, "あ"), None),  # no name
        (["創眞", "ソーマ", "あ"], ("ソーマ", "あ"), (1,)),  # no language list
        (["創眞", None, "あ"], ("創眞", "あ"), (1,)),  # its display name is empty
        (["＠", None, "あ"], ("＠", "あ"), (0,)),
        (["創眞", "ソーマ", [[None, "あ"]]], ("創眞", "あ"), (0,)),  # the list in third place wins
    ],
)
def test_reads_a_line_as_vntextpatch_did(text, expected, name_at):
    (entry,) = read(scn_file([text]))
    assert (entry.name, entry.message) == expected
    assert entry.name_at == (name_at and ("scenes", 0, "texts", 0, *name_at))


def test_reads_the_lines_of_a_scene_before_its_choices():
    data = scn_file([[None, None, "あ"]], [{"text": "はい"}, {"text": "x", "language": [{"text": "いいえ"}]}, {"n": 1}])
    assert shown(data) == [(None, "あ"), (None, "はい"), (None, "いいえ")]


def test_a_line_without_a_message_is_left_out():
    assert read(scn_file([["創眞", None, None]])) == []


@pytest.mark.parametrize("root", [{"name": "x"}, {"scenes": None}, {"scenes": [{"texts": None}]}])
def test_a_file_without_scenes_has_no_entries(root):
    assert read(build_psb(root)) == []


@pytest.mark.parametrize(
    "root",
    [
        {"scenes": [{"texts": [["創眞"]]}]},  # shorter than a line must be
        {"scenes": [{"texts": [["創眞", None]]}]},
        {"scenes": "x"},  # no list where one must stand
        {"scenes": [{"texts": 1}]},
        {"scenes": [{"selects": {"a": 1}}]},
        ["x"],
    ],
)
def test_a_structure_the_rules_do_not_expect_is_unreadable(root):
    with pytest.raises(PsbError):
        read(build_psb(root))


@pytest.mark.parametrize(
    "text, expected",
    [
        ('"It\'s \'fine\'."', "“It’s ‘fine’.”"),
        ("a simple\\n'I'm glad,'", "a simple\\n‘I’m glad,’"),  # the start of a row
        ('One,\\n"two."', "One,\\n“two.”"),
        ('%f"a";x "b"', '%f"a";x “b”'),  # inside a control code
        ('["a"] "b"', '["a"] “b”'),  # and inside brackets
        ('%r"a"', "%r”a”"),  # as VNTextPatch: not a start
        ('so--"a"', "so--”a”"),
        ("“a”", "“a”"),
    ],
)
def test_fancy_quotes(text, expected):
    assert fancy_quotes(text) == expected


def test_writes_message_and_name_where_each_goes():
    own = ["創眞", [["ソーマ", "え", 1, "え", "え"]], None]  # the language has its own name slot
    data = scn_file([["創眞", [[None, "あ", 1, "あ", "あ"]], None], ["創眞", None, "い"], ["創眞", None, "う"], own])
    new = write(data, {0: ("Souma", 'A\r\n"b"'), 1: ("Souma", "B"), 3: ("Souma", "C")})
    assert first_scene(new)["texts"] == [
        ["Souma", [[None, "A\\n“b”", None, "あ", "あ"]], None],
        ["創眞", "Souma", "B"],
        ["創眞", None, "う"],
        ["創眞", [["Souma", "C", None, "え", "え"]], None],  # the internal name stays
    ]


def test_no_speaker_leaves_the_name_alone():
    data = scn_file([["創眞", None, "あ"]])
    assert first_scene(write(data, {0: (None, "A")}))["texts"] == [["創眞", None, "A"]]


def test_a_speaker_for_a_line_without_a_name_is_ignored():
    data = scn_file([[None, [[None, "あ"]], None]])
    assert first_scene(write(data, {0: ("Souma", "A")}))["texts"] == [[None, [[None, "A"]], None]]


def test_a_name_keeps_its_straight_quote():
    data = scn_file([["創眞", "ソーマ", "あ"]])
    assert first_scene(write(data, {0: ("D'Arc", "A")}))["texts"] == [["創眞", "D'Arc", "A"]]


def test_any_character_is_stored_as_typed():
    data = scn_file([[None, None, "あ"]])
    assert shown(write(data, {0: (None, "é — 😀 ♥")})) == [(None, "é — 😀 ♥")]


def test_a_translation_equal_to_its_japanese_is_fine():
    data = scn_file([[None, None, "あ"]])
    assert write(data, {0: (None, "あ")}) == data


@pytest.mark.parametrize("number", [-1, 1])
def test_a_line_number_the_script_does_not_have_is_refused(number):
    with pytest.raises(PsbError):
        write(scn_file([[None, None, "あ"]]), {number: (None, "A")})


def test_equal_choices_keep_their_own_text_and_the_copies_follow():
    data = scn_file(
        selects=[{"text": "はい"}, {"text": "はい"}, {"text": "他"}],
        info=[{"text": "はい", "runLineStr": "はい"}, {"text": "はい"}, {"text": "別"}],
    )
    scene = first_scene(write(data, {0: (None, "Yes"), 1: (None, "Sure"), 2: (None, "Other")}))
    assert [s["text"] for s in scene["selects"]] == ["Yes", "Sure", "Other"]
    assert scene["selectInfo"]["select"] == [{"text": "Yes", "runLineStr": "はい"}, {"text": "Sure"}, {"text": "別"}]


@pytest.mark.parametrize(
    "wrong, reason",
    [
        (lambda edits: {**edits, ("scenes", 0, "texts", 1, 2): "x"}, "changed something else"),  # another line too
        (lambda edits: {}, "does not hold its translation"),  # the translation is missing
    ],
)
def test_refuses_a_file_that_is_not_what_was_asked(wrong, reason, monkeypatch):
    real = Psb.write
    monkeypatch.setattr(Psb, "write", lambda self, edits: real(self, wrong(edits)))
    with pytest.raises(PsbError, match=reason):
        write(scn_file([[None, None, "あ"], [None, None, "い"]]), {0: (None, "A")})
