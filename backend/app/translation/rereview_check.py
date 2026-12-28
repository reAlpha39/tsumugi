"""Context for the re-review check: the scene around a line and a recall of earlier story lines.

Pure builders; the request that uses them is built elsewhere."""

import math
import re
from bisect import bisect_left, bisect_right
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Line, Project, ScriptFile
from app.projects import parser_config
from app.translation.chunker import build_context
from app.translation.earlier import earlier_text
from app.translation.names import characters_block, glossary_block
from app.translation.prompt import TemplateText, render
from app.translation.response_schemas import review_item, typed
from app.translation.runners import ChunkRequest, Reply, RunnerResult

SCENE_BEFORE = 15
SCENE_AFTER = 14
RECALL_TOP = 4
RECALL_POOL = 1500
CHECK_STAGE = "rereview_check"
CHECK_GROUP_STAGE = "rereview_check_group"
CHECK_GROUP_MAX = 8
CHECK_GROUP_SPAN = 80  # ordinals from the group's first line
_CHECKED_ACTIONS = ("restore", "flag", "rewrite")
_DECISIONS = ("keep", "restore", "flag")

_TAG = re.compile(r"\[[^\]]*\]|《[^》]*》")
_WORD = re.compile(r"[぀-ヿ㐀-䶿一-鿿々ー]")
_STRONG = re.compile(r"[゠-ヿ㐀-䶿一-鿿々]")
_NOT_SHOWN = "(English not shown)"


def bigrams(text: str) -> set[str]:
    """Character pairs of kana, kanji or katakana with at least one kanji or katakana; tags and readings dropped."""
    t = _TAG.sub("", text or "")
    return {
        t[i : i + 2]
        for i in range(len(t) - 1)
        if _WORD.match(t[i]) and _WORD.match(t[i + 1]) and (_STRONG.match(t[i]) or _STRONG.match(t[i + 1]))
    }


def _entry(line: Line, english: str, *, marker: str = "") -> str:
    speaker = f"{line.speaker_raw}: " if line.speaker_raw else ""
    return f"{marker}{speaker}{line.source_raw}\n      EN: {english}"


def _live(file_id: int):
    return select(Line).where(Line.file_id == file_id, Line.status != "orphaned")


def _scene_lines(db: Session, line: Line) -> list[Line]:
    base = _live(line.file_id)
    before = db.scalars(base.where(Line.ordinal < line.ordinal).order_by(Line.ordinal.desc()).limit(SCENE_BEFORE)).all()
    after = db.scalars(base.where(Line.ordinal > line.ordinal).order_by(Line.ordinal).limit(SCENE_AFTER)).all()
    return [*reversed(before), line, *after]


def scene_block(db: Session, line: Line, hidden: frozenset[int]) -> str:
    """The lines around `line` in its file, the target marked and its English withheld, `hidden` English withheld."""
    out = []
    for item in _scene_lines(db, line):
        if item.id == line.id:
            out.append(_entry(item, "(line under review)", marker=">> "))
        else:
            out.append(_entry(item, _NOT_SHOWN if item.id in hidden else item.translation or "", marker="   "))
    return "\n".join(out)


def _recall_entry(line: Line, hidden: frozenset[int]) -> str:
    return _entry(line, _NOT_SHOWN if line.id in hidden else line.translation or "")


def _recall_lines(db: Session, line: Line) -> list[Line]:
    """Up to RECALL_TOP earlier lines (before the scene window, this file and the previous one) ranked by the
    idf-weighted bigrams they share with `line`, in story order."""
    first = _scene_lines(db, line)[0].ordinal
    previous = db.scalar(select(func.max(ScriptFile.id)).where(ScriptFile.id < line.file_id))
    rows = db.scalars(
        select(Line)
        .where(Line.status != "orphaned")
        .where(((Line.file_id == line.file_id) & (Line.ordinal < first)) | (Line.file_id == previous))
        .order_by(Line.file_id, Line.ordinal)
    ).all()
    pool = rows[-RECALL_POOL:]
    target = bigrams(line.source_raw)
    shared = [(r, bigrams(r.source_raw) & target) for r in pool]
    df: dict[str, int] = {}
    for _, grams in shared:
        for g in grams:
            df[g] = df.get(g, 0) + 1
    n = len(pool) + 1
    scored = [(sum(math.log(n / (1 + df[g])) for g in grams), r) for r, grams in shared]
    top = sorted((s for s in scored if s[0] > 0), key=lambda s: -s[0])[:RECALL_TOP]
    return sorted((r for _, r in top), key=lambda r: (r.file_id, r.ordinal))


def recall_block(db: Session, line: Line, hidden: frozenset[int]) -> str:
    return "\n".join(_recall_entry(r, hidden) for r in _recall_lines(db, line)) or "(none)"


@dataclass(frozen=True)
class CheckCase:
    line_id: int
    earlier: str
    rewrite: str


def check_cases(
    db: Session, chunk: list[Line], replies: dict[int, Reply], *, ignore_reviews: bool = False,
    first_look: Collection[int] = (),
) -> list[CheckCase]:
    """The lines whose review answer was restore, flag or rewrite and whose only earlier change is Fluency's. None of
    those in first_look: their first review is not a doubt about Fluency's text."""
    cases = []
    for line in chunk:
        reply = replies.get(line.id)
        if line.id in first_look or reply is None or reply.extra.get("action") not in _CHECKED_ACTIONS:
            continue
        earlier = earlier_text(db, line, ignore_reviews=ignore_reviews)
        if earlier is not None and earlier.changed_by == "Fluency":
            cases.append(CheckCase(line.id, earlier.text, line.translation or ""))
    return cases


def group_cases(cases: list[CheckCase], by_id: dict[int, Line]) -> list[list[CheckCase]]:
    """The cases in story order, cut so one call never covers too many lines or too long a stretch of scene."""
    groups: list[list[CheckCase]] = []
    for case in sorted(cases, key=lambda c: by_id[c.line_id].ordinal):
        group = groups[-1] if groups else None
        if (
            group
            and len(group) < CHECK_GROUP_MAX
            and by_id[case.line_id].ordinal - by_id[group[0].line_id].ordinal <= CHECK_GROUP_SPAN
        ):
            group.append(case)
        else:
            groups.append([case])
    return groups


def _line_block(line: Line, case: CheckCase) -> str:
    return (
        f"Line under review, id {line.id}:\n"
        f"Speaker: {line.speaker_raw or '(narration)'}\n"
        f"Japanese: {line.source_raw}\n"
        f"Earlier English: {case.earlier}\n"
        f"Fluency rewrite: {case.rewrite}"
    )


def build_check_request(
    db: Session, project: Project, line: Line, case: CheckCase, hidden: frozenset[int], template: TemplateText
) -> ChunkRequest:
    context = build_context(db, [line], parser_config(project), engine=project.engine)
    values = {
        "characters": characters_block(db, context),
        "glossary": glossary_block(db, context),
        "recall": recall_block(db, line, hidden),
        "scene": scene_block(db, line, hidden),
        "lines": _line_block(line, case),
    }
    request = ChunkRequest(
        system=render(template.system, values),
        user=render(template.user, values),
        line_ids=(line.id,),
        review=True,
        restore=True,
    )
    return typed(request, review_item(restore=True, judge_on=False))


def _group_scene(db: Session, lines: list[Line], shown: list[Line], hidden: frozenset[int]) -> str:
    """The `shown` lines in story order, the group's own marked by id, "..." where live lines are left out."""
    own = {line.id for line in lines}
    live = db.scalars(_live(lines[0].file_id).with_only_columns(Line.ordinal).order_by(Line.ordinal)).all()
    out: list[str] = []
    last = None
    for item in shown:
        if last is not None and bisect_left(live, item.ordinal) > bisect_right(live, last):
            out.append("...")
        if item.id in own:
            out.append(_entry(item, "(line under review)", marker=f">> [#{item.id}] "))
        else:
            out.append(_entry(item, _NOT_SHOWN if item.id in hidden else item.translation or "", marker="   "))
        last = item.ordinal
    return "\n".join(out)


def build_check_group_request(
    db: Session,
    project: Project,
    lines: list[Line],
    cases: list[CheckCase],
    hidden: frozenset[int],
    template: TemplateText,
) -> ChunkRequest:
    """One request for several lines of a file; `lines` and `cases` are parallel and in story order."""
    by_id = {item.id: item for line in lines for item in _scene_lines(db, line)}
    shown = sorted(by_id.values(), key=lambda item: item.ordinal)
    recall: dict[int, Line] = {}
    for line in lines:
        recall.update({r.id: r for r in _recall_lines(db, line) if r.id not in by_id})
    context = build_context(db, lines, parser_config(project), engine=project.engine)
    values = {
        "characters": characters_block(db, context),
        "glossary": glossary_block(db, context),
        "recall": "\n".join(_recall_entry(r, hidden) for r in recall.values()) or "(none)",
        "scene": _group_scene(db, lines, shown, hidden),
        "lines": "\n\n".join(_line_block(line, case) for line, case in zip(lines, cases, strict=True)),
    }
    request = ChunkRequest(
        system=render(template.system, values),
        user=render(template.user, values),
        line_ids=tuple(line.id for line in lines),
        review=True,
        restore=True,
    )
    return typed(request, review_item(restore=True, judge_on=False))


def check_decision(result: RunnerResult | None, line_id: int) -> tuple[str | None, str | None]:
    """("keep" | "restore" | "flag", note) from the reply, or (None, None) when there is no valid entry."""
    reply = result.replies.get(line_id) if result else None
    action = reply.extra.get("action") if reply else None
    if action not in _DECISIONS:
        return None, None
    return action, reply.note
