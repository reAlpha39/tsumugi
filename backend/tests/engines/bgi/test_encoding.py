"""Shift-JIS validation: BGI scripts are cp932, and VNTextPatch corrupts what it cannot store without saying so.

Measured on the real tool: an unencodable character is written as `?`, and an emoji produced a script `extractlocal`
could not read at all, both while exiting 0. A build must therefore refuse before it writes anything.
"""

import pytest

from app.engines.base import ExportMessage
from app.engines.bgi.adapter import wrap_bgi
from app.engines.bgi.encoding import UnencodableText, exportable, unencodable, unstorable, with_lookalikes
from tests.engines.bgi.test_export import bgi_workdir, entries, export, hash_of


@pytest.mark.parametrize("text", ["Wait – now.", "Café", "Hi 👋"], ids=["en_dash", "accent", "emoji"])
def test_a_character_shift_jis_cannot_store_is_rejected(text):
    assert unencodable({"scene_a.bgi": [ExportMessage(1, "h", None, text)]}) == [("scene_a.bgi", 1)]


def test_an_en_dash_fails_the_export(tmp_path, bgi_workdir):
    msg = ExportMessage(1, hash_of(1), None, "Wait – now.")
    with pytest.raises(UnencodableText) as e:
        export(bgi_workdir, tmp_path / "patch", {"scene_a.bgi": [msg]})
    assert "scene_a.bgi:1" in str(e.value)


def test_a_speaker_shift_jis_cannot_store_is_rejected():
    # the name is script text too: the build writes it into the script like a message
    assert unencodable({"scene_a.bgi": [ExportMessage(1, "h", "Nasuka 👋", "Huh?")]}) == [("scene_a.bgi", 1)]


def test_an_ellipsis_and_curly_quotes_are_accepted(tmp_path, bgi_workdir):
    msg = ExportMessage(1, hash_of(1), "Nasuka", "“Wait…” she said.")
    assert unencodable({"scene_a.bgi": [msg]}) == []
    out = tmp_path / "patch"
    assert export(bgi_workdir, out, {"scene_a.bgi": [msg]}) == [out / "scene_a.bgi"]
    assert entries(out / "scene_a.bgi")[1]["message"] == "“Wait…” she said."


def test_the_wrapped_text_is_what_is_validated():
    # `wrap_bgi` adds only `\r\n`, which cp932 stores, so wrapping is never a false positive...
    text = "The Holy Grail War begins tonight. There is no turning back."
    assert "\r\n" in wrap_bgi(text, 20)
    assert unencodable({"scene_a.bgi": [ExportMessage(1, "h", None, wrap_bgi(text, 20))]}) == []
    # ...and the character it carries is what fails, not the break
    assert unencodable({"scene_a.bgi": [ExportMessage(1, "h", None, wrap_bgi(text + " –", 20))]}) == [
        ("scene_a.bgi", 1)
    ]


def test_the_error_names_every_offending_line(tmp_path, bgi_workdir):
    msgs = [ExportMessage(1, hash_of(1), None, "Wait – now."), ExportMessage(2, hash_of(2), None, "Café 👋")]
    assert unencodable({"scene_a.bgi": msgs, "scene_b.bgi": [ExportMessage(7, "h", None, "fine")]}) == [
        ("scene_a.bgi", 1),
        ("scene_a.bgi", 2),
    ]
    with pytest.raises(UnencodableText) as e:
        export(bgi_workdir, tmp_path / "patch", {"scene_a.bgi": msgs})
    text = str(e.value)
    assert "scene_a.bgi:1" in text and "scene_a.bgi:2" in text and "2 lines" in text


def test_a_long_list_of_offending_lines_is_shortened_but_counted():
    msgs = [ExportMessage(i, "h", None, "–") for i in range(25)]
    text = str(UnencodableText(unencodable({"scene_a.bgi": msgs})))
    assert "25 lines" in text and "scene_a.bgi:0" in text and "5 more" in text


def test_nothing_is_written_when_validation_fails(tmp_path, bgi_workdir):
    out = tmp_path / "patch"
    out.mkdir()
    (out / "old.bgi").write_bytes(b"kept")
    with pytest.raises(UnencodableText):
        export(bgi_workdir, out, {"scene_a.bgi": [ExportMessage(1, hash_of(1), None, "Wait – now.")]})
    assert [p.name for p in out.iterdir()] == ["old.bgi"]  # the previous build survives, nothing new lands
    assert sorted(p.name for p in bgi_workdir.iterdir()) == ["source"]  # and the workdir is untouched
    with pytest.raises(UnencodableText):  # a folder that does not exist yet is not created either
        export(bgi_workdir, tmp_path / "fresh", {"scene_a.bgi": [ExportMessage(1, hash_of(1), None, "–")]})
    assert not (tmp_path / "fresh").exists()


@pytest.mark.parametrize(
    "text",
    [
        "\u301c",  # 〜 WAVE DASH: cp932 stores it, VNTextPatch writes `?` (EUC-JP round trips produce this form)
        "\u9ad9",  # 髙: an IBM-extension lead byte, comes back as `?`
        "\u00a2",  # ¢: JIS row 1, comes back as `?`
        "\ue000",  # a private-use codepoint
    ],
)
def test_a_character_the_tool_would_write_as_a_question_mark_is_rejected(text):
    # each of these passes Python's cp932 encoder; measured against the real tool, all come back as `?`
    assert unencodable({"a.bgi": [ExportMessage(0, "h", None, text)]}) == [("a.bgi", 0)]


@pytest.mark.parametrize("text", ["\u301c".replace("\u301c", "\uff5e"), "\u2026", "\u201c\u201d", "\u2019", "\u2460", "\u2160", "\u00b0", "abc", "\u65e5\u672c\u8a9e"])
def test_the_full_width_wave_dash_and_common_punctuation_are_accepted(text):
    # ～ U+FF5E is the form that survives; 〜 U+301C is rejected above
    assert unencodable({"a.bgi": [ExportMessage(0, "h", None, text)]}) == []


def test_a_single_offending_line_reads_grammatically():
    with pytest.raises(UnencodableText) as e:
        raise UnencodableText([("a.bgi", 3)])
    assert str(e.value) == "1 line holds text Shift-JIS cannot store: a.bgi:3"


def test_an_em_dash_becomes_the_cp932_dash_in_body_and_speaker():
    """Drafts write `—` U+2014 for the source's `――`, and Shift-JIS has no em dash; `―` U+2015 looks the same and is
    what the Japanese text itself uses (4 of the first 30 drafted lines of Happy Weekend held one)."""
    original = {"scene_a.bgi": [ExportMessage(1, "h", "A—B", "—Spring. And—")]}
    swapped = with_lookalikes(original)
    assert swapped == {"scene_a.bgi": [ExportMessage(1, "h", "A\u2015B", "\u2015Spring. And\u2015")]}
    assert unencodable(swapped) == []
    assert original["scene_a.bgi"][0].body == "—Spring. And—"  # a new mapping, the input untouched


def test_text_without_a_lookalike_is_left_alone():
    messages = {"scene_a.bgi": [ExportMessage(1, "h", None, "Wait… now. “Fine…”")]}
    assert with_lookalikes(messages) == messages


def test_accented_letters_become_plain_in_body_and_speaker():
    out = with_lookalikes({"a.bgi": [ExportMessage(1, "h", "Ren\u00e9e", "Caf\u00e9, 1\u02e2\u1d57, \u00d1")]})
    assert (out["a.bgi"][0].speaker, out["a.bgi"][0].body) == ("Renee", "Cafe, 1st, N")


def test_no_break_space_and_en_dash_are_swapped():
    out = with_lookalikes({"a.bgi": [ExportMessage(1, "h", None, "a\u00a0b \u2013 c")]})
    assert out["a.bgi"][0].body == "a b - c"


@pytest.mark.parametrize("ch", ["\u00e6", "\u00df", "\u00f8", "\u00bd", "\U0001f44b"])
def test_letters_with_no_plain_form_still_fail(ch):
    assert unstorable(ch) == [ch]


def test_unstorable_skips_swapped_letters():
    assert unstorable("Caf\u00e9 \u2113") == []


def test_japanese_text_is_unchanged():
    assert exportable("\u304c\u300c\u3071\u300d\u2015") == "\u304c\u300c\u3071\u300d\u2015"


@pytest.mark.parametrize("ch", [chr(c) for c in range(0xA0, 0x250)] + ["\u02e2", "\u2113", "\u211d"])
def test_qc_and_build_agree_on_every_character(ch):
    text = f"a{ch}b"
    built = with_lookalikes({"a.bgi": [ExportMessage(1, "h", None, text)]})
    assert (not unstorable(text)) == (not unencodable(built))


def test_with_lookalikes_keeps_the_font_size_and_where_it_came_from():
    out = with_lookalikes({"a.bgi": [ExportMessage(1, "h", None, "a\u2014b", font_size=54, font_from=65)]})
    assert (out["a.bgi"][0].font_size, out["a.bgi"][0].font_from) == (54, 65)


# --- the symbols a game's own script uses ---------------------------------------------------------------


@pytest.mark.parametrize("typed", ["❤", "♥", "♡", "❤\ufe0f", "♥\ufe0f"])
def test_every_heart_becomes_the_games_own(typed):
    assert exportable(f"Ah{typed}!", "❤") == "Ah❤!"
    assert unstorable(f"Ah{typed}!", "❤") == []


def test_a_heart_the_game_also_uses_stays_and_loses_its_invisible_tail():
    assert exportable("♥\ufe0f ♡ ❤", "♡♥") == "♥ ♡ ♥"


def test_without_a_heart_of_its_own_every_heart_is_refused():
    assert unstorable("❤♥", "☃") == ["❤", "♥"]
    assert unstorable("❤\ufe0f") == ["❤", "\ufe0f"]


def test_a_symbol_the_game_uses_is_stored_as_it_is_and_another_is_refused():
    assert exportable("☃ — é", "é☃—") == "☃ — é"
    assert unstorable("☃☂", "☃") == ["☂"]


def test_the_swaps_stay_when_the_game_has_a_heart():
    assert exportable("Café — ❤", "❤") == "Cafe ― ❤"


def test_the_build_check_takes_the_symbols_in_a_body_but_not_in_a_speaker():
    body, speaker = ExportMessage(0, "h", "Yui", "Ah♥"), ExportMessage(1, "h", "Yui❤", "Ah")
    got = with_lookalikes({"a": [body, speaker]}, "❤")
    assert [m.body for m in got["a"]] == ["Ah❤", "Ah"]
    assert unencodable(got, "❤") == [("a", 1)]
    assert unencodable(got) == [("a", 0), ("a", 1)]
