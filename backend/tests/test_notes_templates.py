from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db.models import PromptTemplate
from app.db.session import open_db, _upgrade_notes_templates, _add_ruby_emphasis_rule
from app.translation.prompt import (
    DEFAULT_TEMPLATES, FLUENCY_SYSTEM_PRE_NOTES, FLUENCY_USER_PRE_NOTES,
    ESCALATE_SYSTEM_PRE_NOTES, ESCALATE_USER_PRE_NOTES,
    ESCALATE_SYSTEM,
)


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
        assert row.system_prompt == ESCALATE_SYSTEM
        assert row.user_prompt_template == "owner-edited"
