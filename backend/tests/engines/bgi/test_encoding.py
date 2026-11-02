"""Shift-JIS validation: BGI scripts are cp932, and VNTextPatch corrupts what it cannot store without saying so.

Measured on the real tool: an unencodable character is written as `?`, and an emoji produced a script `extractlocal`
could not read at all, both while exiting 0. A build must therefore refuse before it writes anything.
"""

import pytest

from app.engines.base import ExportMessage
from app.engines.bgi.adapter import wrap_bgi
from app.engines.bgi.encoding import UnencodableText, unencodable
from tests.engines.bgi.test_export import bgi_vntextpatch, bgi_workdir, entries, export, hash_of


@pytest.mark.parametrize("text", ["Wait – now.", "Café", "Hi 👋"], ids=["en_dash", "accent", "emoji"])
def test_a_character_shift_jis_cannot_store_is_rejected(text):
    assert unencodable({"scene_a.bgi": [ExportMessage(1, "h", None, text)]}) == [("scene_a.bgi", 1)]


def test_an_en_dash_fails_the_export(tmp_path, bgi_workdir, bgi_vntextpatch):
    msg = ExportMessage(1, hash_of(1), None, "Wait – now.")
    with pytest.raises(UnencodableText) as e:
        export(bgi_workdir, tmp_path / "patch", {"scene_a.bgi": [msg]})
    assert "scene_a.bgi:1" in str(e.value)


def test_a_speaker_shift_jis_cannot_store_is_rejected():
    # the name is script text too: `insertlocal` writes it into the entry's `name`
    assert unencodable({"scene_a.bgi": [ExportMessage(1, "h", "Nasuka 👋", "Huh?")]}) == [("scene_a.bgi", 1)]


def test_an_ellipsis_and_curly_quotes_are_accepted(tmp_path, bgi_workdir, bgi_vntextpatch):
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


def test_the_error_names_every_offending_line(tmp_path, bgi_workdir, bgi_vntextpatch):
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


def test_nothing_is_written_when_validation_fails(tmp_path, bgi_workdir, bgi_vntextpatch):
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
