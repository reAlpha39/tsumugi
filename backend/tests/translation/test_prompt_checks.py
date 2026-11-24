import re

import pytest

from app.db.models import PromptTemplate
from app.translation.prompt import (
    CHIP_VARIABLES, DEFAULT_TEMPLATES, STAGE_VARIABLES, TemplateError,
    TemplateText, active_template, check_template,
)


def test_check_template_accepts_the_defaults():
    for stage, (_, system, user) in DEFAULT_TEMPLATES.items():
        check_template(stage, system, user)


@pytest.mark.parametrize('system,user,message', [
    ('', '{{lines}}', 'system prompt is empty'),
    ('s', '  ', 'user template is empty'),
    ('s', '{{lines}} {{box}}', 'unknown variable for review: box'),
    ('{{nope}}', '{{lines}}', 'unknown variable for review: nope'),
    ('s', '{{history}}', 'user template must contain {{lines}}'),
])
def test_check_template_refuses(system, user, message):
    with pytest.raises(TemplateError, match=re.escape(message)):
        check_template('review', system, user)


def test_box_is_allowed_for_autofix():
    check_template('autofix', 's', '{{lines}} {{box}}')


def test_chips_match_stage_variables_except_unused_autofix_context():
    for stage, variables in STAGE_VARIABLES.items():
        assert set(CHIP_VARIABLES[stage]) == variables - ({'history', 'preview'} if stage == 'autofix' else set())
        assert len(CHIP_VARIABLES[stage]) == len(set(CHIP_VARIABLES[stage]))


def test_active_template_reads_the_oldest_active_row(db):
    db.add(PromptTemplate(stage='review', name='Second', is_active=True, system_prompt='other', user_prompt_template='other'))
    db.flush()
    assert active_template(db, 'review') == TemplateText(*DEFAULT_TEMPLATES['review'][1:])


def test_active_template_raises_when_no_active_row(db):
    db.query(PromptTemplate).filter_by(stage='review').update({'is_active': False})
    with pytest.raises(LookupError):
        active_template(db, 'review')


def test_certainty_rule_is_review_only():
    from app.translation.prompt import REVIEW_SYSTEM, REVIEW_USER
    check_template("review", REVIEW_SYSTEM, REVIEW_USER)
    with pytest.raises(TemplateError):
        check_template("draft", "x {{certainty_rule}}", "{{lines}}")


def test_review_chip_lists_certainty_rule():
    assert "certainty_rule" in CHIP_VARIABLES["review"]
    assert "certainty_rule" not in CHIP_VARIABLES["draft"]
