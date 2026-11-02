import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from app import garbro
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
from app.engines.bgi.encoding import UnencodableText, unencodable
from app.engines.bgi.markup import from_plain, to_plain
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import _check_unique_basenames, _stage_bytes
from app.wrap import wrap_lines

BGI_MAGIC = b"BURIKO ARC20"
BGI_BREAK = "\r\n"  # BGI's break is a real newline; `[r]` is Kirikiri markup it would draw as four characters
# Device names Win32 resolves instead of creating a file, whatever the extension.
_RESERVED_NAMES = frozenset({"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))})

logger = logging.getLogger(__name__)


def _is_bgi_archive(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        with path.open("rb") as f:
            return f.read(len(BGI_MAGIC)) == BGI_MAGIC
    except OSError:
        return False  # a locked or unreadable archive is not evidence of this engine


def bgi_archives(game_path: Path) -> list[Path]:
    """Every BURIKO ARC20 archive in the folder or one level down, sorted by path."""
    candidates = list(game_path.glob("*.arc")) + list(game_path.glob("*/*.arc"))
    return sorted(p for p in candidates if _is_bgi_archive(p))


class BgiAdapter(EngineAdapter):
    engine_id = "bgi"

    def __init__(self, settings: Settings, run: Callable[[list[str], Path], tuple[int, list[str]]] | None = None):
        self.settings = settings
        # The subprocess runner: the default one in production, a fake in tests. `EngineAdapter` fixes the
        # `import_scripts` signature, so a stop-aware runner cannot be passed per import; see the note there.
        self.run = run

    def identify(self, game_path: Path) -> bool:
        return bool(bgi_archives(game_path)) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())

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
        """Stage every readable story script as `<entry>.bgi` with VNTextPatch's JSON as `<entry>.bgi.json` beside it.

        `extracted_dir`, `exclude_archives` and `encrypted` do not apply: BGI scripts come out of the game's archives,
        and its install is loose files, never an archive of ours to skip.

        shortcut: no import path is Stop-killable, Kirikiri's included (its `run_tool` is a bare subprocess.run too),
        so this matches it rather than introducing a hole; give the adapter a tracked runner when imports move onto a
        job.
        """
        from app.engines.bgi.extract import extract_scripts, subprocess_run  # extract imports this module

        run = self.run or subprocess_run
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            scripts, unreadable = extract_scripts(self.settings, game_path, workdir, logger.info, run)
            if not scripts and not unreadable:  # nothing found is a failure, not an import that kept nothing
                raise ImportFailed("", 0, "no story scripts found in the game's archives")
            files = self._stage(stage, scripts, workdir, run, unreadable)
            if not files:
                # An import that staged nothing would orphan every line the project has (apply_import treats a file
                # missing from the result as gone), so a run that read no script at all is a failure, not a success.
                raise ImportFailed("", 0, _nothing_read(unreadable))
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        if unreadable:  # a warning, not info: this is the line that says the import is incomplete
            logger.warning("Import could not read %d scripts: %s", len(unreadable), ", ".join(unreadable))
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, unreadable=unreadable)

    def _stage(
        self,
        stage: Path,
        scripts: dict[str, bytes],
        workdir: Path,
        run: Callable[[list[str], Path], tuple[int, list[str]]],
        unreadable: list[str],
    ) -> list[ExtractedFile]:
        """Write each script and its sidecar; a script VNTextPatch reads no longer is reported, not dropped."""
        from app.engines.bgi.extract import read_one

        paths = {name: f"{name.replace(chr(92), '/')}.bgi" for name in scripts}
        _check_unique_basenames(paths.values())  # two entries differing only in case land on one file
        files = []
        for name, data in scripts.items():
            # shortcut: `extract_scripts` already parsed this script to test it, so each is read twice; return the
            # entries from there when 186 extra VNTextPatch calls per import start to matter.
            entries = read_one(self.settings, data, workdir, run)
            if entries is None:
                unreadable.append(name)
                continue
            if not entries:  # read fine, no strings: nothing to translate and nothing to patch, as for a .scn
                continue
            target = _stage_bytes(stage, paths[name], data)
            sidecar = target.with_name(target.name + ".json")
            sidecar.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            files.append(ExtractedFile(paths[name], hashlib.sha256(data).hexdigest(), _messages(entries)))
        return files

    def export_scripts(
        self, workdir: Path, config: dict, messages: dict[str, list[ExportMessage]], out_dir: Path
    ) -> list[Path]:
        """Each staged script's sidecar with its translated messages, then `insertlocal` writes the script.

        Not `KirikiriAdapter._export_scn`: that ends in `to_psb`, which writes the PSB's backslash-n break. BGI's
        break is a real newline, so a message is handed over exactly as it stands. `insertlocal` copies every input
        script it has no JSON for, so its input folder holds only the scripts exported here.

        Shift-JIS is checked first, before anything is written: `insertlocal` writes `?` for what cp932 cannot store,
        and an emoji produced a script `extractlocal` could not read at all, both while exiting 0.
        """
        messages = {rel: msgs for rel, msgs in messages.items() if msgs}
        if lines := unencodable(messages):
            raise UnencodableText(lines)
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)
        if not messages:
            return []
        with tempfile.TemporaryDirectory() as tmp:
            scn_dir, json_dir = Path(tmp, "script"), Path(tmp, "json")
            scn_dir.mkdir()
            json_dir.mkdir()
            for rel, msgs in messages.items():  # basenames are unique (the import checked)
                entries = _sidecar_entries(workdir / "source" / f"{rel}.json", rel, msgs)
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

    def build_patch(self, scripts_dir: Path, out_dir: Path) -> Path:
        """Nothing is packed: the engine reads a loose file in the game folder before the same entry in an archive, so the
        patch *is* the folder of exported scripts. A folder with no script in it is a failed build, not an empty patch."""
        if not any(p.is_file() for p in scripts_dir.glob("*.bgi")):
            raise RuntimeError(f"no script to install in {scripts_dir}")
        return scripts_dir

    def install_patch(
        self,
        patch: Path,
        game_path: Path,
        needs_dll: bool,
        installed_name: str | None,
        installed_sha: str | None,
        installed_files: dict[str, str] | None = None,
    ) -> InstallResult:
        """Copy each `<entry>.bgi` into the game folder as `<entry>`: archive entries are extensionless, and a loose file
        of that name is what the engine reads instead of the archived copy. No DLL: BGI needs none.

        A file of that name already there is ours only while its hash is the one we recorded, so an official loose
        script is never overwritten. Every target is checked before anything is copied, and a copy that fails removes
        the ones already written, so a failed install never leaves a half-translated game behind. A script the previous
        install wrote and this patch no longer holds is removed, so nothing is left untracked in the game folder.
        """
        ours = installed_files or {}
        targets = []
        for script in sorted(patch.glob("*.bgi")):
            entry = script.stem
            target = _install_target(game_path, entry)
            if target.exists() and not _is_ours(target, ours.get(entry)):
                raise InstallConflict(f"the game folder already has a {entry} that is not ours; move it out first")
            targets.append((entry, script, target))
        if not targets:  # an empty folder would report a successful install that changed nothing
            raise ValueError("the patch holds no scripts; build it again")
        # Each script is written beside its target and then renamed over it, so a copy that fails part way never
        # touches a working install and never leaves a truncated script in the game folder. A previous install's
        # files are only replaced once the new bytes are complete on disk.
        staged: list[tuple[Path, Path]] = []
        try:
            for _, script, target in targets:
                temporary = target.with_name(f"{target.name}.tsumugi-new")
                staged.append((temporary, target))
                shutil.copyfile(script, temporary)
            files = {entry: _sha256(temporary) for (temporary, _), (entry, _, _) in zip(staged, targets)}
            for temporary, target in staged:
                os.replace(temporary, target)
        except BaseException:
            for temporary, _ in staged:
                with suppress(OSError):  # a temporary that is locked must not stop the others being removed
                    temporary.unlink(missing_ok=True)
            raise
        # A rebuild can hold fewer scripts than the last install (a translation discarded, a scene no longer
        # readable). The leftover loose file would stay in English and `files` would no longer name it, so uninstall
        # could never remove it. Only after the new files are in place, and only while it is still the one we wrote.
        for entry, digest in ours.items():
            if entry in files:
                continue
            try:
                target = _install_target(game_path, entry)
            except InstallConflict:
                continue  # a name our own guard now refuses: we cannot have written it, so there is nothing to remove
            if not _is_ours(target, digest):
                continue  # the user replaced it, so it is theirs now
            try:
                target.unlink()
            except OSError:
                # Locked (the game is running, a scanner holds it). The new files are already in place, so the install
                # succeeded: keep this entry tracked so uninstall and the next install try again rather than leaving the
                # folder and the database disagreeing.
                files[entry] = digest
        return InstallResult(f"{len(files)} files", _manifest(files), False, files)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        """Delete only files whose hash is still the one we wrote: the user may have replaced one with their own."""
        for entry, digest in (installed_files or {}).items():
            target = _install_target(game_path, entry)
            if _is_ours(target, digest):
                target.unlink()


def is_bgi(rel: str) -> bool:
    return rel.lower().endswith(".bgi")


def _install_target(game_path: Path, entry: str) -> Path:
    """Where the loose script for an archive entry goes. The entry name came out of an untrusted archive, so an
    absolute name, a drive or stream (`:`), a UNC or a `..`-like part is refused rather than written outside the game
    folder. The resolved path must still be inside the folder, which also catches a symlinked subfolder. A trailing
    dot or space is refused too: Win32 strips it, so `evil.` and `evil` would write one file under two names."""
    if garbro.unsafe_names([entry]) or entry != entry.rstrip(" ."):
        raise InstallConflict(f"unsafe entry name in the archive: {entry!r}")
    if entry.upper().split(".")[0] in _RESERVED_NAMES:
        raise InstallConflict(f"reserved device name in the archive: {entry!r}")
    target = (game_path / entry).resolve()
    if not target.is_relative_to(game_path.resolve()):
        raise InstallConflict(f"unsafe entry name in the archive: {entry!r}")
    return target


def _is_ours(path: Path, sha256: str | None) -> bool:
    """The same rule Kirikiri's install uses: a file without a recorded hash is never ours."""
    return sha256 is not None and path.is_file() and _sha256(path) == sha256


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _manifest(files: dict[str, str]) -> str:
    """One hash standing for the whole install (what `installed_patch_sha256` holds), so a project keeps a single
    value to compare, while `files` keeps the per-file hashes uninstall needs."""
    text = "\n".join(f"{name} {digest}" for name, digest in sorted(files.items()))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def wrap_bgi(text: str, width: int) -> str:
    """Wrapped like a Kirikiri message, joined with BGI's break instead of `[r]`.

    shortcut: `wrap_lines` counts `[x]` as a zero-width tag, and BGI's `[` is literal text, so a BGI line
    containing one wraps short. A line whose *source* has a bracket does not translate today (the pipeline masks with
    the Kirikiri parser), and `collect_exports` un-escapes `[[` before wrapping; fix the count with per-engine masking.
    """
    return BGI_BREAK.join(wrap_lines(text, width))


def _sidecar_entries(sidecar: Path, rel: str, msgs: list[ExportMessage]) -> list[dict]:
    """The sidecar's entries with the exported messages replaced, and the `name` too where the message carries a
    speaker. Nothing is escaped: BGI's break is a real newline, so a message leaves exactly as it stands. An ordinal
    outside the entries or a hash that no longer matches (the check reads the sidecar's own entry, before any
    replacing) means the source changed since the import.

    The exported body is a masked view (`app.engines.bgi.markup`), so it goes back through `from_plain` with the
    tokens of *this* entry: that restores the `FF 01` cue byte for byte and drops a ruby reading the translator left
    in, which the engine would otherwise draw as furigana over English.
    """
    entries = json.loads(sidecar.read_bytes().decode("utf-8-sig"))
    replaced = {}
    for m in msgs:
        entry = entries[m.ordinal] if 0 <= m.ordinal < len(entries) else None
        if entry is None or scn.entry_hash(entry.get("name"), entry["message"]) != m.source_hash:
            raise StaleExport(rel)
        speaker = {} if m.speaker is None else {"name": m.speaker}  # no speaker leaves the entry's own name
        _, tokens = to_plain(entry["message"])
        replaced[m.ordinal] = {**entry, **speaker, "message": from_plain(m.body, tokens)}
    return [replaced.get(i, entry) for i, entry in enumerate(entries)]


def _nothing_read(unreadable: list[str]) -> str:
    """The failure message for an import that read no script at all, naming what it could not read."""
    if not unreadable:
        return "the game's archives hold no script with any text in it"
    shown = ", ".join(unreadable[:5])
    more = f" and {len(unreadable) - 5} more" if len(unreadable) > 5 else ""
    return f"could not read any story script: {shown}{more}"


def _messages(entries: list[dict]) -> list[ExtractedMessage]:
    """One message per JSON entry, `ordinal` being its index.

    `source_raw` is the masked view (`app.engines.bgi.markup`): the `FF 01` cue becomes a `[[Tn]]` placeholder because
    a write would destroy it, ruby becomes a `base《reading》` hint, and a stray `<` goes. `source_hash` stays over the
    raw message, so the export's stale check compares like with like. `to_kag` is not used: BGI text is plain, and it
    would turn a real `[` into `[[` that no export could undo.
    """
    messages = []
    for i, entry in enumerate(entries):
        name, message = entry.get("name"), entry["message"]
        view, _ = to_plain(message)
        messages.append(
            ExtractedMessage(i, "dialogue" if name else "narration", name, view, scn.entry_hash(name, message))
        )
    return messages
