"""Prepares the e2e world in <dir> before the backend starts: a fixture game, settings with the fake runner, a workspace."""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from tests.fixtures import SAMPLE_KS, ks_bytes  # noqa: E402
from tests.helpers.xp3 import write_xp3  # noqa: E402


def seed(root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    game = root / "game"
    game.mkdir(parents=True)
    (game / "game.exe").write_bytes(b"MZ")
    write_xp3(game / "data.xp3", {"scenario/first.ks": ks_bytes(SAMPLE_KS, "cp932")})
    config = root / "config"
    config.mkdir()
    settings = {
        "access_token": "e2e-token",
        "runners": [{"name": "fake", "base_url": "http://127.0.0.1:8799/v1", "model": "fake"}],
    }
    (config / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    (root / "workspace").mkdir()


if __name__ == "__main__":
    seed(Path(sys.argv[1]))
