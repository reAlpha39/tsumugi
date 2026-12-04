from datetime import datetime, timedelta

from app.db.models import Line, PromptTemplate, Revision, ScriptFile
from app.translation.prompt import active_template, check_template
from app.translation.rereview_check import CHECK_STAGE, CheckCase, build_check_request, check_cases, check_decision
from app.translation.runners import Reply, RunnerResult, parse_reply

T0 = datetime(2026, 1, 1)


def _lines(db, n: int) -> list[Line]:
    script = ScriptFile(relative_path="a.ks", source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=f"行{i}", source_hash=f"h{i}",
             translation=f"en {i}")
        for i in range(n)
    ]
    db.add_all(lines)
    db.flush()
    return lines


def _history(db, line: Line, earlier: str, current: str, *stages: str) -> None:
    """draft(earlier), then one revision per stage; the last one holds `current`."""
    line.translation = current
    db.add(Revision(line_id=line.id, stage="draft", author="t", text=earlier, created_at=T0))
    for i, stage in enumerate(stages, 1):
        text = current if i == len(stages) else f"{current} step{i}"
        db.add(Revision(line_id=line.id, stage=stage, author="t", text=text, created_at=T0 + timedelta(seconds=i)))
    db.flush()


def _reply(action: str) -> Reply:
    return Reply("", "n" if action != "keep" else None, {"action": action})


def test_default_template_seeded_and_valid(db):
    template = active_template(db, CHECK_STAGE)
    assert db.query(PromptTemplate).filter_by(stage=CHECK_STAGE).one().name == "Default re-review check"
    check_template(CHECK_STAGE, template.system, template.user)
    assert "only when the rewrite has a material meaning error" in template.system
    assert "a lost or added hedge, softener, tone or emphasis" in template.system


def test_cases_only_fluency_changed_restore_flag_rewrite(db):
    a, b, c, d, e, f = _lines(db, 6)
    for line in (a, b, c, d):
        _history(db, line, f"early {line.ordinal}", f"late {line.ordinal}", "fluency")
    _history(db, e, "early e", "late e", "fluency", "autofix")
    _history(db, f, "early f", "late f", "autofix")
    replies = {
        a.id: _reply("restore"), b.id: _reply("flag"), c.id: Reply("x", None, {"action": "rewrite"}),
        d.id: _reply("keep"), e.id: _reply("restore"), f.id: _reply("restore"),
    }
    cases = check_cases(db, [a, b, c, d, e, f], replies)
    assert cases == [
        CheckCase(a.id, "early 0", "late 0"),
        CheckCase(b.id, "early 1", "late 1"),
        CheckCase(c.id, "early 2", "late 2"),
    ]


def test_request_has_scene_recall_and_line_block_but_no_review_note(db, project):
    lines = _lines(db, 40)
    target = lines[20]
    target.source_raw = "あの噛みついた時か"
    lines[2].source_raw = "噛みついた時の話"
    case = CheckCase(target.id, "He bit me then.", "That was when he bit me.")
    template = active_template(db, CHECK_STAGE)
    req = build_check_request(db, project, target, case, frozenset({lines[19].id}), template)
    assert "Earlier English: He bit me then." in req.user
    assert "Fluency rewrite: That was when he bit me." in req.user
    assert f"Line under review, id {target.id}:" in req.user
    assert ">> あの噛みついた時か" in req.user
    assert "噛みついた時の話\n      EN: en 2" in req.user  # recall
    assert "(English not shown)" in req.user
    assert req.line_ids == (target.id,)
    assert req.review and req.restore
    assert "{{" not in req.user and "{{" not in req.system


def test_decision_parses_keep_restore_flag_and_rejects_missing():
    ids = (7, 8, 9, 10)
    content = (
        '{"7": {"action": "keep", "note": "same meaning"}, "8": {"action": "restore", "note": "wrong speaker"},'
        ' "9": {"action": "restore"}, "10": {"action": "flag", "note": "both wrong"}}'
    )
    replies = parse_reply(content, ids, review=True, restore=True)
    result = RunnerResult(replies, None, None, None, "m")
    assert check_decision(result, 7) == ("keep", "same meaning")
    assert check_decision(result, 8) == ("restore", "wrong speaker")
    assert check_decision(result, 9) == (None, None)  # restore without a note is dropped by the parser
    assert check_decision(result, 10) == ("flag", "both wrong")
    assert check_decision(result, 99) == (None, None)
    assert check_decision(None, 7) == (None, None)
