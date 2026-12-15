from app.style_guide_text import (
    CONTEXT_OPENING,
    change_label,
    context_span,
    line_changes,
    normalized,
    with_context,
    with_project_rules,
)

GUIDE = "Context: A comedy.\n\nNarration\n- Present tense.\n\nNames and address\n- Family name first."


def test_an_edited_block_is_named_by_its_first_line():
    after = GUIDE.replace("- Family name first.", "- Family name first.\n- Mio is Mio.")
    assert change_label(GUIDE, after) == "Edited Names and address"


def test_the_context_block_is_named_by_the_text_before_its_colon():
    assert change_label(GUIDE, GUIDE.replace("A comedy.", "A drama.")) == "Edited Context"


def test_two_edited_blocks_are_joined_with_and():
    after = GUIDE.replace("Present tense.", "Past tense.").replace("first.", "last.")
    assert change_label(GUIDE, after) == "Edited Narration and Names and address"


def test_more_than_two_changed_blocks_are_counted():
    after = GUIDE.replace("A comedy.", "A drama.").replace("Present tense.", "Past tense.").replace("first.", "last.")
    assert change_label(GUIDE, after) == "Edited 3 sections"


def test_a_block_that_starts_with_a_rule_has_no_name():
    assert change_label("- One.\n\n- Two.", "- One.\n\n- Two, changed.") == "Edited the guide"


def test_a_first_line_over_40_characters_has_no_name():
    title = "A" * 41
    assert change_label(f"{title}\n- a", f"{title}\n- b") == "Edited the guide"


def test_one_removed_named_block_is_named():
    after = GUIDE.replace("\n\nNarration\n- Present tense.", "")
    assert change_label(GUIDE, after) == "Removed Narration"


def test_the_same_blocks_in_a_new_order_are_reordered():
    a, b, c = GUIDE.split("\n\n")
    assert change_label(GUIDE, "\n\n".join([a, c, b])) == "Reordered sections"


def test_line_changes_lists_removed_then_added_and_skips_blank_lines():
    before = "Narration\n- Present tense.\n\nLength\n- Fit the box."
    after = "Narration\n- Past tense.\n\nLength\n- Fit the box.\n\n"
    assert line_changes(before, after) == (["- Present tense."], ["- Past tense."])


def test_normalized_drops_trailing_spaces_of_each_line_and_of_the_text():
    assert normalized("Narration  \n- Present tense.\t\n\n") == "Narration\n- Present tense."


def test_project_rules_is_added_at_the_end_the_first_time():
    assert with_project_rules(GUIDE, ["- Ria says nya."]) == GUIDE + "\n\nProject rules\n- Ria says nya."


def test_rules_go_to_the_end_of_an_existing_project_rules_block():
    guide = "Context: A.\n\nProject rules\n- One.\n\nLength\n- Fit."
    assert with_project_rules(guide, ["- Two."]) == "Context: A.\n\nProject rules\n- One.\n- Two.\n\nLength\n- Fit."


def test_a_rule_the_guide_already_holds_is_not_added_twice():
    guide = GUIDE + "\n\nProject rules\n- Ria says nya."
    assert with_project_rules(guide, ["- Ria says nya.", "- New."]) == guide + "\n- New."


def test_an_empty_guide_gets_only_the_block():
    assert with_project_rules("", ["- A."]) == "Project rules\n- A."


BASE = "Context: A story. Translate every line the way ...\n\nRules"


def test_span_base_layout():
    s, e = context_span(BASE)
    assert BASE[s:e] == "A story."


def test_span_ends_before_translate_sentence_in_older_layout():
    guide = "Context: this is a work of fiction. Translate every line faithfully."
    s, e = context_span(guide)
    assert guide[s:e] == "this is a work of fiction."


def test_span_without_translate_sentence_runs_to_line_end():
    guide = "Context: A story.\nNext para"
    s, e = context_span(guide)
    assert guide[s:e] == "A story."


def test_span_stops_at_line_end_not_next_paragraph():
    guide = "Context: Old.\n\nTranslate every line ..."
    s, e = context_span(guide)
    assert guide[s:e] == "Old."
    assert with_context(guide, "New.").endswith("\n\nTranslate every line ...")


def test_span_none_without_context_line():
    assert context_span("Rules\n- a") is None


def test_with_context_replaces_span_and_keeps_rest():
    out = with_context(BASE, "New premise.")
    assert out.startswith(
        "Context: This is the English localization of a fictional Japanese visual novel. New premise. Translate every line"
    )
    assert out.endswith("\n\nRules")


def test_with_context_prepends_when_missing():
    assert with_context("Rules", "X.") == f"Context: {CONTEXT_OPENING} X.\n\nRules"


def test_with_context_replaces_old_opening():
    guide = "Context: This is the English localization of a Japanese romance. Translate every line ..."
    assert with_context(guide, "X.").count(CONTEXT_OPENING) == 1
    assert "romance" not in with_context(guide, "X.")


def test_empty_context_line_takes_the_premise_on_the_lines_under_it():
    guide = "Context:\nOld premise here.\n\nRules"
    s, e = context_span(guide)
    assert guide[s:e] == "Old premise here."
    assert with_context(guide, "NEW.") == f"Context: {CONTEXT_OPENING} NEW.\n\nRules"


def test_empty_context_line_before_a_blank_line_takes_nothing_from_the_next_block():
    guide = "Context:\n\nRules\n- a"
    s, e = context_span(guide)
    assert guide[s:e] == ""
    assert with_context(guide, "NEW.") == f"Context: {CONTEXT_OPENING} NEW.\n\nRules\n- a"


def test_with_context_writes_one_space_after_the_colon():
    guide = "Context:Old. Translate every line well."
    assert with_context(guide, "NEW.") == f"Context: {CONTEXT_OPENING} NEW. Translate every line well."
