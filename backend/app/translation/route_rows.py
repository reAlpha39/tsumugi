"""What a Route review session hears about a script's lines, read from the database: the rows, the start with the story
so far, and what stopped a line. Nothing the content guard keeps from Codex is in any of it."""

import re
from collections import defaultdict
from collections.abc import Collection
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.characters import export_speaker
from app.db.models import Character, Line, Project
from app.engines.kirikiri.ks_parser import ParseError
from app.importer import ORPHANED
from app.projects import parser_config
from app.qc.rules import qc_label
from app.translation.chunker import context_line
from app.translation.escalate import BLOCKED_KIND
from app.translation.explicit import GuardRow, is_sexual, kept_out
from app.translation.route_prompt import CODEX_TOKENS, Row, Scripts, start_text, story_text, tokens
from app.translation.route_start import characters_text, glossary_text

FLAGGED_BY = {"draft": "Draft", "review": "Review", "fluency": "Fluency", "autofix": "Auto-fix", "escalate": "Escalate",
              "spot-check": "Your spot check"}
_REFUSED = re.compile(r"(?:Dropped (?P<lost>.+?)|New form refused: (?P<form>.+?)); proposed: (?P<text>.*)", re.DOTALL)
_LOST = re.compile(r"(?:^|, )(?:glossary term|standalone honorific|honorific|placeholder) ")
START_TOKENS = 100_000  # the longest start a session gets, Codex's own part included (tested: 99,519)
DOUBT = "an earlier step was not sure of this line"


class Place(NamedTuple):
    """Between two rows of a route: `row` rows of script `script` (its position in the route) stand before it."""

    script: int
    row: int


class Loaded(NamedTuple):
    scripts: Scripts
    lines: dict[int, Line]
    broken: frozenset[int]  # the lines whose source no longer parses: nothing can mask them, so they stay out


def load_rows(
    db: Session, project: Project, files: list[tuple[int, str]], *, ask: Collection[int] = (), guard: bool,
    skip: Collection[int] = (),
) -> Loaded:
    """Every live line of `files` (id and path), in that order, masked as Review's request masks them. The scripts in
    `skip` stay out whole."""
    config = parser_config(project)
    names = {c.id: export_speaker(c.speaker_en, c.given_en, c.name_en) for c in db.scalars(select(Character))}
    if guard:  # the row then shows the script's own tag, which `kept_out` judges
        names = {i: name for i, name in names.items() if name and not is_sexual(name)}
    live = select(Line).where(Line.file_id.in_([file_id for file_id, _ in files]), Line.status != ORPHANED)
    by_file: dict[int, list[Line]] = defaultdict(list)
    for line in db.scalars(live.order_by(Line.file_id, Line.ordinal)):
        by_file[line.file_id].append(line)
    broken: set[int] = set()

    def row(line: Line) -> Row:
        try:
            shown = context_line(line, config, engine=project.engine)
        except ParseError:
            broken.add(line.id)
            return Row(line.id, line.speaker_raw, None, "", None, ask=False, out=True)
        return Row(line.id, shown.speaker, names.get(line.character_id), shown.source.replace("\u3000", ""),
                   shown.translation, ask=line.id in ask, out=line.file_id in skip)

    scripts: Scripts = []
    for file_id, path in files:
        lines = by_file[file_id]
        rows = [row(line) for line in lines]
        if guard:  # also as sent: without its wide spaces, a row can hold a word that its script does not
            texts = [GuardRow(line.id, line.speaker_raw, line.source_raw, line.translation) for line in lines]
            sent = [GuardRow(shown.id, shown.speaker, shown.source, shown.english) for shown in rows]
            out = kept_out(path, texts) | kept_out(path, sent)
            rows = [shown._replace(out=shown.out or shown.id in out) for shown in rows]
        scripts.append((path, rows))
    return Loaded(scripts, {line.id: line for lines in by_file.values() for line in lines}, frozenset(broken))


def part(scripts: Scripts, start: Place, end: Place) -> Scripts:
    """The rows between two places; `scripts` begins with the one `start` is in."""
    return [
        (name, rows[start.row if at == start.script else 0:end.row if at == end.script else None])
        for at, (name, rows) in enumerate(scripts, start.script) if at <= end.script
    ]


def start_of(db: Session, project: Project, line_ids: frozenset[int], story: Scripts, *, guard: bool) -> str:
    """`line_ids` are the lines of all routes of the run, so every route of it is told of the same characters."""
    fixed = (project.style_guide or "", characters_text(db, line_ids, guard=guard), glossary_text(db, guard=guard))
    left = START_TOKENS - CODEX_TOKENS - tokens(start_text(*fixed, "."))
    return start_text(*fixed, story_text(story, left))


def why_stopped(line: Line, *, guard: bool) -> str:
    """For the session: the line's QC issues and what its flags say, in the words the closing message was tested with.
    A note can quote English, so the guard judges each text. A person reads `earlier_problem`."""
    texts = [issue.get("message") or qc_label(issue) for issue in line.qc_issues or []]
    texts += [flag.get("note") or DOUBT for flag in line.flags or [] if flag.get("kind") != BLOCKED_KIND]
    return "; ".join(dict.fromkeys(DOUBT if guard and is_sexual(text) else text for text in texts)) or DOUBT


def _flag_text(flag: dict) -> str:
    note, name = flag.get("note"), FLAGGED_BY.get(flag.get("stage"))
    if not note:
        return DOUBT
    if refused := _REFUSED.fullmatch(note):  # what `apply_fluency` writes when its guard stops a rewrite
        lost = " and ".join(f'"{word}"' for word in dict.fromkeys(_LOST.split(refused["lost"] or "")) if word)
        what = f"dropped {lost}, so it was refused" if lost else f"was refused ({refused['form']})"
        return f"Fluency's new English {what}: {refused['text']}"
    return note if name is None or note.startswith("Read-through") else f"{name} flagged it: {note}"


def earlier_problem(line: Line) -> str:
    """For a person: what stopped the line before Read-through looked at it again, and which step that was."""
    texts = [issue.get("message") or qc_label(issue) for issue in line.qc_issues or []]
    texts = [f"{text.removeprefix('Glossary: ')} (glossary)" if text.startswith("Glossary: ") else text for text in texts]
    return "; ".join(dict.fromkeys([*texts, *map(_flag_text, line.flags or [])])) or DOUBT
