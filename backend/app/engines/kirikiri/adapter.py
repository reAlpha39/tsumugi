import hashlib
import re
import shutil
import subprocess
from pathlib import Path

from app.core.config import Settings
from app.core.tools import run_tool
from app.engines.base import (
    EncryptedArchive,
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallResult,
    NeedsEncryptionAnswer,
)
from app.engines.kirikiri.ks_parser import NotText, ParseError, ParserConfig, decode_script, parse
from app.engines.kirikiri.xp3_reader import Xp3Entry, Xp3FormatError, read_entry, read_index

DESCRAMBLER = "KirikiriDescrambler.exe"
_SCRAMBLED = b"\xfe\xfe"
_PATCH_NAME = re.compile(r"patch(\d*)\.xp3")


def _archive_order(path: Path) -> tuple:
    """Decision 9: data.xp3, other archives alphabetically, then patch.xp3, patch2.xp3, ... numerically."""
    name = path.name.lower()
    if name == "data.xp3":
        return (0, 0, "")
    if m := _PATCH_NAME.fullmatch(name):
        return (2, int(m[1] or 1), "")
    return (1, 0, name)


def _safe_relative(name: str) -> str:
    """Entry names come from untrusted archives: no absolute paths, drive letters, empty or dot segments."""
    parts = name.split("/")
    if name.startswith("/") or any(p in ("", ".", "..") or ":" in p or "\x00" in p for p in parts):
        raise ImportFailed(name, 0, "unsafe entry name")
    return name


def _is_text(data: bytes) -> bool:
    try:
        decode_script(data)
    except NotText:
        return False
    return True


class KirikiriAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    def identify(self, game_path: Path) -> bool:
        return any(game_path.glob("*.xp3")) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
    ) -> ImportResult:
        parser_config = ParserConfig.from_dict(config)
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            return self._import(game_path, extracted_dir, stage, parser_config, exclude_archives, encrypted)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise

    def _import(self, game_path, extracted_dir, stage, config, exclude_archives, encrypted) -> ImportResult:
        excluded = {n.lower() for n in exclude_archives}
        archives = sorted((p for p in game_path.glob("*.xp3") if p.name.lower() not in excluded), key=_archive_order)
        archive_scripts, index_failed = self._archive_scripts(archives, encrypted)

        # Encryption check always runs on the archives, even when a folder was given. A scrambled
        # file is not evidence of encryption; it is descrambled (and tested) only if it gets used.
        # ponytail: with a folder, scrambled archive files are not descrambled just for this check.
        encrypted_found = index_failed or any(
            not d.startswith(_SCRAMBLED) and not _is_text(d) for _, d in archive_scripts
        )
        if extracted_dir is None and index_failed:
            raise EncryptedArchive("the archive index is encrypted; extract the scripts and pick the folder")

        scripts = _folder_scripts(extracted_dir) if extracted_dir is not None else archive_scripts
        if not scripts:
            scn = [e.name for p in archives for e in _read_index_or_empty(p) if e.name.lower().endswith(".scn")]
            if extracted_dir is not None:
                scn += [p.name for p in extracted_dir.rglob("*") if p.suffix.lower() == ".scn"]
            raise ImportFailed(scn[0] if scn else "", 0, ".scn not supported in v1" if scn else "no .ks scripts found")

        files = [self._stage_and_parse(stage, rel, data, config, extracted_dir is None) for rel, data in scripts]
        return ImportResult(sorted(files, key=lambda f: f.relative_path), encrypted_found)

    def _archive_scripts(self, archives: list[Path], encrypted: bool | None) -> tuple[list[tuple[str, bytes]], bool]:
        """Winning .ks entry per basename, later archives overriding earlier ones (Decision 9)."""
        chosen: dict[str, tuple[Path, Xp3Entry, str]] = {}
        index_failed = False
        for archive in archives:
            try:
                entries = read_index(archive)
            except Xp3FormatError as e:
                if encrypted is None:
                    raise NeedsEncryptionAnswer(f"cannot read {archive.name}: {e}") from e
                if not encrypted:
                    raise ImportFailed(archive.name, 0, f"cannot read archive: {e}") from e
                index_failed = True
                continue
            seen: set[str] = set()
            for entry in entries:
                if not entry.name.lower().endswith(".ks"):
                    continue
                rel = _safe_relative(entry.name)
                key = rel.rsplit("/", 1)[-1].lower()
                if key in seen:
                    raise ImportFailed(rel, 0, f"duplicate script name: {key}")
                seen.add(key)
                chosen[key] = (archive, entry, rel)
        scripts = []
        for archive, entry, rel in chosen.values():
            try:
                scripts.append((rel, read_entry(archive, entry)))
            except Xp3FormatError as e:
                raise ImportFailed(rel, 0, f"cannot read from {archive.name}: {e}") from e
        return scripts, index_failed

    def _stage_and_parse(
        self, stage: Path, rel: str, data: bytes, config: ParserConfig, from_archive: bool
    ) -> ExtractedFile:
        target = (stage / rel).resolve()
        if not target.is_relative_to(stage.resolve()):
            raise ImportFailed(rel, 0, "unsafe entry name")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if data.startswith(_SCRAMBLED):
            try:
                run_tool(self.settings, DESCRAMBLER, [str(target)])
            except subprocess.CalledProcessError as e:
                raise ImportFailed(rel, 0, f"descrambler failed: {e.stderr or e.stdout}") from e
            data = target.read_bytes()
        try:
            text, _ = decode_script(data)
        except NotText as e:
            if from_archive:
                raise EncryptedArchive(f"{rel} is not a text script: {e}") from e
            raise ImportFailed(rel, 0, f"not a text script: {e}") from e
        try:
            regions = parse(text, config)
        except ParseError as e:
            raise ImportFailed(rel, e.line_no, e.reason) from e
        messages = [ExtractedMessage(r.ordinal, r.line_type, r.speaker_raw, r.body_raw, r.source_hash) for r in regions]
        return ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages)

    def export_scripts(self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path) -> list[Path]:
        raise NotImplementedError("Task 17")

    def build_patch(self, scripts_dir: Path, out_dir: Path) -> Path:
        raise NotImplementedError("Task 17")

    def install_patch(
        self, patch: Path, game_path: Path, needs_dll: bool, installed_name: str | None, installed_sha: str | None
    ) -> InstallResult:
        raise NotImplementedError("Task 17")

    def uninstall_patch(self, game_path: Path, installed_name: str | None, installed_sha: str | None) -> None:
        raise NotImplementedError("Task 17")


def _read_index_or_empty(archive: Path) -> list[Xp3Entry]:
    try:
        return read_index(archive)
    except Xp3FormatError:
        return []


def _folder_scripts(folder: Path) -> list[tuple[str, bytes]]:
    scripts, seen = [], set()
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() != ".ks" or not path.is_file():
            continue
        rel = path.relative_to(folder).as_posix()
        key = path.name.lower()
        if key in seen:
            raise ImportFailed(rel, 0, f"duplicate script name: {key}")
        seen.add(key)
        scripts.append((rel, path.read_bytes()))
    return scripts
