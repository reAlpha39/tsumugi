from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from sqlalchemy import create_engine, event, exists, insert, literal, select
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateColumn, Table

from app.characters import clear_stale_speaker_names, fill_name_parts
from app.db.models import Base, Job, PromptTemplate
from app.translation.prompt import DEFAULT_TEMPLATES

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
    _add_missing_columns(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    _migrate_character_names(maker)
    _seed_autofix_template(maker)
    _fail_interrupted_jobs(maker)
    return maker


def _add_missing_columns(engine: Engine) -> None:
    """create_all never alters an existing table, so a database an older build made gains new columns here."""
    prep = engine.dialect.identifier_preparer
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            name = prep.format_table(table)
            have = _table_columns(conn, table)
            for col in table.columns:
                if col.name in have:
                    continue
                if not col.nullable and col.server_default is None:
                    raise RuntimeError(f"cannot add NOT NULL column {table.name}.{col.name} to an existing database")
                ddl = CreateColumn(col).compile(dialect=engine.dialect)
                try:
                    conn.exec_driver_sql(f"ALTER TABLE {name} ADD COLUMN {ddl}")
                except OperationalError as exc:
                    # Another thread opening the same database added it between our read and this ALTER.
                    if "duplicate column name" not in str(exc.orig):
                        raise


def _table_columns(conn: Connection, table: Table) -> set[str]:
    name = conn.dialect.identifier_preparer.format_table(table)
    return {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({name})")}


def _migrate_character_names(maker: sessionmaker[Session]) -> None:
    """A database an older build made has English names without parts, and speaker names its import filled in
    that the given name now supplies: the parts are filled first, then the stale speaker names are cleared."""
    with maker() as db:
        fill_name_parts(db)
        clear_stale_speaker_names(db)
        db.commit()


def _seed_autofix_template(maker: sessionmaker[Session]) -> None:
    """An existing database an older build made has no active autofix template; seed one.
    A plain read first, so a database that has it is never write-locked (every open_db runs this). Then one
    INSERT ... SELECT ... WHERE NOT EXISTS, so threads opening the same database cannot both insert."""
    active = exists().where(PromptTemplate.stage == "autofix", PromptTemplate.is_active)
    with maker() as db:
        if db.scalar(select(active)):
            return
        name, system_prompt, user_prompt = DEFAULT_TEMPLATES["autofix"]
        row = select(literal("autofix"), literal(name), literal(system_prompt), literal(user_prompt), literal(True))
        columns = ["stage", "name", "system_prompt", "user_prompt_template", "is_active"]
        db.execute(insert(PromptTemplate).from_select(columns, row.where(~active)))
        db.commit()


def _fail_interrupted_jobs(maker: sessionmaker[Session]) -> None:
    """Decision 15: jobs a dead server left running, queued or paused are failed."""
    with maker() as db:
        for job in db.query(Job).filter(Job.status.in_(INTERRUPTED_STATUSES)):
            job.status = "failed"
            job.finished_at = datetime.now(UTC)
            job.log.append({"line_ids": [], "error": "server restarted"})
        db.commit()
