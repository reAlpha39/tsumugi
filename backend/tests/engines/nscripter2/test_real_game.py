"""The NScripter2 import against installed games.

Set `NSCRIPTER2_REAL_GAME` in `local.env` to one or more game folders, split by `;`; unset, the game tests skip. The game
folder is only read: every write goes into a temporary folder. A failure names a file and ordinal, never the game's text.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.engines.nscripter2.adapter import META_FILE, NScripter2Adapter

GAMES = [Path(p) for p in os.environ.get("NSCRIPTER2_REAL_GAME", "").split(";") if p]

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
