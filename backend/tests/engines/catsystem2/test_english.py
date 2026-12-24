import pytest

from app.engines.base import ExportMessage, StaleExport
from app.engines.bgi.encoding import UnencodableText
from app.engines.catsystem2.cst import read_messages
from app.engines.catsystem2.english import changes_for, sets_size, to_choice, to_script
from tests.engines.catsystem2.helpers import make_cst


@pytest.mark.parametrize(("text", "tokens", "written"), [
    ('"It\'s fine."', (), r'["It\'s] [fine."]'),
    ("I'm sure it's ok", (), r"[I\'m] [sure] [it\'s] [ok]"),
    ("A/B [note] C\\D $5", (), r"[A\$47;B] [\$91;note\$93;] [C\$92;D] [\$36;5]"),
    ("[T0]-san, hi", ("$str20",), "[$str20-san,] [hi]"),
    ("[T0]5 [T0]'s", ("$str20",), r"[$str20\$53;] [$str20\'s]"),
    ('"[T0]." [T0]... [T0], [T0].5', ("$str20",), '["$str20][."] [$str20][...] [$str20,] [$str20][.5]'),
    ("Wait[T0]what[T1]!", (r"\fl", r"\fn"), r"[Wait]\fl[what]\fn[!]"),
    ('"Go!"[T0]"No!"', (r"\n\w0;",), r'["Go!"]\n\w0;["No!"]'),
    ("Nagisa《なぎさ》 ran", (), "[Nagisa] [ran]"),
    ("two  spaces\nand a row", (), "[two] [spaces] [and] [a] [row]"),
    ("[T9]", (), r"[\$91;T9\$93;]"),
])
def test_words_become_groups_and_codes_come_back(text, tokens, written):
    assert to_script(text, tokens) == written


def test_small_text_starts_with_its_code_unless_the_line_sets_a_size():
    assert to_script("Hi there", (), small=True) == r"\fs[Hi] [there]"
    assert to_script("[T0]Hi", (r"\fl",), small=True) == r"\fl[Hi]"


@pytest.mark.parametrize(("tokens", "sized"), [
    ((), False), (("$str20", r"\n\w0;", r"\c0xFF00FF00;"), False), ((r"\fn",), True), ((r"\f32",), True),
])
def test_which_codes_set_a_size(tokens, sized):
    assert sets_size(tokens) is sized


def test_a_choice_uses_full_width_forms_and_no_groups():
    assert to_choice("It's [a] $5 \\ and/or", ()) == "It's　［a］　＄5　＼　and/or"


def test_a_choice_keeps_codes_raw_drops_ruby_and_stays_on_one_line():
    assert to_choice("[T0] Nagisa《なぎさ》\ngo [T1]", ("$str20",)) == "$str20　Nagisa　go　［T1］"


def changes(strings, body, *, speaker=None, names={}, ordinal=0, small=False):
    data = make_cst(strings)
    message = read_messages(data)[ordinal]
    return changes_for("a.cst", data, [ExportMessage(ordinal, message.source_hash, speaker, body, small=small)], names)


def test_the_english_goes_in_the_first_piece_and_the_others_are_emptied():
    strings = [(0x20, "あ\\@"), (0x30, "wait"), (0x20, "\\nい\\@"), (0x20, "\\nう"), (0x20, ""), (0x02, "")]
    assert changes(strings, "Hi there") == {0: "[Hi] [there]\\@", 2: "\\@", 3: ""}


def test_blank_pieces_before_the_first_with_text_stay():
    assert changes([(0x20, "\\n\\@"), (0x20, "あ"), (0x02, "")], "Hi") == {1: "[Hi]"}


def test_the_message_tokens_and_the_small_flag_reach_the_text():
    strings = [(0x20, "$str20あ"), (0x02, "")]
    assert changes(strings, "[T0] hi", small=True) == {0: r"\fs[$str20] [hi]"}


def test_text_with_no_words_leaves_the_pieces_and_still_names_the_speaker():
    assert changes([(0x21, "涼太"), (0x20, "　"), (0x02, "")], "　", speaker="Ryouta") == {0: "Ryouta"}


@pytest.mark.parametrize(("raw", "written"), [
    ("涼太", "Ryouta"),
    ("りんか＠巫女", "りんか＠Shrine Maiden"),
    ("りんか＠？？？", None),       # no English for the shown name, so the string is not touched
    ("りんか＠", None),
    ("$str20", None),
])
def test_speaker_names(raw, written):
    got = changes([(0x21, raw), (0x20, "あ"), (0x02, "")], "Hi", speaker="Ryouta", names={"巫女": "Shrine Maiden"})
    assert got == {1: "[Hi]"} | ({0: written} if written else {})


def test_a_plain_name_with_no_english_stays():
    assert changes([(0x21, "涼太"), (0x20, "あ"), (0x02, "")], "Hi") == {1: "[Hi]"}


def test_a_shown_name_is_made_exportable():
    got = changes([(0x21, "りんか＠巫女"), (0x20, "あ"), (0x02, "")], "Hi", names={"巫女": "Mikó"})
    assert got[0] == "りんか＠Miko"


def test_a_shown_name_the_encoding_cannot_store_names_the_line():
    with pytest.raises(UnencodableText) as error:
        changes([(0x21, "りんか＠巫女"), (0x20, "あ"), (0x02, "")], "Hi", names={"巫女": "ø"})
    assert error.value.lines == [("a.cst", 0)]


def test_a_choice_keeps_its_number_and_target():
    assert changes([(0x30, "fselect"), (0x30, "0 00_08_1 見に行く")], "Go and see") == {1: "0 00_08_1 Go　and　see"}


def test_a_blank_choice_stays_as_it_is():
    assert changes([(0x30, "fselect"), (0x30, "0 00_08_1 見に行く")], " 　") == {}


@pytest.mark.parametrize("export", [ExportMessage(0, "other", None, "Hi"), ExportMessage(7, "x", None, "Hi")])
def test_a_line_from_another_import_is_refused(export):
    with pytest.raises(StaleExport):
        changes_for("a.cst", make_cst([(0x20, "あ"), (0x02, "")]), [export], {})


def test_words_for_a_line_of_only_spaces_go_in_its_first_piece():
    assert changes([(0x20, "　\\@"), (0x02, "")], "...") == {0: "[...]\\@"}
