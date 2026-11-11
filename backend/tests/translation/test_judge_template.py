import json
from pathlib import Path

import pytest

from app.db.models import PromptTemplate
from app.db.session import open_db
from app.translation.prompt import DEFAULT_TEMPLATES


@pytest.mark.parametrize("variant", ["default", "edited_system", "edited_user", "inactive"])
def test_reopen_upgrades_only_the_exact_active_pre_honorific_judge_pair(tmp_path, variant):
    # Literal pair from HEAD before the guide was supplied to the pipeline Judge.
    old_system, old_user = json.loads(Path(__file__).with_name("historical_honorific_judge.json").read_text(encoding="utf-8"))
    system = old_system + (" Owner system edit." if variant == "edited_system" else "")
    user = old_user + (" Owner user edit." if variant == "edited_user" else "")
    active = variant != "inactive"
    path = tmp_path / "judge.sqlite"
    with open_db(path)() as db:
        row = db.query(PromptTemplate).filter_by(stage="judge", is_active=True).one()
        row.system_prompt, row.user_prompt_template, row.is_active = system, user, active
        row_id = row.id
        db.commit()

    for _ in range(2):
        open_db.cache_clear()
        with open_db(path)() as db:
            row = db.get(PromptTemplate, row_id)
            assert row.is_active == active
            if variant == "default":
                assert "Follow the style guide for honorifics and forms of address." in row.system_prompt
                assert row.user_prompt_template.startswith("Style guide:\n{{style_guide}}\n\n")
                assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["judge"][1:]
            else:
                assert (row.system_prompt, row.user_prompt_template) == (system, user)
            assert db.query(PromptTemplate).filter_by(stage="judge").count() == (2 if not active else 1)
