"""Finds the scenes a game stores twice, and which untranslated lines are copies of another line."""

from collections.abc import Mapping, Sequence
from typing import NamedTuple

from sqlalchemy.orm import Session

from app.db.models import AiResponse, Line, Project, Revision
from app.importer import ORPHANED
from app.projects import parser_config
from app.qc.repair import with_hearts
from app.qc.rules import apply_qc, qc_env
from app.translation.chunker import _parses

MIN_RUN = 10
# The first copy's status, best first; any other status with English comes after these.
_RANK = {"approved": 0, "reviewed": 0, "accepted": 1, "drafted": 2}


class SceneLine(NamedTuple):
    id: int
    file_id: int
    key: tuple[str, str | None, str]  # line_type, speaker_raw, source_raw


class HeldLine(NamedTuple):
    file_id: int
    ordinal: int
    first_id: int


class Copied(NamedTuple):
    line_ids: list[int]
    accepted: int
    missing: list[int]  # copies whose first copy has no English


def repeat_groups(lines: Sequence[SceneLine]) -> list[list[int]]:
    """Groups of two or more ids of lines that sit in repeated runs, each in the order given, the groups ordered by
    their earliest line. `lines` holds each file's lines together."""
    parent = list(range(len(lines)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = i = parent[parent[i]]
        return i

    def link(a: int, b: int) -> None:
        low, high = sorted((root(a), root(b)))
        parent[high] = low

    first: dict[tuple, int] = {}
    for i in range(len(lines) - MIN_RUN + 1):
        if lines[i].file_id != lines[i + MIN_RUN - 1].file_id:
            continue
        j = first.setdefault(tuple(line.key for line in lines[i : i + MIN_RUN]), i)
        if j != i and (lines[j].file_id != lines[i].file_id or j + MIN_RUN <= i):
            for n in range(MIN_RUN):
                link(i + n, j + n)  # the lower index becomes the root
    groups: dict[int, list[int]] = {}
    for i, line in enumerate(lines):
        groups.setdefault(root(i), []).append(line.id)
    return [group for group in groups.values() if len(group) > 1]


def held_lines(db: Session, scope: dict) -> dict[int, HeldLine]:
    """Each untranslated line in scope that is a copy, by its id, in group order. The first copy is the best line with
    English anywhere in the project, else the earliest untranslated one in scope. A clean, unflagged draft outside
    the scope does not count: it is waiting for stages this run will not give it."""
    rows = (
        db.query(
            Line.id, Line.file_id, Line.ordinal, Line.line_type, Line.speaker_raw, Line.source_raw,
            Line.translation, Line.status, Line.qc_status, Line.flags,
        )
        .filter(Line.status != ORPHANED)
        .order_by(Line.file_id, Line.ordinal)
        .all()
    )
    by_id = {row.id: row for row in rows}
    file_ids = scope.get("file_ids")
    config = parser_config(db.query(Project).one())
    scene = [SceneLine(r.id, r.file_id, (r.line_type, r.speaker_raw, r.source_raw)) for r in rows]
    def unread(row) -> bool:
        return (file_ids is not None and row.file_id not in file_ids
                and row.status == "drafted" and row.qc_status == "clean" and not row.flags)

    held: dict[int, HeldLine] = {}
    for group in repeat_groups(scene):
        members = [by_id[line_id] for line_id in group]
        waiting = [r for r in members if r.status == "untranslated" and (file_ids is None or r.file_id in file_ids)]
        translated = [r for r in members if r.translation and not unread(r)]
        first = min(translated, key=lambda r: _RANK.get(r.status, len(_RANK)), default=None)
        if first is None and waiting:
            first = waiting[0]
        copies = [r for r in waiting if r.id != first.id]
        # A group shares one source_raw, so one parse check answers for all of it.
        if copies and _parses(db.get(Line, copies[0].id), config):
            held.update({r.id: HeldLine(r.file_id, r.ordinal, first.id) for r in copies})
    return held


def copy_repeats(db: Session, job_id: int, held: Mapping[int, HeldLine]) -> Copied:
    """Writes each first copy's English, with any heart it lost, into its held copies, with QC of their own. Does not
    commit."""
    config = parser_config(db.query(Project).one())
    env = qc_env(db)
    line_ids, missing, accepted = [], [], 0
    for line_id, copy in held.items():
        # populate_existing: accept_clean's bulk update leaves loaded lines with their old status
        first = db.get(Line, copy.first_id, populate_existing=True)
        if not first.translation:
            missing.append(line_id)
            continue
        line = db.get(Line, line_id)
        line.status = "drafted"
        line.flags = list(first.flags) if first.status == "drafted" else []
        # a dismissed box warning says nothing about a larger font
        line.qc_ignored = list(first.qc_ignored) if line.font_size == first.font_size else []
        line.translation = with_hearts(db, line, first.translation, config, env)
        apply_qc(line, config, env)
        if first.status in ("accepted", "reviewed", "approved") and line.qc_status == "clean":
            line.status = "accepted"
            accepted += 1
        revision = Revision(line_id=line_id, stage="tm", author="rule", job_id=job_id, text=line.translation)
        db.add(revision)
        db.flush()  # for revision.id
        db.add(AiResponse(line_id=line_id, job_id=job_id, stage="tm", author="rule", action="copied",
                          note=f"Copied from #{first.id}.", revision_id=revision.id))
        line_ids.append(line_id)
    db.flush()
    return Copied(line_ids, accepted, missing)
