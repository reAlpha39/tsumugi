import hashlib
import itertools
import logging
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Iterable, Mapping
from operator import itemgetter
from pathlib import Path

from app.core.config import Settings
from app.core.tools import run_tool, tool_path
from app.engines.base import (
    EncryptedArchive,
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallConflict,
    InstallResult,
    NeedsEncryptionAnswer,
    StaleExport,
)
from app.engines.kirikiri import scn
from app.engines.kirikiri.detect import PARSER_NOTE, first_import_keys  # noqa: F401  (PARSER_NOTE is re-exported)
from app.engines.kirikiri.ks_parser import (
    Edit,
    NotText,
    ParseError,
    ParserConfig,
    StaleRegion,
    decode_script,
    looks_like_kag,
    parse,
    render_script,
)
from app.engines.kirikiri.psb import MAGICS, PsbError
from app.engines.kirikiri.xp3_reader import Xp3Entry, Xp3FormatError, read_entry, read_index

logger = logging.getLogger(__name__)

DESCRAMBLER = "KirikiriDescrambler.exe"
XP3PACK = "Xp3Pack.exe"
DLL = "version.dll"
OVERRIDE_ARCHIVE = "unencrypted.xp3"  # the override archive the bundled DLL documents
OVERRIDE_DIR = "unencrypted"  # loose files here override every archive
DUMP_TRIGGER = "extract-unencrypted.txt"  # while it exists in the game folder, the DLL saves what the game reads
_SCRAMBLED = b"\xfe\xfe"
_PATCH_NAME = re.compile(r"patch(\d*)\.xp3")


def archive_order(path: Path) -> tuple:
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


def _check_unique_basenames(paths: Iterable[str]) -> None:
    seen: dict[str, str] = {}
    for rel in paths:
        key = rel.rsplit("/", 1)[-1].lower()
        if key in seen:
            raise ImportFailed(rel, 0, f"duplicate script name: {key} ({seen[key]} and {rel})")
        seen[key] = rel


def _is_text(data: bytes) -> bool:
    try:
        decode_script(data)
    except NotText:
        return False
    return True


def _reads_as_encrypted(rel: str, data: bytes) -> bool:
    """Whether a script read straight from the game's archive needs decrypting first. A game with .scn is judged by
    those alone (`_prefer_scn` leaves its .ks out), so a .scn without its container's mark counts."""
    if is_scn(rel):
        return data[:4] not in MAGICS
    return not data.startswith(_SCRAMBLED) and not _is_text(data)


class KirikiriAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "kirikiri"

    @classmethod
    def writes_cp932(cls) -> bool:
        return False  # `.ks` is UTF-16 LE with a BOM, a `.scn` string is UTF-8

    @classmethod
    def plain_text(cls) -> bool:
        return False  # its own text is KAG markup, read and written by the parser

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return None  # Kirikiri is the engine those ways of extracting belong to

    def is_sidecar(self, rel: str) -> bool:
        return is_scn(rel)

    def patch_filename(self) -> str:
        return "patch.xp3"

    def identify(self, game_path: Path) -> bool:
        return any(game_path.glob("*.xp3")) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())

    def describe_archives(self, game_path: Path) -> list[str]:
        """One line per archive, in load order, for the agent's instructions (spec 2.6)."""
        lines = []
        for archive in sorted(game_path.glob("*.xp3"), key=archive_order):
            try:
                entries = read_index(archive)
            except Xp3FormatError:
                lines.append(f"{archive.name}: index unreadable")
                continue
            count = f"{len(entries)} {'entry' if len(entries) == 1 else 'entries'}"
            lines.append(f"{archive.name}: {count}{', names hidden' if _hides_names(entries) else ''}")
        return lines

    def import_scripts(
        self,
        game_path: Path,
        extracted_dir: Path | None,
        workdir: Path,
        config: dict,
        exclude_archives: frozenset[str],
        encrypted: bool | None,
        first_import: bool = False,
    ) -> ImportResult:
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            return self._import(
                game_path, extracted_dir, stage, config, exclude_archives, encrypted, first_import
            )
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise

    def _import(self, game_path, extracted_dir, stage, config, exclude_archives, encrypted, first_import) -> ImportResult:
        excluded = {n.lower() for n in exclude_archives}
        archives = sorted((p for p in game_path.glob("*.xp3") if p.name.lower() not in excluded), key=archive_order)
        archive_scripts, index_failed = self._archive_scripts(archives, encrypted)

        # Encryption check always runs on the archives, even when a folder was given. A scrambled
        # file is not evidence of encryption; it is descrambled (and tested) only if it gets used.
        # ponytail: with a folder, scrambled archive files are not descrambled just for this check.
        encrypted_found = index_failed or (
            extracted_dir is not None and any(_reads_as_encrypted(rel, d) for rel, d in archive_scripts)
        )
        if extracted_dir is None and index_failed:
            raise EncryptedArchive("the archive index is encrypted; extract the scripts and pick the folder")

        scripts = _folder_scripts(extracted_dir) if extracted_dir is not None else archive_scripts
        if not scripts:
            raise ImportFailed("", 0, "no .ks or .scn scripts found")

        keys, note, unreadable = {}, None, {}
        if any(is_scn(rel) for rel, _ in scripts):
            files, unreadable = self._stage_scn_files(stage, scripts)
        else:
            decoded = [self._stage_and_decode(stage, rel, data, extracted_dir is None) for rel, data in scripts]
            if first_import:
                keys, note = first_import_keys([text for _, _, text in decoded], config)
            parser_config = ParserConfig.from_dict({**config, **keys})
            files = [
                f for rel, data, text in decoded
                if (f := self._parse_staged(stage, rel, data, text, parser_config)) is not None
            ]
            _check_unique_basenames(f.relative_path for f in files)
        return ImportResult(
            sorted(files, key=lambda f: f.relative_path), encrypted_found, keys, note,
            unreadable=list(unreadable), unreadable_reasons=unreadable,
        )

    def _archive_scripts(self, archives: list[Path], encrypted: bool | None) -> tuple[list[tuple[str, bytes]], bool]:
        """Winning .ks or .scn entry per basename, later archives overriding earlier ones (Decision 9). System .ks
        entries are dropped first, so only names that would be imported must be unique within an archive."""
        listed: list[tuple[Path, Xp3Entry]] = []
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
            if _hides_names(entries):  # the scripts are in there, but nothing says which entries they are
                index_failed = True
                continue
            listed += [(archive, entry) for entry in entries if entry.name.lower().endswith((".ks", ".scn"))]
        chosen: dict[str, tuple[Path, list[tuple[Xp3Entry, str]]]] = {}
        for archive, entry in _prefer_scn(listed, lambda item: item[1].name):
            rel = _safe_relative(entry.name)
            key = rel.rsplit("/", 1)[-1].lower()
            if key not in chosen or chosen[key][0] != archive:
                chosen[key] = (archive, [])
            chosen[key][1].append((entry, rel))
        scripts = []
        for archive, entries_in_archive in chosen.values():
            for entry, rel in entries_in_archive:
                try:
                    scripts.append((rel, read_entry(archive, entry)))
                except Xp3FormatError as e:
                    raise ImportFailed(rel, 0, f"cannot read from {archive.name}: {e}") from e
        return scripts, index_failed

    def _stage_and_decode(
        self, stage: Path, rel: str, data: bytes, from_archive: bool
    ) -> tuple[str, bytes, str]:
        target = _stage_bytes(stage, rel, data)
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
        return rel, data, text

    def _parse_staged(self, stage: Path, rel: str, data: bytes, text: str, config: ParserConfig) -> ExtractedFile | None:
        target = stage / rel
        try:
            regions = parse(text, config)
        except ParseError as e:
            if looks_like_kag(text):
                raise ImportFailed(rel, e.line_no, e.reason) from e
            target.unlink()  # a `.ks` with no KAG at all is a data file, dropped like a system script
            return None
        if not regions:
            target.unlink()
            return None
        messages = [ExtractedMessage(r.ordinal, r.line_type, r.speaker_raw, r.body_raw, r.source_hash) for r in regions]
        return ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages)

    def _stage_scn_files(
        self, stage: Path, scripts: list[tuple[str, bytes]]
    ) -> tuple[list[ExtractedFile], dict[str, str]]:
        """Spec 2.3: each readable .scn is staged as it is, for the export to start from. Returns the files that hold
        text, and why each unreadable one could not be read, by name in sorted order."""
        _check_unique_basenames(rel for rel, _ in scripts)
        files, unreadable = [], {}
        for rel, data in scripts:
            try:
                entries = scn.read(data)
            except PsbError as e:
                logger.warning("Could not read %s: %s", rel, e)
                unreadable[rel] = str(e)
                continue
            _stage_bytes(stage, rel, data)  # one without text too
            if entries:
                files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), _scn_messages(entries)))
        if not files:
            if not unreadable:
                raise ImportFailed("", 0, "the .scn scripts hold no text")
            rel, reason = next(iter(unreadable.items()))
            raise ImportFailed("", 0, f"none of the {len(scripts)} .scn scripts gave any text. {rel}: {reason}")
        return files, dict(sorted(unreadable.items()))

    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,  # unused: a `.ks`/`.scn` speaker is the line's own, not in the script
    ) -> list[Path]:
        parser_config = ParserConfig.from_dict(config)
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)
        written = []
        for rel, msgs in messages.items():
            if not msgs or is_scn(rel):
                continue
            edits = {m.ordinal: Edit(m.source_hash, m.speaker, m.body) for m in msgs}
            try:
                data = render_script((workdir / "source" / rel).read_bytes(), parser_config, edits)
            except StaleRegion as e:
                raise StaleExport(rel) from e
            target = out_dir / rel.rsplit("/", 1)[-1]  # Decision 8: flat, by basename
            target.write_bytes(data)
            written.append(target)
        scn_messages = {rel: msgs for rel, msgs in messages.items() if msgs and is_scn(rel)}
        return written + self._export_scn(workdir, scn_messages, out_dir)

    def _export_scn(self, workdir: Path, messages: dict[str, list[ExportMessage]], out_dir: Path) -> list[Path]:
        """Spec 2.4: each staged .scn gets its translated messages. All are built before any is written, so a
        refused one leaves no script behind."""
        built = {}
        for rel, msgs in messages.items():
            data = (workdir / "source" / rel).read_bytes()
            try:
                entries = scn.read(data)
            except PsbError as e:
                raise StaleExport(rel) from e
            texts = _scn_texts(entries, rel, msgs)
            try:
                built[out_dir / rel.rsplit("/", 1)[-1]] = scn.write(data, texts)  # Decision 8: flat, by basename
            except PsbError as e:
                raise RuntimeError(f"{rel}: {e}") from e
        for target, data in built.items():
            target.write_bytes(data)
        return list(built)

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        packed = scripts_dir.with_suffix(".xp3")
        packed.unlink(missing_ok=True)  # only this run's output counts
        try:
            result = run_tool(self.settings, XP3PACK, [str(scripts_dir)])
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"{XP3PACK} failed: {e.stdout} {e.stderr}") from e
        if not packed.is_file():
            raise RuntimeError(f"{XP3PACK} wrote no {packed.name}: {result.stdout} {result.stderr}")
        target = out_dir / "patch.xp3"
        os.replace(packed, target)
        return target

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        """`installed_files` does not apply: a Kirikiri install is one archive, whose hash is `installed_sha`."""
        game_dll = game_path / DLL
        new_dll = dll_to_place(self.settings, game_path) if needs_dll else None
        if needs_dll:
            _refuse_loose_scripts(game_path / OVERRIDE_DIR)
        # A game that only XORs its scripts loads a plain patch.xp3 once the DLL is in, but not the DLL's override
        # archive (Daunya-san); the protected Kirikiri Z games need the override archive.
        override = needs_dll and not _scripts_only_xored(game_path)
        ours = installed_name if installed_name and _is_ours(game_path / installed_name, installed_sha) else None
        if ours and (ours == OVERRIDE_ARCHIVE) == override:
            name = ours
        elif override:
            if (game_path / OVERRIDE_ARCHIVE).exists():
                raise InstallConflict(f"the game folder already has an {OVERRIDE_ARCHIVE} that is not ours")
            name = OVERRIDE_ARCHIVE
        else:  # never overwrite a patch that is not ours (an official patch.xp3, say)
            candidates = ("patch.xp3" if i == 1 else f"patch{i}.xp3" for i in itertools.count(1))
            name = next(c for c in candidates if not (game_path / c).exists())
        target = game_path / name
        try:
            shutil.copyfile(patch, target)
            if new_dll:
                shutil.copyfile(new_dll, game_dll)
        except BaseException:  # no partial copy stays in the game folder
            target.unlink(missing_ok=True)
            if new_dll:
                game_dll.unlink(missing_ok=True)
            raise
        if ours and ours != name:  # our patch under the other route's name would load beside the new one
            (game_path / ours).unlink(missing_ok=True)
        return InstallResult(name, _sha256(target), new_dll is not None)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        if installed_name and _is_ours(game_path / installed_name, installed_sha):
            (game_path / installed_name).unlink()
        game_dll = game_path / DLL
        if installed_dll and game_dll.is_file() and _is_ours(game_dll, _sha256(tool_path(self.settings, DLL))):
            game_dll.unlink()


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


_XOR_KEYS = range(1, 256)


def _scripts_only_xored(game_path: Path) -> bool:
    """True when the first script entry of the game's archives, read in load order, keeps its name and reads as
    text under one XOR key (Daunya-san: 0x76). An archive that hides its names, cannot be read, or holds a
    plain script says no."""
    for archive in sorted(game_path.glob("*.xp3"), key=archive_order):
        if _PATCH_NAME.fullmatch(archive.name.lower()) or archive.name.lower() == OVERRIDE_ARCHIVE:
            continue  # a patch (ours, likely) holds plain scripts and says nothing about the game's own
        try:
            entries = read_index(archive)
            if _hides_names(entries):
                return False
            script = next((e for e in entries if e.name.lower().endswith(".ks")), None)
            if script is None:
                continue
            data = read_entry(archive, script)
        except Xp3FormatError:
            return False
        if data.startswith(_SCRAMBLED) or _is_text(data):
            return False
        return any(_is_text(data.translate(bytes(b ^ key for b in range(256)))) for key in _XOR_KEYS)
    return False


def _is_ours(path: Path, sha256: str | None) -> bool:
    return sha256 is not None and _sha256(path) == sha256


def dll_to_place(settings: Settings, game_path: Path) -> Path | None:
    """The bundled DLL to copy into the game folder, or None when an identical one is already there: that one is not
    ours, so the caller leaves its ownership flag as it was. A different DLL there is a conflict."""
    bundled, game_dll = tool_path(settings, DLL), game_path / DLL
    if _sha256(game_dll) not in (None, _sha256(bundled)):
        raise InstallConflict(f"the game folder already has a {DLL} that is not ours")
    return None if game_dll.exists() else bundled


def _refuse_loose_scripts(folder: Path) -> None:
    """Spec 2.5: the game reads loose scripts before any archive, so they would hide the patch."""
    scripts = (p for p in folder.rglob("*") if p.suffix.lower() in (".ks", ".scn") and p.is_file())
    names = sorted(p.relative_to(folder).as_posix() for p in scripts)
    if names:
        raise InstallConflict(
            f"cannot install: loose scripts in {OVERRIDE_DIR}\\ would hide the patch: {', '.join(names)}; move them out first"
        )


def names_hidden(names: list[str]) -> bool:
    """Protected games may rename entries to counters (D.C.5: 倀, 倁, ... from U+5000), dropping the extensions."""
    return sum("." not in name.replace("\\", "/").rsplit("/", 1)[-1] for name in names) * 2 > len(names)


def _hides_names(entries: list[Xp3Entry]) -> bool:
    return names_hidden([e.name for e in entries])


def is_scn(rel: str) -> bool:
    return rel.lower().endswith(".scn")


def _prefer_scn(items: list, rel: Callable = itemgetter(0)) -> list:
    """Spec 2.3: with any .scn in the set, the .ks files are system scripts and are not imported."""
    scn_only = [i for i in items if is_scn(rel(i))]
    return scn_only or items


def _stage_bytes(stage: Path, rel: str, data: bytes) -> Path:
    target = (stage / rel).resolve()
    if not target.is_relative_to(stage.resolve()):
        raise ImportFailed(rel, 0, "unsafe entry name")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def _scn_messages(entries: list[scn.Entry]) -> list[ExtractedMessage]:
    """One message per entry of the script, `ordinal` being the entry's index."""
    messages = []
    for i, (name, message, *_) in enumerate(entries):
        line_type = "dialogue" if name else "narration"
        messages.append(ExtractedMessage(i, line_type, name, scn.to_kag(message), scn.entry_hash(name, message)))
    return messages


def _scn_texts(entries: list[scn.Entry], rel: str, msgs: list[ExportMessage]) -> dict[int, tuple[str | None, str]]:
    """What `scn.write` puts at each exported number. A number outside the entries or a hash that no longer matches
    means the source changed since the import."""
    texts = {}
    for m in msgs:
        entry = entries[m.ordinal] if 0 <= m.ordinal < len(entries) else None
        if entry is None or scn.entry_hash(entry.name, entry.message) != m.source_hash:
            raise StaleExport(rel)
        texts[m.ordinal] = (m.speaker, scn.from_kag(m.body))  # no speaker leaves the entry's own name
    return texts


def _folder_scripts(folder: Path) -> list[tuple[str, bytes]]:
    """Dropped system .ks files first, so only names that would be imported must be unique."""
    paths = [p for p in sorted(folder.rglob("*")) if p.suffix.lower() in (".ks", ".scn") and p.is_file()]
    return [(p.relative_to(folder).as_posix(), p.read_bytes()) for p in _prefer_scn(paths, lambda p: p.name)]
