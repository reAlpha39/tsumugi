import pytest

from app.db.models import PromptTemplate
from app.engines.kirikiri.ks_parser import ParserConfig
from app.translation.autofix import build_autofix_request
from app.translation.escalate import build_escalate_request
from app.translation.fluency import build_fluency_request
from app.translation.pipeline import build_request, _build_draft_request
from app.translation.prompt import STAGE_VARIABLES, VARIABLES, TemplateText
from app.translation.review import build_review_request

BUILDERS = {
    "draft": build_request,
    "review": build_review_request,
    "fluency": build_fluency_request,
    "autofix": build_autofix_request,
    "escalate": build_escalate_request,
}


def build_for(stage, db, project, line, template=None):
    kwargs = {"template": template}
    if stage == "review":
        kwargs["ignore_reviews"] = True
    return BUILDERS[stage](db, project, [line], ParserConfig(), **kwargs)


@pytest.fixture
def line(imported_lines):
    line = imported_lines[0]
    line.translation = "Hello"
    line.qc_issues = [{"message": "Too long"}]
    return line


@pytest.mark.parametrize("stage", BUILDERS)
def test_builder_renders_given_text(stage, db, project, line):
    request = build_for(stage, db, project, line, TemplateText("SYS-X", "USER-X {{lines}}"))
    assert request.system == "SYS-X"
    assert request.user.startswith("USER-X ")


@pytest.mark.parametrize("stage", BUILDERS)
def test_stage_variables_match_builder(stage, db, project, line):
    every = " ".join(f"{{{{{name}}}}}" for name in STAGE_VARIABLES[stage])
    build_for(stage, db, project, line, TemplateText("s", every))
    unknown = next(iter(VARIABLES - STAGE_VARIABLES[stage]), "zzz")
    with pytest.raises(KeyError):
        build_for(stage, db, project, line, TemplateText("s", every + " {{" + unknown + "}}"))


def test_default_uses_active_review_row(db, project, line):
    row = db.query(PromptTemplate).filter_by(stage="review", is_active=True).order_by(PromptTemplate.id).first()
    row.system_prompt = "ACTIVE"
    row.user_prompt_template = "ROW {{lines}}"
    request = build_review_request(db, project, [line], ParserConfig())
    assert request.system == "ACTIVE"
    assert request.user.startswith("ROW ")


def test_draft_wrapper_accepts_template(db, project, line):
    request = _build_draft_request(db, project, [line], ParserConfig(), None, True,
                                   template=TemplateText("WRAPPER", "{{lines}}"))
    assert request.system == "WRAPPER"
