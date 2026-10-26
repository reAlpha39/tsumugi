import pytest

from app.db.models import Line, ScriptFile, SpotCheckItem, SpotCheckSample
from app.spot_check import (
    EmptyPool,
    current_sample,
    draw_sample,
    line_state,
    live_items,
    pool_size,
    tally,
)
from tests.helpers.spot import accept_all


def test_draw_takes_sample_size_of_accepted(db, imported_lines, monkeypatch):
    accept_all(db)
    monkeypatch.setattr("app.spot_check.SAMPLE_SIZE", 3)
    sample = draw_sample(db)
    items = db.query(SpotCheckItem).filter_by(sample_id=sample.id).all()
    assert len(items) == 3
    line_ids = [item.line_id for item in items]
    assert len(set(line_ids)) == 3
    for item in items:
        line = db.get(Line, item.line_id)
        assert line.status == "accepted"


def test_draw_takes_every_line_when_pool_is_smaller(db, imported_lines):
    accept_all(db)
    assert pool_size(db) == 7
    sample = draw_sample(db)
    items = db.query(SpotCheckItem).filter_by(sample_id=sample.id).all()
    assert len(items) == 7


def test_draw_ignores_lines_that_are_not_accepted(db, imported_lines):
    lines = accept_all(db)
    lines[0].status = "approved"
    lines[1].status = "drafted"
    db.commit()
    assert pool_size(db) == 5
    sample = draw_sample(db)
    items = db.query(SpotCheckItem).filter_by(sample_id=sample.id).all()
    assert len(items) == 5
    drawn_ids = {it.line_id for it in items}
    assert lines[0].id not in drawn_ids
    assert lines[1].id not in drawn_ids


def test_draw_with_empty_pool_raises(db, imported_lines):
    assert pool_size(db) == 0
    with pytest.raises(EmptyPool):
        draw_sample(db)
    assert db.query(SpotCheckSample).count() == 0


def test_new_sample_replaces_current(db, imported_lines):
    accept_all(db)
    s1 = draw_sample(db)
    db.commit()
    assert current_sample(db).id == s1.id
    s2 = draw_sample(db)
    db.commit()
    assert current_sample(db).id == s2.id
    assert s2.id > s1.id


def test_sample_survives_reopen(db, imported_lines, project_ctx):
    accept_all(db)
    sample = draw_sample(db)
    db.commit()
    with project_ctx.Session() as s2:
        curr = current_sample(s2)
        assert curr is not None
        assert curr.id == sample.id
        items = s2.query(SpotCheckItem).filter_by(sample_id=curr.id).all()
        assert len(items) == 7


@pytest.mark.parametrize(
    ("status", "flags", "expected"),
    [
        ("accepted", [], "to_check"),
        ("approved", [], "good"),
        ("drafted", [{"stage": "spot-check", "note": "bad"}], "back"),
        ("drafted", [{"stage": "review", "note": "check"}], None),
        ("drafted", [], None),
        ("orphaned", [], None),
    ],
)
def test_line_state(status, flags, expected):
    line = Line(status=status, flags=flags, line_type="dialogue", source_raw="x", source_hash="h")
    assert line_state(line) == expected


def test_live_items_drop_lines_that_changed(db, imported_lines):
    accept_all(db)
    sample = draw_sample(db)
    db.commit()
    lines = db.query(Line).order_by(Line.ordinal).all()
    lines[0].status = "reviewed"
    lines[1].status = "orphaned"
    db.commit()
    live = live_items(db, sample)
    assert len(live) == 5
    assert tally(live) == {"to_check": 5, "good": 0, "back": 0}


def test_current_sample_empty(db, imported_lines):
    assert current_sample(db) is None


def test_live_items_are_in_ordinal_order(db, imported_lines):
    accept_all(db)
    sample = draw_sample(db)
    db.commit()
    live = live_items(db, sample)
    ordinals = [line.ordinal for _, line in live]
    assert ordinals == sorted(ordinals)
    assert len(ordinals) == 7


def test_live_items_with_verdicts_and_multiple_files(db):
    s1 = ScriptFile(relative_path="b.ks", source_sha256="s1")
    s2 = ScriptFile(relative_path="a.ks", source_sha256="s2")
    db.add_all([s1, s2])
    db.flush()

    l1 = Line(file_id=s1.id, ordinal=1, line_type="dialogue", source_raw="1", source_hash="h1", status="accepted")
    l2 = Line(file_id=s1.id, ordinal=2, line_type="dialogue", source_raw="2", source_hash="h2", status="approved")
    l3 = Line(file_id=s2.id, ordinal=1, line_type="dialogue", source_raw="3", source_hash="h3", status="drafted", flags=[{"stage": "spot-check", "note": "bad"}])
    l4 = Line(file_id=s2.id, ordinal=2, line_type="dialogue", source_raw="4", source_hash="h4", status="drafted") # changed outside
    db.add_all([l1, l2, l3, l4])
    db.flush()

    sample = SpotCheckSample()
    db.add(sample)
    db.flush()

    # item for l1: verdict is None (matches accepted)
    # item for l2: verdict is "good" (matches approved)
    # item for l3: verdict is "back" (matches drafted with spot-check flag)
    # item for l4: verdict is "good" (does NOT match drafted without flag)
    i1 = SpotCheckItem(sample_id=sample.id, line_id=l1.id, verdict=None)
    i2 = SpotCheckItem(sample_id=sample.id, line_id=l2.id, verdict="good")
    i3 = SpotCheckItem(sample_id=sample.id, line_id=l3.id, verdict="back")
    i4 = SpotCheckItem(sample_id=sample.id, line_id=l4.id, verdict="good")
    db.add_all([i1, i2, i3, i4])
    db.commit()

    live = live_items(db, sample)
    # order: ScriptFile.relative_path, Line.ordinal
    # "a.ks" (l3) then "b.ks" (l1, l2)
    assert len(live) == 3
    assert [line.id for _, line in live] == [l3.id, l1.id, l2.id]
    assert tally(live) == {"to_check": 1, "good": 1, "back": 1}

