"""A re-import re-runs QC on translated lines whose font size changed, not only on those whose source did."""

import hashlib
from types import SimpleNamespace

import app.api.projects as projects
from app.db.models import Line, Project, ScriptFile
from app.engines.base import ExtractedFile, ExtractedMessage, ImportResult


def _import(db, adapter, *sizes):
    messages = [
        ExtractedMessage(i, "narration", None, f"t{i}", hashlib.sha1(f"t{i}".encode()).hexdigest(), size)
        for i, size in enumerate(sizes)
    ]
    result = ImportResult([ExtractedFile("a.bgi", "sha", messages)], False)
    return projects._apply(db, db.query(Project).one(), result, adapter)


def test_only_translated_lines_whose_font_size_changed_are_rechecked(db, monkeypatch):
    adapter = SimpleNamespace(engine_name=lambda: "bgi")
    _import(db, adapter, None, None)
    for line in db.query(Line):
        line.translation, line.status = "Hello", "accepted"
    db.flush()
    rechecked = []
    monkeypatch.setattr(projects, "recheck_lines", lambda _db, lines, cause: rechecked.append((lines, cause)))

    _import(db, adapter, 45, None)

    ((lines, cause),) = rechecked
    assert [l.source_raw for l in lines] == ["t0"] and cause == "re-import"
