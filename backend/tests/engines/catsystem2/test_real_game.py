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
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.base import ExportMessage, promote_source
from app.engines.catsystem2.adapter import CatSystem2Adapter, _open_archives, _read_import_record, _winners
from app.engines.catsystem2.cst import CstError, _body, read_messages, read_strings, write_strings
from app.engines.catsystem2.english import changes_for
from app.engines.catsystem2.kif import open_archive
from app.engines.catsystem2.markup import to_plain
from app.engines.import_log import EventLog
from app.engines.kirikiri import scn
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.engines.yuris.adapter import _nowrap_settings
from tests.engines.catsystem2.helpers import make_cst, write_game

GAMES = [Path(p) for p in os.environ.get("CATSYSTEM2_REAL_GAME", "").split(";") if p]
_NOT_COMPARED = ("\\@", "\\n", "\r", "\n")  # VNTextPatch and our reader treat breaks differently
_ENGLISH = '"Test line, isn\'t it?"'
_CLICK = "\\@"

needs_game = pytest.mark.skipif(not GAMES, reason="CATSYSTEM2_REAL_GAME is not set in local.env")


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
        scn.run_tool(settings, scn.VNTEXTPATCH, ["extractlocal", str(scripts), str(output)])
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
    """Each thing the two checks below walk over: clicks, codes, ruby, a speaker, a choice, no lines, an update."""
    text, speaker, click, command = 0x20, 0x21, 0x02, 0x30
    split = make_cst([
        (speaker, "りんか"), (text, "雪だ。\\@"), (command, "wait 10"), (text, "[雨/あめ]だ。\\@"), (click, ""),
        (text, "$str20さん\\n\\w0;\\fs小声"), (click, ""),
        (command, "fselect"), (command, "1 a01 帰る"),
    ])
    return write_game(
        folder,
        {"a.cst": split, "b.cst": make_cst([(text, "古い。"), (click, "")]), "empty.cst": make_cst([(command, "end")])},
        {"update01.int": {"b.cst": make_cst([(speaker, "涼太＠巫女"), (text, "新しい。"), (click, "")])}},
    )


def _check_write_back(game: Path) -> None:
    archives, _, _ = _open_archives(game, frozenset(), EventLog())
    problems = []
    for name, archive, entry in _winners(archives).values():
        data = archive.read(entry)
        try:
            if _body(write_strings(data, {})) != _body(data):
                problems.append((name, "body differs"))
        except CstError as error:
            problems.append((name, str(error)))
    assert problems == []


def _check_english_build(game: Path, workdir: Path) -> None:
    """Import, translate every line, build `patch.int`, and compare what it holds with the staged originals."""
    adapter = CatSystem2Adapter(load_settings())
    result = adapter.import_scripts(game, None, workdir, {}, frozenset(), None)
    promote_source(workdir)
    scripts, one = workdir / "scripts", workdir / "one"
    scripts.mkdir()
    problems: list[tuple] = [(name, "unreadable") for name in result.unreadable]
    expected = {}
    for file in result.files:
        rel = file.relative_path
        data = (workdir / "source" / rel).read_bytes()
        exports = []
        for line, message in zip(file.messages, read_messages(data), strict=True):
            body = _ENGLISH + "".join(f"[T{i}]" for i in range(len(to_plain(message.raw)[1])))
            exports.append(ExportMessage(line.ordinal, line.source_hash, "Speaker", body))
            for index, piece in message.pieces:
                if message.kind == "message" and _CLICK in piece:
                    if not piece.endswith(_CLICK) or piece.count(_CLICK) != 1:
                        problems.append((rel, index, "click not only at the end"))
        # One script a call, so a refused script does not hide the rest.
        try:
            adapter.export_scripts(workdir, {}, {rel: exports}, one, names={})
            (one / rel).replace(scripts / rel)
            changes = changes_for(rel, data, exports, {})
        except Exception as error:
            problems.append((rel, f"{type(error).__name__}: {error}"[:80]))
            continue
        expected[rel] = [(s.type, changes.get(i, s.text)) for i, s in enumerate(read_strings(data))]
    assert expected, problems  # nothing to build would hide why

    patch = adapter.build_patch(scripts, workdir / "build", workdir)
    archive = open_archive(patch, _read_import_record(workdir)[1])
    built = {entry.name: entry for entry in archive.entries}
    for rel, strings in expected.items():
        if rel not in built:
            problems.append((rel, "not in the patch"))
            continue
        got = [(s.type, s.text) for s in read_strings(archive.read(built[rel]))]
        if got != strings:
            differs = next((i for i, (a, b) in enumerate(zip(got, strings)) if a != b), min(len(got), len(strings)))
            problems.append((rel, differs, "string differs"))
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
