"""The `siglus-ssu` fake wired into `tool.PREFIX`, with the plan and the call log the tests drive.

`plan(**keys)` writes the plan `tests/fake_siglus_ssu.py` reads (its keys are in that file); `calls()` is the argv of
every call the tool made, the prefix left off; `stages()` is what the stage held at each `-m --apply` and `-c
--dat-repack` call; `run` is a `Run` that starts the fake the way the real tool is started.

`make_source` and `make_scripts` write the two folders a Siglus build reads: the project's `source/` as the import
staged it, and the export's `build/scripts/`.
"""

import csv
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.engines.bgi.extract import subprocess_run
from app.engines.siglus import tool

FAKE = Path(__file__).parents[2] / "fake_siglus_ssu.py"
# The `.inc` global tables' counts in the original archive: a repack without the `.inc` files drops both to 0.
INCOUNTS = {"inc_prop": 356, "inc_cmd": 158}


@pytest.fixture
def siglus_fake(tmp_path, monkeypatch):
    plan_path, log_path = tmp_path / "siglus-plan.json", tmp_path / "siglus-calls.log"
    stages_path = tmp_path / "siglus-stages.log"
    plan_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(tool, "PREFIX", [sys.executable, "-X", "utf8", str(FAKE)])
    monkeypatch.setenv("FAKE_SIGLUS_PLAN", str(plan_path))
    monkeypatch.setenv("FAKE_SIGLUS_LOG", str(log_path))
    monkeypatch.setenv("FAKE_SIGLUS_STAGES", str(stages_path))

    def plan(**keys):
        plan_path.write_text(json.dumps(keys, ensure_ascii=False), encoding="utf-8")

    def calls() -> list[list[str]]:
        if not log_path.is_file():
            return []
        return [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]

    def stages() -> list[dict]:
        if not stages_path.is_file():
            return []
        return [json.loads(line) for line in stages_path.read_text(encoding="utf-8").splitlines()]

    return SimpleNamespace(plan=plan, calls=calls, stages=stages, run=subprocess_run)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows) -> None:
    """A text map as the tool writes it: UTF-8 with a BOM, the header, then `index,kind,original,replacement`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["index", "kind", "original", "replacement"])
        writer.writerows(rows)


@pytest.fixture
def make_source(tmp_path):
    """A `source/` as the import stages it, and the work folder it sits in.

    `scenes` is `{stem: [[index, kind, text], ...]}`. Every scene gets its `.dat` and the untouched `.dat.csv` the
    extraction wrote; `x.inc` is written unless `inc` is False, and `Scene.original.pck` is the counts JSON the fake
    `-a` reads (with the rows it held, so a payload comparison has a baseline).
    """

    def make(scenes: dict, *, inc: bool = True) -> Path:
        work = tmp_path / "w"
        source = work / "source"
        source.mkdir(parents=True, exist_ok=True)
        for stem, rows in scenes.items():
            _write_json(source / f"{stem}.dat", {"rows": rows})
            _write_csv(source / f"{stem}.dat.csv", [(i, k, t, t) for i, k, t in rows])
        if inc:
            (source / "x.inc").write_text("// inc\n", encoding="cp932")
        _write_json(source / "暗号.dat", {"rows": []})
        count = len(scenes)
        _write_json(source / "Scene.original.pck", {"counts": {
            **INCOUNTS, "scn_name": count, "scn_data_index": count, "scn_data_cnt": count}, "scenes": scenes})
        return work

    return make


@pytest.fixture
def make_scripts(tmp_path):
    """The export's folder: one filled `.dat.csv` per scene, and `siglus-export.json`.

    `filled` is `{stem: {index: replacement}}`; a row it does not name keeps its own text, as the export writes it.
    `font` is the message font the export recorded (None: the project set none), `font_scene` the scene it renamed
    font A in (None: none).
    """

    def make(filled: dict[str, dict[int, str]] | None = None, *, warnings=None, profile: int = 2,
             font: str | None = None, font_scene: str | None = None) -> Path:
        work = tmp_path / "w"
        scripts = work / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        for dat in sorted((work / "source").glob("*.dat")):
            rows = json.loads(dat.read_text(encoding="utf-8")).get("rows", [])
            if not rows:  # `暗号.dat` holds no text
                continue
            values = (filled or {}).get(dat.stem, {})
            _write_csv(scripts / f"{dat.stem}.dat.csv", [(i, k, t, values.get(i, t)) for i, k, t in rows])
        _write_json(scripts / "siglus-export.json",
                    {"const_profile": profile, "warnings": list(warnings or []), "font": font,
                     "font_scene": font_scene})
        return scripts

    return make
