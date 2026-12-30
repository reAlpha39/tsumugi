"""Line selection for a job, chunking, and the history/preview context around a chunk."""

import json
from collections.abc import Collection
from dataclasses import dataclass, replace
from itertools import groupby

from sqlalchemy.orm import Session

from app.db.models import AiResponse, Job, Line, Project
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig
from app.engines.kirikiri.tags import mask, mask_for_line, mask_translation
from app.importer import ORPHANED
from app.projects import parser_config

CHUNK_SIZE = 30
HELD_GAP = 10  # this many held lines between two selected ones end a chunk: the model would not see the gap
HISTORY_LINES = 10
PREVIEW_LINES = 3
# Fluency since the stacked pilot (docs/superpowers/specs/2026-11-30-stack-defaults-design.md): a capped number of lines
# per call, whatever the runner's Lines per call, with 15 lines of context on each side. 10 since the 2026-12-10 pilot
# (docs/records/2026-12-10-fluency-unit10-results.md): no worse than 5 in the owner's read and the meaning gate, half the calls.
FLUENCY_LINES = 10
FLUENCY_HISTORY = 15
FLUENCY_PREVIEW = 15


@dataclass(frozen=True)
class ContextLine:
    id: int
    speaker: str | None
    source: str  # masked view
    translation: str | None  # masked view
    character_id: int | None = None  # Line.character_id: who the speaker resolved to


@dataclass(frozen=True)
class ChunkContext:
    history: list[ContextLine]
    lines: list[ContextLine]
    preview: list[ContextLine]


def _parses(line: Line, config: ParserConfig) -> bool:
    try:
        mask(line.source_raw, config)
    except ParseError:  # parser_config changed since the import; QC reports "Re-import needed"
        return False
    return True


def draft_statuses(options: dict) -> list[str]:
    """The statuses of the lines Draft takes."""
    statuses = ["untranslated"]
    if options.get("include_drafted"):
        statuses += ["drafted", "accepted"]
    if options.get("overwrite_reviewed"):
        statuses += ["reviewed", "approved"]
    return statuses


def select_lines(db: Session, job: Job) -> tuple[list[Line], int]:
    """The lines a draft job still has to do (the only stage in M1), in file and ordinal order, and how many
    were skipped: a line whose source no longer parses with the project's config is left out rather than
    failing the job."""
    if job.stage != "draft":
        raise ValueError(f"unsupported stage: {job.stage}")
    done = db.query(AiResponse.line_id).filter(AiResponse.job_id == job.id)
    query = db.query(Line).filter(Line.status.in_(draft_statuses(job.options)), Line.id.not_in(done))
    if (file_ids := job.scope.get("file_ids")) is not None:
        query = query.filter(Line.file_id.in_(file_ids))
    config = parser_config(db.query(Project).one())
    candidates = query.order_by(Line.file_id, Line.ordinal).all()
    lines = [line for line in candidates if _parses(line, config)]
    return lines, len(candidates) - len(lines)


def chunks_phrase(count: int, size: int) -> str:
    if count == 1:
        return "1 chunk"
    if size == 1:
        return f"{count} chunks"
    return f"{count} chunks of up to {size} lines"


def make_chunks(
    lines: list[Line], size: int = CHUNK_SIZE, held: Collection[tuple[int, int]] = ()
) -> list[list[Line]]:
    """Chunks of one file each, up to `size` lines. `held` is the (file_id, ordinal) of the lines a run holds back."""
    spots = set(held)
    ordered = sorted(lines, key=lambda line: (line.file_id, line.ordinal))
    chunks: list[list[Line]] = []
    for file_id, group in groupby(ordered, key=lambda line: line.file_id):
        chunk: list[Line] = []
        for line in group:
            if chunk and (
                len(chunk) == size
                or sum((file_id, n) in spots for n in range(chunk[-1].ordinal + 1, line.ordinal)) >= HELD_GAP
            ):
                chunks.append(chunk)
                chunk = []
            chunk.append(line)
        chunks.append(chunk)
    return chunks


def context_line(line: Line, config: ParserConfig, *, engine: str = 'kirikiri') -> ContextLine:
    masked = mask_for_line(line, config, engine=engine)
    translation = None if line.translation is None else mask_translation(line.translation, masked)
    return ContextLine(line.id, line.speaker_raw, masked.view, translation, line.character_id)


def build_context(
    db: Session,
    chunk: list[Line],
    config: ParserConfig,
    *,
    engine: str = 'kirikiri',
    history_lines: int = HISTORY_LINES,
    preview_lines: int = PREVIEW_LINES,
) -> ChunkContext:
    """History and preview come from the chunk's file, never orphaned, up to history_lines before and preview_lines
    after. A neighbour whose source no longer parses is left out; the chunk's own lines were checked by
    select_lines, so they must parse."""
    first, last = chunk[0], chunk[-1]
    neighbours = db.query(Line).filter(Line.file_id == first.file_id, Line.status != ORPHANED)
    before = neighbours.filter(Line.ordinal < first.ordinal).order_by(Line.ordinal.desc()).limit(history_lines)
    after = neighbours.filter(Line.ordinal > last.ordinal).order_by(Line.ordinal).limit(preview_lines)
    # The chunk's Line objects were selected when the job started: who each speaker is now (spec 2.5, an edit made
    # during a run applies from the next chunk) comes from the table.
    holders = dict(db.query(Line.id, Line.character_id).filter(Line.id.in_([line.id for line in chunk])))
    return ChunkContext(
        history=[context_line(line, config, engine=engine) for line in reversed(before.all()) if _parses(line, config)],
        lines=[replace(context_line(line, config, engine=engine), character_id=holders[line.id]) for line in chunk],
        preview=[context_line(line, config, engine=engine) for line in after if _parses(line, config)],
    )


def format_context(lines: list[ContextLine], with_translation: bool) -> str:
    out = []
    for line in lines:
        out.append(f"{line.speaker}: {line.source}" if line.speaker else line.source)
        if with_translation and line.translation:
            out.append(f"→ {line.translation}")
    return "\n".join(out)


def lines_json(lines: list[ContextLine]) -> str:
    return json.dumps(
        [{"id": str(line.id), "speaker": line.speaker, "text": line.source} for line in lines], ensure_ascii=False
    )


def with_history(context: ChunkContext, lines: int | None) -> ChunkContext:
    if lines is None:
        return context
    if lines == 0:
        return replace(context, history=[])
    return replace(context, history=context.history[-lines:])

