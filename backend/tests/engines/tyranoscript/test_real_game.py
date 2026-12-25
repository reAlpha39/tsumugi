"""The TyranoScript import against installed games.

Set `TYRANOSCRIPT_REAL_GAME` in `local.env` to one or more game folders, split by `;`; unset, the game tests skip. The
game folder is only read: every write goes into a temporary folder. A failure names a file and ordinal, never the game's
text.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.engines.tyranoscript.adapter import META_FILE, TyranoScriptAdapter

GAMES = [Path(p) for p in os.environ.get("TYRANOSCRIPT_REAL_GAME", "").split(";") if p]

_TAG = re.compile(r"\[r\]\u3000*|\[[^\[\]]*\]")  # a row break takes the indent after it along
_PLACEHOLDER = re.compile(r"\[\[T[0-9]+\]\]")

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
