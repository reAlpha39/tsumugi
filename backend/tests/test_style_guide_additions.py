import pytest

from app.db.models import Proposal
from app.db.session import close_db, open_db
from app.proposals import ProposalConflict, ProposalInvalid, accept, rollback
from app.style_guide_history import history_items
from app.translation.prepare_style import STYLE_GUIDE_CUT, parse_style_reply
from app.translation.runners import Reply


def _addition(db, rules=("- Ria says nya.",)):
    prop = Proposal(kind="style_guide", key="style_guide", status="pending", payload={"rules": list(rules)})
    db.add(prop)
    db.flush()
    return prop


def test_an_addition_goes_under_project_rules_of_the_guide_as_it_is_now(db, project):
    project.style_guide = "Narration\n- A."
    prop = _addition(db)
    project.style_guide = "Narration\n- B."  # the owner edited the guide after Reference proposed
    accept(db, prop)
    assert project.style_guide == "Narration\n- B.\n\nProject rules\n- Ria says nya."
    assert prop.payload["based_on"] == "Narration\n- B."
    top = history_items(db)[0]
    assert (top["event"], top["who"], top["label"]) == ("addition", "Reference", 'Added "- Ria says nya."')


def test_edit_then_add_writes_the_owners_rule_by_you(db, project):
    project.style_guide = "Narration\n- A."
    accept(db, _addition(db), {"rules": ["Ria says nya only when excited."]})
    assert project.style_guide.endswith("Project rules\n- Ria says nya only when excited.")
    assert history_items(db)[0]["who"] == "you"


def test_an_empty_edited_rule_is_invalid(db, project):
    with pytest.raises(ProposalInvalid):
        accept(db, _addition(db), {"rules": ["  "]})


@pytest.mark.parametrize("bare", ["- ", "-"])
def test_a_bare_dash_rule_is_invalid_and_changes_nothing(db, project, bare):
    project.style_guide = "Narration\n- A."
    prop = _addition(db)
    with pytest.raises(ProposalInvalid):
        accept(db, prop, {"rules": [bare]})
    assert (prop.status, project.style_guide) == ("pending", "Narration\n- A.")


def test_an_addition_that_would_pass_the_limit_is_refused_and_changes_nothing(db, project):
    project.style_guide = "x" * (STYLE_GUIDE_CUT - 10)
    prop = _addition(db)
    with pytest.raises(ProposalConflict, match="10,500"):
        accept(db, prop)
    assert (prop.status, len(project.style_guide)) == ("pending", STYLE_GUIDE_CUT - 10)


def test_rolling_back_an_accepted_addition_puts_the_guide_back(db, project):
    project.style_guide = "Narration\n- A."
    prop = _addition(db)
    accept(db, prop)
    rollback(db, prop)
    assert project.style_guide == "Narration\n- A."


def test_a_reply_for_a_saved_guide_returns_its_new_lines_as_rules():
    parsed = parse_style_reply(Reply("- New rule.", "why"), current="Narration\n- A.")
    assert (parsed.text, parsed.rules) == (None, ("- New rule.",))


def test_open_db_converts_a_waiting_whole_text_addition_once(project_ctx):
    with project_ctx.Session() as db:
        db.add(Proposal(kind="style_guide", key="style_guide", status="pending",
                        payload={"text": "G\n\n- New.", "based_on": "G", "sample_line_ids": [3]}))
        db.add(Proposal(kind="style_guide", key="style_guide:9", status="pending",
                        payload={"text": "Other guide", "based_on": "G"}))
        db.commit()
    path = project_ctx.dir / "project.db"
    for _ in range(2):
        close_db(path)
        open_db(path)
    with open_db(path)() as db:
        rows = {p.key: p.payload for p in db.query(Proposal)}
    assert rows == {"style_guide": {"rules": ["- New."], "sample_line_ids": [3]},
                    "style_guide:9": {"text": "Other guide", "based_on": "G"}}


def _whole_text(db, text, based_on, key="style_guide"):
    prop = Proposal(kind="style_guide", key=key, status="pending",
                    payload={"text": text, "based_on": based_on})
    db.add(prop)
    db.flush()
    return prop


def test_a_first_guide_is_recorded_as_base_and_an_old_whole_text_one_as_an_edit(db, project):
    accept(db, _whole_text(db, "Written guide", ""))
    assert [(i["event"], i["who"]) for i in history_items(db)] == [("base", "Reference")]
    accept(db, _whole_text(db, "Written guide\n\n- Old way.", "Written guide", "style_guide:2"), {"text": "Edited by hand"})
    assert [(i["event"], i["who"]) for i in history_items(db)][0] == ("edit", "you")


def test_migration_leaves_a_row_with_a_changed_prefix_or_a_non_rule_tail(project_ctx):
    odd = [{"text": "H\n\n- New.", "based_on": "G"}, {"text": "G\n\nA paragraph.", "based_on": "G"}]
    with project_ctx.Session() as db:
        for number, payload in enumerate(odd):
            db.add(Proposal(kind="style_guide", key=f"style_guide:{number}", status="pending", payload=payload))
        db.commit()
    path = project_ctx.dir / "project.db"
    close_db(path)
    open_db(path)
    with open_db(path)() as db:
        assert [p.payload for p in db.query(Proposal).order_by(Proposal.id)] == odd
