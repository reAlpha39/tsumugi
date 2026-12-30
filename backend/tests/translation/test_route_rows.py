"""What a person reads about a line's earlier problem, in the note of Read-through's second look."""

import pytest

from app.db.models import Line
from app.translation.route_rows import earlier_problem
from tests.translation.test_fluency_apply import _rewrite


def flag(stage, note):
    return {"stage": stage, "author": "t", "note": note}


@pytest.mark.parametrize("flags, issues, shown", [
    ([], ["Glossary: 夜学 should be night school"], "夜学 should be night school (glossary)"),
    ([flag("fluency", "her or him?")], ["Too long"], "Too long; Fluency flagged it: her or him?"),
    ([flag("spot-check", "too stiff")], [], "Your spot check flagged it: too stiff"),
    ([flag("import", "odd")], [], "odd"),
    ([flag("review", "Read-through wanted a change but gave no new text.")], [],
     "Read-through wanted a change but gave no new text."),
    ([flag("fluency", None)], [], "an earlier step was not sure of this line"),
    ([], [], "an earlier step was not sure of this line"),
    ([flag("fluency", "Dropped glossary term Touko, honorific Touko-san; proposed: She, too; proposed: x")], [],
     'Fluency\'s new English dropped "Touko" and "Touko-san", so it was refused: She, too; proposed: x'),
    ([flag("fluency", "Dropped standalone honorific Senpai, placeholder [[T0]]; proposed: Hey!")], [],
     'Fluency\'s new English dropped "Senpai" and "[[T0]]", so it was refused: Hey!'),
    ([flag("fluency", "New form refused: the entry is fixed; proposed: Hey!")], [],
     "Fluency's new English was refused (the entry is fixed): Hey!"),
])
def test_the_earlier_problem_names_who_stopped_the_line(flags, issues, shown):
    line = Line(flags=flags, qc_issues=[{"rule": "X", "message": text, "severity": "warning"} for text in issues])
    assert earlier_problem(line) == shown


def test_it_reads_the_note_fluency_writes(ctx_with_lines):
    ctx, lines = ctx_with_lines
    with ctx.Session() as db:
        line = db.get(Line, lines[1].id)
        line.status, line.translation = "drafted", "Touko-san arrived today."
        db.commit()
        assert _rewrite(db, line, text="He arrived today.", glossary_targets=("Touko-san",)).action == "flagged"
        assert earlier_problem(line) == (
            'Fluency\'s new English dropped "Touko-san", so it was refused: He arrived today.')
