"""The CatSystem2 reader against installed games.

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
from app.engines.catsystem2.adapter import CatSystem2Adapter, _open_archives, _winners
from app.engines.catsystem2.cst import read_messages
from app.engines.catsystem2.markup import to_plain
from app.engines.import_log import EventLog
from app.engines.kirikiri import scn
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.tags import mask
from app.engines.yuris.adapter import _nowrap_settings

GAMES = [Path(p) for p in os.environ.get("CATSYSTEM2_REAL_GAME", "").split(";") if p]
_NOT_COMPARED = ("\\@", "\\n", "\r", "\n")  # VNTextPatch and our reader treat breaks differently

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
