from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Line, ScriptFile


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
