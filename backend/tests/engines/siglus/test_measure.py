"""The measurement command: which story scenes of a dump folder the import can read, by the import's own read path."""

import subprocess
import sys
from pathlib import Path

import pytest

from app.db.models import Line
from app.engines.base import ExtractedFile, ExtractedMessage, ImportResult
from app.engines.siglus.adapter import _hash
from app.engines.siglus.measure import MeasureResult, main, measure
from app.importer import ImportSummary, apply_import

from .test_import import GOOD, SANA, SANA_ROWS, import_folder, scenes

UNMATCHED = '@T("【サナ】「ない」")R\n'  # a message the text map has no row for
UNCLAIMED = SANA_ROWS + [(3, 1, "「これは読めない」", "")]


def test_measure_counts_story_scenes_and_names_the_cause(tmp_path):
    folder = scenes(tmp_path, {"001_ok": GOOD, "002_bad": (UNMATCHED, SANA_ROWS), "999_x": (UNMATCHED, SANA_ROWS)})
    result = measure(folder)
    assert result.readable == ["001_ok.ss"]
    assert list(result.unreadable) == ["002_bad.ss"]  # 999_x is not a story scene
    assert "message 0 has no row in the text map" in result.unreadable["002_bad.ss"]


def test_a_scene_that_is_not_a_story_scene_is_left_out(tmp_path):
    folder = scenes(tmp_path, {"001_ok": GOOD, "_00_menu": (UNMATCHED, SANA_ROWS), "12_short": GOOD})
    assert measure(folder) == MeasureResult(["001_ok.ss"], {})


def test_measure_agrees_with_the_import(tmp_path):
    folder = scenes(tmp_path, {"001_ok": GOOD, "002_bad": (SANA + "\n", UNCLAIMED), "003_ok": GOOD})
    res = import_folder(folder, tmp_path)
    result = measure(folder)
    assert result.readable == [f.relative_path for f in res.files]
    assert list(result.unreadable) == res.unreadable == ["002_bad.ss"]
    assert result.unreadable["002_bad.ss"].startswith("rows no message claims")


def test_a_scene_in_a_subfolder_and_a_text_map_in_another_case(tmp_path):
    folder = scenes(tmp_path, {"sub/001_ok": GOOD})
    (folder / "sub/001_ok.dat.csv").rename(folder / "sub/001_OK.dat.csv")
    assert measure(folder).readable == ["sub/001_ok.ss"]


def test_a_999_or_9999_script_is_not_a_story_scene(tmp_path):
    folder = scenes(tmp_path, {"001_ok": GOOD, "9999_マクロ": GOOD, "999_x": GOOD})
    assert measure(folder).readable == ["001_ok.ss"]


def test_all_counts_every_scene_whatever_its_name(tmp_path):
    folder = scenes(tmp_path, {"001_ok": GOOD, "a01x": GOOD, "_000_x": (UNMATCHED, SANA_ROWS), "9999_x": GOOD})
    result = measure(folder, all_scenes=True)
    assert sorted(result.readable) == ["001_ok.ss", "9999_x.ss", "a01x.ss"] and list(result.unreadable) == ["_000_x.ss"]


def test_main_prints_causes_summary_and_kinds_and_exits_zero(tmp_path, capsys):
    folder = scenes(tmp_path, {"001_ok": GOOD, "002_a": (UNMATCHED, SANA_ROWS), "003_b": (SANA + "\n", UNCLAIMED)})
    assert main([str(folder)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("002_a.ss: ") and lines[1].startswith("003_b.ss: rows no message claims")
    assert lines[2:] == ["1/3 story scenes readable", "UnmatchedMessage: 1", "unclaimed: 1"]


@pytest.mark.parametrize("make", [lambda p: p / "nope", lambda p: p])
def test_a_missing_or_empty_folder_says_so_and_exits_zero(tmp_path, capsys, make):
    assert main([str(make(tmp_path))]) == 0
    assert "no story scenes" in capsys.readouterr().out


def test_the_all_flag_reaches_the_command_line(tmp_path):
    folder = scenes(tmp_path, {"a01x": GOOD, "_000_x": (UNMATCHED, SANA_ROWS)})
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "app.engines.siglus.measure", "--all", str(folder)],
                          cwd=Path(__file__).parents[3], capture_output=True, encoding="utf-8")
    assert done.returncode == 0 and "1/2 story scenes readable" in done.stdout


def test_the_module_runs_from_the_command_line_and_writes_nothing(tmp_path):
    folder = scenes(tmp_path, {"001_ok": GOOD, "002_bad": (UNMATCHED, SANA_ROWS)})
    before = sorted(p.relative_to(folder) for p in folder.rglob("*"))
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "app.engines.siglus.measure", str(folder)],
                          cwd=Path(__file__).parents[3], capture_output=True, encoding="utf-8")
    assert done.returncode == 0 and "1/2 story scenes readable" in done.stdout
    assert sorted(p.relative_to(folder) for p in folder.rglob("*")) == before


def old_message(ordinal, speaker, text):
    return ExtractedMessage(ordinal, "dialogue" if speaker else "narration", speaker, text, _hash(speaker, text))


def test_a_project_imported_before_the_new_rules_keeps_every_translation(tmp_path, db):
    """The old rules read the two dialogue lines and not the choice block between them; the new ones add it, so the
    second line moves from ordinal 1 to 2. Rule 2 of the importer must carry its translation over."""
    old = ExtractedFile("001_a.ss", "old", [old_message(0, "麦", "「あ」"), old_message(1, "麦", "「う」")])
    apply_import(db, ImportResult([old], False))
    for line in db.query(Line):
        line.translation, line.status = f"T{line.source_raw}", "approved"
    db.flush()

    ss = "【麦】「あ」R\r\n@選択肢 = selbtn(\r\nはい,\r\nいいえ\r\n)@選択肢終了\r\n【麦】「う」R\r\n"
    rows = [(0, 2, "麦", ""), (1, 1, "「あ」", ""), (2, 3, "はい", ""), (3, 3, "いいえ", ""), (4, 2, "麦", ""),
            (5, 1, "「う」", "")]
    folder = scenes(tmp_path, {"001_a": (ss, rows)})
    summary = apply_import(db, import_folder(folder, tmp_path))
    assert summary == ImportSummary(kept=1, moved=1, new=2, orphaned=0)
    live = {l.source_raw: l for l in db.query(Line).filter(Line.status != "orphaned")}
    assert live["「う」"].ordinal == 3 and live["「う」"].translation == "T「う」"
    assert live["「あ」"].translation == "T「あ」"
    assert all(l.translation for l in db.query(Line) if l.line_type == "dialogue")
