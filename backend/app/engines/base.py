"""Engine-neutral adapter interface. Imports no adapter; the adapter list lives in app.engines."""

import shutil
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ExtractedMessage:
    ordinal: int
    line_type: str
    speaker_raw: str | None
    source_raw: str
    source_hash: str
    font_size: int | None = None  # the literal size the game draws the message at, when the engine can tell


@dataclass(frozen=True)
class ExtractedFile:
    relative_path: str  # "/" separators on every OS
    source_sha256: str
    messages: list[ExtractedMessage]


@dataclass(frozen=True)
class ImportResult:
    files: list[ExtractedFile]
    needs_unencrypted_dll: bool
    parser_keys: dict = field(default_factory=dict)  # parser_config keys a first import decided
    parser_note: str | None = None
    # Scripts the import could not read: skipped, never fatal, and reported so nothing is dropped silently.
    unreadable: list[str] = field(default_factory=list)
    # Relative path to reason, in the order of `unreadable`. A script listed here must not be imported past when the
    # project has lines from it: the import is refused. Kirikiri and AdvHD fill it.
    unreadable_reasons: dict[str, str] = field(default_factory=dict)
    # Structured import-step log for engines that record one (Hibiki, CatSystem2, NScripter2, TyranoScript); empty for
    # the others.
    events: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class ExportMessage:
    ordinal: int
    source_hash: str
    speaker: str | None
    body: str
    font_size: int | None = None  # the size the message is drawn at (BGI)
    font_from: int | None = None  # its `_Font` call's own size, set only when the build lowers that call
    small: bool = False  # the text needs the small size to fit the box (CatSystem2)


@dataclass(frozen=True)
class InstallResult:
    name: str
    sha256: str
    dll_installed: bool
    # One hash per installed file for an engine that installs loose files; empty for an engine that installs one archive.
    files: dict[str, str] = field(default_factory=dict)


class EncryptedArchive(Exception):
    """The scripts are encrypted and no extracted folder was given."""


class NeedsEncryptionAnswer(Exception):
    """An archive index could not be parsed; the user must say whether the game is encrypted."""


class NeedsExtraction(Exception):
    """The game's raw scripts have not been extracted yet, so there is nothing to import."""


class ImportFailed(Exception):
    def __init__(self, relative_path: str, line_no: int, reason: str, events: list[dict] | None = None):
        super().__init__(f"{relative_path}:{line_no}: {reason}" if line_no else f"{relative_path}: {reason}")
        self.relative_path = relative_path
        self.line_no = line_no
        self.reason = reason
        self.events: list[dict] = list(events or ())


class StaleExport(Exception):
    def __init__(self, relative_path: str):
        super().__init__(f"{relative_path} changed since it was imported")
        self.relative_path = relative_path


class UnencodableText(Exception):
    """A translation holds a character the script encoding cannot hold. Deliberately neither a `RuntimeError` nor a
    `ValueError`: the build route answers those with their text (424 and 409; "nothing to export" only for that exact
    text), and this one is a 422 that lists its lines."""


class InstallConflict(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class EngineAdapter(ABC):
    @classmethod
    @abstractmethod
    def engine_name(cls) -> str:
        """The name Project.engine holds for this engine."""

    @classmethod
    def writes_cp932(cls) -> bool:
        """True when the scripts this engine writes are cp932, so a translation holding a character cp932 cannot
        encode would ship corrupted. Kirikiri writes a `.ks` as UTF-16 LE and a `.scn` string as UTF-8, so it is
        False; Yu-ris is cp932. Defaults to True: a wrong True refuses a build and names the line, a wrong False
        ships corrupted text with nothing saying so. Declare it in every adapter (a test pins that)."""
        return True

    @classmethod
    def game_symbols(cls, config: dict) -> str:
        """The characters the cp932 check refuses that this game's own script uses, from the project's stored
        `parser_config`; message text may hold them. Defaults to none: a project pointed at another engine's game keeps
        its config, so only an engine whose import stores them and whose writer can write them reads the key."""
        return ""

    @classmethod
    def overflow_stops_game(cls) -> bool:
        """True when the game stops on text that does not fit its box. QC and the preview then measure the text in
        the game's own cells, and a line that is too long is an error instead of a warning."""
        return False

    @classmethod
    def plain_text(cls) -> bool:
        """True when the engine's message text is plain, so `collect_exports` undoes the `[[` escape and joins wrapped
        lines with a real `\r\n` instead of Kirikiri's `[r]` markup. Kirikiri's own text goes through its parser and
        Yu-ris keeps `[r]`, so it is False. Defaults to False, Kirikiri's behaviour, because a wrong True would put a
        real newline into a script that draws it as nothing. Declare it in every adapter (a test pins that)."""
        return False

    @classmethod
    def wraps_text(cls) -> bool:
        """False when the engine wraps message text itself, so `collect_exports` hands the translation over as it is.
        Siglus draws a `.dat` string inside its own window and `[r]` would show as four characters. Defaults to True."""
        return True

    @classmethod
    def reads_speaker_names(cls) -> bool:
        """True when `export_scripts` writes from its `names` map, so a change to that map (a glossary term included)
        makes a built patch out of date. Defaults to False."""
        return False

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        """Why Kirikiri's ways of getting raw scripts (Dump by playing, Let an agent extract) do not apply to this
        engine, or None for Kirikiri itself. Defaults to None. Declare it in every adapter (a test pins that)."""
        return None

    def starting_values(self, game_path: Path) -> dict:
        """The `Project` columns a new project on this game starts with where they differ from the column defaults. It
        must not raise over a game file it cannot read: the project is still created."""
        return {}

    @abstractmethod
    def identify(self, game_path: Path) -> bool: ...

    @abstractmethod
    def is_sidecar(self, rel: str) -> bool:
        """True for a binary script the export writes whole, not by parsing regions out of it."""

    @abstractmethod
    def patch_filename(self) -> str:
        """The name the build writes its patch under, in the project's build folder."""

    @abstractmethod
    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
    ) -> ImportResult: ...

    @abstractmethod
    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,
    ) -> list[Path]:
        """Write the translated scripts into `out_dir`. `names` maps a Japanese name as it stands in a script to its
        English, for an engine whose script carries the speaker name (Artemis); an engine that reads the speaker from
        the DB's own line ignores it."""

    @abstractmethod
    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        """The patch for the exported scripts. `workdir` is the project folder the import staged into, for an
        engine whose archive has to be re-read for its metadata; Kirikiri's packer needs only the scripts."""

    @abstractmethod
    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult: ...

    @abstractmethod
    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None: ...


def promote_source(workdir: Path) -> None:
    """Swap the staged workdir/source.new into workdir/source. Call only after the DB commit."""
    new, current, old = workdir / "source.new", workdir / "source", workdir / "source.old"
    shutil.rmtree(old, ignore_errors=True)  # leftover from an interrupted promote
    if current.exists():
        current.rename(old)
    new.rename(current)
    shutil.rmtree(old, ignore_errors=True)
