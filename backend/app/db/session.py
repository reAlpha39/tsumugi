import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic, sleep

from sqlalchemy import and_, create_engine, event, exists, insert, literal, or_, select, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateColumn, Table

from app.characters import clear_stale_speaker_names, fill_name_parts
from app.db.models import Base, GlossaryEntry, Job, Project, PromptTemplate
from app.project_paths import stored_extracted
from app.style_guide_history import migrate_style_proposals, seed_versions
from app.translation.prompt import (
    DEFAULT_TEMPLATES,
    REVIEW_SYSTEM_M3A,
    REVIEW_USER_M3A,
    DRAFT_SYSTEM_PRE_NARRATOR, DRAFT_SYSTEM_PRE_NOTES,
    DRAFT_USER, DRAFT_USER_PRE_NOTES, DRAFT_USER_PRE_QUOTES,
    ESCALATE_SYSTEM_PRE_JUDGE, ESCALATE_USER_PRE_JUDGE,
    FLUENCY_SYSTEM_PRE_JUDGE, FLUENCY_USER_PRE_JUDGE, FLUENCY_SYSTEM_PRE_SOURCE, FLUENCY_USER,
    REVIEW_SYSTEM_PRE_JUDGE, REVIEW_USER_PRE_JUDGE,
    FLUENCY_SYSTEM_PRE_NOTES, FLUENCY_USER_PRE_NOTES,
    ESCALATE_SYSTEM_PRE_NOTES, ESCALATE_USER_PRE_NOTES,
    AUTOFIX_SYSTEM_PRE_NOTES, AUTOFIX_SYSTEM_PRE_HONORIFICS, AUTOFIX_USER,
    JUDGE_SYSTEM_PRE_HONORIFICS, JUDGE_USER_PRE_HONORIFICS,
    REVIEW_SYSTEM_PRE_NOTES, REVIEW_SYSTEM_PRE_CERTAINTY, REVIEW_SYSTEM_PRE_STACK, FLUENCY_SYSTEM_PRE_STACK, REVIEW_USER_PRE_RESTORE_NOTE,
    REVIEW_SYSTEM_PRE_MATERIAL, REVIEW_USER_PRE_MATERIAL, REVIEW_SYSTEM_PRE_NARRATOR, REVIEW_USER,
    RUBY_RULE,
    RUBY_RULE_BEFORE_EMPHASIS,
)

INTERRUPTED_STATUSES = ("running", "queued", "paused")

# One lock per database file, so threads opening the same one run the open once and the rest get its result.
# ponytail: in-process only, so two server processes on one file rely on the retries below (create_all and WAL).
_open_locks: dict[Path, threading.Lock] = {}
_open_locks_guard = threading.Lock()
# Set by the server's entry point. Only the server may treat a job left running as one a dead server left behind:
# a side script that opens a live project must not fail the server's running job.
_server_process = False


def mark_server_process() -> None:
    global _server_process
    _server_process = True
_makers: dict[Path, sessionmaker[Session]] = {}

# Two processes opening one fresh file race each other's CREATE and journal-mode switch; both retry.
CREATE_ATTEMPTS = 8
WAL_RETRY_SECONDS = 0.05
WAL_DEADLINE_SECONDS = 10  # the open holds the per-path lock, so this is also the longest a request waits on it
# How long a statement waits for another writer before "database is locked". sqlite3's default 5 s is shorter than
# a box or parser save on a large project (it re-checks every translated line under the write lock), and a pipeline
# run fails on its first locked write. Set after the WAL switch, whose retries assume the default.
BUSY_TIMEOUT_MS = 30_000


def _open_db(db_path: Path) -> sessionmaker[Session]:
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        _enable_wal(cur)
        cur.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    _create_tables(engine)
    is_upgrade = _lacks_person_link(engine)
    _add_missing_columns(engine)
    _add_missing_indexes(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    _shorten_extracted_dir(maker, db_path.parent)
    _migrate_character_names(maker)
    if is_upgrade:
        _tag_person_rows(maker)
    _migrate_style_guide(maker)
    _seed_template(maker, "autofix")
    _seed_template(maker, "review")
    _update_review_template(maker)
    _add_ruby_emphasis_rule(maker)
    _seed_template(maker, "fluency")
    _seed_template(maker, "escalate")
    _seed_template(maker, "escalate_group")
    _seed_template(maker, "judge")
    _seed_template(maker, "rereview_check")
    _seed_template(maker, "rereview_check_group")
    _upgrade_notes_templates(maker)
    _upgrade_judge_templates(maker)
    _upgrade_source_fluency_template(maker)
    _upgrade_honorific_templates(maker)
    _upgrade_restore_note_template(maker)
    _upgrade_certainty_template(maker)
    _upgrade_quote_template(maker)
    _upgrade_stack_templates(maker)
    _upgrade_narrator_template(maker)
    _upgrade_material_template(maker)
    _upgrade_review_narrator_template(maker)
    if _server_process:
        _fail_interrupted_jobs(maker)
    return maker


def _shorten_extracted_dir(maker: sessionmaker[Session], folder: Path) -> None:
    """Older builds stored a full path, which a moved workspace leaves behind."""
    with maker() as db:
        for slug, stored in db.execute(select(Project.id, Project.extracted_dir)).all():
            if stored and Path(stored).is_absolute() and (short := stored_extracted(folder, stored)) != stored:
                keep = Project.updated_at  # the list of projects sorts by it
                db.execute(update(Project).where(Project.id == slug).values(extracted_dir=short, updated_at=keep))
        db.commit()


def open_db(db_path: Path) -> sessionmaker[Session]:
    with _open_locks_guard:
        lock = _open_locks.setdefault(db_path, threading.Lock())
    with lock:
        if db_path not in _makers:
            _makers[db_path] = _open_db(db_path)
        return _makers[db_path]


def close_db(db_path: Path) -> None:
    with _open_locks_guard:
        lock = _open_locks.setdefault(db_path, threading.Lock())
    with lock:
        maker = _makers.pop(db_path, None)
        if maker is not None:
            maker.kw['bind'].dispose()


def has_live_job() -> bool:
    """Whether a project this process has open holds a job that is queued, running, paused or still stopping."""
    live = or_(Job.status.in_(INTERRUPTED_STATUSES), and_(Job.status == "cancelled", Job.finished_at.is_(None)))
    for maker in list(_makers.values()):
        with maker() as db:
            if db.scalars(select(Job.id).where(live).limit(1)).first():
                return True
    return False


def _clear_db_cache() -> None:
    for path in list(_makers):
        close_db(path)


open_db.cache_clear = _clear_db_cache  # type: ignore[attr-defined]  # a changed workspace; tests start a "new server process"


def _enable_wal(cur: sqlite3.Cursor) -> None:
    """Switching a fresh file to WAL needs an exclusive lock. While another process is opening the same file, a
    RESERVED holder makes SQLite refuse the switch at once, and a SHARED or EXCLUSIVE holder makes an attempt wait
    out the busy timeout (about 5 s) before it fails. So the retries are bounded by a deadline, not a count."""
    deadline = monotonic() + WAL_DEADLINE_SECONDS
    while True:
        try:
            cur.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as exc:
            if "database is locked" not in str(exc) or monotonic() >= deadline:
                raise
            sleep(WAL_RETRY_SECONDS)


def _create_tables(engine: Engine) -> None:
    for attempt in range(CREATE_ATTEMPTS):
        try:
            Base.metadata.create_all(engine)
            return
        except OperationalError as exc:
            # Another process opening the same database created a table or index between our check and our CREATE.
            # create_all checks first, so the next run skips what exists now.
            if "already exists" not in str(exc.orig) or attempt == CREATE_ATTEMPTS - 1:
                raise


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


def _add_missing_indexes(engine: Engine) -> None:
    """create_all skips the indexes of a table that already exists, so a database an older build made gains them here."""
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            try:
                index.create(engine, checkfirst=True)
            except OperationalError as exc:
                # Another process opening the same database created it between the check and the CREATE.
                if "already exists" not in str(exc.orig):
                    raise


def _table_columns(conn: Connection, table: Table) -> set[str]:
    name = conn.dialect.identifier_preparer.format_table(table)
    return {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({name})")}


def _lacks_person_link(engine: Engine) -> bool:
    """A database an older build made has no glossary_entry.character_id yet (read before _add_missing_columns adds it)."""
    with engine.connect() as conn:
        return "character_id" not in _table_columns(conn, GlossaryEntry.__table__)


def _tag_person_rows(maker: sessionmaker[Session]) -> None:
    """Existing name rows move to the person category once, when the database gains its character link."""
    from app.person_names import tag_person_rows  # person_names reaches app.projects, which imports this module

    with maker() as db:
        tag_person_rows(db)
        db.commit()


def _migrate_character_names(maker: sessionmaker[Session]) -> None:
    """A database an older build made has English names without parts, and speaker names its import filled in
    that the given name now supplies: the parts are filled first, then the stale speaker names are cleared."""
    with maker() as db:
        fill_name_parts(db)
        clear_stale_speaker_names(db)
        db.commit()


def _migrate_style_guide(maker: sessionmaker[Session]) -> None:
    """A guide an older build saved has no History: record it once as the first version."""
    with maker() as db:
        migrate_style_proposals(db)
        seed_versions(db)
        db.commit()


def _seed_template(maker: sessionmaker[Session], stage: str) -> None:
    """An existing database an older build made has no active template for this stage; seed one.
    A plain read first, so a database that has it is never write-locked (every open_db runs this). Then one
    INSERT ... SELECT ... WHERE NOT EXISTS, so threads opening the same database cannot both insert."""
    active = exists().where(PromptTemplate.stage == stage, PromptTemplate.is_active)
    with maker() as db:
        if db.scalar(select(active)):
            return
        name, system_prompt, user_prompt = DEFAULT_TEMPLATES[stage]
        row = select(literal(stage), literal(name), literal(system_prompt), literal(user_prompt), literal(True))
        columns = ["stage", "name", "system_prompt", "user_prompt_template", "is_active"]
        db.execute(insert(PromptTemplate).from_select(columns, row.where(~active)))
        db.commit()


def _update_review_template(maker: sessionmaker[Session]) -> None:
    """Upgrade only unchanged active defaults, without a write lock when already current."""
    conditions = (
        PromptTemplate.stage == "review",
        PromptTemplate.is_active,
        PromptTemplate.system_prompt == REVIEW_SYSTEM_M3A,
        PromptTemplate.user_prompt_template == REVIEW_USER_M3A,
    )
    with maker() as db:
        if not db.scalar(select(exists().where(*conditions))):
            return
        _, system, user = DEFAULT_TEMPLATES["review"]
        db.execute(update(PromptTemplate).where(*conditions).values(system_prompt=system, user_prompt_template=user))
        db.commit()


def _upgrade_defaults(maker: sessionmaker[Session], old: dict[str, tuple[str, str]]) -> None:
    """Each stage whose active template is exactly its old default (system and user) takes the current default."""
    with maker() as db:
        for stage, (old_system, old_user) in old.items():
            _, system, user = DEFAULT_TEMPLATES[stage]
            db.execute(update(PromptTemplate).where(
                PromptTemplate.stage == stage, PromptTemplate.is_active,
                PromptTemplate.system_prompt == old_system,
                PromptTemplate.user_prompt_template == old_user,
            ).values(system_prompt=system, user_prompt_template=user))
        db.commit()


def _upgrade_notes_templates(maker: sessionmaker[Session]) -> None:
    _upgrade_defaults(maker, {
        "draft": (DRAFT_SYSTEM_PRE_NOTES, DRAFT_USER_PRE_NOTES),
        "fluency": (FLUENCY_SYSTEM_PRE_NOTES, FLUENCY_USER_PRE_NOTES),
        "escalate": (ESCALATE_SYSTEM_PRE_NOTES, ESCALATE_USER_PRE_NOTES),
        "autofix": (AUTOFIX_SYSTEM_PRE_NOTES, AUTOFIX_USER),  # the user prompt did not change
        "review": (REVIEW_SYSTEM_PRE_NOTES, REVIEW_USER_PRE_JUDGE),  # the user prompt did not change in part 1
    })


def _upgrade_source_fluency_template(maker: sessionmaker[Session]) -> None:
    _upgrade_defaults(maker, {"fluency": (FLUENCY_SYSTEM_PRE_SOURCE, FLUENCY_USER)})


def _upgrade_honorific_templates(maker: sessionmaker[Session]) -> None:
    _upgrade_defaults(maker, {
        "autofix": (AUTOFIX_SYSTEM_PRE_HONORIFICS, AUTOFIX_USER),
        "judge": (JUDGE_SYSTEM_PRE_HONORIFICS, JUDGE_USER_PRE_HONORIFICS),
    })


def _upgrade_restore_note_template(maker: sessionmaker[Session]) -> None:
    _upgrade_defaults(maker, {"review": (REVIEW_SYSTEM_PRE_CERTAINTY, REVIEW_USER_PRE_RESTORE_NOTE)})


def _upgrade_certainty_template(maker: sessionmaker[Session]) -> None:
    """The default review template before `{{certainty_rule}}` takes it; an edited one stays."""
    _upgrade_defaults(maker, {"review": (REVIEW_SYSTEM_PRE_CERTAINTY, REVIEW_USER_PRE_MATERIAL)})


def _upgrade_quote_template(maker: sessionmaker[Session]) -> None:
    """The default draft template before the quote rule takes it; an edited one stays."""
    _upgrade_defaults(maker, {"draft": (DRAFT_SYSTEM_PRE_NARRATOR, DRAFT_USER_PRE_QUOTES)})


def _upgrade_narrator_template(maker: sessionmaker[Session]) -> None:
    """The default draft template before the narrator sentence takes it; an edited one stays."""
    _upgrade_defaults(maker, {"draft": (DRAFT_SYSTEM_PRE_NARRATOR, DRAFT_USER)})


def _upgrade_material_template(maker: sessionmaker[Session]) -> None:
    """The default review template before the material-only restore rule takes it; an edited one stays."""
    _upgrade_defaults(maker, {"review": (REVIEW_SYSTEM_PRE_MATERIAL, REVIEW_USER_PRE_MATERIAL)})


def _upgrade_review_narrator_template(maker: sessionmaker[Session]) -> None:
    """The default review template before the narrator paragraph takes it; an edited one stays."""
    _upgrade_defaults(maker, {"review": (REVIEW_SYSTEM_PRE_NARRATOR, REVIEW_USER)})


def _upgrade_stack_templates(maker: sessionmaker[Session]) -> None:
    """The default review and fluency templates before the stacked pilot's texts take them; an edited one stays."""
    _upgrade_defaults(maker, {"review": (REVIEW_SYSTEM_PRE_STACK, REVIEW_USER_PRE_MATERIAL),
                              "fluency": (FLUENCY_SYSTEM_PRE_STACK, FLUENCY_USER)})


def _upgrade_judge_templates(maker: sessionmaker[Session]) -> None:
    """A part 1 default review, fluency or escalate template gets `{{term_rule}}`; an edited one stays."""
    _upgrade_defaults(maker, {
        "review": (REVIEW_SYSTEM_PRE_JUDGE, REVIEW_USER_PRE_JUDGE),
        "fluency": (FLUENCY_SYSTEM_PRE_JUDGE, FLUENCY_USER_PRE_JUDGE),
        "escalate": (ESCALATE_SYSTEM_PRE_JUDGE, ESCALATE_USER_PRE_JUDGE),
    })


def _add_ruby_emphasis_rule(maker: sessionmaker[Session]) -> None:
    """An active default still worded as before emphasis dots were explained gets the new ruby line. Only a template
    whose system prompt is exactly that old default changes; an edited one is the owner's and stays."""
    with maker() as db:
        # A pre-emphasis default becomes the pre-notes default first; _upgrade_notes_templates then takes it on.
        pre_notes = (("draft", DRAFT_SYSTEM_PRE_NOTES), ("escalate", ESCALATE_SYSTEM_PRE_NOTES),
                     ("autofix", AUTOFIX_SYSTEM_PRE_NOTES), ("review", REVIEW_SYSTEM_PRE_NOTES),
                     ("review", REVIEW_SYSTEM_PRE_CERTAINTY))  # the default before {{certainty_rule}}, not the current one
        for stage, system in pre_notes:
            db.execute(update(PromptTemplate).where(
                PromptTemplate.stage == stage, PromptTemplate.is_active,
                PromptTemplate.system_prompt == system.replace(RUBY_RULE, RUBY_RULE_BEFORE_EMPHASIS),
            ).values(system_prompt=system))
        for stage, (_, system, _) in DEFAULT_TEMPLATES.items():
            if RUBY_RULE not in system:
                continue
            old = system.replace(RUBY_RULE, RUBY_RULE_BEFORE_EMPHASIS)
            conditions = (PromptTemplate.stage == stage, PromptTemplate.is_active, PromptTemplate.system_prompt == old)
            if db.scalar(select(exists().where(*conditions))):
                db.execute(update(PromptTemplate).where(*conditions).values(system_prompt=system))
        db.commit()


def _seed_autofix_template(maker: sessionmaker[Session]) -> None:
    _seed_template(maker, "autofix")


def _fail_interrupted_jobs(maker: sessionmaker[Session]) -> None:
    """Decision 15: jobs a dead server left running, queued or paused are failed. The orphaned child processes were
    killed once at start-up (`main`); killing them here would also kill a live server's when a script opens the DB."""
    with maker() as db:
        for job in db.query(Job).filter(Job.status.in_(INTERRUPTED_STATUSES)):
            job.status = "failed"
            job.finished_at = datetime.now(UTC)
            job.quota, job.quota_choice = None, None  # nobody is left to answer an open quota question
            job.log.append({"line_ids": [], "error": "server restarted"})
        for job in db.query(Job).filter(Job.status == "cancelled", Job.finished_at.is_(None)):
            job.finished_at = datetime.now(UTC)
        db.commit()
