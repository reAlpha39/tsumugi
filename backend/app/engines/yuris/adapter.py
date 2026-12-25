"""Yu-ris: scripts read from the folder the extraction job leaves, and written back by `script_write`.

The archives are read and each script's entries taken by `extract.py` (run by the extraction job), which leaves
`<script>` and `<script>.json` pairs, the command list `ysc.ybn` and `archives.json` in one folder. The import only
reads that folder: no archive, no tool call. It takes the lines from each JSON, and reads the scripts themselves for the
game's name list, which says whose name a speaker is.

The export writes the translations, and the English of each listed name, into the staged scripts. A script whose entries
no longer equal its JSON is stale.

`build_patch` is handed the exported scripts and the project folder, so it needs the archives the extraction read
from: their entries carry the metadata a patch has to repeat (file type, name hash, checksum) and the archives
themselves the version and name key. `MANIFEST` beside `source/` records them (the import copies it from the folder).

`install_patch` writes `updateN.ypf`, and the engine loads the *highest* `updateN.ypf` last, so a game that ships
an official update above the slot the patch took would shadow it and the patch would silently do nothing. Field
check: an install on a real game still shows translated text in game.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
from collections.abc import Collection, Iterable, Mapping, Sequence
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
    NeedsExtraction,
    StaleExport,
)
from app.engines.bgi.encoding import exportable, unstorable
from app.engines.kirikiri import scn
from app.engines.yuris import script as ybn
from app.engines.yuris.script_write import Written, name_calls, name_english, unnamed_names, write
from app.engines.yuris.ypf import YpfArchive, YpfEntry, YpfFormatError, is_ypf, read_ypf, write_ypf

# The command list beside every scenario, and the engine's own scripts: menus and config, not story.
COMMAND_LIST = "ysc"
ENGINE_FILES = frozenset({"ysc", "yscfg", "yse", "ysl", "yst", "yst_list", "ysv"})
MANIFEST = "archives.json"  # the archives the extraction read, for the build to take its metadata from
PAC = "pac"  # where the engine reads its archives, and so where a patch slot belongs

# Kirikiri's dump and agent extraction refuse a Yu-ris project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a Yu-ris game's scripts come from Extract with bundled tools"
)

_UPDATE_NAME = re.compile(r"update([1-9])\.ypf")
_BODY_MARKS = re.compile(r"\[\[|\[r\]")  # an escaped `[`, and a row break
logger = logging.getLogger(__name__)


def archive_order(path: Path) -> tuple:
    """The engine loads `data.ypf` first, the rest alphabetically, and `updateN.ypf` last, so an update wins."""
    name = path.name.lower()
    if name == "data.ypf":
        return (0, 0, "")
    if m := _UPDATE_NAME.fullmatch(name):
        return (2, int(m[1]), "")
    return (1, 0, name)


_NO_WRAP = 1_000_000
_WRAP_SETTING = re.compile(r'(MonospaceCharactersPerLine"\s+value=")[^"\r\n]*(\")')


def _nowrap_settings(settings: Settings) -> tuple[Settings, Path]:
    """Settings whose `tool_dir` is a copy of the bundled tools with VNTextPatch's re-wrapping turned off, and the
    folder to delete afterwards. For the Artemis and AdvHD exports; Yu-ris writes its scripts itself.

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


def _folder_files(folder: Path | None) -> list[str]:
    """Every file under the folder, relative with forward slashes, sorted; none for no folder."""
    if folder is None or not folder.is_dir():
        return []
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def _read_sidecar(path: Path) -> bytes | None:
    """The sidecar's bytes when it holds a list of entries, None when it is missing or not one."""
    try:
        raw = path.read_bytes()
        entries = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(entries, list) and all(isinstance(e, dict) for e in entries) else None


def _messages(raw: bytes, rel: str = "", listed: Collection[str] = frozenset()) -> list[ExtractedMessage]:
    """One message per entry of the JSON, `ordinal` being the entry's index. A Yu-ris message is plain cp932 with no
    control codes, so it is kept verbatim. The speaker is the entry's `name` without its voice code, and only one of
    `listed`, or a `【…】` tag, when the game has a name list; the hash keeps the name as the script holds it."""
    messages = []
    for i, entry in enumerate(json.loads(raw.decode("utf-8-sig"))):
        name = entry.get("name")
        if "message" not in entry:
            raise ImportFailed(rel, i, "the JSON has an entry with no message")
        message = entry["message"]
        line_type = "dialogue" if name else "narration"
        messages.append(ExtractedMessage(i, line_type, ybn.speaker(name, listed), message, _hash(name, message)))
    return messages


def _command_names(rel: str, data: bytes) -> tuple[str, ...]:
    try:
        return ybn.command_names(data)
    except ybn.ScriptError as e:
        raise ImportFailed(rel, 0, str(e)) from e


def _read_scripts(folder: Path, story: list[str], names: Sequence[str]
                  ) -> tuple[dict[str, tuple[bytes, bytes]], frozenset[str], list[str]]:
    """Each script that can be imported, as its own bytes and its JSON's, the names those scripts list for their
    speakers, and the scripts with no usable JSON or that cannot be read."""
    found: dict[str, tuple[bytes, bytes]] = {}
    listed: frozenset[str] = frozenset()
    unreadable = []
    for rel in story:
        raw = _read_sidecar(folder / f"{rel}.json")
        if raw is None:
            unreadable.append(rel)
            continue
        data = (folder / rel).read_bytes()
        try:
            listed |= ybn.listed_names([ybn.read(data, names)])
        except ybn.ScriptError:
            unreadable.append(rel)
            continue
        found[rel] = data, raw
    return found, listed, unreadable


def _hash(name: str | None, message: str) -> str:
    return hashlib.sha1(json.dumps([name, message], ensure_ascii=False).encode("utf-8")).hexdigest()


def _source_scripts(source: Path) -> tuple[dict[str, ybn.Script], frozenset[str]]:
    """Every story script of `source/`, and the names they list for their speakers."""
    files = _folder_files(source)
    command = next((rel for rel in files if _is_script(rel) and Path(rel).stem.lower() == COMMAND_LIST), None)
    if command is None:  # the import stages it beside the scripts
        raise RuntimeError(f"no {COMMAND_LIST}.ybn in the imported scripts; re-import the game")
    scripts, listed, rel = {}, frozenset(), command
    try:
        names = ybn.command_names((source / command).read_bytes())
        for rel in _scripts(files):
            scripts[rel] = ybn.read((source / rel).read_bytes(), names)
            listed |= ybn.listed_names([scripts[rel]])
    except ybn.ScriptError as e:
        raise RuntimeError(f"{rel}: {e}") from e
    return scripts, listed


def _uses_english(script: ybn.Script, shown: Mapping[str, str]) -> bool:
    """Whether the script's name list asks for a name that has English; refuses one the game cannot store."""
    used = False
    for name, _ in name_calls(script):
        english = name_english(name, shown)
        if english and unstorable(english):
            raise RuntimeError(f'the English name "{english}" for {name} has a letter Shift-JIS cannot store')
        used = used or bool(english)
    return used


def _log_unnamed(scripts: Iterable[ybn.Script], shown: Mapping[str, str]) -> None:
    """One line for the whole build, from every name list, written or not."""
    names = list(dict.fromkeys(name for script in scripts for name in unnamed_names(script, shown)))
    if names:
        logger.warning("%d %s no English: %s", len(names),
                       "name in the game's name list has" if len(names) == 1 else "names in the game's name list have",
                       ", ".join(names))


def _log_lines(rel: str, script: ybn.Script, written: Written) -> None:
    """One line for each reason. A name-list line is not mentioned: its English comes from Characters."""
    entries = ybn.entries(script) if written.skipped else ()
    left = [i for i in written.skipped if entries[i].kind != "name"]
    for found, one, many in (
        (left, "translation left out, the game needs this line as it is",
         "translations left out, the game needs these lines as they are"),
        (written.dropped, "line written without the name variable in it",
         "lines written without the name variable in them"),
    ):
        if found:
            logger.warning("%s: %d %s (%s %s)", rel, len(found), one if len(found) == 1 else many,
                           "entry" if len(found) == 1 else "entries", ", ".join(map(str, found)))


def _texts(source: Path, rel: str, script: ybn.Script, msgs: list[ExportMessage]) -> dict[int, str]:
    """Each message's entry index and text, once the script's entries still equal its JSON."""
    raw = _read_sidecar(source / f"{rel}.json")
    found = ybn.entries(script)
    if raw is None or json.loads(raw.decode("utf-8-sig")) != ybn.as_json(found):
        raise StaleExport(rel)
    texts = {}
    for m in msgs:
        entry = found[m.ordinal] if 0 <= m.ordinal < len(found) else None
        if entry is None or _hash(entry.name, entry.message) != m.source_hash:
            raise StaleExport(rel)
        texts[m.ordinal] = _BODY_MARKS.sub(lambda mark: "[" if mark[0] == "[[" else "\r\n", m.body)
    return texts


def _write_script(source: Path, rel: str, script: ybn.Script, msgs: list[ExportMessage],
                  shown: Mapping[str, str], listed: frozenset[str]) -> tuple[Written, int]:
    """The script written in memory, and how many of its messages are in it."""
    try:
        texts = _texts(source, rel, script, msgs)
        written = write(script, texts, shown, listed)
    except ybn.ScriptError as e:
        raise RuntimeError(f"{rel}: {e}") from e
    _log_lines(rel, script, written)
    return written, len(texts) - len(written.skipped)


def _archives(workdir: Path) -> list[Path]:
    """The archives the import read, in the order it read them, so a later archive still wins a name."""
    manifest = workdir / "source" / MANIFEST
    if not manifest.is_file():
        raise RuntimeError("this project has no record of the archives it was extracted from; run Extract with "
                           "bundled tools again to build a patch")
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

    @classmethod
    def plain_text(cls) -> bool:
        return False  # a `.ybn` message keeps Kirikiri's `[r]` break

    @classmethod
    def reads_speaker_names(cls) -> bool:
        return True  # the game's name list gets the English names

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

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
        """Stage every script of the extracted folder with its JSON sidecar, the command list and `archives.json`.

        The folder is what the extraction job filled (`extract.py`); this only reads it, so no tool runs and no
        archive is opened. A script that cannot be read or whose JSON is missing or unusable is named in `unreadable`
        and skipped, because one bad scene must not cost the whole import; every script failing is an import failure
        instead, since importing nothing would orphan every line the project has. `game_path`, `exclude_archives` and
        `encrypted` do not apply: the job already chose the archives.
        """
        found = _folder_files(extracted_dir)
        story = _scripts(found)
        if not story:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            _check_unique_basenames(story)
            command_rel = next((rel for rel in found
                                if _is_script(rel) and Path(rel).stem.lower() == COMMAND_LIST), None)
            if command_rel is None:  # the export reads every scenario through it
                raise ImportFailed("", 0, f"no {COMMAND_LIST}.ybn to read the scripts with")
            command_list = (extracted_dir / command_rel).read_bytes()
            names = _command_names(command_rel, command_list)
            _stage(stage, command_rel, command_list)
            manifest = extracted_dir / MANIFEST
            if manifest.is_file():  # without it the build has nothing to take a patch's shape from, and says so
                (stage / MANIFEST).write_bytes(manifest.read_bytes())
            scripts, listed, unreadable = _read_scripts(extracted_dir, story, names)
            if not scripts:
                raise ImportFailed(unreadable[0], 0, f"no script could be read: {unreadable[0]} or its JSON is "
                                                     "unusable; run Extract with bundled tools again")
            files = self._stage_scripts(stage, scripts, listed)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, unreadable=sorted(unreadable))

    def _stage_scripts(self, stage: Path, scripts: dict[str, tuple[bytes, bytes]], listed: frozenset[str]
                       ) -> list[ExtractedFile]:
        """Each script with its JSON. One that parsed with no messages keeps its file and gets no sidecar."""
        files = []
        for rel, (data, raw) in scripts.items():
            _stage(stage, rel, data)
            messages = _messages(raw, rel, listed)
            if messages:
                (stage / f"{rel}.json").write_bytes(raw)
            files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
        return files

    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,  # Japanese to English, for the game's name list
    ) -> list[Path]:
        """The staged scripts with their translated messages and English names, written by `script_write`.

        A message's speaker is not used: the game takes the name from its own list. Every script is built and checked
        in memory before any is written, so a refused build leaves no script behind. Names alone are no patch.
        """
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)
        source = workdir / "source"
        shown = {japanese: exportable(english) for japanese, english in (names or {}).items()}
        scripts, listed = _source_scripts(source)
        for rel, msgs in messages.items():
            if msgs and rel not in scripts:
                raise StaleExport(rel)
        _log_unnamed(scripts.values(), shown)
        built, total = {}, 0
        for rel, script in scripts.items():
            msgs = messages.get(rel, [])
            if _uses_english(script, shown) or msgs:
                written, count = _write_script(source, rel, script, msgs, shown, listed)
                total += count
                if count or written.blob != script.blob:
                    built[out_dir / rel.rsplit("/", 1)[-1]] = written.blob  # basenames are unique (the import checked)
        if not total:
            raise RuntimeError("nothing to export")
        for path, blob in built.items():
            path.write_bytes(blob)
        return list(built)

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
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,  # a loose-file install's record; one archive needs none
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
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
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
