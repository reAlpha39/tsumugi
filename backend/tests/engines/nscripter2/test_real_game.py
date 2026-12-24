"""The NScripter2 import, build and install against installed games.

Set `NSCRIPTER2_REAL_GAME` in `local.env` to one or more game folders, split by `;`; unset, the game tests skip. The game
folder is only read: every write goes into a temporary folder, and Install works on a copy. A failure names a file and
ordinal, never the game's text.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.base import ExportMessage, ExtractedFile, ExtractedMessage, promote_source
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.engines.nscripter2 import english
from app.engines.nscripter2.adapter import META_FILE, NScripter2Adapter
from app.patching import validate_encoding

GAMES = [Path(p) for p in os.environ.get("NSCRIPTER2_REAL_GAME", "").split(";") if p]

_ENGLISH = "It's [[one] & two… ♥ wait_"  # as the DB stores a translation
_ANSWER = 'Go "now"; yes'
_SPEAKER = "Head Nurse"

needs_game = pytest.mark.skipif(not GAMES, reason="NSCRIPTER2_REAL_GAME is not set in local.env")


def _listing(folder: Path) -> dict[str, tuple[int, int]]:
    return {str(p.relative_to(folder)): (p.stat().st_size, p.stat().st_mtime_ns) for p in folder.rglob("*")}


@needs_game
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_line_imports_and_masks(tmp_path, game):
    before = _listing(game)
    assert isinstance(detect(load_settings(), game), NScripter2Adapter)
    result = NScripter2Adapter(load_settings()).import_scripts(game, None, tmp_path, {}, frozenset(), None)
    assert result.unreadable == []
    left_out = sum(len(event["data"].get("left_out", ())) for event in result.events)
    assert left_out == 0
    lost = [
        (file.relative_path, message.ordinal)
        for file in result.files for message in file.messages
        if mask(message.source_raw, ParserConfig()).view != message.source_raw.replace("[[", "[")
    ]
    assert lost == []
    assert _listing(game) == before
    messages = [message for file in result.files for message in file.messages]
    choices = sum(message.line_type == "choice" for message in messages)
    box = json.loads((tmp_path / "source.new" / META_FILE).read_text(encoding="utf-8"))["box"]
    print(f"\n{game.name}: {len(result.files)} scenes, {len(messages) - choices} messages, {choices} choices, box {box}")


def _hashes(folder: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}


def _sources(files: list[ExtractedFile]) -> list[tuple[str, int, str]]:
    return [(file.relative_path, message.ordinal, message.source_hash) for file in files for message in file.messages]


def _translated(message: ExtractedMessage, width: int) -> ExportMessage:
    if not message.source_raw.strip(" \u3000"):
        body = ""
    elif message.line_type == "choice":
        body = english.answer(_ANSWER)
    else:
        body = english.message(_ENGLISH, width)
    return ExportMessage(message.ordinal, message.source_hash, _SPEAKER if message.speaker_raw else None, body)


@needs_game
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_line_builds_and_installs(tmp_path, game):
    original = _listing(game)
    copy, work = tmp_path / "game", tmp_path / "work"
    copy.mkdir()
    work.mkdir()
    for path in game.iterdir():
        if path.is_file() and path.suffix.lower() in (".ns2", ".lua", ".txt"):
            shutil.copyfile(path, copy / path.name)
    before = _hashes(copy)
    adapter = NScripter2Adapter(load_settings())
    result = adapter.import_scripts(copy, None, work, {}, frozenset(), None)
    promote_source(work)
    box = adapter.starting_values(copy)
    messages = {
        file.relative_path: [_translated(message, box["chars_per_line"]) for message in file.messages]
        for file in result.files
    }
    validate_encoding(messages)

    scripts = work / "build" / "scripts"
    scripts.parent.mkdir()
    written = adapter.export_scripts(work, {}, messages, scripts)
    patch = adapter.build_patch(scripts, scripts.parent, work)
    installed = adapter.install_patch(patch, copy, False, None, None).files
    assert _hashes(copy) != before
    assert any(path.suffix == ".txt" for path in scripts.iterdir())  # not `system.lua` alone

    again = adapter.import_scripts(copy, None, work, {}, frozenset(), None, installed_files=installed)
    assert again.unreadable == []
    assert _sources(again.files) == _sources(result.files)

    adapter.uninstall_patch(copy, None, None, False, installed)
    assert _hashes(copy) == before
    assert _listing(game) == original
    lines = [message for file in result.files for message in file.messages]
    exported = [message for file in messages.values() for message in file]
    choices = sum(message.line_type == "choice" for message in lines)
    print(f"\n{game.name}: {len(result.files)} scenes, {len(lines) - choices} messages, {choices} choices, "
          f"{sum(bool(message.speaker_raw) for message in lines)} with a speaker, "
          f"{sum(not message.body for message in exported)} blank, {len(written)} files written, box {box}")
