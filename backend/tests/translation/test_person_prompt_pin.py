import pytest

from app.db.models import Character, GlossaryEntry
from app.translation.prompt import active_template
from app.translation.studio import STUDIO_STAGES, build_studio_request

STAGES = [s for s in STUDIO_STAGES if s not in ("rereview_check", "rereview_check_group", "escalate_group")]  # grouped tabs need 2+


def _render(db, project, line):
    out = {}
    for stage in STAGES:
        request = build_studio_request(db, project, stage, line, active_template(db, stage))
        out[stage] = (request.system, request.user)
    return out


def test_prompts_ignore_category_and_owner(db, project, imported_lines):
    line = imported_lines[1]
    line.translation = "Hello"
    owner = Character(name_jp="戦争", name_en="War", given_en="War")
    entry = GlossaryEntry(source_term="戦争", target_term="War", category="other", kind="fixed")
    db.add_all([owner, entry])
    db.flush()
    assert entry.source_term in line.source_raw  # the entry is in the chunk, so the glossary block is rendered
    before = _render(db, project, line)
    assert any(entry.target_term in system + user for system, user in before.values())

    entry.category, entry.character_id = "person", owner.id
    db.flush()
    assert _render(db, project, line) == before
