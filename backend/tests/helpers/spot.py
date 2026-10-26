from sqlalchemy.orm import Session

from app.db.models import Line


def accept_all(db: Session) -> list[Line]:
    lines = db.query(Line).order_by(Line.ordinal).all()
    for line in lines:
        line.status = "accepted"
        line.translation = f"T{line.ordinal}"
    db.commit()
    return lines
