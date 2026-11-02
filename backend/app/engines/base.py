"""Engine-neutral adapter interface. Imports no adapter; the adapter list lives in app.engines."""

import shutil
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class ExtractedMessage:
    ordinal: int
    line_type: str
    speaker_raw: str | None
    source_raw: str
    source_hash: str


@dataclass(frozen=True)
class ExtractedFile:
    relative_path: str  # "/" separators on every OS
    source_sha256: str
    messages: list[ExtractedMessage]


@dataclass(frozen=True)
class ImportResult:
    files: list[ExtractedFile]
    needs_unencrypted_dll: bool
    blank_lines: bool | None = None
    # Scripts the import could not read, so an import never looks complete while it dropped scenes.
    unreadable: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ExportMessage:
    ordinal: int
    source_hash: str
    speaker: str | None
    body: str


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
    def __init__(self, relative_path: str, line_no: int, reason: str):
        super().__init__(f"{relative_path}:{line_no}: {reason}" if line_no else f"{relative_path}: {reason}")
        self.relative_path = relative_path
        self.line_no = line_no
        self.reason = reason


class StaleExport(Exception):
    def __init__(self, relative_path: str):
        super().__init__(f"{relative_path} changed since it was imported")
        self.relative_path = relative_path


class InstallConflict(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class EngineAdapter(ABC):
    @abstractmethod
    def identify(self, game_path: Path) -> bool: ...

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
        self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path
    ) -> list[Path]: ...

    @abstractmethod
    def build_patch(self, scripts_dir: Path, out_dir: Path) -> Path: ...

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
