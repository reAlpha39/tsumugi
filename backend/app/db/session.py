from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Base, Job

INTERRUPTED_STATUSES = ("running", "queued", "paused")


@cache
def open_db(db_path: Path) -> sessionmaker[Session]:
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    _fail_interrupted_jobs(maker)
    return maker


def _fail_interrupted_jobs(maker: sessionmaker[Session]) -> None:
    """Decision 15: jobs a dead server left running, queued or paused are failed."""
    with maker() as db:
        for job in db.query(Job).filter(Job.status.in_(INTERRUPTED_STATUSES)):
            job.status = "failed"
            job.finished_at = datetime.now(UTC)
            job.log.append({"line_ids": [], "error": "server restarted"})
        db.commit()
