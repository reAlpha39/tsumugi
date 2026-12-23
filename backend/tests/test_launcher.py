"""packaging/launcher.py: what Tsumugi.exe runs."""
import runpy
from pathlib import Path

import pytest

run = runpy.run_path(str(Path(__file__).resolve().parents[2] / "packaging" / "launcher.py"))["run"]


def _raise(error):
    def main():
        raise error
    return main


@pytest.mark.parametrize("main, code, shown", [
    (lambda: None, 0, ""),
    (_raise(KeyboardInterrupt()), 0, ""),
    (_raise(SystemExit(0)), 0, ""),
    (_raise(SystemExit(3)), 3, ""),
    (_raise(SystemExit("Port 8765 is used")), 1, "Port 8765 is used"),
    (_raise(ModuleNotFoundError("no backend")), 1, "no backend"),
])
def test_run_gives_the_exit_code_and_shows_the_reason(capsys, main, code, shown):
    assert run(main) == code
    err = capsys.readouterr().err
    assert (shown in err) if shown else not err
