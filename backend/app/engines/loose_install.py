"""The loose files an engine reads before its archived copy, and the folders an install had to make.

BGI and Artemis both ship a translation as files laid over the game's own tree, guarded by one hash per file so a
file that is not ours is never overwritten and uninstall only deletes ours. An entry name is an archive-relative
path: BGI's entries are bare stems and Artemis's sit in folders (`script/aibeya03_01-1.ast`), so one module handles
both. A folder the install made is recorded in `installed_files` under a key ending in `/` with `FOLDER_MARK` as its
value, so uninstall can remove it again without a new database column; a folder the game already had is never
recorded and never removed.
"""

import hashlib
import os
import shutil
from contextlib import suppress
from pathlib import Path

from app import garbro
from app.engines.base import InstallConflict, InstallResult

# The `installed_files` value under a key ending in "/" that records a folder this install made (`{"script/": ""}`).
# A file's value is always its sha256, so a mark cannot be mistaken for one.
FOLDER_MARK = ""
# Device names Win32 resolves instead of creating a file, whatever the extension.
_RESERVED_NAMES = frozenset({"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))})


def install_target(game_path: Path, entry: str) -> Path:
    """Where the loose script for an archive entry goes. The entry name came out of an untrusted archive, so an
    absolute name, a drive or stream (`:`), a UNC or a `..`-like part is refused rather than written outside the game
    folder. Every `/`-separated part is checked on its own, because a test on the whole name passes `script/CON.ast`;
    a part holding a backslash is refused because Win32 reads it as a separator, so `script\\CON.ast` would hide
    the part after it. A part ending in a dot or a space is refused too: Win32 strips it, so `evil.` and `evil` would
    write one file under two names, and an empty part (`a//b`, `script/`) is refused rather than collapsed by `Path`.
    The resolved path must still be inside the folder, which also catches a symlinked subfolder."""
    if garbro.unsafe_names([entry]):
        raise InstallConflict(f"unsafe entry name in the archive: {entry!r}")
    for part in entry.split("/"):
        if not part or "\\" in part or part != part.rstrip(" ."):
            raise InstallConflict(f"unsafe entry name in the archive: {entry!r}")
        if part.upper().split(".")[0] in _RESERVED_NAMES:
            raise InstallConflict(f"reserved device name in the archive: {entry!r}")
    target = (game_path / entry).resolve()
    if not target.is_relative_to(game_path.resolve()):
        raise InstallConflict(f"unsafe entry name in the archive: {entry!r}")
    return target


def install(files: list[tuple[str, Path]], game_path: Path, installed_files: dict[str, str] | None) -> InstallResult:
    """Copy each `(entry, patch file)` to its archive path in the game folder, making the folders it needs.

    A file of that name already there is ours only while its hash is the one we recorded, so an official loose script
    is never overwritten. Every target is checked before anything is copied, and a copy that fails removes the ones
    already written, so a failed install never leaves a half-translated game behind. A script the previous install
    wrote and this patch no longer holds is removed, so nothing is left untracked in the game folder.
    """
    ours = installed_files or {}
    root = game_path.resolve()
    targets = []
    # Two entries that resolve to one file would stage the same temporary twice: the second rename would fail and
    # leave the first file behind untracked, where uninstall could never remove it. The filesystem is compared
    # case-insensitively because the game folder on Windows is.
    landed: set[str] = set()
    for entry, script in files:
        target = install_target(game_path, entry)
        if str(target).casefold() in landed:
            raise InstallConflict(f"two scripts in the patch land on one file: {entry!r}")
        landed.add(str(target).casefold())
        # A file byte-for-byte this patch's script is ours too: an install that failed while renaming left it in
        # place and recorded nothing, and refusing it would wedge every later install.
        if target.exists() and not (_is_ours(target, ours.get(entry)) or _is_ours(target, _sha256(script))):
            raise InstallConflict(f"the game folder already has a {entry} that is not ours; move it out first")
        targets.append((entry, script, target))
    if not targets:  # an empty folder would report a successful install that changed nothing
        raise ValueError("the patch holds no scripts; build it again")
    # A folder an earlier install made stays marked, so a rebuild that lands its scripts in the same place can still
    # remove it on uninstall.
    marks = {key: value for key, value in ours.items() if key.endswith("/")}
    made: dict[str, str] = {}
    # Each script is written beside its target and then renamed over it, so a copy that fails part way never touches a
    # working install and never leaves a truncated script in the game folder. A previous install's files are only
    # replaced once the new bytes are complete on disk.
    staged: list[tuple[Path, Path]] = []
    try:
        for _, script, target in targets:
            _make_folders(target, root, made)
            temporary = target.with_name(f"{target.name}.tsumugi-new")
            staged.append((temporary, target))
            shutil.copyfile(script, temporary)
        written = {entry: _sha256(temporary) for (temporary, _), (entry, _, _) in zip(staged, targets)}
        for temporary, target in staged:
            os.replace(temporary, target)
    except BaseException:
        for temporary, _ in staged:
            with suppress(OSError):  # a temporary that is locked must not stop the others being removed
                temporary.unlink(missing_ok=True)
        _remove_folders(made, root)  # a failed install leaves no folder it made
        raise
    tracked = {**marks, **made, **written}
    # A rebuild can hold fewer scripts than the last install (a translation discarded, a scene no longer readable). The
    # leftover loose file would stay in English and `tracked` would no longer name it, so uninstall could never remove
    # it. Only after the new files are in place, and only while it is still the one we wrote.
    for entry, digest in ours.items():
        if entry.endswith("/") or entry in tracked:
            continue
        try:
            target = install_target(game_path, entry)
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
            tracked[entry] = digest
    count = sum(1 for key in tracked if not key.endswith("/"))  # a folder mark is not a file
    return InstallResult(f"{count} files", _manifest(tracked), False, tracked)


def uninstall(game_path: Path, installed_files: dict[str, str] | None) -> None:
    """Delete only files whose hash is still the one we wrote, then the folders this install made and left empty.

    The user may have replaced a file with their own, and may have put one into a folder we made, so a folder is
    removed only while it is still there and empty.
    """
    ours = installed_files or {}
    for entry, digest in ours.items():
        if entry.endswith("/"):
            continue
        target = install_target(game_path, entry)
        if _is_ours(target, digest):
            target.unlink()
    _remove_folders({key: value for key, value in ours.items() if key.endswith("/")}, game_path.resolve())


def _make_folders(target: Path, root: Path, made: dict[str, str]) -> None:
    """Create each missing parent folder of `target`, recording every level it made.

    `install_target` has resolved `target` inside `root`, so walking up from its parent reaches `root`.
    """
    missing = []
    folder = target.parent
    while folder != root and not folder.exists():
        missing.append(folder)
        folder = folder.parent
    for folder in reversed(missing):
        folder.mkdir()
        made[f"{folder.relative_to(root).as_posix()}/"] = FOLDER_MARK


def _remove_folders(marks: dict[str, str], root: Path) -> None:
    """Remove the marked folders, deepest first, only while one still exists and is empty."""
    for key in sorted(marks, key=len, reverse=True):
        folder = install_target(root, key.rstrip("/"))
        if folder.is_dir() and not any(folder.iterdir()):
            with suppress(OSError):
                folder.rmdir()  # a locked folder stays: an empty one left behind is harmless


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
