"""Yu-ris: scripts out of a YPF archive through VNTextPatch, which needs the command list `ysc.ybn` beside each.

`VNTextPatch`'s `YurisScenarioScript.Load` reads `<folder>/ysc.ybn` from the script's own folder and fails without
it, so every staged script is extracted from a folder that holds a copy. One call per script, because a batch
reports a single `Total lines` and a scene with no text cannot then be told from an unreadable one, and because the
export has to name the script whose output is missing.

`build_patch` is handed the exported scripts and the project folder, so it needs the archives the import read
from: their entries carry the metadata a patch has to repeat (file type, name hash, checksum) and the archives
themselves the version and name key. `MANIFEST` beside `source/` records them.

VNTextPatch's writer re-wraps every message it writes, changed or not, at the `MonospaceCharactersPerLine` of its
own config, so a single translated line used to ship eleven re-wrapped lines nobody reviewed. The export runs a
copy of the tool with that setting turned off, then reads each written script's attribute values to prove the
translation landed: the tool's own extractor reports `Total lines: 0` for some script shapes whose text it wrote
perfectly well, so re-extracting cannot tell a lost translation from a parsing quirk.

`install_patch` writes `updateN.ypf`, and the engine loads the *highest* `updateN.ypf` last, so a game that ships
an official update above the slot the patch took would shadow it and the patch would silently do nothing. Field
check: an install on a real game still shows translated text in game.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from app.core.config import Settings
from app.engines.base import (
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallConflict,
    InstallResult,
    StaleExport,
)
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.yuris import ystb
from app.engines.yuris.ypf import YpfArchive, YpfEntry, YpfFormatError, is_ypf, read_names, read_ypf, write_ypf

# The command list beside every scenario, and the engine's own scripts: menus and config, not story.
COMMAND_LIST = "ysc"
ENGINE_FILES = frozenset({"ysc", "yscfg", "yse", "ysl", "yst", "yst_list", "ysv"})
MANIFEST = "archives.json"  # the archives the import read, for the build to take its metadata from
PAC = "pac"  # where the engine reads its archives, and so where a patch slot belongs

_UPDATE_NAME = re.compile(r"update([1-9])\.ypf")
_TOTAL_LINES = "Total lines:"  # what VNTextPatch prints for a script it parsed; a failure prints an error instead


def archive_order(path: Path) -> tuple:
    """The engine loads `data.ypf` first, the rest alphabetically, and `updateN.ypf` last, so an update wins."""
    name = path.name.lower()
    if name == "data.ypf":
        return (0, 0, "")
    if m := _UPDATE_NAME.fullmatch(name):
        return (2, int(m[1]), "")
    return (1, 0, name)


def _vntextpatch(settings: Settings, script_dir: Path, json_dir: Path) -> str:
    """One VNTextPatch `extractlocal` call, returning its output. The tool exits 0 even when it cannot read a
    script (a missing or truncated `ysc.ybn`), writing no JSON, so its output is the only sign it parsed one."""
    json_dir.mkdir(parents=True, exist_ok=True)  # VNTextPatch fails if its output folder is missing
    proc = scn.run_tool(settings, scn.VNTEXTPATCH, ["extractlocal", str(script_dir), str(json_dir)])
    return f"{proc.stdout or ''}{proc.stderr or ''}"


def _insert(settings: Settings, script_dir: Path, json_dir: Path, out_dir: Path) -> str:
    """One `insertlocal` call, returning its output. It exits 0 whether or not it wrote a script (a missing
    `ysc.ybn`, a JSON shorter than the scene, a script it cannot decode), so the caller checks the file."""
    proc = scn.run_tool(settings, scn.VNTEXTPATCH, ["insertlocal", str(script_dir), str(json_dir), str(out_dir)])
    return f"{proc.stdout or ''}{proc.stderr or ''}"


_NO_WRAP = 1_000_000
_WRAP_SETTING = re.compile(r'(MonospaceCharactersPerLine"\s+value=")[^"\r\n]*(\")')


def _nowrap_settings(settings: Settings) -> tuple[Settings, Path]:
    """Settings whose `tool_dir` is a copy of the bundled tools with VNTextPatch's re-wrapping turned off, and the
    folder to delete afterwards.

    VNTextPatch rewrites every message it writes, including the ones it was not asked to change: at the bundled
    `MonospaceCharactersPerLine` of 50 it inserts a break into any message longer than that, so a script with one
    translated line ships eleven lines nobody reviewed. Turning that setting off makes its writer leave a message
    alone, which is what an untouched entry has to be. It is a setting of the tool, not an argument, so the tool is
    copied beside a rewritten config; the bundled folder is never touched.
    """
    stage = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(settings.tool_dir, stage / "tools")
    except OSError:  # a missing `tool_dir`, a full disk: do not leave the empty folder behind
        shutil.rmtree(stage, ignore_errors=True)
        raise
    config = stage / "tools" / f"{scn.VNTEXTPATCH}.config"
    text = config.read_text(encoding="utf-8-sig")
    if not _WRAP_SETTING.search(text):  # a tool version that stopped wrapping needs no copy, but must be noticed
        shutil.rmtree(stage, ignore_errors=True)
        raise RuntimeError(f"{config.name} has no MonospaceCharactersPerLine to turn off")
    config.write_text(_WRAP_SETTING.sub(rf"\g<1>{_NO_WRAP}\g<2>", text), encoding="utf-8")
    return settings.model_copy(update={"tool_dir": stage / "tools"}), stage


def _tool_message(output: str, filenames: set[str]) -> str:
    """The tool's own error line: its output lists the files it looked at before saying what went wrong."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    reason = [line for line in lines if not line.endswith((".ybn", ".scn")) and line not in filenames]
    return "; ".join(reason) or "VNTextPatch read no script"


def _is_script(rel: str) -> bool:
    return rel.lower().endswith(".ybn")


def _is_engine_file(rel: str) -> bool:
    return Path(rel).stem.lower() in ENGINE_FILES


def _scripts(rels: Iterable[str]) -> list[str]:
    """The scenarios, with the engine files dropped first, so only names that get imported must be unique."""
    return [rel for rel in rels if _is_script(rel) and not _is_engine_file(rel)]


def _basename(rel: str) -> str:
    return rel.rsplit("/", 1)[-1].lower()


def _stage(stage: Path, rel: str, data: bytes) -> Path:
    target = (stage / rel).resolve()
    if not target.is_relative_to(stage.resolve()):
        raise ImportFailed(rel, 0, "unsafe entry name")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def _messages(raw: bytes, rel: str = "") -> list[ExtractedMessage]:
    """One message per entry of VNTextPatch's JSON, `ordinal` being the entry's index. A Yu-ris message is plain
    cp932 with no control codes, so it is kept verbatim; the speaker is the entry's `name`."""
    messages = []
    for i, entry in enumerate(json.loads(raw.decode("utf-8-sig"))):
        name = entry.get("name")
        if "message" not in entry:
            raise ImportFailed(rel, i, "VNTextPatch wrote an entry with no message")
        message = entry["message"]
        line_type = "dialogue" if name else "narration"
        messages.append(ExtractedMessage(i, line_type, name, message, _hash(name, message)))
    return messages


def _hash(name: str | None, message: str) -> str:
    return hashlib.sha1(json.dumps([name, message], ensure_ascii=False).encode("utf-8")).hexdigest()


def _sidecar_entries(sidecar: Path, rel: str, msgs: list[ExportMessage]) -> list[dict]:
    """The sidecar's entries with the exported messages replaced, and the `name` too where the message carries a
    speaker. A Yu-ris message is plain cp932, so nothing is masked or unmasked; the only change is the export step's
    `[r]`, which is this engine's break. An ordinal outside the entries or a hash that no longer matches (the check
    reads the sidecar's own entry, before any replacing) means the source changed since the import."""
    entries = json.loads(sidecar.read_bytes().decode("utf-8-sig"))
    replaced = {}
    for m in msgs:
        entry = entries[m.ordinal] if 0 <= m.ordinal < len(entries) else None
        if entry is None or _hash(entry.get("name"), entry["message"]) != m.source_hash:
            raise StaleExport(rel)
        speaker = {} if m.speaker is None else {"name": m.speaker}  # no speaker leaves the entry's own name
        replaced[m.ordinal] = {**entry, **speaker, "message": m.body.replace("[r]", "\r\n")}
    return [replaced.get(i, entry) for i, entry in enumerate(entries)]


def _tool_message(output: str, filenames: set[str]) -> str:
    """The tool's own error line: its output lists the files it looked at before saying what went wrong."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    reason = [line for line in lines if not line.endswith((".ybn", ".scn")) and line not in filenames]
    return "; ".join(reason) or "VNTextPatch read no script"


def _check_written(target: Path, rel: str, msgs: list[ExportMessage]) -> None:
    """Prove the translation is in the script that was written. VNTextPatch's Yu-ris extractor reports
    `Total lines: 0` for some script shapes whose text it wrote perfectly well, so re-extracting cannot tell a lost
    translation from a parsing quirk; the script's own attribute values can. Decoding the values XORs the whole
    section (about 12 ms on a real script), so each script is decoded once for all of its messages."""
    try:
        blob = target.read_bytes()
    except OSError as e:
        raise RuntimeError(f"cannot read the {target.name} VNTextPatch wrote: {e}") from e
    try:
        plain = ystb.strip_breaks(ystb.values(blob))
    except ystb.YstbFormatError as e:  # not a `RuntimeError` or `ValueError`, so the route would answer 500
        raise RuntimeError(f"VNTextPatch wrote {target.name}, which is not a YSTB scenario: {e}") from e
    for m in msgs:
        if not ystb.holds(plain, m.body.replace("[r]", "\r\n")):
            raise RuntimeError(f"VNTextPatch wrote no translation into {rel}: line {m.ordinal} is not in the script")


def _archives(workdir: Path) -> list[Path]:
    """The archives the import read, in the order it read them, so a later archive still wins a name."""
    manifest = workdir / "source" / MANIFEST
    if not manifest.is_file():
        raise RuntimeError("this project has no record of the archives it was imported from; import the game from "
                           "its .ypf archive to build a patch")
    return [Path(name) for name in json.loads(manifest.read_text("utf-8"))["archives"]]


def _originals(workdir: Path) -> dict[str, tuple[YpfArchive, YpfEntry]]:
    """Each script's archive entry, from the archives the import read: a later archive's entry replaces an earlier
    one's, as the import took it."""
    found: dict[str, tuple[YpfArchive, YpfEntry]] = {}
    for path in _archives(workdir):
        try:
            archive = read_ypf(path)
        except (OSError, YpfFormatError) as e:
            raise RuntimeError(f"cannot read {path} to build the patch from it; re-import the game: {e}") from e
        for entry in archive.entries:
            if _is_script(entry.name) and not _is_engine_file(entry.name):
                found[_basename(entry.name)] = (archive, entry)
    return found


class YurisAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "yuris"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.ybn` message is cp932

    def is_sidecar(self, rel: str) -> bool:
        return _is_script(rel)

    def patch_filename(self) -> str:
        return "patch.ypf"

    def identify(self, game_path: Path) -> bool:
        return any(p.suffix.lower() == ".exe" for p in game_path.iterdir()) and any(
            is_ypf(p) for p in game_path.rglob("*.ypf"))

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
            scripts, archives = (self._folder_scripts(extracted_dir) if extracted_dir is not None
                                 else self._archive_scripts(game_path, exclude_archives))
            story = _scripts(rel for rel, _ in scripts)
            if not story:
                raise ImportFailed("", 0, "no .ybn scripts found")
            _check_unique_basenames(story)
            command_list = next(((rel, data) for rel, data in scripts
                                 if _is_engine_file(rel) and Path(rel).stem.lower() == COMMAND_LIST), None)
            if command_list is None:  # VNTextPatch reads every scenario through it
                raise ImportFailed("", 0, f"no {COMMAND_LIST}.ybn to read the scripts with")
            return self._extract(stage, story, dict(scripts), command_list, archives)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise

    def _archive_scripts(self, game_path: Path, exclude_archives: frozenset[str]
                         ) -> tuple[list[tuple[str, bytes]], list[Path]]:
        """Every .ybn entry of every archive that holds one, later archives overriding earlier ones by basename.
        Archives are probed by their entry names, so the 1.6 GB `cg.ypf` is never read whole and the script
        archive is found whatever it is called. The archives read come back with the scripts: the build takes its
        version, key and entry metadata from them."""
        excluded = {name.lower() for name in exclude_archives}
        archives = sorted((p for p in game_path.rglob("*.ypf") if p.name.lower() not in excluded), key=archive_order)
        chosen: dict[str, tuple[Path, str]] = {}
        read: list[Path] = []
        for archive in archives:
            try:
                rels = [_safe_relative(rel) for rel in read_names(archive) if _is_script(rel)]
            except YpfFormatError as e:
                raise ImportFailed(archive.name, 0, f"cannot read archive: {e}") from e
            if rels:
                read.append(archive)
            for rel in rels:
                key = _basename(rel)
                if chosen.get(key, (None,))[0] == archive:  # staged and extracted by basename
                    raise ImportFailed(rel, 0, f"duplicate script name: {key}")
                chosen[key] = (archive, rel)
        scripts = []
        for archive, rel in chosen.values():
            try:
                scripts.append((rel, next(e.payload for e in read_ypf(archive).entries if e.name == rel)))
            except (YpfFormatError, StopIteration) as e:
                raise ImportFailed(rel, 0, f"cannot read from {archive.name}: {e}") from e
        return scripts, read

    def _folder_scripts(self, folder: Path) -> tuple[list[tuple[str, bytes]], list[Path]]:
        paths = [p for p in sorted(folder.rglob("*")) if _is_script(p.name) and p.is_file()]
        return [(p.relative_to(folder).as_posix(), p.read_bytes()) for p in paths], []

    def _extract(self, stage: Path, scripts: list[str], data: dict[str, bytes],
                 command_list: tuple[str, bytes], archives: list[Path]) -> ImportResult:
        """Stage each script with its JSON sidecar, extracting one script per VNTextPatch call from a folder that
        holds `ysc.ybn`. A script that parses with no messages keeps its file and gets no sidecar; one the tool
        could not read is skipped and named in `unreadable`, because VNTextPatch exits 0 and writes no JSON either
        way and one bad scene must not cost the whole import. Every script failing means the command list itself
        could not be read, so that is an import failure rather than an import of nothing."""
        command_rel, command_data = command_list
        _stage(stage, command_rel, command_data)  # beside the scripts, where the export needs it too
        if archives:  # a folder import read no archive, so the build has nothing to take a patch's shape from
            (stage / MANIFEST).write_text(json.dumps({"archives": [str(p) for p in archives]}), encoding="utf-8")
        files, unreadable, failures = [], [], []
        for rel in scripts:
            _stage(stage, rel, data[rel])
            with tempfile.TemporaryDirectory(dir=stage) as tmp:
                script_dir, json_dir = Path(tmp, "script"), Path(tmp, "json")
                script_dir.mkdir()
                shutil.copyfile(stage / rel, script_dir / Path(rel).name)
                (script_dir / f"{COMMAND_LIST}.ybn").write_bytes(command_data)
                try:
                    output = _vntextpatch(self.settings, script_dir, json_dir)
                except subprocess.CalledProcessError as e:
                    raise ImportFailed(rel, 0, f"VNTextPatch failed: {e.stderr or e.stdout}") from e
                if _TOTAL_LINES not in output:
                    (stage / rel).unlink()  # the scene is skipped whole, not staged without its JSON
                    unreadable.append(rel)
                    failures.append(_tool_message(output, {Path(rel).name, f"{COMMAND_LIST}.ybn"}))
                    continue
                path = json_dir / f"{Path(rel).stem}.json"
                raw = path.read_bytes() if path.is_file() else None
            if raw is not None:
                (stage / f"{rel}.json").write_bytes(raw)
            files.append(ExtractedFile(rel, hashlib.sha256(data[rel]).hexdigest(), _messages(raw, rel) if raw else []))
        if unreadable and len(unreadable) == len(scripts):  # the command list is the one thing every script reads
            raise ImportFailed(unreadable[0], 0, f"no script could be read, so {command_rel} is unreadable: "
                                                 f"{failures[0]}")
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, None, sorted(unreadable))

    def export_scripts(
        self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path
    ) -> list[Path]:
        """Each sidecar gets its translated messages, then `insertlocal` writes them into the staged script. One call
        per script: a batch reports one result for the whole folder, so a script it could not write could not be
        named. The tool exits 0 either way, so what it wrote is the only signal, and a script is read back to prove
        the translation landed: its extractor reports `Total lines: 0` for some shapes whose text it wrote fine."""
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)
        command = next(iter(sorted((workdir / "source").rglob(f"{COMMAND_LIST}.ybn"))), None)
        if command is None:  # the import stages it beside the scripts
            raise RuntimeError(f"no {COMMAND_LIST}.ybn in the imported scripts; re-import the game")
        written = []
        nowrap, stage = _nowrap_settings(self.settings)  # once per export: the copy is the whole tool folder
        try:
            for rel, msgs in messages.items():
                if not msgs:
                    continue
                entries = _sidecar_entries(workdir / "source" / f"{rel}.json", rel, msgs)
                with tempfile.TemporaryDirectory() as tmp:
                    script_dir, json_dir = Path(tmp, "script"), Path(tmp, "json")
                    script_dir.mkdir()
                    json_dir.mkdir()
                    shutil.copyfile(workdir / "source" / rel, script_dir / _basename(rel))
                    shutil.copyfile(command, script_dir / command.name)  # VNTextPatch reads every script through it
                    (json_dir / f"{Path(rel).stem}.json").write_text(json.dumps(entries, ensure_ascii=False),
                                                                     encoding="utf-8")
                    output = _insert(nowrap, script_dir, json_dir, out_dir)
                target = out_dir / _basename(rel)
                (out_dir / command.name).unlink(missing_ok=True)  # the tool copies the command list through, unasked
                if not target.is_file() or not target.stat().st_size:
                    raise RuntimeError(f"VNTextPatch wrote no {target.name}: "
                                       f"{_tool_message(output, {target.name, command.name})}")
                _check_written(target, rel, msgs)
                written.append(target)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        if not written:
            raise RuntimeError("nothing to export")
        return written

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path) -> Path:
        """The exported scripts as one archive, in the original's shape: its version and name key, and each entry's
        own file type, name hash and checksum. `write_ypf` carries an unchanged payload's stored bytes and trailer
        through untouched and re-compresses a changed one, which then loses a trailer that described the old stream.
        The originals come from the archives the import recorded, since the build is handed only the scripts."""
        originals = _originals(workdir)
        entries, version, key = [], None, None
        for script in sorted(scripts_dir.iterdir()):
            if not script.is_file():
                continue
            original = originals.get(_basename(script.name))
            if original is None:
                raise RuntimeError(f"{script.name} is not in the archive the project was imported from; re-import "
                                   "the game")
            archive, entry = original
            version, key = archive.version, archive.key
            payload = script.read_bytes()
            entries.append(entry if payload == entry.payload else replace(entry, payload=payload, stored=b""))
        if not entries:
            raise RuntimeError("nothing to export")
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / self.patch_filename()
        write_ypf(target, entries, version=version, key=key)
        return target

    def install_patch(
        self, patch: Path, game_path: Path, needs_dll: bool, installed_name: str | None, installed_sha: str | None
    ) -> InstallResult:
        """The patch as a new `updateN.ypf`, the lowest free slot, never over a file that is not ours.

        `amanee.exe` carries `update1.ypf` .. `update9.ypf` and loads `pac/*.ypf` with the highest update winning,
        so `pac/` is where a patch belongs. Its strings do not say which folder it reads the updates from, so a slot
        counts as taken in either the root or `pac/` (a name in one place may shadow the other), and an install
        over our own file writes back where that file already is: a second install reuses the slot instead of
        leaving the first as an orphan.
        """
        if needs_dll:  # the flag belongs to the game's engine, not to this adapter, so it is stale
            raise ValueError("Yu-ris needs no unencrypted-DLL helper, so this project's DLL flag is stale; "
                             "re-import the game folder to clear it")
        slot = _slot_name(installed_name)  # only a slot this adapter writes may be reused
        if slot and _is_ours(game_path / slot, installed_sha):
            name = slot
        else:  # never overwrite an update that is not ours
            free = next((c for c in _slot_names() if not _taken(game_path, c)), None)
            if free is None:
                raise InstallConflict("the game folder already has update1.ypf to update9.ypf that are not ours; "
                                      "move them out first")
            name = _slot_path(game_path, free)
        target = game_path / name
        target.parent.mkdir(parents=True, exist_ok=True)  # a game folder without its pac/ (a test, a rebuild)
        _copy_in_place(patch, target)
        return InstallResult(name, _sha256(target), False)

    def uninstall_patch(
        self, game_path: Path, installed_name: str | None, installed_sha: str | None, installed_dll: bool
    ) -> None:
        """Delete the update this project installed, and only while it is still the file we wrote."""
        slot = _slot_name(installed_name)
        target = game_path / slot if slot else None
        if target is not None and _inside(target, game_path) and _is_ours(target, installed_sha):
            target.unlink()


def _copy_in_place(patch: Path, target: Path) -> None:
    """Copy beside the target, then move it into place in one step: a crash or a full disk leaves whatever was
    already at `target` untouched, and no partial file is ever visible under the slot's own name."""
    staging = target.with_name(f"{target.name}.part")
    try:
        shutil.copyfile(patch, staging)
        os.replace(staging, target)
    except BaseException:
        staging.unlink(missing_ok=True)
        raise


def _slot_name(name: str | None) -> str | None:
    """The slot a recorded name refers to, or None when it names anything else.

    A recorded name is joined onto the game folder, so it may only be a slot this adapter writes: `updateN.ypf` at
    the root or under `pac/`. A traversal, an absolute path or any other file is not ours to reuse or to delete.
    Windows stores a path with either separator, so both are accepted.
    """
    if not name:
        return None
    folder, _, base = name.replace("\\", "/").rpartition("/")
    base = base.lower()
    if folder.lower() not in ("", PAC) or not _UPDATE_NAME.fullmatch(base):
        return None
    return f"{PAC}/{base}" if folder else base


def _slot_names() -> list[str]:
    """The slots this adapter can own, lowest first, which is the order it fills them in.

    The engine and `archive_order` make the *highest* `updateN.ypf` win, so the lowest free slot is the weakest
    claim on the load order: a game that ships an official `update2.ypf` would shadow our `update1.ypf` and the
    patch would silently do nothing. Taking the lowest free slot is still the rule (it never overwrites an
    official update), so this is a field check rather than a code change.
    """
    return [f"update{i}.ypf" for i in range(1, 10)]


def _slot_path(game_path: Path, name: str) -> str:
    """Beside the game's archives when it has a `pac/` folder, which is where the engine reads them."""
    return f"{PAC}/{name}" if (game_path / PAC).is_dir() else name


def _taken(game_path: Path, name: str) -> bool:
    """A slot is taken wherever the file sits: the engine's own strings do not say which folder it reads."""
    return any(_occupied(folder / name) for folder in (game_path, game_path / PAC))


def _occupied(path: Path) -> bool:
    """`exists()` is false for a broken symlink, and a copy to one would be written through the link into whatever
    it points at, outside the game folder, so a link is taken even when its target is gone."""
    return path.is_symlink() or path.exists()


def _inside(path: Path, game_path: Path) -> bool:
    """The file's own folder with links followed, so a delete cannot be steered out of the game folder."""
    return path.parent.resolve().is_relative_to(game_path.resolve())


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _is_ours(path: Path, sha256: str | None) -> bool:
    return sha256 is not None and _sha256(path) == sha256


def _check_unique_basenames(rels: Iterable[str]) -> None:
    """Scripts are staged and extracted by basename, so two scripts of one name cannot both be imported."""
    seen: set[str] = set()
    for rel in rels:
        key = _basename(rel)
        if key in seen:
            raise ImportFailed(rel, 0, f"duplicate script name: {key}")
        seen.add(key)
