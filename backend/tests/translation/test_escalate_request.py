from dataclasses import replace
import json
from pathlib import Path
import re

import pytest

from app.characters import resolve_speakers
from app.db.models import Character, GlossaryEntry, Line, Project, PromptTemplate, ScriptFile, TermNote
from app.engines.kirikiri.ks_parser import ParserConfig
from app.translation import escalate
from app.translation.earlier import RESTORE_BLOCK_INTRO
from app.translation.escalate import (
    ESCALATE_AFTER,
    ESCALATE_BEFORE,
    ESCALATE_GROUP_MAX_CHARS,
    ESCALATE_MIN_AFTER,
    ESCALATE_MIN_BEFORE,
    ESCALATE_PROMPT_BUDGET,
    ESCALATE_STEPS,
    ESCALATE_TOO_LONG,
    build_escalate_request,
    over_budget,
    runner_prompt_cap,
    window_caps,
)
from app.translation.agy_runner import MAX_PROMPT_CHARS, AgyRunner
from app.translation.ladder import Step
from app.translation.prompt import TemplateText
from tests.fakes import FakeRunner
from tests.fixtures import SAMPLE_CONFIG
from tests.translation.test_rejected_autofix import CANDIDATE, restored_line

TARGET = 200


def _file(db, count=260, width=0):
    """One file of drafted lines. Line i reads 行iii... in Japanese and Tiii... in English, so its ordinal can be found
    in a rendered prompt; `width` pads each of the two texts."""
    script = ScriptFile(relative_path="wide.ks", source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(
            file_id=script.id,
            ordinal=i,
            line_type="narration",
            source_raw=f"行{i:03d}" + "あ" * width,
            source_hash=f"h{i}",
            status="drafted",
            translation=f"T{i:03d}" + "x" * width,
        )
        for i in range(count)
    ]
    db.add_all(lines)
    db.flush()
    return lines


def _build(db, target, **kwargs):
    return build_escalate_request(db, db.query(Project).one(), [target], ParserConfig(), **kwargs)


def _context_ordinals(request):
    """The ordinals of the history lines and then the preview lines in the rendered user prompt."""
    return [int(n) for n in re.findall(r"→ T(\d{3})", request.user)]


def _cost(width):
    return len(f"行000{'あ' * width}\n→ T000{'x' * width}") + 1


# --- constants ---


def test_constants():
    assert (ESCALATE_BEFORE, ESCALATE_AFTER) == (150, 50)
    assert (ESCALATE_MIN_BEFORE, ESCALATE_MIN_AFTER) == (10, 3)
    assert ESCALATE_PROMPT_BUDGET == 28_500
    assert "even with 10 lines before and 3 after" in ESCALATE_TOO_LONG
    assert "shorten the style guide or the glossary" in ESCALATE_TOO_LONG


def test_steps():
    assert ESCALATE_STEPS == (
        Step("50 lines before and 16 after", 50, True),
        Step("10 lines before and 3 after", 10, True),
        Step("10 lines before and 3 after and no characters block", 10, False),
        Step("3 lines before and 0 after", 3, True, "(Answered with 3 lines before and 0 after.)"),
        Step("no context and no characters block", 0, False, "(Answered with no context.)"),
    )

    assert all(step.answered_with is None for step in ESCALATE_STEPS[:3])


@pytest.mark.parametrize(
    ("history_lines", "caps"),
    [(None, (150, 50)), (50, (50, 16)), (10, (10, 3)), (300, (300, 50)), (4, (4, 0)), (3, (3, 0)), (0, (0, 0))],
)
def test_window_caps(history_lines, caps):
    assert window_caps(history_lines) == caps


# --- the request ---


def test_the_lines_json_holds_the_masked_target_with_its_flags_and_issues(db, imported_lines):
    line = imported_lines[0]  # セイバー: [[T0]]「シロウ、下がって！」
    line.status = "drafted"
    line.translation = '[voice storage="s01"]Stand back!'
    line.flags = [{"stage": "review", "author": "agy", "note": "who is he?", "at": "2026-01-01"}]
    line.qc_issues = [{"rule": "BOX_OVERFLOW", "severity": "warning", "message": "Too long for box"}]
    project = db.query(Project).one()
    project.chars_per_line, project.lines_per_box = 46, 3

    request = build_escalate_request(db, project, [line], SAMPLE_CONFIG)

    (item,) = json.loads(re.search(r"^\[\{.*\}\]$", request.user, re.M).group(0))
    assert item == {
        "id": str(line.id),
        "speaker": "セイバー",
        "text": "[[T0]]「シロウ、下がって！」",
        "draft": "[[T0]]Stand back!",
        "flags": [{"stage": "review", "author": "agy", "note": "who is he?"}],
        "issues": [{"label": "Too long for box", "message": "Too long for box"}],
    }
    assert "46 characters per row, 3 rows" in request.user
    assert request.line_ids == (line.id,)
    assert request.review is True and request.note_optional is True


def test_a_line_with_no_flags_or_issues_sends_empty_lists(db):
    target = _file(db, 5)[2]
    (item,) = json.loads(re.search(r"^\[\{.*\}\]$", _build(db, target).user, re.M).group(0))
    assert item["flags"] == [] and item["issues"] == []
    assert "term_notes" not in item


def test_escalate_line_carries_term_notes(db, imported_lines):
    line = imported_lines[0]
    line.status, line.translation = "drafted", "Atashi-chan-sama arrives."
    entry = GlossaryEntry(id=12, source_term="あたしちゃん様", target_term="Atashi-chan-sama")
    db.add(entry)
    db.flush()
    db.add(TermNote(entry_id=entry.id, line_id=line.id, note="a boast here"))
    db.flush()
    (item,) = json.loads(re.search(r"^\[\{.*\}\]$", _build(db, line).user, re.M).group(0))
    assert item["term_notes"] == [{"entry": 12, "note": "a boast here"}]


def test_a_wide_window_lists_150_before_and_50_after_in_reading_order(db):
    target = _file(db)[TARGET]

    request = _build(db, target)

    assert request.window == (150, 50)
    ordinals = _context_ordinals(request)
    assert ordinals == list(range(50, 200)) + list(range(201, 251))


def test_the_window_stops_at_the_start_of_the_file(db):
    target = _file(db)[3]
    assert _build(db, target).window == (3, 50)


def test_the_window_stops_at_the_end_of_the_file(db):
    target = _file(db, 120)[100]
    assert _build(db, target).window == (100, 19)


def test_an_orphaned_neighbour_is_left_out(db):
    lines = _file(db)
    lines[199].status = "orphaned"
    request = _build(db, lines[TARGET])
    assert 199 not in _context_ordinals(request)
    assert request.window == (150, 50)  # the history reaches one line further back


def test_a_neighbour_whose_source_no_longer_parses_is_left_out(db):
    lines = _file(db)
    lines[201].source_raw = "[unclosed"
    request = _build(db, lines[TARGET])
    assert 201 not in _context_ordinals(request)
    assert request.window == (150, 49)


def test_neighbours_from_another_file_are_never_sent(db):
    lines = _file(db, 5)
    other = ScriptFile(relative_path="other.ks", source_sha256="y")
    db.add(other)
    db.flush()
    db.add(Line(file_id=other.id, ordinal=9, line_type="narration", source_raw="他", source_hash="z", translation="Tother"))
    db.flush()
    assert "Tother" not in _build(db, lines[2]).user


def test_history_lines_50_gives_the_50_16_window(db):
    target = _file(db)[TARGET]
    request = _build(db, target, history_lines=50)
    assert request.window == (50, 16)
    assert _context_ordinals(request) == list(range(150, 200)) + list(range(201, 217))


def test_characters_false_leaves_the_characters_block_empty(db, imported_lines):
    line = imported_lines[0]
    line.status, line.translation = "drafted", "Stand back!"
    db.add(Character(name_jp="セイバー", name_en="Saber"))
    db.flush()
    resolve_speakers(db)
    project = db.query(Project).one()

    with_block = build_escalate_request(db, project, [line], SAMPLE_CONFIG)
    without = build_escalate_request(db, project, [line], SAMPLE_CONFIG, characters=False)

    assert "セイバー → Saber" in with_block.user
    assert "Characters:\n(none)" in without.user and "セイバー → Saber" not in without.user


def test_a_custom_template_without_box_or_preview_still_renders(db):
    target = _file(db, 20)[10]
    db.query(PromptTemplate).filter_by(stage="escalate").update(
        {"system_prompt": "System {{style_guide}}", "user_prompt_template": "Check {{lines}}"}
    )
    request = _build(db, target)
    assert request.user.startswith("Check [{") and request.system == "System "


def test_a_step_window_under_the_floor_is_never_trimmed(db):
    target = _file(db)[TARGET]
    db.query(Project).one().style_guide = "x" * ESCALATE_PROMPT_BUDGET

    three = _build(db, target, history_lines=3)
    none = _build(db, target, history_lines=0, characters=False)

    assert _build(db, target, history_lines=10).window == (10, 3)
    assert over_budget(three)
    assert three.window == (3, 0)
    assert none.window == (0, 0)
    assert "Characters:\n(none)" in none.user


# --- the budget ---


def test_a_prompt_that_does_not_fit_loses_the_farthest_before_lines_first(db):
    target = _file(db, width=194)[TARGET]  # about 400 characters a context line

    request = _build(db, target)

    assert request.prompt_chars <= ESCALATE_PROMPT_BUDGET
    assert request.window[1] == 50 and 10 <= request.window[0] < 150
    ordinals = _context_ordinals(request)
    before = [n for n in ordinals if n < TARGET]
    assert before == list(range(TARGET - request.window[0], TARGET))  # the nearest ones
    assert ESCALATE_PROMPT_BUDGET - request.prompt_chars < _cost(194)  # one more would not have fitted
    assert not over_budget(request)


def test_when_ten_before_and_fifty_after_do_not_fit_the_farthest_after_lines_go(db):
    target = _file(db, width=300)[TARGET]

    request = _build(db, target)

    assert request.prompt_chars <= ESCALATE_PROMPT_BUDGET
    assert request.window[0] == 10 and 3 <= request.window[1] < 50
    after = [n for n in _context_ordinals(request) if n > TARGET]
    assert after == list(range(TARGET + 1, TARGET + 1 + request.window[1]))  # the nearest ones
    assert not over_budget(request)


@pytest.mark.parametrize("history_lines", [None, 50, 10, 0])
def test_a_prompt_over_budget_at_the_floor_is_built_and_reported(db, history_lines):
    target = _file(db, width=16_000 if history_lines == 0 else 2_500)[TARGET]

    request = _build(db, target, history_lines=history_lines)  # never raises

    assert request.window == ((0, 0) if history_lines == 0 else (10, 3))
    assert over_budget(request)


def test_over_budget_is_a_strict_limit(db):
    target = _file(db, 5)[2]
    request = _build(db, target)
    assert not over_budget(request)
    assert not over_budget(type(request)(system="x" * (ESCALATE_PROMPT_BUDGET - 2), user="", line_ids=(1,)))
    assert over_budget(type(request)(system="x" * (ESCALATE_PROMPT_BUDGET - 1), user="", line_ids=(1,)))


def test_a_blocked_flag_is_never_sent(db):
    target = _file(db, 5)[2]
    target.flags = [
        {"stage": "review", "author": "agent", "note": "check"},
        {"stage": "escalate", "kind": "blocked", "author": "agent", "note": "blocked"},
    ]
    (item,) = json.loads(re.search(r"^\[\{.*\}\]$", _build(db, target).user, re.M).group(0))
    assert item["flags"] == [{"stage": "review", "author": "agent", "note": "check"}]


def test_an_escalate_flag_without_a_kind_is_still_sent(db):
    target = _file(db, 5)[2]
    target.flags = [{"stage": "escalate", "author": "agent", "note": "still ambiguous"}]
    (item,) = json.loads(re.search(r"^\[\{.*\}\]$", _build(db, target).user, re.M).group(0))
    assert item["flags"] == [{"stage": "escalate", "author": "agent", "note": "still ambiguous"}]


def test_the_judge_slot_swaps_new_form_for_ask(db, imported_lines):
    line = imported_lines[0]
    line.status, line.translation = "drafted", "Stand back!"
    project = db.query(Project).one()
    off = build_escalate_request(db, project, [line], SAMPLE_CONFIG)
    on = build_escalate_request(db, project, [line], SAMPLE_CONFIG, judge_on=True)
    assert 'Include optional "new_form"' in off.user and '"ask"' not in off.user
    assert '"ask": {"entry": <id>' in on.user and 'Include optional "new_form"' not in on.user
    assert "{{" not in on.user


def test_the_escalate_glossary_shows_a_fixed_entrys_id_only_with_the_judge_on(db, imported_lines):
    line = imported_lines[0]
    line.status, line.translation = "drafted", "Stand back!"
    entry = GlossaryEntry(source_term="下がって", target_term="back off")
    db.add(entry)
    db.flush()
    project = db.query(Project).one()
    off = build_escalate_request(db, project, [line], SAMPLE_CONFIG)
    on = build_escalate_request(db, project, [line], SAMPLE_CONFIG, judge_on=True)
    assert "下がって → back off\n" in off.user and "fixed]" not in off.user
    assert f"下がって → back off [entry {entry.id}, fixed]" in on.user


# --- restore block ---


def test_escalate_request_carries_the_restore_block(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        request = _build(db, line)
        assert RESTORE_BLOCK_INTRO in request.user
        entries = json.loads(request.user[request.user.index(RESTORE_BLOCK_INTRO) + len(RESTORE_BLOCK_INTRO):].splitlines()[0])
        assert entries == [{"id": str(line.id), "rejected_candidate": CANDIDATE, "review_note": "Use the descriptive noun."}]


def test_escalate_request_without_a_restore_is_unchanged(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "A plain line."
        assert RESTORE_BLOCK_INTRO not in _build(db, line).user


def test_escalate_budget_counts_the_block(ctx_with_lines, monkeypatch):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = restored_line(db, lines[1].id)
        db.add_all(
            Line(file_id=line.file_id, ordinal=1000 + i, line_type="narration", source_raw=f"後{i:03d}",
                 source_hash=f"p{i}", status="drafted", translation=f"P{i:03d}" + "x" * 200)
            for i in range(20)
        )
        db.flush()
        monkeypatch.setattr(escalate, "ESCALATE_PROMPT_BUDGET", 10**9)
        monkeypatch.setattr(escalate, "restore_block", lambda *args, **kwargs: "")
        no_block = _build(db, line)
        assert no_block.window[1] > ESCALATE_MIN_AFTER
        budget = no_block.prompt_chars + 30  # slack: the per-line cost estimate runs a character high
        monkeypatch.setattr(escalate, "ESCALATE_PROMPT_BUDGET", budget)
        assert _build(db, line).window == no_block.window  # just fits without the block
        monkeypatch.undo()
        monkeypatch.setattr(escalate, "ESCALATE_PROMPT_BUDGET", budget)
        with_block = _build(db, line)
        assert with_block.window[1] < no_block.window[1]
        assert with_block.prompt_chars <= budget


def test_the_box_is_the_lines_own_at_its_font_size(db, imported_lines):
    line = imported_lines[0]
    line.status, line.font_size = "drafted", 45
    project = db.query(Project).one()
    project.chars_per_line, project.lines_per_box = 48, 3
    project.parser_config = {**(project.parser_config or {}), "bgi_default_font_size": 36}

    request = build_escalate_request(db, project, [line], replace(SAMPLE_CONFIG, bgi_default_font_size=36))

    assert "38 characters per row, 2 rows" in request.user
    line.font_size = None
    request = build_escalate_request(db, project, [line], replace(SAMPLE_CONFIG, bgi_default_font_size=36))
    assert "48 characters per row, 3 rows" in request.user


# --- grouped requests ---

GOLDEN = Path(__file__).parent / "fixtures" / "escalate-one-line-golden.json"
GROUP = (10, 14, 18)


def _golden_target(db):
    """The fixture tests/translation/fixtures/escalate-one-line-golden.json was recorded from, at 781e0e4f."""
    target = _file(db, 260)[TARGET]
    target.flags = [{"stage": "review", "author": "agy", "note": "who is he?"}]
    target.qc_issues = [{"rule": "BOX_OVERFLOW", "severity": "warning", "message": "Too long for box"}]
    return target


def _group(db, lines, ordinals=GROUP, **kwargs):
    return build_escalate_request(db, db.query(Project).one(), [lines[i] for i in ordinals], ParserConfig(), **kwargs)


def _items(request):
    return json.loads(re.search(r"^\[\{.*\}\]$", request.user, re.M).group(0))


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"capped": True}, {"capped": False}, {"group_template": TemplateText("G {{style_guide}}", "G {{lines}} {{span}}")}],
)
def test_one_line_piece_is_byte_identical(db, kwargs):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))

    request = _build(db, _golden_target(db), **kwargs)

    assert {
        "system": request.system,
        "user": request.user,
        "line_ids": list(request.line_ids),
        "window": list(request.window),
        "response_schema": request.response_schema,
    } == golden


def test_group_renders_span_marks_and_boxes(db):
    lines = _file(db, 60)
    project = db.query(Project).one()
    project.chars_per_line, project.lines_per_box = 46, 3

    request = _group(db, lines)

    ids = tuple(lines[i].id for i in GROUP)
    assert request.line_ids == ids
    for line_id in ids:
        assert request.user.count(f"[#{line_id}]") == 1
    for i in range(11, 18):
        if i not in GROUP:
            assert f"[#{lines[i].id}]" not in request.user
            assert f"行{i:03d}" in request.user  # context inside the span
    items = _items(request)
    assert [item["id"] for item in items] == [str(line_id) for line_id in ids]
    assert all(item["box"] == "46 characters per row, 3 rows" for item in items)
    assert set(json.loads(request.response_schema)["properties"]) == {str(line_id) for line_id in ids}


def test_group_carries_each_targets_restore_block(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        first = restored_line(db, lines[1].id)
        db.query(GlossaryEntry).delete()  # restored_line adds the same entry again
        second = restored_line(db, lines[3].id)
        request = build_escalate_request(db, db.query(Project).one(), [first, second], SAMPLE_CONFIG)
        entries = json.loads(request.user[request.user.index(RESTORE_BLOCK_INTRO) + len(RESTORE_BLOCK_INTRO):].splitlines()[0])
        assert [entry["id"] for entry in entries] == [str(first.id), str(second.id)]


def test_group_span_skips_lines_that_no_longer_parse(db):
    lines = _file(db, 60)
    lines[12].source_raw = "[unclosed"

    request = _group(db, lines)

    assert "unclosed" not in request.user and "T012" not in request.user
    assert "行011" in request.user and "行013" in request.user


def test_capped_group_fits_the_budget(db):
    lines = _file(db, 120, width=300)

    request = _group(db, lines, (60, 64, 68))

    assert request.prompt_chars <= ESCALATE_PROMPT_BUDGET
    assert request.window[0] == ESCALATE_MIN_BEFORE and ESCALATE_MIN_AFTER <= request.window[1] < 50
    ordinals = _context_ordinals(request)
    assert [n for n in ordinals if n < 60] == list(range(50, 60))  # the nearest before the first
    assert [n for n in ordinals if n > 68] == list(range(69, 69 + request.window[1]))  # the nearest after the last


def test_uncapped_group_keeps_a_single_lines_context(db):
    lines = _file(db, 400, width=194)
    one_line = _build(db, lines[TARGET])
    assert one_line.window[1] == 50 and ESCALATE_MIN_BEFORE < one_line.window[0] < 150  # the one line is trimmed

    request = _group(db, lines, (TARGET, TARGET + 4, TARGET + 8), capped=False)

    assert request.window == one_line.window
    assert ESCALATE_PROMPT_BUDGET < request.prompt_chars <= ESCALATE_GROUP_MAX_CHARS
    assert _group(db, lines, (TARGET, TARGET + 4, TARGET + 8)).window[0] < one_line.window[0]  # capped keeps less


def test_uncapped_group_room_counts_the_single_lines_characters_block(db):
    lines = _file(db, 400, width=194)
    lines[TARGET - 30].speaker_raw = "セイバー"
    db.add(Character(name_jp="セイバー", name_en="Saber", notes="n" * 3_000))
    db.flush()
    resolve_speakers(db)

    request = _group(db, lines, (TARGET, TARGET + 4), capped=False)

    assert request.window == _build(db, lines[TARGET]).window


def test_edited_single_template_governs_only_one_line_pieces(db):
    lines = _file(db, 60)
    db.query(PromptTemplate).filter_by(stage="escalate").update(
        {"system_prompt": "SINGLE {{style_guide}}", "user_prompt_template": "SINGLE {{lines}}"}
    )

    assert _build(db, lines[10]).system == "SINGLE "
    grouped = _group(db, lines)
    assert "SINGLE" not in grouped.system + grouped.user
    assert "Lines to decide:" in grouped.user


def test_group_template_override_reaches_grouped_pieces(db):
    lines = _file(db, 60)
    request = _group(db, lines, group_template=TemplateText("GROUPMARK {{style_guide}}", "U {{span}}\n{{lines}}"))
    assert request.system == "GROUPMARK " and request.user.startswith("U ")


def test_unknown_variable_in_group_template_raises(db):
    lines = _file(db, 60)
    with pytest.raises(KeyError):
        _group(db, lines, group_template=TemplateText("S", "{{nope}}"))


def test_agy_runner_reports_its_prompt_cap():
    assert AgyRunner.prompt_cap == MAX_PROMPT_CHARS
    assert runner_prompt_cap(FakeRunner()) is None


def test_a_groups_items_each_carry_their_own_box_at_their_font_size(db):
    lines = _file(db, 60)
    project = db.query(Project).one()
    project.chars_per_line, project.lines_per_box = 48, 3
    config = replace(ParserConfig(), bgi_default_font_size=36)
    lines[10].font_size = 45

    request = build_escalate_request(db, project, [lines[10], lines[14], lines[18]], config)

    boxes = {item["id"]: item["box"] for item in _items(request)}
    assert boxes[str(lines[10].id)] == "38 characters per row, 2 rows"  # as test_the_box_is_the_lines_own_at_its_font_size
    assert boxes[str(lines[14].id)] == boxes[str(lines[18].id)] == "48 characters per row, 3 rows"
