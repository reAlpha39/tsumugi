"""CatSystem2: scripts read straight from the game's `.int` archives, and built back into one more.

`scene.int` holds the scripts and each `updateNN.int` replaces some of them, in number order. The import stages every
script with text in `source.new/`, at its archive name, beside `META_FILE`: the archive key, the exe it came from, and
the name and size of every archive read. The build needs both, and never reads the game folder. It writes
`patch.int`, holding the translated scripts only, and a copy of `META_FILE` from the import it was made from.
`install.py` puts that archive into the game folder.
"""

import hashlib
import json
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.engines.base import (
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallResult,
    StaleExport,
)
from app.engines.catsystem2.cst import (
    CstError,
    Message,
    read_messages,
    read_strings,
    shown_name,
    speaker_tag,
    write_strings,
)
from app.engines.catsystem2.english import changes_for
from app.engines.catsystem2.install import META_FILE, SCENE, UPDATE_NAME, install, uninstall
from app.engines.catsystem2.kif import (
    OUR_KEY_SEED, Archive, Entry, KifError, build_archive, find_seed, key_seed_of, open_archive,
)
from app.engines.catsystem2.markup import UnknownMarkup
from app.engines.hibiki.adapter import _stage_script
from app.engines.import_log import EventLog, ImportCancelled
from app.engines.unpack import Unpack, all_failed, build_refuses, for_import, no_tools, none_found

NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a CatSystem2 game's scripts are read directly from its "
    "archives"
)
PROGRESS_EVERY = 50  # scripts between progress events and Stop checks
HIDDEN_NAME = "？？？"

@dataclass(frozen=True)
class _Unpacked:
    """An archive another tool opened, in the shape of `Archive`: only its scripts."""
    path: Path
    files: Mapping[str, bytes]

    @property
    def entries(self) -> tuple[Entry, ...]:
        return tuple(Entry(name, 0, len(data)) for name, data in self.files.items())

    def read(self, entry: Entry) -> bytes:
        return self.files[entry.name]


# Lower-cased script name to the name it was first seen under, and the archive and entry that hold its latest version.
Winners = dict[str, tuple[str, Archive | _Unpacked, Entry]]


def _scene(game_path: Path) -> Path | None:
    return next((p for p in game_path.iterdir() if p.name.lower() == SCENE and p.is_file()), None)


def _check_cancelled(cancelled: Callable[[], bool] | None) -> None:
    if cancelled is not None and cancelled():
        raise ImportCancelled()


def _open(path: Path, seed: int | None, no_seed: str, unpack: Unpack) -> Archive | _Unpacked:
    """`no_seed` is why there is no `seed`; without one our reader cannot read a name."""
    try:
        if seed is None:
            raise KifError(no_seed)
        return open_archive(path, seed)
    except KifError as e:
        files = unpack(path, lambda name: name.lower().endswith(".cst"), str(e))
        if not files and path.name.lower() == SCENE:
            raise none_found(path, str(e))
        return _Unpacked(path, files)
    except OSError as e:
        raise ImportFailed(path.name, 0, str(e)) from e


def _is_our_patch(path: Path, excluded: set[str]) -> bool:
    if path.name.lower() in excluded:
        return True
    try:
        return key_seed_of(path) == OUR_KEY_SEED
    except (KifError, OSError):
        return False


def _open_archives(
    game_path: Path, exclude: frozenset[str], log: EventLog, unpack: Unpack = no_tools
) -> tuple[list[Archive | _Unpacked], int | None, str | None]:
    """`scene.int` and the game's own updates in number order, the archive key and the exe holding it (None when no exe
    does: then `unpack` opens every archive, and no patch can be built).

    An update this project installed, or one carrying our key seed (a deleted or second project's), is our English.
    """
    try:
        scene = _scene(game_path)
        if scene is None:
            raise KifError(f"the game folder has no {SCENE}")
        updates = sorted((p for p in game_path.iterdir() if UPDATE_NAME.fullmatch(p.name) and p.is_file()),
                         key=lambda p: p.name.lower())
    except (KifError, OSError) as e:
        raise ImportFailed("", 0, str(e)) from e
    seed, exe, no_seed = _find_seed(game_path, scene)
    if exe is not None:
        log.add("info", f"found game executable {exe}", data={"exe": exe})
    excluded = {name.lower() for name in exclude}
    archives, failures = [], []
    for path in [scene, *updates]:
        if path is not scene and _is_our_patch(path, excluded):
            log.add("info", f"skipped {path.name}: it is our own patch", data={"archive": path.name})
            continue
        try:
            archives.append(_open(path, seed, no_seed, unpack))
        except ImportFailed as failed:
            failures.append(failed)
    if failures:
        raise all_failed(failures)
    if seed is None:
        log.add("guard", build_refuses([archive.path.name for archive in archives]))
    return archives, seed, exe


def _find_seed(game_path: Path, scene: Path) -> tuple[int | None, str | None, str]:
    """The key and its exe, or None twice and why."""
    try:
        return *find_seed(game_path, scene), ""
    except KifError as e:
        return None, None, str(e)
    except OSError as e:
        raise ImportFailed("", 0, str(e)) from e


def _winners(archives: list[Archive | _Unpacked]) -> Winners:
    winners: Winners = {}
    for archive in archives:
        for entry in archive.entries:
            key = entry.name.lower()
            if key.endswith(".cst"):
                name = winners[key][0] if key in winners else entry.name  # a re-import must find the same file
                winners[key] = (name, archive, entry)
    return winners


def _line(ordinal: int, message: Message) -> ExtractedMessage:
    speaker = speaker_tag(message.speaker)
    line_type = "choice" if message.kind == "choice" else "dialogue" if speaker else "narration"
    return ExtractedMessage(ordinal, line_type, speaker, message.source, message.source_hash)


def _stage(stage: Path, name: str, data: bytes) -> None:
    try:
        _stage_script(stage, name, data)
    except (OSError, ValueError) as e:
        raise ImportFailed(name, 0, f"cannot stage {name}: {e}") from e


def _read_scripts(
    winners: Winners, stage: Path, log: EventLog, cancelled: Callable[[], bool] | None
) -> tuple[list[ExtractedFile], list[str]]:
    """Stage every script with text; a damaged one is reported and the rest go on."""
    files: list[ExtractedFile] = []
    unreadable: dict[str, str] = {}
    shown: set[str] = set()
    for index, (_, (name, archive, entry)) in enumerate(sorted(winners.items())):
        if index % PROGRESS_EVERY == 0:
            _check_cancelled(cancelled)
        try:
            data = archive.read(entry)
        except (KifError, OSError) as e:
            raise ImportFailed(name, 0, str(e)) from e
        try:
            messages = read_messages(data)
        except (CstError, UnknownMarkup) as e:
            unreadable[name] = str(e)
            messages = []
        if messages:
            _stage(stage, name, data)
            shown.update(filter(None, (shown_name(m.speaker) for m in messages)))
            lines = [_line(ordinal, message) for ordinal, message in enumerate(messages)]
            files.append(ExtractedFile(name, hashlib.sha256(data).hexdigest(), lines))
        if (index + 1) % PROGRESS_EVERY == 0:
            log.add("info", f"parsed {index + 1}/{len(winners)} scripts",
                    data={"parsed": index + 1, "total": len(winners)})
    _report(log, unreadable, shown - {HIDDEN_NAME})
    return files, list(unreadable)


def _report(log: EventLog, unreadable: dict[str, str], shown: set[str]) -> None:
    if unreadable:
        reasons = "; ".join(f"{name}: {reason}" for name, reason in unreadable.items())
        log.add("guard", f"could not read {len(unreadable)} script(s): {reasons}", data={"unreadable": unreadable})
    if shown:
        log.add("info", f"Names shown instead of a speaker's own: {', '.join(sorted(shown))}. "
                        "Add them to the glossary to translate them in the name box.", data={"names": sorted(shown)})


def _write_record(stage: Path, seed: int | None, exe: str | None, archives: list[Archive | _Unpacked]) -> None:
    try:
        record = {"seed": seed, "exe": exe,
                  "archives": [{"name": a.path.name, "size": a.path.stat().st_size} for a in archives]}
        (stage / META_FILE).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        raise ImportFailed("", 0, f"cannot stage the import: {e}") from e


def _import(
    game_path: Path, workdir: Path, exclude: frozenset[str], log: EventLog, cancelled: Callable[[], bool] | None,
    unpack: Unpack,
) -> ImportResult:
    _check_cancelled(cancelled)
    archives, seed, exe = _open_archives(game_path, exclude, log, unpack)
    stage = workdir / "source.new"
    shutil.rmtree(stage, ignore_errors=True)
    try:
        stage.mkdir(parents=True)
    except OSError as e:
        raise ImportFailed("", 0, f"cannot stage the import: {e}") from e
    try:
        files, unreadable = _read_scripts(_winners(archives), stage, log, cancelled)
        if not files:
            raise ImportFailed("", 0, "no script with any text found")
        _check_cancelled(cancelled)
        _write_record(stage, seed, exe, archives)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
        raise
    lines = sum(len(f.messages) for f in files)
    log.add("info", f"imported {len(files)} script(s), {lines} line(s)", decision=True,
            data={"files": len(files), "lines": lines})
    return ImportResult(files, False, unreadable=unreadable, events=log.events)


def _export_script(
    workdir: Path, rel: str, exports: list[ExportMessage], names: Mapping[str, str], target: Path
) -> None:
    """Write one translated script and read it back: a wrong one would end up in the game folder."""
    try:
        data = (workdir / "source" / rel).read_bytes()
    except FileNotFoundError:
        raise StaleExport(rel) from None
    changes = changes_for(rel, data, exports, names)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(write_strings(data, changes))
    expected = [(s.type, changes.get(i, s.text)) for i, s in enumerate(read_strings(data))]
    try:
        written = [(s.type, s.text) for s in read_strings(target.read_bytes())]
    except CstError:
        written = None
    if written != expected:
        raise RuntimeError(f"{rel}: the written script does not read back")


def _read_import_record(workdir: Path) -> tuple[bytes, int]:
    """`META_FILE` as it is, and the archive key in it."""
    try:
        record = (workdir / "source" / META_FILE).read_bytes()
        seed = json.loads(record)["seed"]
        if seed is not None:
            return record, int(seed)
    except (OSError, ValueError, KeyError, TypeError):
        raise RuntimeError("the import record is missing; import the game again") from None
    raise RuntimeError("no exe in the game folder holds this game's archive key, and a patch cannot be built without it")


def _reads_back(patch: Path, seed: int, files: list[tuple[str, bytes]]) -> bool:
    try:
        archive = open_archive(patch, seed)
        return [(entry.name, archive.read(entry)) for entry in archive.entries] == files
    except (KifError, OSError):
        return False


class CatSystem2Adapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "catsystem2"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.cst` string is cp932

    @classmethod
    def plain_text(cls) -> bool:
        return True

    @classmethod
    def wraps_text(cls) -> bool:
        return False  # the game wraps between word groups itself

    @classmethod
    def reads_speaker_names(cls) -> bool:
        return True  # a name shown instead of a speaker's own is looked up in the `names` map

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return True  # a `.cst` is binary: the export writes it whole

    def patch_filename(self) -> str:
        return "patch.int"

    def starting_values(self, game_path: Path) -> dict:
        # CatSystem2 shows text at two sizes: the box is the small one, `cs2_normal_chars` the width of the normal one.
        return {"chars_per_line": 80, "lines_per_box": 2, "parser_config": {"cs2_normal_chars": 68}}

    def identify(self, game_path: Path) -> bool:
        """A `scene.int` in the folder root that is a `KIF` archive. A missing key is the import's to report."""
        try:
            scene = _scene(game_path)
            if scene is None:
                return False
            with scene.open("rb") as file:
                return file.read(4) == b"KIF\0"
        except OSError:
            return False

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
        *,
        on_event: Callable[[dict], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
        installed_files: Mapping[str, str] | None = None,  # unused: we only add an archive
    ) -> ImportResult:
        """Read every script's messages and choices; `extracted_dir` and `encrypted` do not apply.

        `on_event` streams each event as it is logged; `cancelled` is polled at the start, every `PROGRESS_EVERY`
        scripts and before the record is written, and a true answer raises `ImportCancelled` with `source.new` removed.
        """
        log = EventLog(on_event)
        try:
            tools = for_import(self.settings, workdir, log, cancelled)
            return _import(Path(game_path), workdir, exclude_archives, log, cancelled, tools)
        except ImportFailed as e:
            if not e.events:
                where = e.relative_path
                log.add("failed", f"{where}: {e.reason}" if where else e.reason,
                        data={"file": where} if where else None)
                e.events = list(log.events)
            raise

    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,
    ) -> list[Path]:
        if out_dir.exists():
            shutil.rmtree(out_dir)  # a script that lost its translations must not be packed again
        out_dir.mkdir(parents=True)
        written = []
        for rel, exports in messages.items():
            _export_script(workdir, rel, exports, names or {}, out_dir / rel)
            written.append(out_dir / rel)
        return written

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        """`patch.int`: every exported script under its archive name, sealed with the game's key."""
        files = sorted(
            (p.relative_to(scripts_dir).as_posix(), p.read_bytes()) for p in scripts_dir.rglob("*") if p.is_file()
        )
        if not files:
            raise ValueError("nothing to export")
        record, seed = _read_import_record(workdir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / META_FILE).write_bytes(record)
        patch = out_dir / self.patch_filename()
        patch.write_bytes(build_archive(files, seed))
        if not _reads_back(patch, seed, files):
            patch.unlink()
            raise RuntimeError("patch.int does not read back")
        return patch

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        return install(patch, game_path, installed_name, installed_sha)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        uninstall(game_path, installed_name, installed_sha)
