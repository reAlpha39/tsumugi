from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.characters import resolve_speakers
from app.core import proc as procs
from app.db.models import Character, GlossaryEntry, Job, Line, Project, Proposal, ScriptFile
from app.db.session import INTERRUPTED_STATUSES
from app.projects import ProjectContext
from app.translation.runners import ChunkRequest, Reply
from tests.fixtures import SAMPLE_CONFIG


def add_lines(db: Session, rows: Sequence[tuple[str, str, str | None]]) -> list[Line]:
    """Helper to populate script files and dialogue lines for prepare/setup tests."""
    files: dict[str, ScriptFile] = {}
    ordinals: dict[int, int] = defaultdict(int)
    lines: list[Line] = []

    for path, source, translation in rows:
        if path not in files:
            script = db.query(ScriptFile).filter_by(relative_path=path).first()
            if not script:
                script = ScriptFile(relative_path=path, source_sha256="test")
                db.add(script)
                db.flush()
                ordinals[script.id] = 0
            else:
                max_ord = db.query(func.max(Line.ordinal)).filter_by(file_id=script.id).scalar()
                ordinals[script.id] = (max_ord + 1) if max_ord is not None else 0
            files[path] = script

        script = files[path]
        ordinal = ordinals[script.id]
        ordinals[script.id] += 1

        line = Line(
            file_id=script.id,
            ordinal=ordinal,
            line_type="dialogue",
            source_raw=source,
            source_hash=f"h{len(lines)}",
            translation=translation,
            status="accepted" if translation is not None else "untranslated",
        )
        lines.append(line)
        db.add(line)

    db.flush()
    return lines


def term(i: int) -> str:
    """Two consecutive CJK characters from U+4E00 + 2*i."""
    return chr(0x4E00 + 2 * i) + chr(0x4E00 + 2 * i + 1)


def rows_for(n: int, translated: bool = False) -> list[tuple[str, str, str | None]]:
    """Each of n terms in 5 lines of one file, source f"{term(i)}の話", translation f"T{i}" when translated."""
    return [
        ("file1.ks", f"{term(i)}の話", f"T{i}" if translated else None)
        for i in range(n)
        for _ in range(5)
    ]


def stop_running(ctx: ProjectContext) -> None:
    """Sets every live job to cancelled in a new session, as the Stop route does."""
    with ctx.Session() as db:
        jobs = db.query(Job).filter(Job.status.in_(INTERRUPTED_STATUSES)).all()
        for j in jobs:
            j.status = "cancelled"
            procs.kill_owned((ctx.slug, j.id))
        db.commit()


def proposals(ctx: ProjectContext, kind: str | None = "glossary") -> dict[str, Proposal]:
    """All proposals keyed by key, optionally filtered by kind."""
    with ctx.Session() as db:
        q = db.query(Proposal)
        if kind is not None:
            q = q.filter(Proposal.kind == kind)
        props = q.all()
        db.expunge_all()
        return {p.key: p for p in props}


def propose_all(req: ChunkRequest) -> dict[int, Reply]:
    """Answers every candidate number with Reply(f"E{k}", f"why {k}", {"category": "concept"})."""
    return {k: Reply(f"E{k}", f"why {k}", {"category": "concept"}) for k in req.line_ids}


def propose_characters(req: ChunkRequest) -> dict[int, Reply]:
    """Answers every candidate number with Style and Name."""
    return {k: Reply(f"Style {k}.", f"why {k}", {"name": f"Name{k}"}) for k in req.line_ids}


def propose_style(req: ChunkRequest) -> dict[int, Reply]:
    """Answers candidate 1 with a revised style guide."""
    return {1: Reply("Revised guide.", "added a tense rule", {})}


def by_kind(
    *,
    glossary: Any = propose_all,
    character: Any = propose_characters,
    style: Any = propose_style,
) -> Any:
    """A runner answer that picks by the request's system prefix."""

    def answer(req: ChunkRequest) -> Any:
        if req.system.startswith("You help set up a glossary"):
            return glossary(req)
        if req.system.startswith("You help set up the characters"):
            return character(req)
        if req.system.startswith("You review the style guide"):
            return style(req)
        if req.system.startswith("You read the glossary notes"):  # a note that allows nothing beside the main wording
            return {k: Reply("ok", None, {"forms": []}) for k in req.line_ids}
        raise ValueError(f"Unknown system prefix in by_kind: {req.system[:50]}")

    return answer


def request_kinds(runner: Any) -> list[str]:
    """List of glossary, character or style_guide for each request, by system prefix."""
    kinds: list[str] = []
    for req in runner.requests:
        if req.system.startswith("You help set up a glossary"):
            kinds.append("glossary")
        elif req.system.startswith("You help set up the characters"):
            kinds.append("character")
        elif req.system.startswith("You review the style guide"):
            kinds.append("style_guide")
        else:
            kinds.append("unknown")
    return kinds


def set_style_guide(ctx: ProjectContext, text: str) -> None:
    with ctx.Session() as db:
        proj = db.get(Project, ctx.slug)
        if proj:
            proj.style_guide = text
            db.commit()


def seed_speakers(db: Session) -> None:
    add_character(db, "愛乃亜", name_en="Menoa")
    add_speaker_lines(db, "愛乃亜", 21)
    add_speaker_lines(db, "少女", 20)
    resolve_speakers(db)


def set_status(ctx: ProjectContext, key: str, status: str) -> None:
    with ctx.Session() as db:
        prop = db.query(Proposal).filter_by(key=key).first()
        if prop:
            prop.status = status
            db.commit()


def add_entry(ctx: ProjectContext, source_term: str, target_term: str = "") -> None:
    with ctx.Session() as db:
        db.add(GlossaryEntry(source_term=source_term, target_term=target_term))
        db.commit()


def run_prepare_job(
    ctx: ProjectContext,
    rows: Sequence[tuple[str, str, str | None]],
    runner: Any,
    options: dict | None = None,
    *,
    ask_style: bool = False,
    setup: Any = None,
    fallback: Any = None,
    judge: Any = None,
    context: Any = None,
) -> Job:
    """Sets parser_config to SAMPLE_CONFIG.to_dict(), adds lines and commits only when the project has no lines yet,
    creates a queued job with `options` (default {"prepare": True}), calls run_prepare, returns the reloaded job."""
    with ctx.Session() as db:
        proj = db.get(Project, ctx.slug)
        if proj:
            proj.parser_config = SAMPLE_CONFIG.to_dict()
        if db.query(Line).count() == 0:
            add_lines(db, rows)
            if setup is not None:
                setup(db)
        if not ask_style:
            has_guide = db.query(Proposal.id).filter(Proposal.kind == "style_guide").first() is not None
            if not has_guide:
                db.add(
                    Proposal(
                        kind="style_guide",
                        key="style_guide",
                        status="pending",
                        payload={"text": "", "based_on": "", "sample_line_ids": []},
                        note="ask_style=False seed",
                    )
                )
        job = Job(stage="prepare", options=options or {"prepare": True}, status="queued")
        db.add(job)
        db.commit()
        job_id = job.id

    from app.translation.prepare import run_prepare

    run_prepare(ctx, job_id, runner, fallback, judge=judge, context=context)

    with ctx.Session() as db:
        reloaded = db.get(Job, job_id)
        db.expunge_all()
        return reloaded


def seed(db_for: Any, slug: str, rows: Sequence[tuple[str, str] | tuple[str, str, int]]) -> dict[str, int]:
    """Glossary proposals from (key, status) or (key, status, term_lines) rows, inserted in the order given."""
    with db_for(slug) as db:
        line = db.query(Line).first()
        if not line:
            lines = add_lines(db, [("file1.ks", "甲の話", "A story of Kou.")])
            line = lines[0]
        line_id = line.id

        ids: dict[str, int] = {}
        for key, status, *term_lines in rows:
            prop = Proposal(
                kind="glossary",
                key=key,
                status=status,
                note=f"Note for {key}",
                payload={
                    "english": f"English_{key}",
                    "category": "concept",
                    "entry_note": f"Guidance for {key}",
                    "marker": "",
                    "evidence": {
                        "term_lines": term_lines[0] if term_lines else 1,
                        "form_lines": 1,
                    },
                    "sample_line_ids": [line_id],
                },
            )
            db.add(prop)
            db.flush()
            ids[key] = prop.id
        db.commit()
        return ids


def seed_character(
    db_for: Any,
    slug: str,
    key: str,
    status: str = "pending",
    *,
    is_new: bool = False,
    name: str = "",
    style: str = "Brisk.",
    line_count: int = 1,
) -> int:
    """Inserts a character proposal with Task 3 payload (including sample_line_ids) and returns its id."""
    with db_for(slug) as db:
        line = db.query(Line).first()
        if not line:
            lines = add_lines(db, [("file1.ks", f"{key}の話", f"A story of {key}.")])
            line = lines[0]
        line_id = line.id

        prop = Proposal(
            kind="character",
            key=key,
            status=status,
            note=f"Note for character {key}",
            payload={
                "name": name,
                "is_new": is_new,
                "style": style,
                "held": {
                    "name_en": "",
                    "gender": "",
                    "notes": "",
                },
                "line_count": line_count,
                "sample_line_ids": [line_id],
            },
        )
        db.add(prop)
        db.commit()
        return prop.id


def seed_style_guide(
    db_for: Any,
    slug: str,
    status: str = "pending",
    text: str = "Guide B",
    based_on: str = "",
) -> int:
    """Inserts a style guide proposal with Task 3 payload and returns its id."""
    with db_for(slug) as db:
        prop = Proposal(
            kind="style_guide",
            key="style_guide",
            status=status,
            note="Note for style guide",
            payload={
                "text": text,
                "based_on": based_on,
                "sample_line_ids": [],
            },
        )
        db.add(prop)
        db.commit()
        return prop.id


def add_glossary_entry(
    db_for: Any,
    slug: str,
    source_term: str,
    target_term: str = "x",
    category: str = "concept",
    notes: str = "",
) -> GlossaryEntry:
    with db_for(slug) as db:
        entry = GlossaryEntry(
            source_term=source_term,
            target_term=target_term,
            category=category,
            notes=notes,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry


def add_speaker_lines(
    db: Session,
    tag: str | None,
    n: int,
    *,
    translated: bool = False,
) -> list[Line]:
    script = db.query(ScriptFile).filter_by(relative_path="speakers.ks").first()
    if not script:
        script = ScriptFile(relative_path="speakers.ks", source_sha256="test")
        db.add(script)
        db.flush()

    max_ord = db.query(func.max(Line.ordinal)).filter_by(file_id=script.id).scalar()
    start_ord = (max_ord + 1) if max_ord is not None else 0

    lines: list[Line] = []
    for i in range(n):
        ordinal = start_ord + i
        line = Line(
            file_id=script.id,
            ordinal=ordinal,
            line_type="narration" if tag is None else "dialogue",
            speaker_raw=tag,
            source_raw=f"はい{i}。",
            source_hash=f"h_spk_{script.id}_{ordinal}_{i}",
            translation=f"Yes {i}." if translated else None,
            status="accepted" if translated else "untranslated",
        )
        lines.append(line)
        db.add(line)

    db.flush()
    return lines


def add_character(db: Session, name_jp: str, **fields: Any) -> Character:
    char = Character(name_jp=name_jp, **fields)
    db.add(char)
    db.flush()
    return char


def glossary_proposal(db: Session, key: str, **payload: Any) -> Proposal:
    full_payload = {
        "english": "Hyouji",
        "category": "concept",
        "entry_note": "",
        "marker": "",
        "evidence": {"term_lines": 1, "form_lines": 1},
        "sample_line_ids": [],
    }
    full_payload.update(payload)
    p = Proposal(
        kind="glossary",
        key=key,
        payload=full_payload,
        status="pending",
        note="Agent note",
    )
    db.add(p)
    db.flush()
    return p
