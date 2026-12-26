"""Export, build, install, uninstall and launch: what the patch routes run."""

import hashlib
import json
import logging
import shutil
import subprocess
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.build_policy import build_policy_matches, invalidate_build_policy, project_policy, write_build_policy
from app.characters import export_speaker
from app.core.config import Settings
from app.db.models import Character, GlossaryEntry, Line, Project, ScriptFile
from app.engines import BY_ENGINE, FALLBACK_ENGINE
from app.engines.base import EngineAdapter, ExportMessage, InstallResult, StaleExport
from app.engines.bgi.adapter import is_bgi, wrap_bgi
from app.engines.bgi.encoding import UnencodableText, unencodable, with_lookalikes
from app.engines.bgi.fonts import drawn_sizes, script_fonts
from app.engines.catsystem2.cst import CstError, read_messages
from app.engines.catsystem2.english import sets_size
from app.engines.catsystem2.install import META_FILE as CATSYSTEM2_RECORD
from app.engines.catsystem2.markup import UnknownMarkup, to_plain
from app.engines.kirikiri import krkrpatch
from app.engines.kirikiri.ks_parser import ParseError, ParserConfig, decode_script, parse
from app.engines.kirikiri.tags import macro_problems
from app.engines.nscripter2 import english
from app.engines.nscripter2.game_files import META_FILE as NSCRIPTER2_RECORD
from app.engines.tyranoscript.game_files import META_FILE as TYRANOSCRIPT_RECORD
from app.engines.yuris.script import CODE as YURIS_VOICE_CODE
from app.importer import ORPHANED
from app.projects import ProjectContext, check_inputs, parser_config
from app.qc.rules import qc_label
from app.queries import progress
from app.wrap import box_for, visible_len, wrap_for_export, wrap_lines

EXPORTED_STATUSES = ("drafted", "accepted", "reviewed", "approved")  # orphaned and untranslated lines stay out
_EXPORTED = (Line.status.in_(EXPORTED_STATUSES), Line.qc_status != "error", Line.translation.is_not(None))
# Engines whose build follows the import record: a re-import after a game update changes that file and no line.
_IMPORT_RECORDS = {
    "catsystem2": CATSYSTEM2_RECORD, "nscripter2": NSCRIPTER2_RECORD, "tyranoscript": TYRANOSCRIPT_RECORD,
}
logger = logging.getLogger(__name__)


def adapter_for(engine: str | None) -> type[EngineAdapter]:
    """The adapter class Project.engine names; an unknown or missing engine reads as Kirikiri."""
    if engine is not None and engine not in BY_ENGINE:
        logger.warning("engine %r has no adapter; falling back to Kirikiri", engine)
    return BY_ENGINE.get(engine or FALLBACK_ENGINE, BY_ENGINE[FALLBACK_ENGINE])


def uses_krkrpatch(project: Project) -> bool:
    """Only a Kirikiri project installs through KrkrPatch; the setting means nothing once the game folder is another engine's."""
    return project.engine == "kirikiri" and project.install_method == "krkrpatch"


def _adapter(settings: Settings, engine: str | None) -> EngineAdapter:
    return adapter_for(engine)(settings)


def _line_speakers(db: Session) -> dict[int, str]:
    """Each character's id and the English its lines export as the speaker (blank when it has none yet)."""
    return {
        id_: export_speaker(*texts)
        for id_, *texts in db.execute(
            select(Character.id, Character.speaker_en, Character.given_en, Character.name_en)
        )
    }


def export_digest(db: Session, project: Project) -> str:
    """A sha256 of everything a build takes from the database: what differs from the record's means out of date."""
    digest = hashlib.sha256()

    def add(value: object) -> None:  # one JSON document per line, so no two inputs can run together
        digest.update(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8", "surrogatepass") + b"\n")

    add([project.engine, project.chars_per_line, project.lines_per_box, project.parser_config])
    if adapter_for(project.engine).reads_speaker_names():
        add(speaker_names(db))
    if name := _IMPORT_RECORDS.get(project.engine):
        record = Path(db.get_bind().url.database).parent / "source" / name
        add(hashlib.sha256(record.read_bytes()).hexdigest() if record.is_file() else None)
    if project.engine == "yuris":  # the script with the name list is built too, and may have no translated line
        scripts = select(ScriptFile.relative_path, ScriptFile.source_sha256).order_by(ScriptFile.relative_path)
        add([list(row) for row in db.execute(scripts)])
    # A Yu-ris message carries no speaker; its names are in the digest already.
    speakers = {} if project.engine == "yuris" else _line_speakers(db)
    rows = db.execute(
        select(ScriptFile.relative_path, ScriptFile.source_sha256, Line.ordinal, Line.line_type, Line.source_hash,
               Line.translation, Line.font_size, Line.character_id)
        .join(ScriptFile, Line.file_id == ScriptFile.id)
        .where(*_EXPORTED)
        .order_by(ScriptFile.relative_path, Line.ordinal)
    )
    for *row, character_id in rows:
        add([*row, speakers.get(character_id) or None])
    return digest.hexdigest()


def collect_exports(db: Session, project: Project, adapter: EngineAdapter) -> dict[str, list[ExportMessage]]:
    """Spec 4.2 step 1: the lines that export their translation; every other line exports as extracted.
    Translations are raw script text already (unmask escapes `[`), so only attribute choices change:
    their values are literal, so `[[` goes back to `[`. A line whose character has an English name exports it as
    the speaker: its speaker name, else its given name, else its full name (export_speaker); every other
    speaker stays as extracted."""
    names = _line_speakers(db)
    rows = db.execute(
        select(Line, ScriptFile.relative_path)
        .join(ScriptFile, Line.file_id == ScriptFile.id)
        .where(*_EXPORTED)
        .order_by(ScriptFile.relative_path, Line.ordinal)
    ).all()
    workdir = Path(db.get_bind().url.database).parent  # project.db sits in the project folder (app.projects)
    config = parser_config(project)
    kinds: dict[str, dict[int, str]] = {}
    out: dict[str, list[ExportMessage]] = defaultdict(list)
    plain = adapter.plain_text()  # its text carries no markup, so the `[[` escape is undone here, not by a parser
    stops = adapter.overflow_stops_game()  # NScripter2: the body is script text, wrapped in its cells
    default_size = config.bgi_default_font_size if project.engine == "bgi" else None
    texts: dict[str, dict[int, str]] = defaultdict(dict)  # BGI with a default size: each file's wrapped messages' text
    normal = config.cs2_normal_chars if project.engine == "catsystem2" else None
    long_texts: dict[str, set[int]] = defaultdict(set)  # CatSystem2: messages too long for the box at normal size
    for line, rel in rows:
        try:
            if macro_problems(line.source_raw, line.translation, config, engine=project.engine, line_type=line.line_type):
                continue
        except ParseError:
            continue  # malformed text cannot safely pass the structural check
        if adapter.is_sidecar(rel):  # an entry has no regions to parse; the export checks it against its source
            # A choice is a literal attribute value the engine draws as-is, so it must not be `[r]`/`\r\n` wrapped.
            # TyranoScript neither wraps nor is plain: a `[link]` choice may hold tags, so its `[[` must stay.
            kind = "attr" if line.line_type == "choice" and (plain or adapter.wraps_text()) else "message"
        else:
            if rel not in kinds:
                kinds[rel] = _region_kinds(workdir, rel, config)
            kind = kinds[rel].get(line.ordinal)  # a stale ordinal fails the export's hash check
        if stops:
            body = (english.message(line.translation, project.chars_per_line) if kind == "message"
                    else english.answer(line.translation))
        elif kind == "message":
            # The DB stores a literal `[` as `[[` for every engine (unmask writes it that way, and the punctuation
            # fixer maps the full-width bracket to it). Kirikiri undoes that in `from_kag`; a plain-text engine has no
            # parser, so it is undone here, before wrapping, because `wrap_lines` counts `[[` as one character.
            text = line.translation.replace("[[", "[") if plain else line.translation
            if project.engine == "yuris" and (code := YURIS_VOICE_CODE.match(text)):
                text = text[code.end():]  # the export keeps the source's own, and it does not count towards the row
            body = (
                text
                if not adapter.wraps_text()
                else wrap_bgi(text, project.chars_per_line)
                if plain
                else wrap_for_export(text, project.chars_per_line)
            )
            if default_size is not None:
                texts[rel][line.ordinal] = text
            # The stored text, as QC counts it: in the export's own text a literal `[note]` would count as nothing.
            if normal is not None:
                rows = wrap_lines(line.translation, normal)  # an over-wide word is one row, wider than the box
                if len(rows) > project.lines_per_box or any(visible_len(row) > normal for row in rows):
                    long_texts[rel].add(line.ordinal)
        elif kind in ("attr", "eval_choice"):
            body = line.translation.replace("[[", "[")
        else:  # a choice pair's text: raw script text, never wrapped
            body = line.translation
        # A blank English name is not one yet. Yu-ris takes names from the game's list, not from its lines.
        speaker = None if project.engine == "yuris" else names.get(line.character_id) or None
        out[rel].append(ExportMessage(line.ordinal, line.source_hash, speaker, body))
    for rel, file_texts in texts.items():
        out[rel] = _at_drawn_size(out[rel], file_texts, workdir, rel, project, default_size)
    for rel, ordinals in long_texts.items():
        out[rel] = _in_small_text(out[rel], ordinals, workdir, rel)
    return dict(out)


def _at_drawn_size(messages: list[ExportMessage], texts: dict[int, str], workdir: Path, rel: str,
                   project: Project, default: int) -> list[ExportMessage]:
    """The file's messages wrapped at the box of the size each is drawn at, with that size and, when the build lowers
    its `_Font` call, the call's own size. A script the walk cannot read or match to its sidecar keeps the project box."""
    fonts = script_fonts(workdir, rel)
    if fonts is None:
        return messages
    cpl, lpb = project.chars_per_line, project.lines_per_box
    drawn = drawn_sizes(fonts, texts, cpl, lpb, default)
    resized = []
    for message in messages:
        if message.ordinal not in texts or message.ordinal not in drawn:
            resized.append(message)
            continue
        size, font_from = drawn[message.ordinal]
        body = wrap_bgi(texts[message.ordinal], box_for(cpl, lpb, default, size)[0])
        resized.append(replace(message, body=body, font_size=size, font_from=font_from))
    return resized


def _in_small_text(
    messages: list[ExportMessage], too_long: set[int], workdir: Path, rel: str
) -> list[ExportMessage]:
    """The messages, those too long at normal size marked `small` unless the script's own message sets a size. A script
    that cannot be read marks nothing: the export refuses it a moment later."""
    try:
        script = read_messages((workdir / "source" / rel).read_bytes())
    except (OSError, CstError, UnknownMarkup):
        return messages
    small = {i for i in too_long if 0 <= i < len(script) and not sets_size(to_plain(script[i].raw)[1])}
    return [replace(message, small=True) if message.ordinal in small else message for message in messages]


def _region_kinds(workdir: Path, rel: str, config: ParserConfig) -> dict[int, str]:
    try:
        text, _ = decode_script((workdir / "source" / rel).read_bytes())
        return {region.ordinal: region.kind for region in parse(text, config)}
    except ParseError as e:  # the parser settings changed since the import
        raise StaleExport(rel) from e


def speaker_names(db: Session) -> dict[str, str]:
    """Every Japanese name a script may hold, mapped to its English: each character's `name_jp` and aliases, then the
    glossary over them. A character with no English is absent rather than blank (a blank would empty the name box),
    and a glossary entry wins for the same key: it is the owner's explicit rendering of a variant like `少女`."""
    names: dict[str, str] = {}
    for name_jp, speaker_en, given_en, name_en, aliases in db.execute(
        select(Character.name_jp, Character.speaker_en, Character.given_en, Character.name_en, Character.aliases)
    ):
        if english := export_speaker(speaker_en, given_en, name_en):  # a character with no English is left out
            for key in [name_jp, *(aliases or [])]:
                names[key] = english
    names.update(
        (source, target.strip())
        for source, target in db.execute(select(GlossaryEntry.source_term, GlossaryEntry.target_term))
        if target.strip()  # a blank target is not a rendering, so it must not blank out the character's own name
    )
    return names


ERROR_LINES_SHOWN = 20


def readiness(db: Session) -> dict:
    """`progress` plus the first lines (script order) that ship as the original Japanese because they have a QC
    error: the same set `progress` counts as `errors`, so a count above the list's length means more."""
    rows = db.execute(
        select(Line, ScriptFile.relative_path)
        .join(ScriptFile, Line.file_id == ScriptFile.id)
        .where(Line.status != ORPHANED, Line.qc_status == "error")
        .order_by(ScriptFile.relative_path, Line.ordinal)
        .limit(ERROR_LINES_SHOWN)
    ).all()
    error_lines = [
        {"id": line.id, "file": path, "label": qc_label(next((i for i in line.qc_issues if i.get("severity") == "error"), {}))}
        for line, path in rows
    ]
    return {**progress(db), "error_lines": error_lines}


def validate_encoding(messages: dict[str, list[ExportMessage]], symbols: str = "") -> None:
    """Refuse text the engine's script encoding cannot store, for an engine whose scripts are cp932 (see
    `EngineAdapter.writes_cp932`). VNTextPatch, which some of them write through, writes an invalid byte pair or a `?`
    for such a character and exits 0, so a patch would ship corrupted text with nothing saying so. `bgi.encoding` does
    the check: it round-trips each character through cp932, and refuses the 2,262 codepoints that VNTextPatch turns
    into `?` although cp932 accepts them. The body and the speaker are both script text, so both are checked; a
    body may hold the game's own `symbols` (`EngineAdapter.game_symbols`)."""
    if lines := unencodable(messages, symbols):
        raise UnencodableText(lines)


def patch_path(build_dir: Path, engine: str | None, settings: Settings) -> Path:
    """What a build leaves behind, and what install reads: the adapter's own artefact. BGI's is the folder of loose
    scripts it exports; every other engine names a file (`patch.xp3`, `patch.ypf`)."""
    name = adapter_for(engine)(settings).patch_filename()
    return build_dir / name if name else build_dir / "scripts"


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def build(ctx: ProjectContext, settings: Settings) -> Path:
    from app.api.projects import _project_lock
    with _project_lock(ctx):
        return _build(ctx, settings)


def _build(ctx: ProjectContext, settings: Settings) -> Path:
    started = datetime.now(UTC)  # a revision made during the build is newer than it, so it shows as stale
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        adapter = _adapter(settings, project.engine)
        engine = project.engine
        mapping, masking_context = project_policy(project)
        invalidate_build_policy(ctx.dir / "build")
        # The last build's patch goes first: it is what Install takes, so a build refused before it packs anything
        # (unencodable text, a stale export, a refused check) must not leave the previous translation looking current.
        _remove(patch_path(ctx.dir / "build", project.engine, settings))
        digest = export_digest(db, project)  # before the export reads: an edit in between then shows as stale
        messages = collect_exports(db, project, adapter)
        errors_left_out = progress(db)["errors"]  # the lines that ship as the Japanese; Install reports this number
        config = dict(project.parser_config)
        names = speaker_names(db)  # an engine whose script carries the speaker name needs it; the rest ignore it
    if adapter.writes_cp932():  # the shared home, called once per build, for the engines whose scripts are cp932
        symbols = adapter.game_symbols(config)
        messages = with_lookalikes(messages, symbols)
        validate_encoding(messages, symbols)
    font_lowered = sum(m.font_from is not None or m.small for msgs in messages.values() for m in msgs)
    scripts = ctx.dir / "build" / "scripts"
    written = adapter.export_scripts(ctx.dir, config, messages, scripts, names=names)
    try:
        patch = adapter.build_patch(scripts, ctx.dir / "build", ctx.dir)
    except RuntimeError as e:
        if not written:  # Xp3Pack may refuse an empty folder (M0 checks)
            raise ValueError("nothing to export") from e
        raise
    from app.api.projects import _locked_project
    with ctx.Session() as db:
        project = _locked_project(db, ctx)
        if project.engine != engine or project_policy(project) != (mapping, masking_context):
            _remove(patch)
            raise ValueError("build the patch again: macro policy changed")
        write_build_policy(ctx.dir / "build", engine=engine, mapping=mapping,
                           masking_context=masking_context, built_at=started,
                           errors_left_out=errors_left_out, font_lowered=font_lowered, export_digest=digest)
        if project.installed_patch_name and project.installed_built_at is None:  # installed before this was saved
            project.installed_built_at = project.patch_built_at or datetime.fromtimestamp(0, UTC)
        project.patch_built_at = started
        db.commit()
    return patch


def install(ctx: ProjectContext, settings: Settings) -> InstallResult:
    from app.api.projects import _project_lock
    with _project_lock(ctx):
        return _install(ctx, settings)


def _install(ctx: ProjectContext, settings: Settings) -> InstallResult:
    # The caller holds the project lock, which every policy change also needs, so a plain read is current. A SQLite
    # write lock here would last the whole archive copy and fail a running job's saves as "database is locked".
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        adapter = _adapter(settings, project.engine)
        patch = patch_path(ctx.dir / "build", project.engine, settings)
        if not patch.exists():  # a folder for BGI, a file for the rest
            raise ValueError("build the patch first")
        mapping, masking_context = project_policy(project)
        if not build_policy_matches(ctx.dir / "build", engine=project.engine, mapping=mapping,
                                    masking_context=masking_context, built_at=project.patch_built_at):
            raise ValueError("build the patch again: macro policy changed")
        if project.dump_state is not None:  # the dump's loose scripts would block it, or the game would dump ours
            raise ValueError("finish the dump first")
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        krkr = uses_krkrpatch(project)
        if project.installed_patch_name and (project.installed_patch_name == krkrpatch.RECORD_NAME) != krkr:
            raise ValueError("uninstall the patch first")  # the other route's files would load beside this one
        if krkr:
            result = krkrpatch.install(settings, patch, game_path, project.game_exe, project.installed_files,
                                       ctx.dir / "build")
        else:
            result = adapter.install_patch(
                patch,
                game_path,
                project.needs_unencrypted_dll,
                project.installed_patch_name,
                project.installed_patch_sha256,
                project.installed_files,
            )
        project.installed_patch_name, project.installed_patch_sha256 = result.name, result.sha256
        project.installed_files = result.files
        project.installed_built_at = project.patch_built_at
        project.installed_dll = project.installed_dll or result.dll_installed  # a DLL stays until uninstall
        db.commit()
    return result


def uninstall(ctx: ProjectContext, settings: Settings) -> None:
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
        if project.dump_state is not None:  # it would remove the DLL the dump runs on
            raise ValueError("finish the dump first")
        game_path = Path(project.game_path)
        check_inputs(game_path, None, None)
        if project.installed_patch_name == krkrpatch.RECORD_NAME:  # the record decides, not the current method
            for name in krkrpatch.uninstall(game_path, project.installed_files):
                logger.warning("KrkrPatch uninstall left %s in the game folder: it was changed after install", name)
        else:
            _adapter(settings, project.engine).uninstall_patch(
                game_path,
                project.installed_patch_name,
                project.installed_patch_sha256,
                project.installed_dll,
                project.installed_files,
            )
        project.installed_patch_name = project.installed_patch_sha256 = None
        project.installed_files = {}
        project.installed_built_at = None
        project.installed_dll = False
        db.commit()


def launch(ctx: ProjectContext, settings: Settings, *, use_loader: bool = True) -> None:
    """use_loader=False starts the game exe even for a KrkrPatch project (a dump runs on version.dll)."""
    with ctx.Session() as db:
        project = db.get_one(Project, ctx.slug)
    if not project.game_exe:
        raise ValueError("set the game executable first")
    game_path = Path(project.game_path)
    check_inputs(game_path, None, project.game_exe)  # the exe must stay inside the game folder
    exe = game_path / project.game_exe
    if not exe.is_file():
        raise ValueError(f"game executable not found: {exe}")
    if use_loader and uses_krkrpatch(project):
        args = krkrpatch.launch_args(game_path, settings.locale_emulator_path)
    else:
        args = [settings.locale_emulator_path, "-run", str(exe)] if settings.locale_emulator_path else [str(exe)]
    subprocess.Popen(args, cwd=game_path)
