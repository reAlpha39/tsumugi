"""Emphasis dots (`《・・》`, Japanese bouten) are not a reading: the rule tells the model to stress the word instead of
dropping the emphasis. Projects still on the old default wording get the new line; an edited template is left alone."""

from pathlib import Path

import pytest

from app.db.models import PromptTemplate
from app.db.session import open_db
from app.translation.prompt import DEFAULT_TEMPLATES, RUBY_RULE, RUBY_RULE_BEFORE_EMPHASIS

def _active(db, stage: str) -> PromptTemplate:
    """The stage's active row; open_db seeds only some stages (a new project seeds draft), so add one if missing."""
    row = db.query(PromptTemplate).filter_by(stage=stage, is_active=True).one_or_none()
    if row is None:
        name, system, user = DEFAULT_TEMPLATES[stage]
        row = PromptTemplate(stage=stage, name=name, system_prompt=system, user_prompt_template=user, is_active=True)
        db.add(row)
        db.flush()
    return row


STAGES_WITH_RUBY = [stage for stage, (_, system, _) in DEFAULT_TEMPLATES.items() if "《》" in system]


def test_every_template_that_mentions_ruby_says_what_emphasis_dots_mean():
    assert sorted(STAGES_WITH_RUBY) == ["autofix", "draft", "escalate", "escalate_group", "fluency", "review"]
    for stage in STAGES_WITH_RUBY:
        system = DEFAULT_TEMPLATES[stage][1]
        assert RUBY_RULE in system and "《・・》" in system and RUBY_RULE_BEFORE_EMPHASIS not in system.replace(RUBY_RULE, "")


@pytest.mark.parametrize("stage", STAGES_WITH_RUBY)
def test_an_unchanged_old_default_gets_the_emphasis_line(tmp_path: Path, stage):
    open_db.cache_clear()
    path = tmp_path / "old.db"
    with open_db(path)() as db:
        row = _active(db, stage)
        row.system_prompt = row.system_prompt.replace(RUBY_RULE, RUBY_RULE_BEFORE_EMPHASIS)
        row_id = row.id
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        assert db.get(PromptTemplate, row_id).system_prompt == DEFAULT_TEMPLATES[stage][1]


def test_an_edited_template_keeps_its_wording(tmp_path: Path):
    open_db.cache_clear()
    path = tmp_path / "edited.db"
    with open_db(path)() as db:
        row = _active(db, "draft")
        edited = row.system_prompt.replace(RUBY_RULE, RUBY_RULE_BEFORE_EMPHASIS) + "\nKeep honorifics."
        row.system_prompt, row_id = edited, row.id
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        assert db.get(PromptTemplate, row_id).system_prompt == edited
