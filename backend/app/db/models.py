from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Float,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class UTCDateTime(TypeDecorator):
    """Stored as naive UTC (SQLite drops tzinfo); always read back as aware UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=UTC)


# In-place changes (job.log.append(...), project.stage_runners["draft"] = ...) are tracked and saved.
JsonObject = MutableDict.as_mutable(JSON)
JsonList = MutableList.as_mutable(JSON)


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "project"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # slug
    title: Mapped[str] = mapped_column(String)
    developer: Mapped[str | None] = mapped_column(String, default=None)
    vndb_id: Mapped[str | None] = mapped_column(String, default=None)
    cover_path: Mapped[str | None] = mapped_column(String, default=None)
    engine: Mapped[str] = mapped_column(String, default="kirikiri")
    game_path: Mapped[str] = mapped_column(String)
    game_exe: Mapped[str | None] = mapped_column(String, default=None)
    extracted_dir: Mapped[str | None] = mapped_column(String, default=None)
    source_lang: Mapped[str] = mapped_column(String, default="ja")
    target_lang: Mapped[str] = mapped_column(String, default="en")
    chars_per_line: Mapped[int] = mapped_column(Integer, default=60)
    lines_per_box: Mapped[int] = mapped_column(Integer, default=3)
    parser_config: Mapped[dict] = mapped_column(JsonObject, default=dict)
    style_guide: Mapped[str] = mapped_column(Text, default="")
    stage_runners: Mapped[dict] = mapped_column(JsonObject, default=dict)
    needs_unencrypted_dll: Mapped[bool] = mapped_column(Boolean, default=False)
    installed_dll: Mapped[bool] = mapped_column(Boolean, default=False)
    installed_patch_name: Mapped[str | None] = mapped_column(String, default=None)
    installed_patch_sha256: Mapped[str | None] = mapped_column(String, default=None)
    # {"<archive entry name>": "<sha256>"}: BGI installs N loose files, and uninstall hash-checks each. server_default
    # lets _add_missing_columns add the column to a database an older build made.
    installed_files: Mapped[dict] = mapped_column(JsonObject, default=dict, server_default="{}")
    # Kirikiri patch loader: "version_dll" (the dumped-scripts proxy DLL) or "krkrpatch".
    install_method: Mapped[str] = mapped_column(String, default="version_dll", server_default="version_dll")
    # {"started_at": str, "game_path": str, "preexisting": [str], "folder_existed": bool}; set while a dump by
    # playing is open. game_path is the folder the dump started in; Finish works there, whatever the project says now.
    dump_state: Mapped[dict | None] = mapped_column(JsonObject, default=None)
    last_qc_recheck: Mapped[dict | None] = mapped_column(JsonObject, default=None)
    assistant_mode: Mapped[str | None] = mapped_column(String, default=None)
    extract_mode: Mapped[str | None] = mapped_column(String, default=None)
    patch_built_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    installed_built_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)  # the installed build's time
    assistant_usage: Mapped[dict | None] = mapped_column(JsonObject, default=None)  # usage of cleared chat rows
    fluency_guard_standalone_honorifics: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # A second model checks each re-review restore or flag of a Fluency rewrite before it is applied.
    check_rereview_restores: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # What a run does when a runner's quota runs out: ask | wait | fallback. server_default lets open_db add both
    # columns to a database an older build made.
    quota_action: Mapped[str] = mapped_column(String, default="ask", server_default="ask")
    quota_max_wait_min: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    # How many Escalate lines of one file go in a single call (1 = one line per call).
    escalate_group_size: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    # Route review: the switch, and [{"name": str, "before": [names], "scripts": [ScriptFile ids]}], ordered by "before".
    route_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    routes: Mapped[list] = mapped_column(JsonList, default=list, server_default="[]")
    # Whether Route review and Link routes read the scripts whose name says h-scene.
    route_explicit: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)


class ScriptFile(Base):
    __tablename__ = "script_file"

    id: Mapped[int] = mapped_column(primary_key=True)
    relative_path: Mapped[str] = mapped_column(String, unique=True)
    source_sha256: Mapped[str] = mapped_column(String)


class Line(Base):
    __tablename__ = "line"
    __table_args__ = (UniqueConstraint("file_id", "ordinal"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[int] = mapped_column(ForeignKey("script_file.id"))
    ordinal: Mapped[int] = mapped_column(Integer)
    line_type: Mapped[str] = mapped_column(String)  # dialogue | narration | choice
    speaker_raw: Mapped[str | None] = mapped_column(String, default=None)
    # No FK: SQLite cannot add one to an existing table, and projects already exist.
    # app.characters.resolve_speakers keeps it consistent with Character.name_jp and aliases.
    character_id: Mapped[int | None] = mapped_column(Integer, default=None)
    source_raw: Mapped[str] = mapped_column(Text)
    source_hash: Mapped[str] = mapped_column(String)
    font_size: Mapped[int | None] = mapped_column(Integer, default=None)  # BGI: the `_Font` size at this message
    translation: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String, default="untranslated")
    qc_status: Mapped[str] = mapped_column(String, default="clean")
    qc_issues: Mapped[list] = mapped_column(JsonList, default=list)
    qc_ignored: Mapped[list] = mapped_column(JsonList, default=list)
    flags: Mapped[list] = mapped_column(JsonList, default=list)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)


class Character(Base):
    __tablename__ = "character"

    id: Mapped[int] = mapped_column(primary_key=True)
    name_jp: Mapped[str] = mapped_column(String, unique=True)
    # name_en is the full name the prompt uses. app.characters.apply_english_name keeps it equal to family_en and
    # given_en joined by one space; a row an older build saved keeps its name_en as saved and only gains the parts.
    # server_default lets _add_missing_columns add the columns to a database an older build made.
    name_en: Mapped[str] = mapped_column(String, default="")
    family_en: Mapped[str] = mapped_column(String, default="", server_default="")
    given_en: Mapped[str] = mapped_column(String, default="", server_default="")
    # What the game's name box shows; empty falls back to given_en, then name_en.
    speaker_en: Mapped[str] = mapped_column(String, default="", server_default="")
    aliases: Mapped[list] = mapped_column(JsonList, default=list)
    gender: Mapped[str] = mapped_column(String, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    personality_prompt: Mapped[str] = mapped_column(Text, default="")
    vndb_char_id: Mapped[str | None] = mapped_column(String, unique=True, default=None)
    # The fields the owner changed in the editor; the VNDB import leaves those alone.
    user_edited_fields: Mapped[list] = mapped_column(JsonList, default=list)
    # True while a draft run's automatic naming is the only author of the names. Output only: the API and the editor
    # never set it; a name edit or the VNDB import writing the names clears it.
    auto_named: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class GlossaryEntry(Base):
    __tablename__ = "glossary_entry"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_term: Mapped[str] = mapped_column(String, unique=True)
    target_term: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String, default="other")  # location | item | concept | other | person
    notes: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String, default="fixed", server_default="fixed")
    source_exclusions: Mapped[list] = mapped_column(JsonList, default=list, server_default="[]")
    # The character a person-name row belongs to; only a `person` row has one.
    character_id: Mapped[int | None] = mapped_column(ForeignKey("character.id"), index=True, default=None)
    # Whose name it is was decided, by app.translation.call_owner or by the owner: the step leaves the row alone.
    link_settled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # The notes as app.translation.note_forms last read them: an unchanged note is not read again.
    notes_read: Mapped[str] = mapped_column(Text, default="", server_default="")


class GlossaryForm(Base):
    __tablename__ = "glossary_form"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("glossary_entry.id"), index=True)
    text: Mapped[str] = mapped_column(String)
    when_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String)  # listed | pending
    origin: Mapped[str] = mapped_column(String)  # owner | fluency | escalate | judge | audit | note
    line_id: Mapped[int | None] = mapped_column(ForeignKey("line.id"), default=None)
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    draft_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class TermNote(Base):
    __tablename__ = "term_note"
    __table_args__ = (UniqueConstraint("entry_id", "line_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("glossary_entry.id"), index=True)
    line_id: Mapped[int] = mapped_column(ForeignKey("line.id"), index=True)
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class Proposal(Base):
    __tablename__ = "proposal"
    __table_args__ = (UniqueConstraint("kind", "key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String)
    key: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JsonObject, default=dict)
    status: Mapped[str] = mapped_column(String, default="pending")
    note: Mapped[str] = mapped_column(Text, default="")
    job_id: Mapped[int | None] = mapped_column(ForeignKey("job.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)  # when the owner rejected it


class StyleGuideVersion(Base):
    __tablename__ = "style_guide_version"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    event: Mapped[str] = mapped_column(String)  # seed | edit | addition | base | restore
    source: Mapped[str | None] = mapped_column(String, default=None)  # owner | reference | assistant
    restored_from: Mapped[int | None] = mapped_column(Integer, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class Job(Base):
    __tablename__ = "job"

    id: Mapped[int] = mapped_column(primary_key=True)
    stage: Mapped[str] = mapped_column(String)
    runner: Mapped[dict] = mapped_column(JsonObject, default=dict)
    scope: Mapped[dict] = mapped_column(JsonObject, default=dict)
    # queued | running | paused | done | done_with_errors | failed | cancelled
    status: Mapped[str] = mapped_column(String, default="queued")
    chunks_done: Mapped[int] = mapped_column(Integer, default=0)
    chunks_total: Mapped[int] = mapped_column(Integer, default=0)
    options: Mapped[dict] = mapped_column(JsonObject, default=dict)
    summary: Mapped[dict] = mapped_column(JsonObject, default=dict)
    # Entries are always {"line_ids": [int], "error": str}.
    log: Mapped[list] = mapped_column(JsonList, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)  # written last by the worker
    # The open quota question, {"runner": str, "resets_at": ISO str, "fallback": str | None}, and the owner's answer
    # ("wait" | "fallback") to it; the route that answers writes quota_choice once.
    quota: Mapped[dict | None] = mapped_column(JsonObject, default=None)
    quota_choice: Mapped[str | None] = mapped_column(String, default=None)


class Revision(Base):
    __tablename__ = "revision"

    id: Mapped[int] = mapped_column(primary_key=True)
    line_id: Mapped[int] = mapped_column(ForeignKey("line.id"), index=True)
    stage: Mapped[str] = mapped_column(String)  # draft | review | fluency | escalate | autofix | human | tm
    author: Mapped[str] = mapped_column(String)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("job.id"), default=None)
    text: Mapped[str] = mapped_column(Text)
    # Evidence owned by a Review restore; old revisions cannot prove what was rejected.
    rejected_autofix: Mapped[dict | None] = mapped_column(JsonObject, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class SpotCheckSample(Base):
    __tablename__ = "spot_check_sample"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class SpotCheckItem(Base):
    __tablename__ = "spot_check_item"
    __table_args__ = (UniqueConstraint("sample_id", "line_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sample_id: Mapped[int] = mapped_column(ForeignKey("spot_check_sample.id"), index=True)
    line_id: Mapped[int] = mapped_column(ForeignKey("line.id"))
    verdict: Mapped[str | None] = mapped_column(String, default=None)
    reason: Mapped[str | None] = mapped_column(Text, default=None)
    judged_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)


class PromptTemplate(Base):
    __tablename__ = "prompt_template"

    id: Mapped[int] = mapped_column(primary_key=True)
    stage: Mapped[str] = mapped_column(String)
    name: Mapped[str] = mapped_column(String)
    system_prompt: Mapped[str] = mapped_column(Text)
    user_prompt_template: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)


class JobEvent(Base):
    __tablename__ = "job_event"
    __table_args__ = (Index("ix_job_event_job_id_id", "job_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("job.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    stage: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    decision: Mapped[bool] = mapped_column(Boolean, default=False)
    line_ids: Mapped[list] = mapped_column(JsonList, default=list)
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JsonObject, default=dict)


class AiResponse(Base):
    __tablename__ = "ai_response"
    __table_args__ = (Index("ix_ai_response_job_id_line_id", "job_id", "line_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    line_id: Mapped[int] = mapped_column(ForeignKey("line.id"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("job.id"), default=None)
    stage: Mapped[str] = mapped_column(String)
    author: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)  # translated|kept|rewrote|flagged|fixed|restored|edited|copied
    note: Mapped[str | None] = mapped_column(Text, default=None)
    revision_id: Mapped[int | None] = mapped_column(ForeignKey("revision.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    # Auto-fix "kept the old text": the line's text and QC issue ids then, so the next run skips it while unchanged.
    kept_state: Mapped[dict | None] = mapped_column(JSON, default=None)


class AssistantMessage(Base):
    __tablename__ = "assistant_message"

    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String, default="text")
    text: Mapped[str | None] = mapped_column(Text, default=None)
    tool_calls: Mapped[list | None] = mapped_column(JsonList, default=None)
    tool_call_id: Mapped[str | None] = mapped_column(String, default=None)
    tool_name: Mapped[str | None] = mapped_column(String, default=None)
    result: Mapped[dict | None] = mapped_column(JsonObject, default=None)
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    ok: Mapped[bool | None] = mapped_column(Boolean, default=None)
    card: Mapped[dict | None] = mapped_column(JsonObject, default=None)
    context: Mapped[dict | None] = mapped_column(JsonObject, default=None)
    tokens_in: Mapped[int | None] = mapped_column(Integer, default=None)
    tokens_out: Mapped[int | None] = mapped_column(Integer, default=None)
    cost: Mapped[float | None] = mapped_column(Float, default=None)
    model: Mapped[str | None] = mapped_column(String, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
