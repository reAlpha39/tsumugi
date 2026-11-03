import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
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
    NeedsExtraction,
    StaleExport,
)
from app.engines.bgi.encoding import UnencodableText, unencodable
from app.engines.bgi.markup import from_plain, to_plain
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import _check_unique_basenames, _stage_bytes
from app.wrap import wrap_lines

BGI_MAGIC = b"BURIKO ARC20"
BGI_BREAK = "\r\n"  # BGI's break is a real newline; `[r]` is Kirikiri markup it would draw as four characters
# Kirikiri's dump and agent extraction refuse a BGI project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; a BGI game's scripts come from Extract with bundled tools"
)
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
    @classmethod
    def engine_name(cls) -> str:
        return "bgi"

    @classmethod
    def writes_cp932(cls) -> bool:
        return True  # a `.bgi` script stores Shift-JIS

    @classmethod
    def plain_text(cls) -> bool:
        return True  # a `.bgi` message is plain: no markup, a real newline for a break

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        return is_bgi(rel)  # a `.bgi` has no regions to parse: the export writes it whole

    def patch_filename(self) -> str:
        """Empty: the patch is the folder of exported scripts, not a file (see `build_patch`)."""
        return ""

    def __init__(self, settings: Settings):
        self.settings = settings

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
        """Stage every readable script of the extracted folder as `<entry>.bgi` with its `<entry>.bgi.json` beside it.

        The folder is what the extraction job (GARbro, then VNTextPatch) filled; this only reads it, so no tool runs.
        A script whose JSON is missing or unusable is reported in `unreadable`, and one with no strings is skipped.
        `game_path`, `exclude_archives` and `encrypted` do not apply: the install is loose files, never an archive
        of ours to skip.
        """
        found = extracted_dir.iterdir() if extracted_dir and extracted_dir.is_dir() else ()
        scripts = sorted((p for p in found if p.suffix.lower() == ".bgi" and p.is_file()), key=lambda p: p.name.lower())
        if not scripts:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        unreadable: list[str] = []
        try:
            files = self._stage(stage, scripts, unreadable)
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

    def _stage(self, stage: Path, scripts: list[Path], unreadable: list[str]) -> list[ExtractedFile]:
        """Write each script and its sidecar; a script with no usable JSON is reported, not dropped."""
        _check_unique_basenames([p.name for p in scripts])  # two names differing only in case land on one file
        files = []
        for script in scripts:
            entries = _read_entries(script.with_name(script.name + ".json"))
            if entries is None:
                unreadable.append(script.stem)
                continue
            if not entries:  # read fine, no strings: nothing to translate and nothing to patch, as for a .scn
                continue
            data = script.read_bytes()
            target = _stage_bytes(stage, script.name, data)
            target.with_name(target.name + ".json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            files.append(ExtractedFile(script.name, hashlib.sha256(data).hexdigest(), _messages(entries)))
        return files

    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,  # unused: BGI's speaker travels in the message, not in the script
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

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path | None = None) -> Path:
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
            # A file byte-for-byte this patch's script is ours too: an install that failed while renaming left it in
            # place and recorded nothing, and refusing it would wedge every later install.
            if target.exists() and not (_is_ours(target, ours.get(entry)) or _is_ours(target, _sha256(script))):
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


def named(unreadable: list[str]) -> str:
    """The first five names and a count of the rest."""
    more = f" and {len(unreadable) - 5} more" if len(unreadable) > 5 else ""
    return f"{', '.join(unreadable[:5])}{more}"


def _nothing_read(unreadable: list[str]) -> str:
    """The failure message for an import that read no script at all, naming what it could not read."""
    if not unreadable:
        return "the game's archives hold no script with any text in it"
    return f"could not read any story script: {named(unreadable)}"


def _read_entries(path: Path) -> list[dict] | None:
    """The sidecar's entries, or None when the file is missing, is not JSON, or is not a list of dicts that each carry
    a string `message` (the extraction job's output is a file on disk, so it is checked, not trusted)."""
    try:
        entries = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        return None
    if not isinstance(entries, list) or not all(isinstance(e, dict) and isinstance(e.get("message"), str) for e in entries):
        return None
    return entries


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
