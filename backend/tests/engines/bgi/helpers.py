"""Shared by the BGI extraction tests: the fixture scripts, and a game folder the fake GARbro can list."""

import json
from pathlib import Path

from app.engines.bgi.adapter import BGI_MAGIC

FIXTURES = Path(__file__).parents[2] / "fixtures/bgi"
FAKE_GARBRO = Path(__file__).parents[2] / "fake_garbro.py"
FAKE_VNTEXTPATCH = Path(__file__).parents[2] / "fake_bgi_vntextpatch.py"

SCENE_A = (FIXTURES / "scene_a.bgi").read_bytes()
SCENE_B = (FIXTURES / "scene_b.bgi").read_bytes()
SCRIPT_MAGIC = b"BurikoCompiledScript"
EMPTY_SCRIPT = SCRIPT_MAGIC + b"EMPTY"  # the fake reads this and finds no strings
BROKEN_SCRIPT = SCRIPT_MAGIC + b"CRASH"  # the fake reports the disassembler crash the real tool reports
# `read_one` renames its copy to `script.bgi`, so a call is identified by what it was given.
BYTES = {SCENE_A: "scene_a", SCENE_B: "scene_b", EMPTY_SCRIPT: "empty", BROKEN_SCRIPT: "broken"}


def bgi_game(tmp_path: Path, tools, archives: dict[str, dict[str, bytes | dict]]) -> Path:
    """A game folder holding one BURIKO ARC20 archive per name, and the entries the fake GARbro reports for it."""
    game = tmp_path / "game"
    game.mkdir(exist_ok=True)
    (game / "game.exe").write_bytes(b"MZ")  # an .exe beside an archive is what makes the folder detect as BGI
    plan = {}
    for name, entries in archives.items():
        (game / name).write_bytes(BGI_MAGIC + b"\x00" * 8)
        plan[name] = {"entries": {e: d if isinstance(d, dict) else list(d) for e, d in entries.items()}}
    tools.plan.write_text(json.dumps(plan))
    return game
