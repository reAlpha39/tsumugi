"""Yu-ris: scripts out of a YPF archive through VNTextPatch, which needs the command list `ysc.ybn` beside each.

`VNTextPatch`'s `YurisScenarioScript.Load` reads `<folder>/ysc.ybn` from the script's own folder and fails without
it, so every staged script is extracted from a folder that holds a copy. One call per script, because a batch
reports a single `Total lines` and a scene with no text cannot then be told from an unreadable one.
"""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from app.core.config import Settings
from app.engines.base import EngineAdapter, ExportMessage, ExtractedFile, ExtractedMessage, ImportFailed, ImportResult
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import _safe_relative
from app.engines.yuris.ypf import YpfFormatError, is_ypf, read_names, read_ypf

# The command list beside every scenario, and the engine's own scripts: menus and config, not story.
COMMAND_LIST = "ysc"
ENGINE_FILES = frozenset({"ysc", "yscfg", "yse", "ysl", "yst", "yst_list", "ysv"})

_UPDATE_NAME = re.compile(r"update(\d)\.ypf")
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


class YurisAdapter(EngineAdapter):
    def __init__(self, settings: Settings):
        self.settings = settings

    @classmethod
    def engine_name(cls) -> str:
        return "yuris"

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
            scripts = self._folder_scripts(extracted_dir) if extracted_dir is not None else self._archive_scripts(
                game_path, exclude_archives)
            story = _scripts(rel for rel, _ in scripts)
            if not story:
                raise ImportFailed("", 0, "no .ybn scripts found")
            _check_unique_basenames(story)
            command_list = next(((rel, data) for rel, data in scripts
                                 if _is_engine_file(rel) and Path(rel).stem.lower() == COMMAND_LIST), None)
            if command_list is None:  # VNTextPatch reads every scenario through it
                raise ImportFailed("", 0, f"no {COMMAND_LIST}.ybn to read the scripts with")
            return self._extract(stage, story, dict(scripts), command_list)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise

    def _archive_scripts(self, game_path: Path, exclude_archives: frozenset[str]) -> list[tuple[str, bytes]]:
        """Every .ybn entry of every archive that holds one, later archives overriding earlier ones by basename.
        Archives are probed by their entry names, so the 1.6 GB `cg.ypf` is never read whole and the script
        archive is found whatever it is called."""
        excluded = {name.lower() for name in exclude_archives}
        archives = sorted((p for p in game_path.rglob("*.ypf") if p.name.lower() not in excluded), key=archive_order)
        chosen: dict[str, tuple[Path, str]] = {}
        for archive in archives:
            try:
                rels = [_safe_relative(rel) for rel in read_names(archive) if _is_script(rel)]
            except YpfFormatError as e:
                raise ImportFailed(archive.name, 0, f"cannot read archive: {e}") from e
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
        return scripts

    def _folder_scripts(self, folder: Path) -> list[tuple[str, bytes]]:
        paths = [p for p in sorted(folder.rglob("*")) if _is_script(p.name) and p.is_file()]
        return [(p.relative_to(folder).as_posix(), p.read_bytes()) for p in paths]

    def _extract(self, stage: Path, scripts: list[str], data: dict[str, bytes],
                 command_list: tuple[str, bytes]) -> ImportResult:
        """Stage each script with its JSON sidecar, extracting one script per VNTextPatch call from a folder that
        holds `ysc.ybn`. A script that parses with no messages keeps its file and gets no sidecar; one the tool
        could not read is skipped and named in `unreadable`, because VNTextPatch exits 0 and writes no JSON either
        way and one bad scene must not cost the whole import. Every script failing means the command list itself
        could not be read, so that is an import failure rather than an import of nothing."""
        command_rel, command_data = command_list
        _stage(stage, command_rel, command_data)  # beside the scripts, where the export needs it too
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
        raise NotImplementedError("the Yu-ris export lands in Task 6")

    def build_patch(self, scripts_dir: Path, out_dir: Path) -> Path:
        raise NotImplementedError("the Yu-ris patch build lands in Task 6")

    def install_patch(
        self, patch: Path, game_path: Path, needs_dll: bool, installed_name: str | None, installed_sha: str | None
    ):
        raise NotImplementedError("the Yu-ris install lands in Task 8")

    def uninstall_patch(
        self, game_path: Path, installed_name: str | None, installed_sha: str | None, installed_dll: bool
    ) -> None:
        raise NotImplementedError("the Yu-ris uninstall lands in Task 8")


def _check_unique_basenames(rels: Iterable[str]) -> None:
    """Scripts are staged and extracted by basename, so two scripts of one name cannot both be imported."""
    seen: set[str] = set()
    for rel in rels:
        key = _basename(rel)
        if key in seen:
            raise ImportFailed(rel, 0, f"duplicate script name: {key}")
        seen.add(key)
