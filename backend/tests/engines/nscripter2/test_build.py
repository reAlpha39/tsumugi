"""Build: each translation written back into its own script, read back, beside the edited `system.lua`."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.nscripter2 import build, system_lua
from app.engines.nscripter2.adapter import META_FILE, NScripter2Adapter
from tests.engines.nscripter2.helpers import SYSTEM, script
from tests.engines.nscripter2.test_adapter import make_game

# exports by (scene, ordinal): body, speaker
ENGLISH = {("02_s00", 0): ("Morning.", None), ("02_s00", 1): ('"Good\\nmorning."', "Nurse/A"),
           ("02_s01", 0): ("Go", None), ("02_s01", 1): ("Stop", None), ("02_s01", 3): ("…Night.", None)}
TOO_BIG = ("does not fit the game's text box of 59 characters by 5 rows. "
           "Set that size in Settings > Text box, or shorten the line.")
LONG_NAME = ("1 line has a speaker name wider than the 55 characters the game's backlog holds. "
             "Shorten the name on Reference > Characters.")
NO_BOX = "the game's 00.txt does not say how big its text box is, so Build cannot tell whether a line is safe"
NO_RECORD = "the import record is missing; import the game again"


@dataclass(frozen=True)
class Project:
    adapter: NScripter2Adapter
    workdir: Path
    hashes: dict[tuple[str, int], str]

    def messages(self, exports):
        out: dict[str, list[ExportMessage]] = {}
        for (scene, ordinal), (body, speaker) in exports.items():
            source_hash = self.hashes.get((scene, ordinal), "0")
            out.setdefault(scene, []).append(ExportMessage(ordinal, source_hash, speaker, body))
        return out

    def export(self, messages):
        scripts = self.workdir / "build" / "scripts"
        self.adapter.export_scripts(self.workdir, {}, messages, scripts)
        return self.adapter.build_patch(scripts, self.workdir / "build", self.workdir)

    def build(self, exports):
        return self.export(self.messages(exports))

    def refused(self, error, exports):
        with pytest.raises(error) as failure:
            self.build(exports)
        assert not (self.workdir / "build" / "scripts").exists()
        return str(failure.value)


def import_game(tmp_path, change=None) -> Project:
    adapter = NScripter2Adapter(load_settings())
    workdir = tmp_path / "w"
    result = adapter.import_scripts(make_game(tmp_path / "g", change), None, workdir, {}, frozenset(), None)
    promote_source(workdir)
    hashes = {(f.relative_path, m.ordinal): m.source_hash for f in result.files for m in f.messages}
    return Project(adapter, workdir, hashes)


@pytest.fixture
def project(tmp_path) -> Project:
    return import_game(tmp_path)


def files(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def rows(count, width=59):
    return "\\n".join(["a" * width] * count)


def test_each_line_is_written_where_it_was(project):
    patch = project.build(ENGLISH)
    assert patch == project.workdir / "build" / "scripts"
    assert files(patch) == {"system.lua": system_lua.patch(SYSTEM), "02.txt": script(
        "@s00", "　Morning.", '[Nurse／A/10000]"Good\\nmorning."', "@s01", 'select "Go",@a,"Stop",@b', "あ\\nい",
        "…Night.")}
    assert (patch.parent / META_FILE).read_bytes() == (project.workdir / "source" / META_FILE).read_bytes()


def test_one_answer_of_a_select_can_be_translated_alone(project):
    patch = project.build({("02_s01", 1): ("Stop", None)})
    assert 'select "行く",@a,"Stop",@b'.encode("cp932") in files(patch)["02.txt"]


def test_an_empty_body_leaves_the_line_japanese(project):
    patch = project.build({("02_s00", 0): ("Morning.", None), ("02_s00", 1): ("", "Nurse")})
    assert "[鮎/10000]「おはよう」".encode("cp932") in files(patch)["02.txt"]


def test_no_speaker_keeps_the_japanese_one(project):
    patch = project.build({("02_s00", 1): ("Hi.", None)})
    assert "[鮎/10000]Hi.".encode("cp932") in files(patch)["02.txt"]


def test_a_script_with_no_translated_line_is_left_out(tmp_path):
    project = import_game(tmp_path, {"03.txt": script("　雨だ。")})
    assert sorted(files(project.build(ENGLISH))) == ["02.txt", "system.lua"]


def test_a_rebuild_drops_the_scripts_of_the_build_before(tmp_path):
    project = import_game(tmp_path, {"03.txt": script("　雨だ。")})
    project.build({**ENGLISH, ("03_top", 0): ("Rain.", None)})
    assert sorted(files(project.build(ENGLISH))) == ["02.txt", "system.lua"]


@pytest.mark.parametrize("exports", [{}, {("02_s00", 0): ("", None)}], ids=["no-export", "empty-body"])
def test_nothing_to_export(project, exports):
    assert project.refused(ValueError, exports) == "nothing to export"


@pytest.mark.parametrize("damage", ["hash", "scene", "ordinal"])
def test_a_stale_export_names_the_scene(project, damage):
    messages = project.messages({("02_s00", 0): ("Morning.", None)})
    message = messages["02_s00"][0]
    if damage == "hash":
        messages["02_s00"] = [replace(message, source_hash="0")]
    elif damage == "ordinal":
        messages["02_s00"] = [replace(message, ordinal=2)]
    else:
        messages = {"02_nowhere": [message]}
    with pytest.raises(StaleExport) as failure:
        project.export(messages)
    assert failure.value.relative_path == ("02_nowhere" if damage == "scene" else "02_s00")
    assert not (project.workdir / "build" / "scripts").exists()


@pytest.mark.parametrize("body", [rows(6), rows(1, 60)], ids=["six-rows", "60-cells"])
def test_a_line_that_does_not_fit_is_refused(project, body):
    assert project.refused(ValueError, {("02_s00", 0): (body, None)}) == f"1 line {TOO_BIG}\n02_s00:0"


def test_two_lines_that_do_not_fit(project):
    exports = {("02_s00", 0): (rows(6), None), ("02_s00", 1): (rows(1, 60), None)}
    assert project.refused(ValueError, exports) == (
        "2 lines do not fit the game's text box of 59 characters by 5 rows. "
        "Set that size in Settings > Text box, or shorten the lines."
        "\n02_s00:0\n02_s00:1")


@pytest.mark.parametrize("exports", [
    {("02_s00", 1): (rows(5), None)},
    {("02_s00", 0): (rows(5), None)},  # the full-width space in front of narration does not count
    {("02_s01", 0): ("a" * 80, None)},
], ids=["five-rows", "five-rows-of-narration", "long-answer"])
def test_what_fits_builds(project, exports):
    assert "02.txt" in files(project.build(exports))


def test_only_twenty_lines_are_named(tmp_path):
    project = import_game(tmp_path, {"02.txt": script(*["　朝だ。"] * 21)})
    message = project.refused(ValueError, {("02_top", i): (rows(6), None) for i in range(21)})
    assert message.split("\n")[1:] == [f"02_top:{i}" for i in range(20)] + ["and 1 more"]


def test_a_speaker_name_wider_than_the_backlog_is_refused(project):
    assert project.refused(ValueError, {("02_s00", 1): ("Hi.", "a" * 56)}) == f"{LONG_NAME}\n02_s00:1"
    assert "02.txt" in files(project.build({("02_s00", 1): ("Hi.", "a" * 55)}))


def test_a_game_that_does_not_say_its_box_is_refused(tmp_path):
    project = import_game(tmp_path, {"00.txt": script("wait 1")})
    assert project.refused(ValueError, ENGLISH) == NO_BOX


def test_an_unknown_system_lua_is_refused(tmp_path):
    project = import_game(tmp_path, {"system.lua": b"local x=1\r\n"})
    assert project.refused(RuntimeError, ENGLISH) == system_lua.UNKNOWN


@pytest.mark.parametrize("content", [None, b"broken", b"[]", b"{}", b'{"box": [30]}'])
def test_a_missing_or_damaged_record_is_refused(project, content):
    record = project.workdir / "source" / META_FILE
    record.unlink() if content is None else record.write_bytes(content)
    assert project.refused(RuntimeError, ENGLISH) == NO_RECORD


def drop_a_line(data, texts):
    return build_write(data, texts).replace("あ\\nい\r\n".encode("cp932"), b"")


def change_an_untouched_line(data, texts):
    return build_write(data, texts).replace("あ\\nい".encode("cp932"), "あ\\nう".encode("cp932"))


def lose_a_voice_name(data, texts):
    return build_write(data, texts).replace(b"/10000]", b"]")


build_write = build.write_texts


@pytest.mark.parametrize("write", [drop_a_line, change_an_untouched_line, lose_a_voice_name])
def test_a_script_that_does_not_read_back_is_refused(project, monkeypatch, write):
    monkeypatch.setattr(build, "write_texts", write)
    assert project.refused(RuntimeError, ENGLISH) == "02.txt: the written script does not read back"


@pytest.mark.parametrize("exports", [
    {("02_s00", 0): ("Good\nmorning.", None)},
    {("02_s01", 0): ('Say "go"', None)},
], ids=["real-newline", "quote-in-an-answer"])
def test_what_the_writer_cannot_hold_does_not_read_back(project, exports):
    assert project.refused(RuntimeError, exports) == "02.txt: the written script does not read back"
