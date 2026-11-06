import json
from pathlib import Path

import pytest

from sqlalchemy import select

from app.db.models import PromptTemplate
from app.db.session import open_db, _upgrade_notes_templates, _add_ruby_emphasis_rule
from app.translation.prompt import (
    DEFAULT_TEMPLATES, check_template, FLUENCY_SYSTEM_PRE_NOTES, FLUENCY_USER_PRE_NOTES,
    ESCALATE_SYSTEM_PRE_NOTES, ESCALATE_USER_PRE_NOTES,
)
import app.translation.prompt as prompt


def test_the_draft_default_asks_for_term_notes():
    _, system, user = DEFAULT_TEMPLATES["draft"]
    assert "Follow fixed glossary entries exactly" in system
    assert "term_notes" in user
    assert "\n\n\nReply" not in prompt.DRAFT_USER
    check_template("draft", system, user)


def _old_draft_template(db_path):
    maker = open_db(db_path)
    with maker() as db:
        row = PromptTemplate(
            stage="draft", name="Default draft", is_active=True,
            system_prompt=prompt.DRAFT_SYSTEM_PRE_NOTES,
            user_prompt_template=prompt.DRAFT_USER_PRE_NOTES,
        )
        db.add(row)
        db.commit()
        return row.id


def test_an_old_default_draft_template_is_upgraded(tmp_path):
    path = tmp_path / "old-draft.sqlite"
    row_id = _old_draft_template(path)
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["draft"][1:]



def test_a_pre_emphasis_default_draft_template_upgrades_to_the_current_default(tmp_path):
    path = tmp_path / "pre-emphasis-draft.sqlite"
    row_id = _old_draft_template(path)
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        row.system_prompt = prompt.DRAFT_SYSTEM_PRE_NOTES.replace(
            prompt.RUBY_RULE, prompt.RUBY_RULE_BEFORE_EMPHASIS
        )
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["draft"][1:]


def test_a_pre_emphasis_draft_with_an_edited_user_still_gets_the_emphasis_rule(tmp_path):
    path = tmp_path / "pre-emphasis-edited-user.sqlite"
    row_id = _old_draft_template(path)
    edited = prompt.DRAFT_USER_PRE_NOTES + "!"
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        row.system_prompt = prompt.DRAFT_SYSTEM_PRE_NOTES.replace(
            prompt.RUBY_RULE, prompt.RUBY_RULE_BEFORE_EMPHASIS
        )
        row.user_prompt_template = edited
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == (prompt.DRAFT_SYSTEM_PRE_NOTES, edited)


def test_an_edited_draft_template_is_left_alone(tmp_path):
    path = tmp_path / "edited-draft.sqlite"
    row_id = _old_draft_template(path)
    edited = prompt.DRAFT_USER_PRE_NOTES + "!"
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        row.user_prompt_template = edited
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert row.user_prompt_template == edited


def test_a_system_edited_draft_template_is_left_alone(tmp_path):
    path = tmp_path / "system-edited.sqlite"
    row_id = _old_draft_template(path)
    edited = prompt.DRAFT_SYSTEM_PRE_NOTES + "!"
    with open_db(path)() as db:
        db.get(PromptTemplate, row_id).system_prompt = edited
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == (edited, prompt.DRAFT_USER_PRE_NOTES)


# Fixture contains the exact default prompt strings from git revision 8842ed2.
def test_historical_fluency_and_escalate_defaults_upgrade(tmp_path):
    historical = json.loads(Path(__file__).with_name('historical_notes_templates.json').read_text(encoding='utf-8'))
    path = tmp_path / 'historical.sqlite'
    maker = open_db(path)
    with maker() as db:
        for stage in ('fluency', 'escalate'):
            system, user = historical[stage]
            db.add(PromptTemplate(stage=stage, name='historical', is_active=True, system_prompt=system, user_prompt_template=user))
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        for stage in ('fluency', 'escalate'):
            row = db.query(PromptTemplate).filter_by(stage=stage, name='historical').one()
            assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES[stage][1:]


def test_historical_pre_emphasis_escalate_pair_upgrades(tmp_path):
    historical = json.loads(Path(__file__).with_name('historical_notes_templates.json').read_text(encoding='utf-8'))
    path = tmp_path / 'pre-emphasis-escalate.sqlite'
    maker = open_db(path)
    system, user = historical['escalate']
    with maker() as db:
        db.add(PromptTemplate(stage='escalate', name='historical', is_active=True, system_prompt=system.replace(prompt.RUBY_RULE, prompt.RUBY_RULE_BEFORE_EMPHASIS), user_prompt_template=user))
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.query(PromptTemplate).filter_by(stage='escalate', name='historical').one()
        assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES['escalate'][1:]


def test_fluency_and_escalate_defaults_explain_new_form_notes():
    for stage in ("fluency", "escalate"):
        _, system, user = DEFAULT_TEMPLATES[stage]
        assert "new_form" in user
        assert "term_notes" in user
        assert "flexible" in system.lower() or "flexible" in user.lower()


def test_old_note_templates_upgrade_but_edited_user_template_stays(tmp_path):
    maker = open_db(tmp_path / "notes.sqlite")
    with maker() as db:
        for stage, system, user in (
            ("fluency", FLUENCY_SYSTEM_PRE_NOTES, FLUENCY_USER_PRE_NOTES),
            ("escalate", ESCALATE_SYSTEM_PRE_NOTES, ESCALATE_USER_PRE_NOTES),
        ):
            row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == stage, PromptTemplate.is_active))
            row.system_prompt, row.user_prompt_template = system, user
        db.commit()
    _upgrade_notes_templates(maker)
    with maker() as db:
        for stage in ("fluency", "escalate"):
            row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == stage, PromptTemplate.is_active))
            assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES[stage][1:]
            row.user_prompt_template += " owner edit"
        db.commit()
    # Exact-old-default gating leaves a user's edited template untouched.
    _upgrade_notes_templates(maker)
    with maker() as db:
        assert db.scalar(select(PromptTemplate.user_prompt_template).where(PromptTemplate.stage == "fluency", PromptTemplate.is_active)).endswith(" owner edit")


def test_escalate_pre_emphasis_system_upgrades_even_with_edited_user_prompt(tmp_path):
    maker = open_db(tmp_path / "ruby.sqlite")
    from app.translation.prompt import RUBY_RULE, RUBY_RULE_BEFORE_EMPHASIS
    old_system = ESCALATE_SYSTEM_PRE_NOTES.replace(RUBY_RULE, RUBY_RULE_BEFORE_EMPHASIS)
    with maker() as db:
        row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == "escalate", PromptTemplate.is_active))
        row.system_prompt, row.user_prompt_template = old_system, "owner-edited"
        db.commit()
    _add_ruby_emphasis_rule(maker)
    with maker() as db:
        row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == "escalate", PromptTemplate.is_active))
        assert row.system_prompt == ESCALATE_SYSTEM_PRE_NOTES
        assert row.user_prompt_template == "owner-edited"


def test_autofix_and_review_defaults_explain_flexible_forms():
    _, autofix, _ = DEFAULT_TEMPLATES["autofix"]
    _, review, _ = DEFAULT_TEMPLATES["review"]
    assert "whose when-note fits" in autofix and "Follow fixed glossary entries exactly" in autofix
    assert "not a glossary violation" in review
    for stage in ("autofix", "review"):
        check_template(stage, *DEFAULT_TEMPLATES[stage][1:])


def _historical_row(path, stage, *, pre_emphasis=False):
    historical = json.loads(Path(__file__).with_name('historical_notes_templates.json').read_text(encoding='utf-8'))
    system, user = historical[stage]
    if pre_emphasis:
        system = system.replace(prompt.RUBY_RULE, prompt.RUBY_RULE_BEFORE_EMPHASIS)
    with open_db(path)() as db:
        db.add(PromptTemplate(stage=stage, name='historical', is_active=True, system_prompt=system, user_prompt_template=user))
        db.commit()
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.query(PromptTemplate).filter_by(stage=stage, name='historical').one()
        return row.system_prompt, row.user_prompt_template


def test_historical_autofix_and_review_defaults_upgrade(tmp_path):
    for stage in ("autofix", "review"):
        assert _historical_row(tmp_path / f"{stage}.sqlite", stage) == DEFAULT_TEMPLATES[stage][1:]


def test_pre_emphasis_autofix_and_review_defaults_upgrade_to_the_current_ones(tmp_path):
    for stage in ("autofix", "review"):
        assert _historical_row(tmp_path / f"{stage}-ruby.sqlite", stage, pre_emphasis=True) == DEFAULT_TEMPLATES[stage][1:]


def test_judge_default_template_checks():
    _, system, user = DEFAULT_TEMPLATES["judge"]
    check_template("judge", system, user)
    for phrase in ("never write a new sentence", "keep the baseline unless", "weigh the evidence"):
        assert phrase in system
    assert "{{evidence}}" in user and "{{lines}}" in user


def test_judge_template_names_the_line_fields_and_the_pick_numbers():
    _, system, user = DEFAULT_TEMPLATES["judge"]
    for field in ('"baseline"', '"options"', '"letter"', '"draft_notes"', '"make_flexible"', '"entry"'):
        assert field in user
    assert "sentences" not in user
    assert "0 is the baseline, 1 is option A, 2 is option B" in system and "never a letter" in system


def test_only_the_judge_sees_evidence():
    assert "evidence" in prompt.STAGE_VARIABLES["judge"] and "evidence" in prompt.CHIP_VARIABLES["judge"]
    assert all("evidence" not in names for stage, names in prompt.STAGE_VARIABLES.items() if stage != "judge")
    with pytest.raises(prompt.TemplateError):
        check_template("draft", "system", "{{evidence}} {{lines}}")


def test_a_new_database_seeds_the_judge_template(tmp_path):
    with open_db(tmp_path / "judge.sqlite")() as db:
        row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == "judge", PromptTemplate.is_active))
        assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["judge"][1:]
