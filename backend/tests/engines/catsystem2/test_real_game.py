"""The CatSystem2 reader and build against installed games.

Set `CATSYSTEM2_REAL_GAME` in `local.env` to one or more game folders, split by `;`; unset, the game tests skip. The game
folder is only read: every write goes into a temporary folder.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

from app.core.config import Settings, load_settings
from app.core.tools import run_tool
from app.engines import detect
from app.engines.base import ExportMessage, ExtractedFile, promote_source
from app.engines.catsystem2.adapter import CatSystem2Adapter, _open_archives, _read_import_record, _winners
from app.engines.catsystem2.cst import CstError, Message, _body, read_messages, read_strings, shown_name, write_strings
from app.engines.catsystem2.english import changes_for
from app.engines.catsystem2.kif import Archive, open_archive
from app.engines.catsystem2.markup import to_plain
from app.engines.import_log import EventLog
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from tests.engines.catsystem2.helpers import make_cst, write_game

VNTEXTPATCH = "VNTextPatch/VNTextPatch.exe"
GAMES = [Path(p) for p in os.environ.get("CATSYSTEM2_REAL_GAME", "").split(";") if p]
_NOT_COMPARED = ("\\@", "\\n", "\r", "\n")  # VNTextPatch and our reader treat breaks differently
_ENGLISH = '"Test line, isn\'t it?"'
_CLICK = "\\@"
# What `_ENGLISH` must look like in a built message (its last group is left open for a player's name) and in a choice.
_GROUPED = r'["Test] [line,] [isn\'t] [it?"'
_SPACED = '"Test\u3000line,\u3000isn\'t\u3000it?"'

needs_game = pytest.mark.skipif(not GAMES, reason="CATSYSTEM2_REAL_GAME is not set in local.env")


_WRAP_SETTING = re.compile(r'(MonospaceCharactersPerLine"\s+value=")[^"\r\n]*(\")')


def _nowrap_settings(settings: Settings) -> tuple[Settings, Path]:
    """Settings whose `tool_dir` is a copy of the bundled tools with VNTextPatch's re-wrapping turned off, and the
    folder to delete afterwards: it re-wraps every message it writes, also the ones nobody asked it to change."""
    stage = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(settings.tool_dir, stage / "tools")
        config = stage / "tools" / f"{VNTEXTPATCH}.config"
        text = config.read_text(encoding="utf-8-sig")
        if not _WRAP_SETTING.search(text):  # a tool version that stopped wrapping needs no copy, but must be noticed
            raise RuntimeError(f"{config.name} has no MonospaceCharactersPerLine to turn off")
        config.write_text(_WRAP_SETTING.sub(r"\g<1>1000000\g<2>", text), encoding="utf-8")
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return settings.model_copy(update={"tool_dir": stage / "tools"}), stage


def _bare(text: str) -> str:
    for code in _NOT_COMPARED:
        text = text.replace(code, "")
    return text


def _view_loses_text(source: str) -> bool:
    """Whether the masked view differs from the source by more than its line breaks and `[` escapes."""
    got = re.sub(r"\[\[(T[0-9]+)\]\]", r"[\1]", mask(source, ParserConfig()).view)
    return got != source.replace("\n", "").replace("[[", "[")


def test_the_view_check_notices_lost_text():
    assert _view_loses_text("あ\n;い")
    assert not _view_loses_text("あ\nい[T0]")


def test_the_string_check_notices_a_changed_command():
    data = make_cst([(0x30, "wait 10")])
    changed = make_cst([(0x30, "wait 99")])
    assert _compare_script("a.cst", data, changed, {0: "wait 99"}) == [("a.cst", 0, "other string changed")]


@needs_game
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_script_imports_and_masks(tmp_path, game):
    assert isinstance(detect(load_settings(), game), CatSystem2Adapter)
    result = CatSystem2Adapter(load_settings()).import_scripts(game, None, tmp_path, {}, frozenset(), None)
    assert result.unreadable == []
    problems = []
    for file in result.files:
        for message in read_messages((tmp_path / "source.new" / file.relative_path).read_bytes()):
            tokens = tuple(f"[T{i}]" for i in range(len(to_plain(message.raw)[1])))
            if mask(message.source, ParserConfig()).tags != tokens or _view_loses_text(message.source):
                problems.append((file.relative_path, message.source))
    assert problems == []


@needs_game
@pytest.mark.skipif(sys.platform != "win32", reason="the bundled VNTextPatch runs on Windows")
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_script_reads_the_same_text_as_vntextpatch(tmp_path, game):
    """Every script the import reads, not only those with lines, so a script wrongly taken as empty shows up."""
    archives, _, _ = _open_archives(game, frozenset(), EventLog())
    scripts, output = tmp_path / "scripts", tmp_path / "output"
    scripts.mkdir()
    output.mkdir()
    ours = {}
    for name, archive, entry in _winners(archives).values():
        data = archive.read(entry)
        assert Path(name).name == name, f"unexpected entry name {name}"
        (scripts / name).write_bytes(data)
        ours[name] = _bare("".join(message.raw for message in read_messages(data)))

    settings, stage = _nowrap_settings(load_settings())
    try:
        run_tool(settings, VNTEXTPATCH, ["extractlocal", str(scripts), str(output)])
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    different = []
    for name, text in ours.items():
        sidecar = output / f"{Path(name).stem}.json"
        entries = json.loads(sidecar.read_text(encoding="utf-8-sig")) if sidecar.exists() else []
        if _bare("".join(entry["message"] for entry in entries)) != text:
            different.append(name)
    assert different == []


def _made_up_game(folder: Path) -> Path:
    """Each thing the two checks below walk over: clicks, codes, ruby, every speaker form, narration, lines of only a
    space or a code, a choice, a script with no lines and an update."""
    text, speaker, click, command = 0x20, 0x21, 0x02, 0x30
    main = make_cst([
        (speaker, "りんか"), (text, "雪だ。\\@"), (command, "wait 10"), (text, "[雨/あめ]だ。\\@"), (click, ""),
        (speaker, "$str20"), (text, "俺だ。"), (click, ""),
        (text, "$str20さん\\n\\w0;\\fs小声"), (click, ""),
        (text, "朝だ。"), (click, ""),
        (text, "　"), (text, "風だ。"), (click, ""),
        (text, "　"), (click, ""),
        (text, "\\fn"), (click, ""),
        (command, "fselect"), (command, "1 a01 帰る"),
    ])
    return write_game(
        folder,
        {"a.cst": main, "b.cst": make_cst([(text, "古い。"), (click, "")]), "empty.cst": make_cst([(command, "end")])},
        {"update01.int": {"b.cst": make_cst([(speaker, "涼太＠巫女"), (text, "新しい。"), (click, "")])}},
    )


def _check_write_back(game: Path) -> None:
    archives, _, _ = _open_archives(game, frozenset(), EventLog())
    winners = _winners(archives)
    assert winners, "no script to check"
    problems = []
    for name, archive, entry in winners.values():
        data = archive.read(entry)
        try:
            if _body(write_strings(data, {})) != _body(data):
                problems.append((name, "body differs"))
        except CstError as error:
            problems.append((name, str(error)))
    assert problems == []


def _exports(file: ExtractedFile, messages: list[Message]) -> list[ExportMessage]:
    """Each line in English: the test sentence, then the line's codes in order."""
    exports = []
    for line, message in zip(file.messages, messages, strict=True):
        tokens = "".join(f"[T{i}]" for i in range(len(to_plain(message.raw)[1])))
        exports.append(ExportMessage(line.ordinal, line.source_hash, "Speaker", _ENGLISH + tokens))
    return exports


def _speaker_after(speaker: str) -> str:
    """What a speaker string must read in the patch, with "Shown" as the English of every shown name."""
    identity, separator, shown = speaker.partition("＠")
    if "$str" in speaker or (separator and not shown):
        return speaker
    return f"{identity}＠Shown" if separator else "Speaker"


def _has_codes(text: str, codes: tuple[str, ...]) -> bool:
    """Whether every code is in the text, in order."""
    position = 0
    for code in codes:
        position = text.find(code, position)
        if position < 0:
            return False
        position += len(code)
    return True


def _line_faults(message: Message, before: list[str], after: list[str]) -> list[str]:
    """What is wrong with one built line, judged from the original script and not from the export's own rules."""
    faults = []
    texts = [after[index] for index, _ in message.pieces]
    words = _GROUPED
    if message.kind == "choice":
        index, piece = message.pieces[0]
        target = before[index].removesuffix(piece)  # `number target `
        if not texts[0].startswith(target):
            faults.append("choice target changed")
        texts, words = [texts[0].removeprefix(target)], _SPACED
    english = "".join(texts)
    if words not in english:
        faults.append("no English")
    if not _has_codes(english, to_plain(message.raw)[1]):
        faults.append("code lost")
    # The test sentence and the codes are ASCII, so anything else but a space is the game's own text.
    if any(not (char.isascii() or char.isspace()) for char in english):
        faults.append("Japanese left")
    for index, piece in message.pieces:
        clicks = int(piece.endswith(_CLICK))
        if piece.count(_CLICK) != clicks:
            faults.append("click not only at the end")
        elif after[index].count(_CLICK) != clicks or after[index].endswith(_CLICK) != bool(clicks):
            faults.append("click moved or lost")
    speaker = message.speaker_index
    if speaker is not None and after[speaker] != _speaker_after(before[speaker]):
        faults.append("wrong speaker")
    return faults


def _compare_script(rel: str, data: bytes, built: bytes, changes: dict[int, str]) -> list[tuple]:
    """Every string is what the export meant to write, and every line passes its own checks."""
    before, after = read_strings(data), read_strings(built)
    got = [(s.type, s.text) for s in after]
    expected = [(s.type, changes.get(i, s.text)) for i, s in enumerate(before)]
    if len(got) != len(expected):
        return [(rel, "string count differs")]
    problems: list[tuple] = []
    if got != expected:
        problems.append((rel, next(i for i, (a, b) in enumerate(zip(got, expected)) if a != b), "string differs"))
    texts_before, texts_after = [s.text for s in before], [s.text for s in after]
    messages = read_messages(data)
    # A command, or anything else no message, choice or speaker holds, is the game's own whatever the export meant.
    owned = {index for message in messages for index, _ in message.pieces} | {m.speaker_index for m in messages}
    problems.extend((rel, i, "other string changed")
                    for i, (old, new) in enumerate(zip(texts_before, texts_after)) if i not in owned and new != old)
    for message in messages:  # never the built script: its word groups are not the game's markup
        faults = _line_faults(message, texts_before, texts_after)
        problems.extend((rel, message.pieces[0][0], fault) for fault in faults)
    return problems


def _export_each(
    adapter: CatSystem2Adapter, files: list[ExtractedFile], workdir: Path, scripts: Path
) -> tuple[dict[str, tuple[bytes, dict[int, str]]], list[tuple]]:
    """Export the scripts into `scripts`; each one's original and meant changes, and the ones refused."""
    one = workdir / "one"
    exported, problems = {}, []
    for file in files:
        rel = file.relative_path
        data = (workdir / "source" / rel).read_bytes()
        messages = read_messages(data)
        exports = _exports(file, messages)
        names = {name: "Shown" for message in messages if (name := shown_name(message.speaker))}
        # One script a call, so a refused script does not hide the rest.
        try:
            adapter.export_scripts(workdir, {}, {rel: exports}, one, names=names)
            (one / rel).replace(scripts / rel)
            exported[rel] = data, changes_for(rel, data, exports, names)
        except Exception as error:
            problems.append((rel, f"{type(error).__name__}: {error}"[:80]))
    return exported, problems


def _compare_archive(archive: Archive, exported: dict[str, tuple[bytes, dict[int, str]]]) -> list[tuple]:
    built = {entry.name: entry for entry in archive.entries}
    problems: list[tuple] = []
    for rel, (data, changes) in exported.items():
        if rel in built:
            problems.extend(_compare_script(rel, data, archive.read(built[rel]), changes))
        else:
            problems.append((rel, "not in the patch"))
    return problems


def _check_english_build(game: Path, workdir: Path) -> None:
    """Import, translate every line, build `patch.int`, and check what it holds against the staged originals."""
    adapter = CatSystem2Adapter(load_settings())
    result = adapter.import_scripts(game, None, workdir, {}, frozenset(), None)
    promote_source(workdir)
    scripts = workdir / "scripts"
    scripts.mkdir()
    exported, problems = _export_each(adapter, result.files, workdir, scripts)
    problems += [(name, "unreadable") for name in result.unreadable]
    assert exported, problems  # nothing to build would hide why
    patch = adapter.build_patch(scripts, workdir / "build", workdir)
    problems += _compare_archive(open_archive(patch, _read_import_record(workdir)[1]), exported)
    assert problems == []


def test_the_write_back_check_runs_on_a_made_up_game(tmp_path):
    _check_write_back(_made_up_game(tmp_path / "game"))


def test_the_english_build_check_runs_on_a_made_up_game(tmp_path):
    _check_english_build(_made_up_game(tmp_path / "game"), tmp_path / "work")


@needs_game
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_script_writes_back_unchanged(game):
    _check_write_back(game)


@needs_game
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_line_can_be_built_in_english(tmp_path, game):
    _check_english_build(game, tmp_path)
