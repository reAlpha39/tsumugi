"""The TyranoScript import, build and install against installed games.

Set `TYRANOSCRIPT_REAL_GAME` in `local.env` to one or more game folders, split by `;`; unset, the game tests skip. The
game folder is only read: every write goes into a temporary folder, and Install works on a copy of its archive. A
failure names a file and ordinal, never the game's text.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import shutil
from collections import Counter
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.base import ExportMessage, ExtractedFile, ExtractedMessage, promote_source
from app.engines.kirikiri.ks_parser import ParserConfig, tokenize
from app.engines.kirikiri.tags import mask
from app.engines.tyranoscript.adapter import META_FILE, TyranoScriptAdapter

GAMES = [Path(p) for p in os.environ.get("TYRANOSCRIPT_REAL_GAME", "").split(";") if p]

_TAG = re.compile(r"\[r\]\u3000*|\[[^\[\]]*\]")  # a row break takes the indent after it along
_PLACEHOLDER = re.compile(r"\[\[T[0-9]+\]\]")

_ENGLISH = "*It's* [[one] & two… ♥"  # as the DB stores a translation
_CHOICE = 'Go "now" #1'
_SPEAKER = "Head Knight"
_ARCHIVE = "resources/app.asar"

needs_game = pytest.mark.skipif(not GAMES, reason="TYRANOSCRIPT_REAL_GAME is not set in local.env")


def _listing(folder: Path) -> dict[str, tuple[int, int]]:
    return {str(p.relative_to(folder)): (p.stat().st_size, p.stat().st_mtime_ns) for p in folder.rglob("*")}


@needs_game
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_line_imports_and_masks(tmp_path, game):
    before = _listing(game)
    assert isinstance(detect(load_settings(), game), TyranoScriptAdapter)
    adapter = TyranoScriptAdapter(load_settings())
    result = adapter.import_scripts(game, None, tmp_path, {}, frozenset(), None)
    assert result.unreadable == []
    left_out = sum(len(event["data"].get("left_out", ())) for event in result.events)
    assert left_out == 0
    lost = [
        (file.relative_path, message.ordinal)
        for file in result.files for message in file.messages
        if _PLACEHOLDER.sub("", mask(message.source_raw, ParserConfig()).view) != _TAG.sub("", message.source_raw)
    ]
    assert lost == []
    assert _listing(game) == before

    messages = [message for file in result.files for message in file.messages]
    types = Counter(message.line_type for message in messages)
    sizes = Counter(message.font_size for message in messages if message.font_size is not None)
    record = json.loads((tmp_path / "source.new" / META_FILE).read_text(encoding="utf-8"))
    box = adapter.starting_values(game)
    print(f"\n{game.name}: {len(result.files)} scripts, {types['dialogue']} dialogue, {types['narration']} narration, "
          f"{types['choice']} choices, {sum(sizes.values())} lines with a font size {dict(sorted(sizes.items()))}, "
          f"box {box.get('chars_per_line')} x {box.get('lines_per_box')} at {record['font_size']}")


def _digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _sources(files: list[ExtractedFile]) -> list[tuple[str, int, str]]:
    return [(file.relative_path, message.ordinal, message.source_hash) for file in files for message in file.messages]


def _translated(message: ExtractedMessage) -> ExportMessage:
    """The English, then the message's own tags: a row break and ruby belong to the Japanese."""
    body = _CHOICE
    if message.line_type != "choice":
        body = _ENGLISH + "".join(
            message.source_raw[token.start:token.end]
            for token in tokenize(message.source_raw, ParserConfig())
            if token.kind == "tag" and token.name not in ("r", "ruby")
        )
    return ExportMessage(message.ordinal, message.source_hash, _SPEAKER if message.speaker_raw else None, body)


@needs_game
@pytest.mark.parametrize("game", GAMES, ids=lambda game: game.name)
def test_every_line_builds_and_installs(tmp_path, game):
    before = _listing(game)
    copy, work = tmp_path / "game", tmp_path / "work"
    (copy / _ARCHIVE).parent.mkdir(parents=True)
    shutil.copyfile(game / _ARCHIVE, copy / _ARCHIVE)
    work.mkdir()
    original, size = _digest(copy / _ARCHIVE), (copy / _ARCHIVE).stat().st_size
    adapter = TyranoScriptAdapter(load_settings())
    result = adapter.import_scripts(copy, None, work, {}, frozenset(), None)
    promote_source(work)
    lines = [message for file in result.files for message in file.messages]
    messages = {file.relative_path: [_translated(message) for message in file.messages] for file in result.files}
    names = {message.speaker_raw: _SPEAKER for message in lines if message.speaker_raw}

    scripts = work / "build" / "scripts"
    scripts.parent.mkdir()
    try:
        written = adapter.export_scripts(work, {}, messages, scripts, names=names)
        patch = adapter.build_patch(scripts, scripts.parent, work)
        installed = adapter.install_patch(patch, copy, False, None, None)
    except Exception as error:  # pytest's traceback would print the frames' arguments, which hold whole scripts
        pytest.fail(f"{type(error).__name__}: {error}", pytrace=False)
    assert _digest(copy / _ARCHIVE) != original
    added = (copy / _ARCHIVE).stat().st_size - size

    again = adapter.import_scripts(copy, None, work, {}, frozenset(), None)
    assert again.unreadable == []
    differing = [
        (old or new)[:2]
        for old, new in itertools.zip_longest(_sources(result.files), _sources(again.files)) if old != new
    ]
    assert differing == []

    adapter.uninstall_patch(copy, _ARCHIVE, installed.sha256, False, installed.files)
    assert _digest(copy / _ARCHIVE) == original
    assert _listing(game) == before
    choices = sum(message.line_type == "choice" for message in lines)
    print(f"\n{game.name}: {len(lines) - choices} messages, {choices} choices, {len(written)} scripts changed, "
          f"{added} bytes added")
