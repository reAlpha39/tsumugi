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


def _draft_row(db_path, system, user):
    """open_db seeds no Draft row (create_project does), so a test adds one."""
    maker = open_db(db_path)
    with maker() as db:
        row = PromptTemplate(stage="draft", name="Default draft", is_active=True,
                             system_prompt=system, user_prompt_template=user)
        db.add(row)
        db.commit()
        return row.id


def _old_draft_template(db_path):
    return _draft_row(db_path, prompt.DRAFT_SYSTEM_PRE_NOTES, prompt.DRAFT_USER_PRE_NOTES)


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
        assert "new_form" in prompt.term_rule_text(stage, False)  # the default holds it as {{term_rule}}
        assert "{{term_rule}}" in user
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


# --- the judge's term rule (part 2) ---


def _frozen():
    return json.loads(Path(__file__).with_name('historical_notes_templates.json').read_text(encoding='utf-8'))


def test_term_rule_judge_off_is_part_ones_rule():
    frozen = _frozen()
    for stage in ("fluency", "escalate"):
        rule = prompt.term_rule_text(stage, False)
        assert rule.strip().startswith('Include optional "new_form": {"entry": <id>, "form": "<English used>", "reason": "<one sentence>"}')
        assert rule in frozen[f"{stage}_pre_judge"][1]  # exactly the sentence part 1 shipped
    assert prompt.term_rule_text("review", False) == ""


def test_default_templates_render_part_ones_text_when_the_judge_is_off():
    frozen = _frozen()
    # Review's restore line changed later (restore note); the judge invariant holds for the template frozen before it.
    current = {**{s: DEFAULT_TEMPLATES[s][2] for s in DEFAULT_TEMPLATES}, "review": prompt.REVIEW_USER_PRE_RESTORE_NOTE}
    for stage in ("review", "fluency", "escalate"):
        user = prompt.render(current[stage], {**dict.fromkeys(prompt.STAGE_VARIABLES[stage], ""), "term_rule": prompt.term_rule_text(stage, False)})
        old = prompt.render(frozen[f"{stage}_pre_judge"][1], dict.fromkeys(prompt.STAGE_VARIABLES[stage], ""))
        assert user == old


def test_term_rule_judge_on_asks():
    for stage in ("fluency", "escalate"):
        rule = prompt.term_rule_text(stage, True)
        assert '"ask": {"entry": <id>, "options": [' in rule
        assert "up to 2 options" in rule and "full English sentence" in rule and "make_flexible" in rule
        assert 'Do not send "new_form"' in rule and 'Include optional "new_form"' not in rule
    review = prompt.term_rule_text("review", True)
    assert '"ask": {"entry": <id>, "options": [' in review
    assert "exactly one option" in review and "listed form" in review and "new_form" not in review


def test_term_rule_is_a_variable_of_review_fluency_and_escalate_only():
    for stage in ("review", "fluency", "escalate"):
        assert "term_rule" in prompt.STAGE_VARIABLES[stage]
        assert "{{term_rule}}" in DEFAULT_TEMPLATES[stage][2]
        check_template(stage, *DEFAULT_TEMPLATES[stage][1:])
    for stage in ("draft", "autofix", "judge"):
        assert "term_rule" not in prompt.STAGE_VARIABLES[stage]
        with pytest.raises(prompt.TemplateError):
            check_template(stage, "system", "{{term_rule}} {{lines}}")


def _stage_rows(maker, rows):
    with maker() as db:
        for stage, system, user in rows:
            row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == stage, PromptTemplate.is_active))
            row.system_prompt, row.user_prompt_template = system, user
        db.commit()


def test_part_one_defaults_upgrade_and_edited_stay(tmp_path):
    frozen = _frozen()
    path = tmp_path / "part-one.sqlite"
    stages = ("review", "fluency", "escalate")
    _stage_rows(open_db(path), [(s, *frozen[f"{s}_pre_judge"]) for s in stages])
    open_db.cache_clear()
    maker = open_db(path)
    with maker() as db:
        for stage in stages:
            row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == stage, PromptTemplate.is_active))
            assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES[stage][1:]
    # An edited part 1 default never changes, in the system or the user prompt.
    _stage_rows(maker, [("review", frozen["review_pre_judge"][0] + "!", frozen["review_pre_judge"][1]),
                        ("fluency", frozen["fluency_pre_judge"][0], frozen["fluency_pre_judge"][1] + "!"),
                        ("escalate", "owner", "{{lines}}")])
    open_db.cache_clear()
    with open_db(path)() as db:
        rows = {r.stage: r for r in db.scalars(select(PromptTemplate).where(PromptTemplate.is_active))}
        assert rows["review"].system_prompt.endswith("!") and "term_rule" not in rows["review"].user_prompt_template
        assert rows["fluency"].user_prompt_template.endswith("!") and "term_rule" not in rows["fluency"].user_prompt_template
        assert (rows["escalate"].system_prompt, rows["escalate"].user_prompt_template) == ("owner", "{{lines}}")


def test_pre_notes_and_pre_emphasis_defaults_end_at_the_current_defaults(tmp_path):
    frozen = _frozen()
    for stage in ("review", "fluency", "escalate"):
        assert _historical_row(tmp_path / f"{stage}.sqlite", stage) == DEFAULT_TEMPLATES[stage][1:]
    for stage in ("review", "escalate"):
        assert _historical_row(tmp_path / f"{stage}-ruby.sqlite", stage, pre_emphasis=True) == DEFAULT_TEMPLATES[stage][1:]
    assert frozen["review"][1] != DEFAULT_TEMPLATES["review"][2]  # the old key is the older text, kept as it was


def test_an_edited_template_without_term_rule_renders_and_never_asks(db, project, imported_lines):
    from app.translation.escalate import build_escalate_request
    from app.translation.fluency import build_fluency_request
    from app.translation.review import build_review_request
    from tests.fixtures import SAMPLE_CONFIG

    line = imported_lines[0]
    line.status, line.translation = "drafted", "Hello"
    db.flush()
    template = prompt.TemplateText("owner system", "owner user {{lines}}")
    for build in (build_review_request, build_fluency_request, build_escalate_request):
        request = build(db, project, [line], SAMPLE_CONFIG, template=template, judge_on=True)
        assert '"ask"' not in request.system + request.user


def test_part_one_review_and_escalate_with_the_pre_emphasis_ruby_line_reopen_as_the_current_default(tmp_path):
    frozen = _frozen()
    for stage in ("review", "escalate"):
        system, user = frozen[f"{stage}_pre_judge"]
        assert prompt.RUBY_RULE in system
        path = tmp_path / f"{stage}.sqlite"
        _stage_rows(open_db(path), [(stage, system.replace(prompt.RUBY_RULE, prompt.RUBY_RULE_BEFORE_EMPHASIS), user)])
        open_db.cache_clear()
        with open_db(path)() as db:
            row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == stage, PromptTemplate.is_active))
            assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES[stage][1:]


def test_the_ask_rule_says_an_option_must_differ_from_the_stages_own_sentence():
    for stage in ("review", "fluency", "escalate"):
        assert "must differ from" in prompt.term_rule_text(stage, True)
        assert "entry id shown in the glossary" in prompt.term_rule_text(stage, True)


@pytest.mark.parametrize("edited", [False, True])
def test_pre_source_fluency_upgrade_preserves_edits(tmp_path, edited):
    path = tmp_path / "pre-source.sqlite"
    old = prompt.FLUENCY_SYSTEM_PRE_JUDGE + (" Be brief." if edited else "")
    _stage_rows(open_db(path), [("fluency", old, prompt.FLUENCY_USER)])
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == "fluency", PromptTemplate.is_active))
        expected = (old, prompt.FLUENCY_USER) if edited else DEFAULT_TEMPLATES["fluency"][1:]
        assert (row.system_prompt, row.user_prompt_template) == expected


def test_new_fluency_default_renders_for_both_judge_modes():
    for judge_on in (False, True):
        values = dict.fromkeys(prompt.STAGE_VARIABLES["fluency"], "")
        values["term_rule"] = prompt.term_rule_text("fluency", judge_on)
        rendered = prompt.render(DEFAULT_TEMPLATES["fluency"][2], values)
        assert "{{" not in rendered
        assert "new_form" in rendered


def test_review_restore_note_says_what_the_current_english_got_wrong():
    # dc5fl #340: "Changed 'parent' to 'mom'." under a mom -> parent diff read as reversed
    user = DEFAULT_TEMPLATES["review"][2]
    assert "explaining why (required)" not in user
    assert "what the current English got wrong" in user
    assert "Current English says" in user


@pytest.mark.parametrize("edited", [False, True])
def test_pre_restore_note_review_upgrade_preserves_edits(tmp_path, edited):
    path = tmp_path / "pre-restore-note.sqlite"
    old_user = prompt.REVIEW_USER_PRE_RESTORE_NOTE + ("\nBe brief." if edited else "")
    _stage_rows(open_db(path), [("review", prompt.REVIEW_SYSTEM_PRE_CERTAINTY, old_user)])
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == "review", PromptTemplate.is_active))
        expected = (prompt.REVIEW_SYSTEM_PRE_CERTAINTY, old_user) if edited else DEFAULT_TEMPLATES["review"][1:]
        assert (row.system_prompt, row.user_prompt_template) == expected


def test_restore_note_changes_only_the_restore_line():
    old = prompt.REVIEW_USER_PRE_RESTORE_NOTE.splitlines()
    new = prompt.REVIEW_USER_PRE_MATERIAL.splitlines()
    changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    assert len(changed) == 1 and changed[0][0].startswith('- "restore"') and changed[0][1].startswith('- "restore"')


def test_open_db_upgrades_the_old_review_default_to_the_certainty_rule(tmp_path):
    path = tmp_path / "pre-certainty.sqlite"
    _stage_rows(open_db(path), [("review", prompt.REVIEW_SYSTEM_PRE_CERTAINTY, prompt.REVIEW_USER_PRE_MATERIAL)])
    open_db.cache_clear()
    for _ in range(2):  # the second open changes nothing
        with open_db(path)() as db:
            row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == "review", PromptTemplate.is_active))
            assert (row.system_prompt, row.user_prompt_template) == (prompt.REVIEW_SYSTEM, prompt.REVIEW_USER)
        open_db.cache_clear()


def test_an_edited_review_system_prompt_stays_without_the_certainty_rule(tmp_path):
    path = tmp_path / "edited-review.sqlite"
    edited = prompt.REVIEW_SYSTEM_PRE_CERTAINTY + "\nBe brief."
    _stage_rows(open_db(path), [("review", edited, prompt.REVIEW_USER)])
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.scalar(select(PromptTemplate).where(PromptTemplate.stage == "review", PromptTemplate.is_active))
        assert (row.system_prompt, row.user_prompt_template) == (edited, prompt.REVIEW_USER)


QUOTE_RULE = r'Inside the JSON strings, write every double quote as \" (a spoken line reads "text": "\"Huh?\""). Never leave "text" empty.'


def test_the_draft_default_ends_with_the_quote_rule():
    _, system, user = DEFAULT_TEMPLATES["draft"]
    assert prompt.DRAFT_QUOTE_RULE == QUOTE_RULE
    assert user == prompt.DRAFT_USER_PRE_QUOTES + "\n\n" + QUOTE_RULE
    assert user.count(QUOTE_RULE) == 1 and QUOTE_RULE not in system
    check_template("draft", system, user)


def test_the_pre_quotes_constant_is_todays_draft_default():
    assert [prompt.DRAFT_SYSTEM_PRE_NARRATOR, prompt.DRAFT_USER_PRE_QUOTES] == _frozen()["draft_pre_quotes"]


def test_open_db_upgrades_the_pre_quotes_draft_default(tmp_path):
    path = tmp_path / "pre-quotes.sqlite"
    system, user = _frozen()["draft_pre_quotes"]
    row_id = _draft_row(path, system, user)
    open_db.cache_clear()
    for _ in range(2):  # the second open changes nothing
        with open_db(path)() as db:
            row = db.get(PromptTemplate, row_id)
            assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["draft"][1:]
        open_db.cache_clear()


@pytest.mark.parametrize("edit", ["system", "user"])
def test_an_edited_pre_quotes_draft_stays_without_the_quote_rule(tmp_path, edit):
    path = tmp_path / f"edited-{edit}.sqlite"
    system, user = _frozen()["draft_pre_quotes"]
    if edit == "system":
        system += "\nBe brief."
    else:
        user += "\nBe brief."
    row_id = _draft_row(path, system, user)
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == (system, user)


PILOT = next((d / ".superpowers" / "stack-pilot" / "win" for d in Path(__file__).resolve().parents
              if (d / ".superpowers" / "stack-pilot" / "win").exists()), Path("/nonexistent"))


def _active(db, stage):
    return db.scalar(select(PromptTemplate).where(PromptTemplate.stage == stage, PromptTemplate.is_active))


def test_open_db_upgrades_the_pre_stack_review_and_fluency_defaults(tmp_path):
    path = tmp_path / "pre-stack.sqlite"
    _stage_rows(open_db(path), [("review", prompt.REVIEW_SYSTEM_PRE_STACK, prompt.REVIEW_USER_PRE_MATERIAL),
                                ("fluency", prompt.FLUENCY_SYSTEM_PRE_STACK, prompt.FLUENCY_USER)])
    open_db.cache_clear()
    for _ in range(2):  # the second open changes nothing
        with open_db(path)() as db:
            assert _active(db, "review").system_prompt == prompt.REVIEW_SYSTEM
            assert _active(db, "fluency").system_prompt == prompt.FLUENCY_SYSTEM
        open_db.cache_clear()


def test_open_db_keeps_an_edited_fluency_template(tmp_path):
    path = tmp_path / "edited-fluency.sqlite"
    edited = prompt.FLUENCY_SYSTEM_PRE_STACK + "\nBe brief."
    _stage_rows(open_db(path), [("fluency", edited, prompt.FLUENCY_USER)])
    open_db.cache_clear()
    with open_db(path)() as db:
        assert _active(db, "fluency").system_prompt == edited


def test_default_review_has_no_certainty_rule_and_keeps_the_rereview_rules():
    assert "{{certainty_rule}}" not in prompt.REVIEW_SYSTEM
    assert "{{certainty_rule}}" in prompt.REVIEW_SYSTEM_PRE_STACK
    old, new = prompt.REVIEW_SYSTEM_PRE_STACK.splitlines(), prompt.REVIEW_SYSTEM_PRE_MATERIAL.splitlines()
    changed = [(a, b) for a, b in zip(old, new, strict=True) if a != b]
    assert len(changed) == 1 and changed[0][1].startswith("For a line without earlier English:")
    check_template("review", prompt.REVIEW_SYSTEM, prompt.REVIEW_USER)
    check_template("fluency", prompt.FLUENCY_SYSTEM, prompt.FLUENCY_USER)


@pytest.mark.skipif(not PILOT.exists(), reason="pilot texts are git-ignored")
def test_new_defaults_match_the_pilot_texts():
    assert prompt.REVIEW_SYSTEM_PRE_MATERIAL == (PILOT / "candidate-review-system.txt").read_text(encoding="utf-8")
    assert prompt.FLUENCY_SYSTEM == (PILOT / "candidate-fluency-system.txt").read_text(encoding="utf-8")
    assert prompt.REVIEW_SYSTEM_PRE_STACK == (PILOT / "control-review-system.txt").read_text(encoding="utf-8")
    assert prompt.FLUENCY_SYSTEM_PRE_STACK == (PILOT / "control-fluency-system.txt").read_text(encoding="utf-8")


# The two texts measured on 2026-12-22; see docs/records/2026-12-22-material-restore-results.md.
MATERIAL_RULE = (
    "When changed_by does not name auto-fix, the current English is a deliberate rewrite for natural English. Restore only "
    "for a material error against the Japanese: a fact, a name, who does what to whom, who or what is meant, a yes or no, a "
    "condition, the scope of a statement or a number changed, was dropped or was invented. A dropped or softened hedge, lost "
    "filler, a different tone or strength of wording, and restructuring are not reasons to restore. Check each of those facts "
    "in the Japanese before you answer keep."
)
MATERIAL_KEEP = (
    '- "keep": the translation is accurate; for a line with "earlier", it has no material error against the Japanese, however '
    "it is worded; text is omitted; note is optional."
)


def test_the_material_rule_changes_only_the_two_measured_lines():
    def changed(old, new):
        return [b for a, b in zip(old.splitlines(), new.splitlines(), strict=True) if a != b]

    assert changed(prompt.REVIEW_SYSTEM_PRE_MATERIAL, prompt.REVIEW_SYSTEM_PRE_NARRATOR) == [MATERIAL_RULE]
    assert changed(prompt.REVIEW_USER_PRE_MATERIAL, prompt.REVIEW_USER) == [MATERIAL_KEEP]


@pytest.mark.parametrize("edited", [False, True])
def test_open_db_gives_the_material_rule_to_an_untouched_review_default_only(tmp_path, edited):
    path = tmp_path / "pre-material.sqlite"
    old = (prompt.REVIEW_SYSTEM_PRE_MATERIAL + ("\nBe brief." if edited else ""), prompt.REVIEW_USER_PRE_MATERIAL)
    _stage_rows(open_db(path), [("review", *old)])
    open_db.cache_clear()
    for _ in range(2):  # the second open changes nothing
        with open_db(path)() as db:
            row = _active(db, "review")
            assert (row.system_prompt, row.user_prompt_template) == (old if edited else DEFAULT_TEMPLATES["review"][1:])
        open_db.cache_clear()


# The sentence measured on one-night-after, dc5 and dc5fl (2026-12-21); see docs/records/2026-12-21-narrator-rule-results.md.
NARRATOR_RULE = (
    "Narration can switch to another character's point of view partway through a chunk, usually at a scene change. "
    "After such a switch, if the protagonist is not in the scene and the narration follows one character's own "
    "actions and thoughts, that character is narrating: write those lines in that character's first person (I, my). "
    "While the protagonist is in the scene, or when the narration describes characters from outside (the girl, the "
    "young man), keep the person the earlier narration uses."
)


def test_the_draft_default_ends_with_the_narrator_rule():
    system, user = _frozen()["draft_pre_narrator"]
    assert [prompt.DRAFT_SYSTEM_PRE_NARRATOR, prompt.DRAFT_USER] == [system, user]
    assert DEFAULT_TEMPLATES["draft"][1:] == (system.rstrip() + "\n" + NARRATOR_RULE, user)
    check_template("draft", *DEFAULT_TEMPLATES["draft"][1:])


def test_open_db_upgrades_the_pre_narrator_draft_default(tmp_path):
    path = tmp_path / "pre-narrator.sqlite"
    row_id = _draft_row(path, *_frozen()["draft_pre_narrator"])
    open_db.cache_clear()
    for _ in range(2):  # the second open changes nothing
        with open_db(path)() as db:
            row = db.get(PromptTemplate, row_id)
            assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["draft"][1:]
        open_db.cache_clear()


def test_an_older_draft_default_reaches_the_narrator_rule(tmp_path):
    path = tmp_path / "pre-quotes-to-narrator.sqlite"
    row_id = _draft_row(path, *_frozen()["draft_pre_quotes"])
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == DEFAULT_TEMPLATES["draft"][1:]


def test_an_edited_draft_stays_without_the_narrator_rule(tmp_path):
    path = tmp_path / "edited-pre-narrator.sqlite"
    system, user = _frozen()["draft_pre_narrator"]
    row_id = _draft_row(path, system + "\nBe brief.", user)
    open_db.cache_clear()
    with open_db(path)() as db:
        row = db.get(PromptTemplate, row_id)
        assert (row.system_prompt, row.user_prompt_template) == (system + "\nBe brief.", user)


# The paragraph measured on Review with one-night-after, dc5 and dc5fl (2026-12-23); see docs/records/2026-12-23-review-narrator-results.md.
REVIEW_NARRATOR_RULE = (
    "Narration can switch to another character's point of view partway through a chunk, usually at a scene change. After such "
    "a switch, if the protagonist is not in the scene and the narration follows one character's own actions and thoughts, that "
    "character is narrating: those lines belong in that character's first person (I, my), even when the lines before them say "
    "she or he. For a line without earlier English, keep a correct I, and rewrite she or he to I when it means that narrator. "
    "For a line with earlier English, never restore she or he over a correct I. While the protagonist is in the scene, or when "
    "the narration describes characters from outside (the girl, the young man), keep the person the earlier narration uses."
)


def test_the_review_default_adds_only_the_narrator_rule_before_the_placeholder_line():
    old, new = prompt.REVIEW_SYSTEM_PRE_NARRATOR.splitlines(), prompt.REVIEW_SYSTEM.splitlines()
    at = new.index(REVIEW_NARRATOR_RULE)
    assert new[:at] + new[at + 1:] == old
    assert new[at + 1].startswith("Keep every [[T0]] placeholder")
    assert DEFAULT_TEMPLATES["review"][1:] == (prompt.REVIEW_SYSTEM, prompt.REVIEW_USER)
    check_template("review", *DEFAULT_TEMPLATES["review"][1:])


@pytest.mark.parametrize("edited", [False, True])
def test_open_db_gives_the_narrator_rule_to_an_untouched_review_default_only(tmp_path, edited):
    path = tmp_path / "pre-review-narrator.sqlite"
    old = (prompt.REVIEW_SYSTEM_PRE_NARRATOR + ("\nBe brief." if edited else ""), prompt.REVIEW_USER)
    _stage_rows(open_db(path), [("review", *old)])
    open_db.cache_clear()
    for _ in range(2):  # the second open changes nothing
        with open_db(path)() as db:
            row = _active(db, "review")
            assert (row.system_prompt, row.user_prompt_template) == (old if edited else DEFAULT_TEMPLATES["review"][1:])
        open_db.cache_clear()
