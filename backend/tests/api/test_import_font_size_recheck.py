"""A re-import re-runs QC on translated lines whose font size changed, not only on those whose source did."""

import hashlib
from types import SimpleNamespace

import pytest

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


def _translated_then_resized(db, monkeypatch, *, default_size, engine="bgi"):
    adapter = SimpleNamespace(engine_name=lambda: engine)
    _import(db, adapter, None, None)
    for line in db.query(Line):
        line.translation, line.status = "Hello", "accepted"
    project = db.query(Project).one()
    project.parser_config = {"bgi_default_font_size": default_size} if default_size else {}
    db.flush()
    rechecked = []
    monkeypatch.setattr(projects, "recheck_lines", lambda _db, lines, cause: rechecked.append((lines, cause)))
    _import(db, adapter, 45, None)
    return rechecked


@pytest.mark.parametrize("engine", ["bgi", "tyranoscript"])
def test_only_translated_lines_whose_font_size_changed_are_rechecked_when_the_default_is_set(db, monkeypatch, engine):
    ((lines, cause),) = _translated_then_resized(db, monkeypatch, default_size=36, engine=engine)

    assert [l.source_raw for l in lines] == ["t0"] and cause == "re-import"


def test_a_font_size_change_alone_rechecks_nothing_when_the_default_is_unset(db, monkeypatch):
    ((lines, _cause),) = _translated_then_resized(db, monkeypatch, default_size=None)

    assert lines == []


def test_an_import_completes_when_the_stored_config_holds_a_key_parser_config_does_not_know(db):
    project = db.query(Project).one()
    project.parser_config = {"chars_per_line": 50, "advhd_reader": "cp932-2"}
    db.flush()

    summary = _import(db, SimpleNamespace(engine_name=lambda: "advhd"), 45)

    assert summary is not None
