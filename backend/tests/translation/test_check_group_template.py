from pathlib import Path

import pytest

from app.db.models import PromptTemplate
from app.db.session import open_db
from app.translation.prompt import (
    REREVIEW_CHECK_GROUP_SYSTEM,
    REREVIEW_CHECK_GROUP_USER,
    REREVIEW_CHECK_USER,
    STAGE_VARIABLES,
    check_template,
    grouped_check_templates,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_grouped_default_equals_the_measured_wording():
    assert REREVIEW_CHECK_GROUP_SYSTEM == (FIXTURES / "check-group-system.txt").read_text(encoding="utf-8")
    assert REREVIEW_CHECK_GROUP_USER == (FIXTURES / "check-group-user.txt").read_text(encoding="utf-8")


def test_a_missing_anchor_raises():
    with pytest.raises(ValueError, match="anchor"):
        grouped_check_templates("no anchors", REREVIEW_CHECK_USER)


def test_the_grouped_stage_takes_the_one_line_variables():
    assert STAGE_VARIABLES["rereview_check_group"] == STAGE_VARIABLES["rereview_check"]
    check_template("rereview_check_group", REREVIEW_CHECK_GROUP_SYSTEM, REREVIEW_CHECK_GROUP_USER)


def test_open_db_seeds_it_once_and_leaves_an_edited_one_line_template(tmp_path: Path):
    open_db.cache_clear()
    path = tmp_path / "older.db"
    with open_db(path)() as db:
        db.query(PromptTemplate).filter_by(stage="rereview_check", is_active=True).update({"system_prompt": "mine"})
        db.query(PromptTemplate).filter_by(stage="rereview_check_group").delete()
        db.commit()

    open_db.cache_clear()
    with open_db(path)() as db:
        def active(stage):
            return [r.system_prompt for r in db.query(PromptTemplate).filter_by(stage=stage, is_active=True)]

        assert active("rereview_check_group") == [REREVIEW_CHECK_GROUP_SYSTEM]
        assert active("rereview_check") == ["mine"]
