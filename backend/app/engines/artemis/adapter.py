"""Artemis: scripts read from `.pfs` archives with the bundled GARbro, VNTextPatch and the Lua reader.

A folder is this engine when it holds an `.exe` and an archive whose first three bytes say `pf6` or `pf8`, named
`*.pfs` or a split such as `*.pfs.002`; an older `pf2` archive holds no scripts. The scripts are either `.ast`, UTF-8,
read by VNTextPatch, or `scenario/*.lua` Lua tables read in-process (`lua_scenario`); both arrive as a `<rel>` +
`<rel>.json` pair and both install as loose files. The engine reads a loose file before the archived copy, so the
patch is a folder of exported scripts laid over the game's own tree. Detection probes the magic only; whether an
archive holds any script is the extraction's question.
"""

import hashlib
import json
import logging
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

from app.core.config import Settings
from app.engines import loose_install
from app.engines.artemis import lua_scenario
from app.engines.artemis.markup import UnknownMarkup, from_plain, to_plain
from app.engines.artemis.names import set_names, shown_names
from app.engines.base import (
    EngineAdapter,
    ExportMessage,
    ExtractedFile,
    ExtractedMessage,
    ImportFailed,
    ImportResult,
    InstallResult,
    NeedsExtraction,
    StaleExport,
)
from app.engines.bgi.adapter import named
from app.engines.kirikiri import scn
from app.engines.kirikiri.adapter import _safe_relative, _stage_bytes
from app.engines.yuris.adapter import _folder_files

PFS_MAGICS = (b"pf6", b"pf8")
# Kirikiri's dump and agent extraction refuse an Artemis project with this.
NOTHING_TO_EXTRACT = (
    "Dump by playing and Let an agent extract are Kirikiri's; an Artemis game's scripts come from Extract with bundled tools"
)
# Every script came back as a stub: the text is in the scripts but in a layout nothing here can read, so BGI's
# "nothing read" would be built from an empty `unreadable` list and explain nothing.
NO_TEXT = (
    "no script in a layout Tsumugi reads: this game's .ast files hold their text in per-language tables (text[N].ja), "
    "which VNTextPatch cannot read, and its .lua scripts hold no message"
)

logger = logging.getLogger(__name__)


def _has_magic(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(3) in PFS_MAGICS
    except OSError:
        return False  # a locked or unreadable archive is not evidence of this engine


def pfs_archives(game_path: Path) -> list[Path]:
    """Every script `.pfs` in the folder or one level down, sorted by path.

    A name counts when a `.pfs` part ends it or is followed only by `.` and digits, so a split archive such as
    `root.pfs.002` is found; the magic decides, so a `pf2` media split still is not.
    """
    found = (p for p in game_path.glob("*") if _pfs_name(p.name))
    below = (p for p in game_path.glob("*/*") if _pfs_name(p.name))
    return sorted(p for p in [*found, *below] if _has_magic(p))


def _pfs_name(name: str) -> bool:
    stem, dot, rest = name.lower().rpartition(".pfs")
    return bool(dot) and (not rest or (rest.startswith(".") and rest[1:].isdigit()))


def is_ast(rel: str) -> bool:
    return rel.lower().endswith(".ast")


def is_lua(rel: str) -> bool:
    return rel.lower().endswith(".lua")


def slots(entry: dict) -> list[str]:
    """A message's speaker slots as the JSON holds them: `names` for two, `name` for one, nothing for narration."""
    if "names" in entry:
        return entry["names"]
    if "name" in entry:
        return [entry["name"]]
    return []


def entry_hash(entry: dict) -> str:
    """Over the raw message, not the masked view, so the export's stale check compares like with like."""
    return hashlib.sha1(
        json.dumps([slots(entry) or None, entry["message"]], ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _valid_names(names: object) -> bool:
    return isinstance(names, list) and bool(names) and all(isinstance(n, str) and n for n in names)


def _valid(entry: object) -> bool:
    """A message's shape: a string `message`, and at most one of `name` (one slot) or `names` (two or more)."""
    if not isinstance(entry, dict) or not isinstance(entry.get("message"), str):
        return False
    if "name" in entry and "names" in entry:
        return False
    if "name" in entry:
        return isinstance(entry["name"], str) and bool(entry["name"])
    if "names" in entry:
        return _valid_names(entry["names"])
    return True


def read_entries(path: Path) -> list[dict] | None:
    """A sidecar's entries, or None when it is missing, is not UTF-8 JSON, or holds an entry this engine cannot hold.

    A malformed sidecar must not end a whole extraction, and the speaker shape decides how a message exports, so it
    is checked here rather than at the first write.
    """
    try:
        entries = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(entries, list) or not all(_valid(entry) for entry in entries):
        return None
    return entries


def _entries_for(source: list[dict], rel: str, msgs: list[ExportMessage]) -> list[dict]:
    """The sidecar's entries with the exported messages' text replaced and their names left exactly as they were.

    A name is not touched here on purpose: `insertlocal` writes an empty file and exits 0 for a change in slot count,
    so the slot the owner is shown is set on the written script instead (`artemis.names`). An ordinal outside the
    entries or a hash that no longer matches (the check reads the sidecar's own entry, before any replacing) means
    the source changed since the import. The exported body is a masked view (`artemis.markup`), so it goes back
    through `from_plain` with the tokens of *this* entry: that restores an `[exfont]` tag byte for byte and drops a
    ruby reading the translator left in, which the engine would otherwise draw as furigana over English.
    """
    replaced = {}
    for m in msgs:
        entry = source[m.ordinal] if 0 <= m.ordinal < len(source) else None
        if entry is None or entry_hash(entry) != m.source_hash:
            raise StaleExport(rel)
        _, tokens = to_plain(entry["message"])
        replaced[m.ordinal] = {**entry, "message": from_plain(m.body, tokens)}
    return [replaced.get(i, entry) for i, entry in enumerate(source)]


def _write_lua(workdir: Path, rel: str, msgs: list[ExportMessage], out_dir: Path) -> None:
    """A `scenario/*.lua` with the translated strings spliced in, then read back. No tool runs: the reader and the
    writer are this app's own.

    A name tag is never written: the game draws a speaker name from an image plate (`name_<speaker>.png`), so English
    in `["0"]` would blank the plate. A `[[…]]` string cannot hold a line break, so a body the pipeline wrapped is
    joined back into one line.
    """
    source = read_entries(workdir / "source" / f"{rel}.json")
    if source is None:
        raise RuntimeError(f"cannot read the {rel} sidecar; re-import the game")
    asked = [{**entry, "message": " ".join(entry["message"].splitlines())} for entry in _entries_for(source, rel, msgs)]
    try:
        data = lua_scenario.write_script(
            (workdir / "source" / rel).read_bytes(), [entry["message"] for entry in asked]
        )
    except ValueError as e:
        raise RuntimeError(f"{rel}: {e}") from e
    _check_lua(rel, data, asked)
    target = out_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)  # only now: a script that failed the read-back leaves no file for it


def _check_lua(rel: str, data: bytes, asked: list[dict]) -> None:
    """Prove what was written: the bytes parsed again, and every entry compared with the one handed to the writer.

    Comparing every message, not just the one translated, is what catches a splice that landed on the wrong span: the
    writer works by byte offset, so a block whose tag precedes its text can shift the rest of the file.
    """
    entries = lua_scenario.read_entries(data)
    if entries is None:
        raise RuntimeError(f"{rel}: the written script cannot be read back")
    if len(entries) != len(asked):
        raise RuntimeError(f"{rel}: the written script holds {len(entries)} messages, not {len(asked)}")
    for i, (entry, want) in enumerate(zip(entries, asked)):
        if entry["message"] != want["message"] or slots(entry) != slots(want):
            raise RuntimeError(f"{rel}: the written script differs at entry {i + 1}")


def _write_one(
    settings: Settings, workdir: Path, rel: str, msgs: list[ExportMessage], out_dir: Path, names: Mapping[str, str]
) -> None:
    """`insertlocal` on one script, then the shown name slot, then the read-back. Only a script that passes is kept.

    The temporary folders are per script: `insertlocal` copies every input script it has no JSON for, so its input
    folder must hold exactly this one. The written text is edited as text (an `.ast` is UTF-8), then read back with
    `extractlocal` — looked up on the module at call time, so a test can replace it.
    """
    source = read_entries(workdir / "source" / f"{rel}.json")
    if source is None:
        raise RuntimeError(f"cannot read the {rel} sidecar; re-import the game")
    entries = _entries_for(source, rel, msgs)
    with tempfile.TemporaryDirectory(dir=workdir) as tmp:
        script_dir, json_dir, written_dir = Path(tmp, "script"), Path(tmp, "json"), Path(tmp, "out")
        script_dir.mkdir()
        json_dir.mkdir()
        shutil.copyfile(workdir / "source" / rel, script_dir / Path(rel).name)
        (json_dir / f"{Path(rel).stem}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        try:
            scn.insert(settings, script_dir, json_dir, written_dir)
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"VNTextPatch failed on {rel}: {e.stderr or e.stdout}") from e
        path = written_dir / Path(rel).name
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError(f"cannot read back the {rel} VNTextPatch wrote: it wrote no file")
        # read as bytes: a text-mode read would collapse the `\r\n` an `.ast` script uses into `\n`
        text = path.read_bytes().decode("utf-8")
        wanted = _wanted(source, msgs, names, rel)
        data = set_names(text, wanted).encode("utf-8")
        _check_written(settings, rel, data, entries, wanted, Path(tmp))
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)  # only now: a script that failed the read-back leaves no file for it


def _wanted(source: list[dict], msgs: list[ExportMessage], names: Mapping[str, str], rel: str) -> list[list[str]]:
    """The slots each name table in the written script is to hold, in the file's own order, and a warning for every
    slot two left in Japanese (a name the owner has not translated yet, which is not a failure)."""
    exported = {m.ordinal: m for m in msgs}
    wanted = []
    for i, entry in enumerate(source):
        own = slots(entry)
        if not own:
            continue  # a narration has no name table, so it is not one of `set_names`' matches
        message = exported.get(i)
        if message is None:
            wanted.append(own)
            continue
        wanted_slots, kept = shown_names(own, message.speaker, names)
        if kept is not None:
            logger.warning("%s line %d: slot 2 '%s' has no glossary entry or character; kept in Japanese", rel, i, kept)
        wanted.append(wanted_slots)
    return wanted


def _check_written(
    settings: Settings, rel: str, data: bytes, asked: list[dict], wanted: list[list[str]], work: Path
) -> None:
    """Prove what was written: `extractlocal` on the bytes, compared against the entries handed to `insertlocal`.

    An empty file, a script it cannot read, or a different entry count is a failure, and so is any entry whose text
    or slots differ from the asked-for ones — every entry is compared, not just the first, so a write that landed one
    message and lost the next is caught. `insertlocal` exits 0 whatever it wrote, so this is the only signal there is.
    """
    from app.engines.artemis import extract  # deferred: `extract` imports this module's `read_entries` and friends

    entries, message = extract.read_one(settings, rel, data, work, extract.subprocess_run)
    if entries is None:
        raise RuntimeError(f"cannot read back the {rel} VNTextPatch wrote: {message}")
    if len(entries) != len(asked):
        raise RuntimeError(f"VNTextPatch wrote {rel} without line {len(asked) - 1}")
    # an entry with no name table is not one of `set_names`' matches, so its slots are the empty list
    wanted_by_entry = dict(zip((i for i, entry in enumerate(asked) if slots(entry)), wanted))
    for i, entry in enumerate(entries):
        if entry["message"] != asked[i]["message"] or slots(entry) != wanted_by_entry.get(i, []):
            raise RuntimeError(f"VNTextPatch wrote {rel} without line {i}")


def _patch_files(patch: Path) -> list[tuple[str, Path]]:
    """Every exported script under the patch, as `(archive path, file)`: `.ast` and `scenario/*.lua` both install
    loose, and one folder of them is one patch. A `.lua` outside `scenario/` is the engine's own script and is not
    installed over."""
    found = [*patch.rglob("*.ast"), *patch.rglob("*.lua")]
    rels = [p.relative_to(patch).as_posix() for p in sorted(found)]
    return [(rel, patch / rel) for rel in rels if not rel.lower().endswith(".lua") or lua_scenario.is_scenario(rel)]


def _check_unique_rels(rels: list[str]) -> None:
    """Two rels that differ only in case are one file on Windows, so each whole lower-cased rel must be unique."""
    seen: set[str] = set()
    for rel in rels:
        key = _safe_relative(rel).lower()
        if key in seen:
            raise ImportFailed(rel, 0, f"duplicate script name: {key}")
        seen.add(key)


def _messages(entries: list[dict]) -> list[ExtractedMessage]:
    """One message per sidecar entry, `ordinal` being its index.

    `source_raw` is the masked view (`app.engines.artemis.markup`): ruby becomes a `base《reading》` hint and a font tag
    a `[Tn]` placeholder, since a write would destroy either. `source_hash` stays over the raw message, so the export's
    stale check compares like with like. A message holding markup this engine does not know raises `UnknownMarkup`: it
    would otherwise be translated around and written back over the game's own markup.

    The speaker is slot one. A message's slots are alternative display names for one character (`鈴芽` / `少女`), and
    slot one is the identity the game looks a character up by, so it is what a `Line` resolves on.
    """
    messages = []
    for i, entry in enumerate(entries):
        names = slots(entry)
        view, _ = to_plain(entry["message"])
        messages.append(ExtractedMessage(i, "dialogue" if names else "narration", names[0] if names else None, view,
                                         entry_hash(entry)))
    return messages


class ArtemisAdapter(EngineAdapter):
    @classmethod
    def engine_name(cls) -> str:
        return "artemis"

    @classmethod
    def writes_cp932(cls) -> bool:
        return False  # a `.ast` script stores UTF-8

    @classmethod
    def plain_text(cls) -> bool:
        return True  # an `.ast` message is plain: no markup, a real newline for a break

    @classmethod
    def reads_speaker_names(cls) -> bool:
        return True  # a `.ast` carries the speaker's Japanese name, which the export looks up in `names`

    @classmethod
    def nothing_to_extract(cls) -> str | None:
        return NOTHING_TO_EXTRACT

    def is_sidecar(self, rel: str) -> bool:
        # both are written whole; the export checks each against its sidecar. A `.lua` only under `scenario/`: a
        # `system/*.lua` is the engine's own and is never a script of ours
        return is_ast(rel) or lua_scenario.is_scenario(rel)

    def patch_filename(self) -> str:
        """Empty: the patch is the folder of exported scripts, not a file (see `build_patch`)."""
        return ""

    def __init__(self, settings: Settings):
        self.settings = settings

    def identify(self, game_path: Path) -> bool:
        return bool(pfs_archives(game_path)) and any(p.suffix.lower() == ".exe" for p in game_path.iterdir())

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
        """Stage every readable script of the extracted folder with its JSON sidecar beside it.

        The folder is what the extraction job filled (`extract.py`); this only reads it, so no tool runs and no archive
        is opened. A `.ast` and a `scenario/*.lua` are both a `<rel>` + `<rel>.json` pair: VNTextPatch read the first,
        the Lua reader the second, and the import cannot tell them apart. A script whose JSON is missing or unusable is
        named in `unreadable` and skipped, because one bad scene must not cost the whole import; a stub scene (`[]`) is
        skipped quietly, and every script coming back a stub is `NO_TEXT`, since importing nothing would orphan every
        line the project has. `game_path`, `exclude_archives` and `encrypted` do not apply: the job already chose the
        archives.
        """
        story = [rel for rel in _folder_files(extracted_dir) if is_ast(rel) or lua_scenario.is_scenario(rel)]
        if not story:
            raise NeedsExtraction()
        stage = workdir / "source.new"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        unreadable: list[str] = []
        try:
            _check_unique_rels(story)
            files = self._stage_scripts(stage, extracted_dir, story, unreadable)
            if not files:
                # An import that staged nothing would orphan every line the project has (apply_import treats a file
                # missing from the result as gone), so a run that read no script at all is a failure, not a success.
                if unreadable:
                    raise ImportFailed(unreadable[0], 0, f"could not read any story script: {named(unreadable)}")
                raise ImportFailed("", 0, NO_TEXT)
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)  # workdir/source is never touched
            raise
        if unreadable:  # a warning, not info: this is the line that says the import is incomplete
            logger.warning("Import could not read %d scripts: %s", len(unreadable), ", ".join(unreadable))
        return ImportResult(sorted(files, key=lambda f: f.relative_path), False, unreadable=sorted(unreadable))

    def _stage_scripts(
        self, stage: Path, folder: Path, story: list[str], unreadable: list[str]
    ) -> list[ExtractedFile]:
        """Each readable script with its JSON. A stub keeps no file: there is nothing to translate and nothing to patch."""
        files = []
        for rel in story:
            entries = read_entries(folder / f"{rel}.json")
            if entries is None:
                unreadable.append(rel)
                continue
            if not entries:
                continue
            try:
                messages = _messages(entries)
            except UnknownMarkup as e:
                logger.warning("%s: %s", rel, e)
                unreadable.append(rel)
                continue
            data = (folder / rel).read_bytes()
            _stage_bytes(stage, rel, data)
            # re-written rather than copied: the export reads this, so a BOM in the tool's own file must not reach it
            (stage / f"{rel}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            files.append(ExtractedFile(rel, hashlib.sha256(data).hexdigest(), messages))
        return files

    def export_scripts(
        self,
        workdir: Path,
        config: dict,
        messages: dict[str, list[ExportMessage]],
        out_dir: Path,
        names: Mapping[str, str] | None = None,
    ) -> list[Path]:
        """Each script with its translated messages, the English in the shown name slot, and the result read back.

        A `.ast` goes through `insertlocal`, a `scenario/*.lua` through `lua_scenario.write_script`; both are read back
        and compared entry by entry, and only a script that holds what was asked for reaches `out_dir`. Slot one of an
        `.ast` name table is the character's identity (the key the game looks faces and voices up by), so it is never
        written: the names handed to `insertlocal` are the source's own, and slot two is set on the written text
        afterwards (`artemis.names`). `insertlocal` refuses a change in slot count by writing an empty file and exiting
        0, so nothing it says can be trusted. One script per call in its own folders, because a batch reports one
        result for the whole folder and a script it refused could not be named.
        """
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True)
        written = []
        for rel in sorted(rel for rel, msgs in messages.items() if msgs):
            if is_lua(rel):
                _write_lua(workdir, rel, messages[rel], out_dir)
            else:
                _write_one(self.settings, workdir, rel, messages[rel], out_dir, names or {})
            written.append(out_dir / rel)
        return written

    def build_patch(self, scripts_dir: Path, out_dir: Path, workdir: Path | None = None) -> Path:
        """Nothing is packed: the engine reads a loose file in the game folder before the same entry in an archive, so the
        patch *is* the folder of exported scripts, laid out as the archive tree. A folder with no script in it is a
        failed build, not an empty patch."""
        if not _patch_files(scripts_dir):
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
        """Copy each `**/*.ast` and `**/*.lua` into the game folder at its archive path, making the folders it needs.
        No DLL.

        The build folder mirrors the archive tree, so `script/scene_a.ast` lands as `script/scene_a.ast` and
        `scenario/01/a.lua` as `scenario/01/a.lua`: the entry names in `installed_files` are `/`-separated archive
        paths. A folder the install made is recorded so uninstall can remove it again (`loose_install`). The game's
        `.pfs` is never touched: a loose file is read first.
        """
        return loose_install.install(_patch_files(patch), game_path, installed_files)

    def uninstall_patch(
        self,
        game_path: Path,
        installed_name: str | None,
        installed_sha: str | None,
        installed_dll: bool,
        installed_files: dict[str, str] | None = None,
    ) -> None:
        """Delete only files whose hash is still the one we wrote, then the folders this install made and left empty."""
        loose_install.uninstall(game_path, installed_files)
