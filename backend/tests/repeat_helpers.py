"""Scripts that repeat a scene, for the repeated-scene tests."""

from sqlalchemy.orm import Session

from app.db.models import Line, ScriptFile

SCENE = [f"場面{n}" for n in range(10)]


def add_script(db: Session, path: str, sources: list[str], *, speaker: str | None = None, **fields) -> list[int]:
    """One script whose lines hold `sources` in order; returns the line ids."""
    script = ScriptFile(relative_path=path, source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(file_id=script.id, ordinal=n, line_type="dialogue" if speaker else "narration", speaker_raw=speaker,
             source_raw=text, source_hash=f"h{n}", **fields)
        for n, text in enumerate(sources)
    ]
    db.add_all(lines)
    db.commit()
    return [line.id for line in lines]
