import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def _calls(text: str):
    for match in re.finditer(r"(?<!def )\brun_qc\(", text):
        depth, end = 1, match.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(text[end], 0)
            end += 1
        yield text[match.start():end]


def test_every_run_qc_call_passes_the_lines_font_size():
    """A caller that forgets font_size judges a sized line against the project box (Auto-fix would loop)."""
    calls = [(path, call) for path in APP.rglob("*.py") for call in _calls(path.read_text(encoding="utf-8"))]
    assert calls  # the scan found the callers
    assert [f"{path.name}: {call}" for path, call in calls if "font_size=" not in call] == []


def test_every_run_qc_call_passes_an_address():
    """A caller that forgets address= rejects a held "you" the save path accepts (Auto-fix would loop)."""
    calls = [(path, call) for path in APP.rglob("*.py") for call in _calls(path.read_text(encoding="utf-8"))]
    assert calls
    assert [f"{path.name}: {call}" for path, call in calls if "address=" not in call] == []
