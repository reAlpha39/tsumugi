import pytest

from app.characters import resolve_speakers
from app.db.models import AiResponse, Character, Line, ScriptFile
from app.engines.kirikiri.ks_parser import ParserConfig
from app.translation.chunker import (
    ContextLine,
    chunks_phrase,
    build_context,
    format_context,
    lines_json,
    make_chunks,
    select_lines,
    with_history,
)
from app.translation.names import characters_block
from app.translation.prompt import DEFAULT_TEMPLATES, VARIABLES, TemplateError, render, validate
from tests.fixtures import SAMPLE_CONFIG


def test_validate_rejects_unknown():
    validate("{{lines}} {{history}}")
    with pytest.raises(TemplateError, match="unknown variable: foo"):
        validate("{{foo}}")


def test_default_template_renders_all_vars():
    _, system, user = DEFAULT_TEMPLATES["draft"]
    out = render(user, {v: f"<{v}>" for v in VARIABLES})
    assert "<lines>" in out and "{{" not in out and "[[T0]]" in system


def test_render_does_not_expand_variables_inside_values():
    assert render("{{style_guide}}|{{lines}}", {"style_guide": "{{lines}}", "lines": "L"}) == "{{lines}}|L"


def test_selection_respects_lock_and_job_id(db, imported_lines, make_job):
    l = imported_lines
    l[0].status, l[1].status, l[3].status = "approved", "drafted", "accepted"
    job = make_job(stage="draft", options={})
    assert not {l[0], l[1], l[3]} & set(select_lines(db, job)[0])
    job2 = make_job(stage="draft", options={"include_drafted": True, "overwrite_reviewed": True})
    assert {l[0], l[1], l[3]} <= set(select_lines(db, job2)[0])
    job3 = make_job(stage="draft", options={"include_drafted": True})  # spec 11: include_drafted re-processes accepted lines
    assert l[3] in select_lines(db, job3)[0] and l[0] not in select_lines(db, job3)[0]
    db.add(AiResponse(job_id=job2.id, line_id=l[2].id, stage="draft", author="x", action="translated")); db.flush()
    assert l[2] not in select_lines(db, job2)[0]


def test_selection_never_takes_orphaned_and_filters_by_file(db, imported_lines, make_job):
    imported_lines[0].status = "orphaned"
    other = ScriptFile(relative_path="other.ks", source_sha256="x")
    db.add(other)
    db.flush()
    db.add(Line(file_id=other.id, ordinal=0, line_type="narration", source_raw="外", source_hash="h"))
    db.flush()
    everything = make_job(stage="draft", options={"include_drafted": True, "overwrite_reviewed": True})
    assert imported_lines[0] not in select_lines(db, everything)[0]
    scoped = make_job(stage="draft", options={})
    scoped.scope = {"file_ids": [other.id]}
    assert [x.source_raw for x in select_lines(db, scoped)[0]] == ["外"]


def test_selection_skips_a_source_that_no_longer_parses(db, many_lines, make_job):
    many_lines[0].source_raw = "[unclosed"
    lines, skipped = select_lines(db, make_job(stage="draft", options={}))
    ids = {x.id for x in lines}
    assert many_lines[0].id not in ids and many_lines[1].id in ids and skipped == 1


def test_chunks_and_context(db, many_lines):  # 75 lines in one file
    chunks = make_chunks(many_lines, 30)
    assert [len(c) for c in chunks] == [30, 30, 15]
    ctx = build_context(db, chunks[1], ParserConfig())
    assert len(ctx.history) == 10 and ctx.history[-1].id == chunks[0][-1].id and len(ctx.preview) == 3
    assert [c.id for c in ctx.lines] == [x.id for x in chunks[1]]
    assert ctx.preview[0].id == chunks[2][0].id


def test_chunks_are_per_file_and_ordered(db, many_lines):
    other = ScriptFile(relative_path="b.ks", source_sha256="x")
    db.add(other)
    db.flush()
    extra = Line(file_id=other.id, ordinal=0, line_type="narration", source_raw="外", source_hash="h")
    db.add(extra)
    db.flush()
    chunks = make_chunks([extra, *many_lines[::-1]], 100)
    assert [len(c) for c in chunks] == [75, 1] and chunks[0][0].ordinal == 0 and chunks[1] == [extra]


def test_context_is_masked_and_skips_orphans(db, imported_lines):
    l = imported_lines
    l[0].translation = '[voice storage="s01"]Stand back!'  # the same tag as the source's, so it masks to its placeholder
    l[3].status = "orphaned"
    ctx = build_context(db, [l[2]], SAMPLE_CONFIG)
    assert ctx.history == [
        ContextLine(l[0].id, "セイバー", "[[T0]]「シロウ、下がって！」", "[[T0]]Stand back!"),
        ContextLine(l[1].id, None, "夜の聖《せい》杯戦争が始まる。もう戻れない。", None),
    ]
    assert [c.id for c in ctx.preview] == [l[4].id, l[5].id, l[6].id]  # the orphan is skipped
    assert ctx.lines == [ContextLine(l[2].id, None, "戦う", None)]


def test_a_chunks_own_lines_carry_the_character_id_as_of_the_chunk_not_the_selection(db, imported_lines):
    rin_line = next(line for line in imported_lines if line.speaker_raw == "リン")  # the body never says リン
    chunk = [rin_line]
    db.expunge(rin_line)  # the job selected it in a session that has closed, before any character held リン
    rin = Character(name_jp="凛", name_en="Rin", aliases=["リン"])
    db.add(rin)
    db.flush()
    resolve_speakers(db)

    ctx = build_context(db, chunk, SAMPLE_CONFIG)

    assert [line.character_id for line in ctx.lines] == [rin.id]
    assert characters_block(db, ctx) == "- 凛 → Rin"


def test_context_leaves_out_neighbours_that_no_longer_parse(db, many_lines):
    many_lines[29].source_raw = "[unclosed"
    ctx = build_context(db, many_lines[30:60], ParserConfig())
    assert len(ctx.history) == 9 and many_lines[29].id not in {c.id for c in ctx.history}


def test_format_context():
    assert format_context([ContextLine(1, "Saber", "「x」", '"X"'), ContextLine(2, None, "y", None)], True) == \
        'Saber: 「x」\n→ "X"\ny'
    assert format_context([ContextLine(1, "Saber", "「x」", '"X"')], False) == "Saber: 「x」"


def test_lines_json():
    assert lines_json([ContextLine(7, None, "日本", None)]) == '[{"id": "7", "speaker": null, "text": "日本"}]'


def test_with_history_keeps_the_last_lines():
    from app.translation.chunker import ChunkContext

    history = [ContextLine(i, None, f"text {i}", None) for i in range(1, 11)]
    lines = [ContextLine(11, None, "cur", None)]
    preview = [ContextLine(12, None, "prev", None)]
    ctx = ChunkContext(history=history, lines=lines, preview=preview)

    c4 = with_history(ctx, 4)
    assert [x.id for x in c4.history] == [7, 8, 9, 10]
    assert c4.lines == ctx.lines
    assert c4.preview == ctx.preview

    c0 = with_history(ctx, 0)
    assert c0.history == []
    assert c0.lines == ctx.lines
    assert c0.preview == ctx.preview

    cn = with_history(ctx, None)
    assert [x.id for x in cn.history] == list(range(1, 11))
    assert cn.lines == ctx.lines
    assert cn.preview == ctx.preview

    # Input unchanged
    assert len(ctx.history) == 10
    assert [x.id for x in ctx.history] == list(range(1, 11))



def test_build_context_takes_history_and_preview_sizes(db, many_lines):
    chunk = many_lines[30:35]
    ctx = build_context(db, chunk, ParserConfig(), history_lines=20, preview_lines=7)
    assert [c.id for c in ctx.history] == [x.id for x in many_lines[10:30]]
    assert [c.id for c in ctx.preview] == [x.id for x in many_lines[35:42]]


def test_build_context_defaults_stay_ten_and_three(db, many_lines):
    ctx = build_context(db, many_lines[30:35], ParserConfig())
    assert len(ctx.history) == 10 and len(ctx.preview) == 3


@pytest.mark.parametrize("count, size, text", [
    (1, 30, "1 chunk"), (4, 1, "4 chunks"), (15, 8, "15 chunks of up to 8 lines"),
])
def test_chunks_phrase(count, size, text):
    assert chunks_phrase(count, size) == text


def _without(lines, held):
    return [line for line in lines if (line.file_id, line.ordinal) not in held]


@pytest.mark.parametrize("count, sizes", [(9, [21]), (10, [5, 15])])
def test_ten_held_lines_end_a_chunk(many_lines, count, sizes):
    held = {(many_lines[0].file_id, n) for n in range(5, 5 + count)}
    assert [len(c) for c in make_chunks(_without(many_lines[:30], held), 30, held)] == sizes


def test_a_chunk_after_a_held_scene_fills_up_again(many_lines):
    held = {(many_lines[0].file_id, n) for n in range(10, 20)}
    chunks = make_chunks(_without(many_lines, held), 30, held)
    assert [(c[0].ordinal, c[-1].ordinal) for c in chunks] == [(0, 9), (20, 49), (50, 74)]


def test_held_lines_of_another_file_do_not_count(many_lines):
    held = {(many_lines[0].file_id + 1, n) for n in range(75)}
    assert make_chunks(many_lines, 30, held) == make_chunks(many_lines, 30)
