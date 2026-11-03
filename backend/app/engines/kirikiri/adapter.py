import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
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
from app.engines.kirikiri.ks_parser import (
    Edit,
    NotText,
    ParseError,
    ParserConfig,
    StaleRegion,
    decode_script,
    parse,
    render_script,
)
from app.engines.kirikiri.xp3_reader import Xp3Entry, Xp3FormatError, read_entry, read_index

PARSER_NOTE = "Most scripts have no [p], [cm] or [er]: a blank line ends a message (Settings › Text box)"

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


def _has_text_line(text: str) -> bool:
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith((";", "@", "*")):
            continue
        if re.sub(r"\[[^\]]*\]", "", line).strip():
            return True
    return False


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
        parser_config = ParserConfig.from_dict(config)
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            return self._import(
                game_path, extracted_dir, stage, parser_config, exclude_archives, encrypted,
                first_import and "blank_line_ends_message" not in config,
            )
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise

    def _import(self, game_path, extracted_dir, stage, config, exclude_archives, encrypted, decide_blank_lines) -> ImportResult:
        excluded = {n.lower() for n in exclude_archives}
        archives = sorted((p for p in game_path.glob("*.xp3") if p.name.lower() not in excluded), key=archive_order)
        archive_scripts, index_failed = self._archive_scripts(archives, encrypted)

        # Encryption check always runs on the archives, even when a folder was given. A scrambled
        # file is not evidence of encryption; it is descrambled (and tested) only if it gets used.
        # A .scn is binary by nature and says nothing about encryption.
        # ponytail: with a folder, scrambled archive files are not descrambled just for this check.
        encrypted_found = index_failed or (
            extracted_dir is not None and any(
                not d.startswith(_SCRAMBLED) and not _is_text(d) for rel, d in archive_scripts if not is_scn(rel)
            )
        )
        if extracted_dir is None and index_failed:
            raise EncryptedArchive("the archive index is encrypted; extract the scripts and pick the folder")

        scripts = _folder_scripts(extracted_dir) if extracted_dir is not None else archive_scripts
        if not scripts:
            raise ImportFailed("", 0, "no .ks or .scn scripts found")

        decision = None
        if any(is_scn(rel) for rel, _ in scripts):
            files = self._stage_scn_files(stage, scripts)
        else:
            decoded = [self._stage_and_decode(stage, rel, data, extracted_dir is None) for rel, data in scripts]
            if decide_blank_lines:
                texts = [text for _, _, text in decoded if _has_text_line(text)]
                tags = "|".join(re.escape(tag) for tag in config.boundary_tags)
                boundary = re.compile(r"\[(?:" + tags + r")(?:\s[^\]]*)?\s*\]", re.IGNORECASE) if tags else None
                with_boundary = sum(bool(boundary and boundary.search(text)) for text in texts)
                decision = len(texts) >= 10 and with_boundary * 10 < len(texts)
                config = replace(config, blank_line_ends_message=decision)
            files = [
                f for rel, data, text in decoded
                if (f := self._parse_staged(stage, rel, data, text, config)) is not None
            ]
            _check_unique_basenames(f.relative_path for f in files)
        return ImportResult(sorted(files, key=lambda f: f.relative_path), encrypted_found, decision)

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
            raise ImportFailed(rel, e.line_no, e.reason) from e
        if not regions:
            target.unlink()
            return None
        messages = [ExtractedMessage(r.ordinal, r.line_type, r.speaker_raw, r.body_raw, r.source_hash) for r in regions]
        return ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages)

    def _stage_scn_files(self, stage: Path, scripts: list[tuple[str, bytes]]) -> list[ExtractedFile]:
        """Spec 2.3: stage each .scn as is, extract them all in one VNTextPatch run (it takes a flat folder of
        .scn files) and keep its JSON next to each as `<name>.scn.json`, for the export to start from."""
        _check_unique_basenames(rel for rel, _ in scripts)
        targets = {rel: _stage_bytes(stage, rel, data) for rel, data in scripts}
        with tempfile.TemporaryDirectory(dir=stage) as tmp:
            scn_dir, json_dir = Path(tmp, "scn"), Path(tmp, "json")
            scn_dir.mkdir()
            for rel, data in scripts:  # basenames are unique (Decision 8)
                (scn_dir / rel.rsplit("/", 1)[-1]).write_bytes(data)
            try:
                scn.extract(self.settings, scn_dir, json_dir)
            except subprocess.CalledProcessError as e:
                raise ImportFailed("", 0, f"VNTextPatch failed: {e.stderr or e.stdout}") from e
            files = []
            for rel, data in scripts:
                path = json_dir / f"{Path(rel).stem}.json"
                if path.is_file():  # no JSON means a script without strings: nothing to import
                    raw = path.read_bytes()
                    targets[rel].with_name(targets[rel].name + ".json").write_bytes(raw)
                    files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), _scn_messages(raw)))
        return files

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
        """Spec 2.4: each sidecar gets its translated messages, then VNTextPatch inserts them into the staged .scn.
        It copies every input script it has no JSON for, so its input folder holds only the scripts exported here."""
        if not messages:
            return []
        with tempfile.TemporaryDirectory() as tmp:
            scn_dir, json_dir = Path(tmp, "scn"), Path(tmp, "json")
            scn_dir.mkdir()
            json_dir.mkdir()
            for rel, msgs in messages.items():  # basenames are unique (Decision 8)
                entries = _scn_entries(workdir / "source" / f"{rel}.json", rel, msgs)
                shutil.copyfile(workdir / "source" / rel, scn_dir / rel.rsplit("/", 1)[-1])
                text = json.dumps(entries, ensure_ascii=False)
                (json_dir / f"{Path(rel).stem}.json").write_text(text, encoding="utf-8")
            try:
                scn.insert(self.settings, scn_dir, json_dir, out_dir)
            except subprocess.CalledProcessError as e:
                raise RuntimeError(f"VNTextPatch failed: {e.stderr or e.stdout}") from e
        written = [out_dir / rel.rsplit("/", 1)[-1] for rel in messages]
        if missing := [p.name for p in written if not p.is_file()]:  # the patch would quietly lack the translation
            raise RuntimeError(f"VNTextPatch wrote no {', '.join(missing)}")
        return written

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
        if installed_name and _is_ours(game_path / installed_name, installed_sha):
            name = installed_name
        elif needs_dll:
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


def _hides_names(entries: list[Xp3Entry]) -> bool:
    """Protected games may rename entries to counters (D.C.5: 倀, 倁, ... from U+5000), dropping the extensions."""
    return sum("." not in e.name.rsplit("/", 1)[-1] for e in entries) * 2 > len(entries)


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


def _scn_messages(raw: bytes) -> list[ExtractedMessage]:
    """One message per entry of VNTextPatch's JSON, `ordinal` being the entry's index."""
    messages = []
    for i, entry in enumerate(json.loads(raw.decode("utf-8-sig"))):
        name, message = entry.get("name"), entry["message"]
        line_type = "dialogue" if name else "narration"
        messages.append(ExtractedMessage(i, line_type, name, scn.to_kag(message), scn.entry_hash(name, message)))
    return messages


def _scn_entries(sidecar: Path, rel: str, msgs: list[ExportMessage]) -> list[dict]:
    """The sidecar's entries with the exported messages replaced, and the `name` too where the message carries a
    speaker. Every message leaves in the PSB's break form, translated or not. An ordinal outside the entries or a
    hash that no longer matches (the check reads the sidecar's own entry, before any replacing) means the source
    changed since the import."""
    entries = json.loads(sidecar.read_bytes().decode("utf-8-sig"))
    replaced = {}
    for m in msgs:
        entry = entries[m.ordinal] if 0 <= m.ordinal < len(entries) else None
        if entry is None or scn.entry_hash(entry.get("name"), entry["message"]) != m.source_hash:
            raise StaleExport(rel)
        speaker = {} if m.speaker is None else {"name": m.speaker}  # no speaker leaves the entry's own name
        replaced[m.ordinal] = {**entry, **speaker, "message": scn.from_kag(m.body)}
    final = [replaced.get(i, entry) for i, entry in enumerate(entries)]
    return [{**entry, "message": scn.to_psb(entry["message"])} for entry in final]


def _folder_scripts(folder: Path) -> list[tuple[str, bytes]]:
    """Dropped system .ks files first, so only names that would be imported must be unique."""
    paths = [p for p in sorted(folder.rglob("*")) if p.suffix.lower() in (".ks", ".scn") and p.is_file()]
    return [(p.relative_to(folder).as_posix(), p.read_bytes()) for p in _prefer_scn(paths, lambda p: p.name)]
