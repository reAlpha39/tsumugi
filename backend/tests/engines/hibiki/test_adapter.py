"""`HibikiAdapter`: detection, direct import from the game `.exe`/archives, CP932 export, patch build, and the
safe install/uninstall for both a new `init.txt` slot and an archive that already exists.

Every game folder here is synthetic: the exe is `tests.engines.hibiki.helpers`'s tiny PE with a real `IDI_ARC`, and
the archives are written by the product's own `dat` codec. No line is taken from a real game.
"""

import hashlib
import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.db.models import Line
from app.engines import ADAPTERS, BY_ENGINE, detect
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.base import ExportMessage, ImportFailed, InstallConflict, StaleExport, promote_source
from app.engines.bgi.encoding import UnencodableText
from app.engines.hibiki import adapter as hibiki_adapter
from app.engines.hibiki.adapter import BUILD_MANIFEST, META_FILE, HibikiAdapter, ImportCancelled, NOTHING_TO_EXTRACT
from app.engines.hibiki.dat import DatEntry, build_dat, parse_toc, xor_payload
from app.importer import apply_import
from app.projects import create_project
from tests.engines.hibiki.helpers import KEY, build_idi_arc, build_pe, make_dat_with_lst

DIALOGUE = '@nm t="愛子" s=aik_0122\nこんにちは[np]\n'
RUBY = '@nm t="愛子"\n力[力\'ちから]を込めた[np]\n'
NARRATION = '雨が降っていた[np]\n'
CHOICE = '@exlink txt="何か買って行く" target="*branch1"\n'
COMMENT_ONLY = '; nothing here\n*label\n'

# Later archives override earlier ones; `empty.ks` has no message and is skipped.
ARCHIVES = [
    ("arc/system.dat", {"common.ks": NARRATION, "system_only.ks": RUBY}, True),
    ("arc/add_base.dat", {"base_only.ks": NARRATION}, False),
    ("arc/add0.dat", {"add0_only.ks": NARRATION}, False),
    ("arc/append01.dat", {"common.ks": DIALOGUE, "choice.ks": CHOICE, "empty.ks": COMMENT_ONLY}, False),
]
INIT = (
    '@addarc path="arc/system.dat"\n'
    '@addarc path="arc/add_base.dat"\n'
    '@add_patch name="arc/add"\n'
    '@addarc path="arc/append01.dat"\n'
    '@addarc path="append7.dat"\n'
)
# No free slot at all, so the chosen slot is the existing `system.dat` and the install must back it up.
REPLACE_INIT = '@addarc path="arc/system.dat"\n'
NO_KS_INIT = '@addarc path="arc/system.dat"\n@addarc path="append7.dat"\n'
NO_KS_ARCHIVES = [("arc/system.dat", {"readme.txt": "hello"}, True)]

# CRLF throughout: a multi-line message whose region raw holds `[r]\r\n`, which the import hashes as-is. Reading
# the staged script in text mode would translate it to `\n` and raise StaleExport.
CRLF_DIALOGUE = '@nm t="愛子"\r\nHello[r]\r\nworld[np]\r\n'
CRLF_ARCHIVES = [("arc/system.dat", {"crlf.ks": CRLF_DIALOGUE.encode("cp932")}, True)]


def write_game(folder: Path, *, archives=ARCHIVES, init_text=INIT, key: bytes = KEY,
               with_loop: bool = True) -> Path:
    """A synthetic hibiki game folder: a PE with `IDI_ARC` plus the `.dat` archives it declares."""
    (folder / "arc").mkdir(parents=True, exist_ok=True)
    lst: list[DatEntry] = []
    for rel, scripts, base in archives:
        payloads = [(name, text if isinstance(text, bytes) else text.encode("cp932"))
                    for name, text in scripts.items()]
        if base:  # a base archive's real TOC lives in the exe's `<stem>.lst`
            raw, entries = make_dat_with_lst(payloads, key)
            lst.extend(entries)
        else:
            raw = build_dat(payloads, key)
        (folder / rel).write_bytes(raw)
    idi = build_idi_arc(init_text.encode("cp932"), lst, key)
    (folder / "bride.exe").write_bytes(build_pe(idi, key, with_loop=with_loop))
    return folder


def adapter() -> HibikiAdapter:
    return HibikiAdapter(load_settings())


def imported(tmp_path, *, archives=ARCHIVES, init_text=INIT):
    game = write_game(tmp_path / "game", archives=archives, init_text=init_text)
    work = tmp_path / "work"
    work.mkdir()
    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)
    return game, work, result


def file_of(result, rel):
    return next(f for f in result.files if f.relative_path == rel)


def message(result, rel, body, speaker=None, ordinal=0):
    source = file_of(result, rel).messages[ordinal]
    return ExportMessage(source.ordinal, source.source_hash, speaker if source.line_type == "dialogue" else None, body)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(tmp_path, work, messages):
    """Export `messages` and build the patch, returning `(patch, out_dir)`.

    The build writes into `work/build`, exactly where `patching.build` puts it for `workdir = ctx.dir`, so a later
    import finds the record that says what our install occupies.
    """
    scripts = work / "build/scripts"
    adapter().export_scripts(work, {}, messages, scripts)
    return adapter().build_patch(scripts, work / "build", work), scripts


def read_patch(patch: Path, key: bytes = KEY) -> dict[str, str]:
    data = patch.read_bytes()
    out = {}
    for entry in parse_toc(data):
        payload = xor_payload(data[entry.offset:entry.offset + entry.size], key)
        out[entry.name] = payload.decode("cp932")
    return out


def install(game, patch, previous=None):
    return adapter().install_patch(
        patch, game, False, previous.name if previous else None, previous.sha256 if previous else None,
        previous.files if previous else None,
    )


def uninstall(game, installed):
    adapter().uninstall_patch(game, installed.name, installed.sha256, False, installed.files)


def snapshot(game: Path) -> dict[str, bytes]:
    return {p.relative_to(game).as_posix(): p.read_bytes() for p in sorted(game.rglob("*")) if p.is_file()}


# --- identify --------------------------------------------------------------


def test_identify_accepts_a_synthetic_hibiki_folder(tmp_path):
    assert adapter().identify(write_game(tmp_path / "game"))


def test_identify_refuses_an_empty_folder(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    assert adapter().identify(game) is False


def test_identify_refuses_a_kirikiri_or_advhd_folder(tmp_path):
    kirikiri = tmp_path / "kirikiri"
    kirikiri.mkdir()
    (kirikiri / "game.exe").write_bytes(b"MZ" + bytes(64))
    (kirikiri / "data.xp3").write_bytes(b"XP3")
    assert adapter().identify(kirikiri) is False
    advhd = tmp_path / "advhd"
    advhd.mkdir()
    (advhd / "AdvHD.exe").write_bytes(b"MZ" + bytes(64))
    (advhd / "Rio.arc").write_bytes(b"not an arc")
    assert adapter().identify(advhd) is False


def test_identify_refuses_a_corrupt_exe_and_ignores_unins000(tmp_path):
    corrupt = tmp_path / "corrupt"
    (corrupt / "arc").mkdir(parents=True)
    (corrupt / "bride.exe").write_bytes(b"MZ" + b"garbage" * 40)
    (corrupt / "arc/system.dat").write_bytes(b"data")
    assert adapter().identify(corrupt) is False

    game = write_game(tmp_path / "game")
    for dat in list(game.glob("*.dat")) + list((game / "arc").glob("*.dat")):
        dat.unlink()
    (game / "unins000.dat").write_bytes(b"an uninstaller, not an archive")
    assert adapter().identify(game) is False  # a lone unins000.dat is not a game archive


# --- import ----------------------------------------------------------------


def test_import_reads_archives_in_order_and_skips_comment_only_scripts(tmp_path):
    game, work, result = imported(tmp_path)

    assert [f.relative_path for f in result.files] == [
        "add0_only.ks", "base_only.ks", "choice.ks", "common.ks", "system_only.ks",
    ]
    assert [m.line_type for m in file_of(result, "common.ks").messages] == ["dialogue"]
    assert file_of(result, "common.ks").messages[0].speaker_raw == "愛子"
    assert file_of(result, "common.ks").messages[0].source_raw == "こんにちは"  # the append archive won
    assert file_of(result, "choice.ks").messages[0].line_type == "choice"
    assert (work / "source.new/empty.ks").exists() is False
    assert (work / "source").exists() is False  # staged only, until promote_source

    meta = json.loads((work / "source.new" / META_FILE).read_text(encoding="utf-8"))
    assert meta == {"key": KEY.hex(), "slot_rel": "append7.dat", "replaces_existing": False,
                    "original_sha256": None, "exe_rel": "bride.exe"}
    assert file_of(result, "common.ks").source_sha256 == sha((work / "source.new/common.ks").read_bytes())


def test_import_reads_ruby_as_a_plain_hint(tmp_path):
    _, _, result = imported(tmp_path)
    assert file_of(result, "system_only.ks").messages[0].source_raw == "力力《ちから》を込めた"


def test_import_raises_when_no_ks_scripts_exist(tmp_path):
    game = write_game(tmp_path / "game", archives=NO_KS_ARCHIVES, init_text=NO_KS_INIT)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(ImportFailed, match="no .ks scripts found"):
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert not (work / "source.new").exists()


def test_import_raises_when_the_exe_has_no_idi_arc(tmp_path):
    game = tmp_path / "game"
    (game / "arc").mkdir(parents=True)
    (game / "arc/system.dat").write_bytes(b"data")
    (game / "bride.exe").write_bytes(b"MZ" + bytes(64))
    with pytest.raises(ImportFailed):
        adapter().import_scripts(game, None, tmp_path / "work", {}, frozenset(), None)


def test_import_records_structured_events_on_success(tmp_path):
    _game, _work, result = imported(tmp_path)

    assert result.events
    keys = {"id", "created_at", "stage", "kind", "decision", "message", "line_ids", "data"}
    for event in result.events:
        assert set(event) == keys
        assert event["stage"] == "import"
        assert event["kind"] in ("info", "guard", "failed")
        assert isinstance(event["id"], int) and isinstance(event["message"], str)
        assert isinstance(event["decision"], bool)
        assert event["line_ids"] == [] and isinstance(event["data"], dict)
    assert [e["id"] for e in result.events] == list(range(1, len(result.events) + 1))
    assert any(e["data"].get("exe") == "bride.exe" for e in result.events)  # the .exe is named
    assert any(e["data"].get("key_bytes") == 259 for e in result.events)  # key length
    assert any(e["data"].get("key_method") == "text_loop" for e in result.events)  # recovery method
    assert any(e["data"].get("archives") == 4 for e in result.events)  # archive count
    assert any(e["data"].get("slot_rel") == "append7.dat" for e in result.events)  # patch slot
    assert any(e["data"].get("files") == 5 for e in result.events)  # imported summary
    assert any(e["decision"] for e in result.events)  # Decisions filter shows the key/slot/summary milestones


def test_import_records_failed_event_on_exe_or_script_error(tmp_path):
    # A corrupt IDI_ARC: the exe is identified, but no key or table can be read from its resource.
    corrupt = tmp_path / "corrupt"
    (corrupt / "arc").mkdir(parents=True)
    (corrupt / "arc/system.dat").write_bytes(b"data")
    (corrupt / "bride.exe").write_bytes(build_pe(b"not a dat" * 32, KEY))
    with pytest.raises(ImportFailed) as exc:
        adapter().import_scripts(corrupt, None, tmp_path / "work", {}, frozenset(), None)
    assert exc.value.events and exc.value.events[-1]["kind"] == "failed"
    assert exc.value.events[-1]["message"]  # names the failure reason
    assert any(e["data"].get("exe") == "bride.exe" for e in exc.value.events)  # emitted before reading the exe

    # A readable game whose one .ks is not CP932: the info steps precede the terminal failed event.
    bad = write_game(tmp_path / "bad", archives=[("arc/system.dat", {"bad.ks": b"\x81"}, True)],
                     init_text=REPLACE_INIT)
    work = tmp_path / "work2"
    work.mkdir()
    with pytest.raises(ImportFailed) as exc2:
        adapter().import_scripts(bad, None, work, {}, frozenset(), None)
    assert exc2.value.events[-1]["kind"] == "failed"
    assert "bad.ks" in exc2.value.events[-1]["message"]
    assert "is not CP932 text" in exc2.value.events[-1]["message"]
    assert exc2.value.events[-1]["data"] == {"file": "bad.ks"}
    assert any(e["kind"] == "info" for e in exc2.value.events[:-1])

    # A parse error has a line: the terminal event names the script and the line.
    parse = write_game(tmp_path / "parse",
                       archives=[("arc/system.dat", {"bad.ks": '@nm t="愛子\nこんにちは[np]\n'}, True)],
                       init_text=REPLACE_INIT)
    work3 = tmp_path / "work3"
    work3.mkdir()
    with pytest.raises(ImportFailed) as exc3:
        adapter().import_scripts(parse, None, work3, {}, frozenset(), None)
    terminal = exc3.value.events[-1]
    assert terminal["kind"] == "failed"
    assert terminal["message"] == "bad.ks:1: unclosed quote"
    assert terminal["data"] == {"file": "bad.ks", "line": 1}


def test_import_summarizes_skipped_empty_scripts_in_events(tmp_path):
    _game, _work, result = imported(tmp_path)  # ARCHIVES holds one comment-only empty.ks

    skipped = [e for e in result.events if "skipped" in e["data"]]
    assert len(skipped) == 1  # one summary event, not one per skipped script
    assert skipped[0]["data"]["skipped"] == 1
    assert all("empty.ks" not in e["message"] for e in result.events)


def _many_script_archive(count: int):
    return [("arc/system.dat", {f"s{i:02d}.ks": NARRATION for i in range(count)}, True)]


def test_import_streams_events_and_periodic_progress_via_on_event(tmp_path):
    game = write_game(tmp_path / "game", archives=_many_script_archive(55), init_text=INIT)
    work = tmp_path / "work"
    work.mkdir()
    seen: list[dict] = []

    result = adapter().import_scripts(game, None, work, {}, frozenset(), None, on_event=seen.append)

    assert seen == result.events  # every event was streamed as it was logged, in order
    assert any(e["message"] == "parsed 50/55 .ks script(s)" for e in seen)

    # Without a sink the same import stays quiet: progress needs `on_event`, and nothing else is invented.
    quiet_work = tmp_path / "quiet"
    quiet_work.mkdir()
    quiet = adapter().import_scripts(game, None, quiet_work, {}, frozenset(), None)
    assert not any(e["message"].startswith("parsed ") for e in quiet.events)


def test_import_aborts_cleanly_when_cancelled_raises_import_cancelled(tmp_path):
    game = write_game(tmp_path / "game", archives=_many_script_archive(5), init_text=INIT)
    work = tmp_path / "work"
    work.mkdir()
    seen: list[dict] = []

    def two_scripts_staged() -> bool:
        stage = work / "source.new"
        return stage.is_dir() and sum(1 for _ in stage.glob("*.ks")) >= 2

    with pytest.raises(ImportCancelled):
        adapter().import_scripts(game, None, work, {}, frozenset(), None,
                                 on_event=seen.append, cancelled=two_scripts_staged)

    assert not (work / "source.new").exists()  # the half-staged import is cleaned up
    assert not any(e["kind"] == "failed" for e in seen)  # a cancel is not a failure


def test_record_accepts_explicit_decision_override(db, make_job):
    from app.translation.events import record

    job = make_job(stage="import", options={})
    overridden = record(db, job.id, "import", "info", "explicit", decision=True)
    default_info = record(db, job.id, "import", "info", "default info")
    default_decision = record(db, job.id, "import", "failed", "default decision")
    db.flush()

    assert overridden.decision is True  # the caller's boolean wins over the kind
    assert default_info.decision is False  # `info` is not a decision kind
    assert default_decision.decision is True  # a decision kind keeps its default when `decision` is omitted


def test_import_records_the_lst_fallback_key_method(tmp_path):
    """Without a `.text` XOR loop the key comes from the `.lst` padding, and the event says so."""
    game = write_game(tmp_path / "game", with_loop=False)
    work = tmp_path / "work"
    work.mkdir()

    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)

    key_events = [e for e in result.events if "key_method" in e["data"]]
    assert len(key_events) == 1
    assert key_events[0]["data"]["key_method"] == "lst_fallback"
    assert key_events[0]["data"]["key_bytes"] == len(KEY)


def _fail(message):
    def boom(*_args, **_kwargs):
        raise OSError(message)
    return boom


def test_import_wraps_an_archive_read_oserror_in_events(tmp_path, monkeypatch):
    game = write_game(tmp_path / "game")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(hibiki_adapter, "read_archive_scripts", _fail("disk went away"))

    with pytest.raises(ImportFailed, match="cannot read the game's archives") as exc:
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert exc.value.events[-1]["kind"] == "failed"
    assert "disk went away" in exc.value.events[-1]["message"]
    assert not (work / "source.new").exists()


def test_import_wraps_a_stage_mkdir_oserror_in_events(tmp_path, monkeypatch):
    game = write_game(tmp_path / "game")
    work = tmp_path / "work"
    work.mkdir()
    real_mkdir = Path.mkdir

    def boom(self, *args, **kwargs):
        if self.name == "source.new":
            raise OSError("no space left on device")
        return real_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", boom)
    with pytest.raises(ImportFailed, match="cannot stage the import") as exc:
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert exc.value.events[-1]["kind"] == "failed"
    assert "no space left on device" in exc.value.events[-1]["message"]


def test_import_wraps_a_script_staging_oserror_in_events(tmp_path, monkeypatch):
    game = write_game(tmp_path / "game")
    work = tmp_path / "work"
    work.mkdir()

    def boom(stage, name, payload):
        raise OSError(f"cannot write {name}")

    monkeypatch.setattr(hibiki_adapter, "_stage_script", boom)
    with pytest.raises(ImportFailed, match="cannot stage") as exc:
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert exc.value.events[-1]["kind"] == "failed"
    assert "cannot write" in exc.value.events[-1]["message"]
    assert not (work / "source.new").exists()


def test_import_wraps_a_meta_write_oserror_in_events(tmp_path, monkeypatch):
    game = write_game(tmp_path / "game")
    work = tmp_path / "work"
    work.mkdir()
    real_write_text = Path.write_text

    def boom(self, *args, **kwargs):
        if self.name == META_FILE:
            raise OSError("disk full")
        return real_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", boom)
    with pytest.raises(ImportFailed, match="cannot stage the import") as exc:
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert exc.value.events[-1]["kind"] == "failed"
    assert "disk full" in exc.value.events[-1]["message"]
    assert not (work / "source.new").exists()


def test_import_wraps_a_slot_inspect_oserror_in_events(tmp_path, monkeypatch):
    game = write_game(tmp_path / "game", archives=[("arc/system.dat", {"common.ks": DIALOGUE}, True)],
                      init_text=REPLACE_INIT)
    work = tmp_path / "work"
    work.mkdir()

    def boom(_path):
        raise OSError("permission denied")

    monkeypatch.setattr(hibiki_adapter, "_sha256", boom)
    with pytest.raises(ImportFailed, match="cannot inspect") as exc:
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert exc.value.events[-1]["kind"] == "failed"
    assert "permission denied" in exc.value.events[-1]["message"]
    assert not (work / "source.new").exists()


def test_import_stages_a_new_slot_and_keeps_the_replace_case(tmp_path):
    game = write_game(tmp_path / "game", archives=[("arc/system.dat", {"common.ks": DIALOGUE}, True)],
                      init_text=REPLACE_INIT)
    work = tmp_path / "work"
    work.mkdir()
    adapter().import_scripts(game, None, work, {}, frozenset(), None)
    meta = json.loads((work / "source.new" / META_FILE).read_text(encoding="utf-8"))
    assert meta["slot_rel"] == "arc/system.dat"
    assert meta["replaces_existing"] is True
    assert meta["original_sha256"] == sha((game / "arc/system.dat").read_bytes())


def test_a_failed_import_leaves_source_alone(tmp_path, monkeypatch):
    game = write_game(tmp_path / "game")
    work = tmp_path / "work"
    (work / "source").mkdir(parents=True)
    (work / "source/kept.ks").write_text("kept", encoding="utf-8")
    calls = []
    real = hibiki_adapter.parse_ks

    def boom(text):
        calls.append(text)
        if len(calls) == 2:
            assert (work / "source.new").exists()
            raise OSError("disk full")
        return real(text)

    monkeypatch.setattr(hibiki_adapter, "parse_ks", boom)
    with pytest.raises(OSError, match="disk full"):
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert (work / "source/kept.ks").read_text(encoding="utf-8") == "kept"
    assert not (work / "source.new").exists()


def test_a_reimport_keeps_translations(tmp_path):
    game = write_game(tmp_path / "game")
    ctx = create_project(load_settings(), title="hibiki", game_path=game, extracted_dir=None,
                         game_exe="bride.exe", engine="hibiki")
    with ctx.Session() as db:
        apply_import(db, adapter().import_scripts(game, None, ctx.dir, {}, frozenset(), None))
        db.commit()
    promote_source(ctx.dir)
    with ctx.Session() as db:
        line = db.query(Line).first()
        line.translation, line.status = "Hello.", "drafted"
        db.commit()
        line_id = line.id
    with ctx.Session() as db:
        summary = apply_import(db, adapter().import_scripts(game, None, ctx.dir, {}, frozenset(), None))
        db.commit()
        assert db.get(Line, line_id).translation == "Hello."
        assert db.query(Line).count() == 5
    assert (summary.kept, summary.new, summary.orphaned) == (5, 0, 0)


# --- export and build ------------------------------------------------------


def test_export_and_build_wrap_dialogue_but_not_choices(tmp_path):
    _, work, result = imported(tmp_path)
    promote_source(work)
    messages = {
        "common.ks": [message(result, "common.ks", "Hello there[r]my friend", speaker="Aiko")],
        "choice.ks": [message(result, "choice.ks", "Buy something?")],
    }
    patch, _ = build(tmp_path, work, messages)

    texts = read_patch(patch)
    assert texts["common.ks"].startswith('@nm t="Aiko"')
    assert "Hello there[r]my friend" in texts["common.ks"]
    assert "[np]" in texts["common.ks"]
    assert texts["choice.ks"] == '@exlink txt="Buy something?" target="*branch1"\n'

    record = json.loads((patch.parent / BUILD_MANIFEST).read_text(encoding="utf-8"))
    assert record == {"slot_rel": "append7.dat", "patch_sha256": sha(patch.read_bytes()),
                      "replaces_existing": False, "original_sha256": None}


def test_export_strips_ruby_hints(tmp_path):
    _, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work,
                     {"system_only.ks": [message(result, "system_only.ks", "My《power》 fist")]})
    assert "My fist" in read_patch(patch)["system_only.ks"]


def test_build_refuses_when_nothing_was_exported(tmp_path):
    _, work, _ = imported(tmp_path)
    promote_source(work)
    empty = tmp_path / "build/scripts"
    empty.mkdir(parents=True)
    with pytest.raises(RuntimeError, match="nothing to export"):
        adapter().build_patch(empty, tmp_path / "build", work)


def test_export_raises_a_stale_export_when_the_source_changed(tmp_path):
    _, work, result = imported(tmp_path)
    promote_source(work)
    (work / "source/common.ks").write_text('@nm t="愛子"\nこんばんは[np]\n', encoding="cp932")
    with pytest.raises(StaleExport, match="common.ks"):
        adapter().export_scripts(work, {}, {"common.ks": [message(result, "common.ks", "Hello")]},
                                 tmp_path / "build/scripts")


def test_export_refuses_text_cp932_cannot_store(tmp_path):
    _, work, result = imported(tmp_path)
    promote_source(work)
    with pytest.raises(UnencodableText):
        adapter().export_scripts(work, {}, {"common.ks": [message(result, "common.ks", "An—em dash")]},
                                 tmp_path / "build/scripts")


def test_export_preserves_crlf_and_does_not_raise_stale_export(tmp_path):
    game = write_game(tmp_path / "game", archives=CRLF_ARCHIVES)
    work = tmp_path / "work"
    work.mkdir()
    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)
    promote_source(work)
    src = file_of(result, "crlf.ks").messages[0]
    msg = ExportMessage(src.ordinal, src.source_hash, src.speaker_raw, "EN first[r]EN second")
    patch, _ = build(tmp_path, work, {"crlf.ks": [msg]})

    text = read_patch(patch)["crlf.ks"]
    assert "EN first[r]EN second" in text
    assert text.endswith("\r\n")  # the staged bytes are read and written raw, never newline-translated
    assert "\r\r\n" not in text
    assert "\n" not in text.replace("\r\n", "")


# --- install and uninstall -------------------------------------------------


def test_install_creates_a_new_slot_and_uninstall_removes_it(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    before = snapshot(game)

    installed = install(game, patch)

    assert installed.name == "append7.dat"
    assert installed.files == {}
    assert (game / "append7.dat").read_bytes() == patch.read_bytes()

    uninstall(game, installed)
    assert snapshot(game) == before  # no backup, no leftover slot


def test_install_refuses_a_foreign_file_in_the_new_slot(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    (game / "append7.dat").write_bytes(b"someone else's archive")

    with pytest.raises(InstallConflict, match="not ours"):
        install(game, patch)
    assert (game / "append7.dat").read_bytes() == b"someone else's archive"


def test_uninstall_refuses_a_modified_new_slot(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    installed = install(game, patch)
    (game / "append7.dat").write_bytes(b"edited by hand")

    with pytest.raises(InstallConflict, match="not the patch we installed"):
        uninstall(game, installed)
    assert (game / "append7.dat").read_bytes() == b"edited by hand"


def test_reinstall_refuses_a_modified_new_slot(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    first = install(game, patch)
    (game / "append7.dat").write_bytes(b"edited by hand")

    with pytest.raises(InstallConflict, match="not ours"):
        install(game, patch, first)


def test_install_replaces_an_existing_archive_and_keeps_the_original(tmp_path):
    game = write_game(tmp_path / "game",
                      archives=[("arc/system.dat", {"common.ks": DIALOGUE, "system_only.ks": RUBY}, True)],
                      init_text=REPLACE_INIT)
    original = (game / "arc/system.dat").read_bytes()
    work = tmp_path / "work"
    work.mkdir()
    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    before = snapshot(game)

    installed = install(game, patch)

    assert installed.name == "arc/system.dat"
    assert installed.files == {"arc/system.dat": sha(patch.read_bytes()),
                               "arc/system.dat.tsumugi-orig": sha(original)}
    assert (game / "arc/system.dat").read_bytes() == patch.read_bytes()
    assert (game / "arc/system.dat.tsumugi-orig").read_bytes() == original

    uninstall(game, installed)
    assert snapshot(game) == before


def test_install_refuses_a_patch_that_changed_after_the_build(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    before = snapshot(game)
    patch.write_bytes(patch.read_bytes() + b"edited")

    with pytest.raises(ValueError, match="build the patch again"):
        install(game, patch)
    assert snapshot(game) == before


def test_install_refuses_a_missing_build_record(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    (patch.parent / BUILD_MANIFEST).unlink()

    with pytest.raises(ValueError, match="build the patch again"):
        install(game, patch)
    assert not (game / "append7.dat").exists()


def test_install_refuses_a_slot_outside_the_game_folder(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    record = json.loads((patch.parent / BUILD_MANIFEST).read_text(encoding="utf-8"))
    record["slot_rel"] = "../escape.dat"
    (patch.parent / BUILD_MANIFEST).write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(InstallConflict, match="not inside the game folder"):
        install(game, patch)
    assert not (tmp_path / "escape.dat").exists()


def test_a_reimport_while_patched_reads_the_game_not_our_patch(tmp_path):
    """Fresh drafts land in `append7.dat`; re-importing must read the game's own archives, not our English."""
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    install(game, patch)

    again = adapter().import_scripts(game, None, work, {}, frozenset(), None)

    assert file_of(again, "common.ks").messages[0].source_raw == "こんにちは"
    meta = json.loads((work / "source.new" / META_FILE).read_text(encoding="utf-8"))
    assert meta["slot_rel"] == "append7.dat"  # our own slot counts as free, so the slot does not move
    assert meta["replaces_existing"] is False
    assert (game / "append7.dat").read_bytes() == patch.read_bytes()  # the import wrote nothing into the game


def test_a_reimport_while_a_replace_is_installed_reads_the_backup(tmp_path):
    game = write_game(tmp_path / "game",
                      archives=[("arc/system.dat", {"common.ks": DIALOGUE, "system_only.ks": RUBY}, True)],
                      init_text=REPLACE_INIT)
    work = tmp_path / "work"
    work.mkdir()
    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    install(game, patch)

    again = adapter().import_scripts(game, None, work, {}, frozenset(), None)

    assert file_of(again, "common.ks").messages[0].source_raw == "こんにちは"
    meta = json.loads((work / "source.new" / META_FILE).read_text(encoding="utf-8"))
    assert meta["replaces_existing"] is True
    assert meta["original_sha256"] == sha((game / "arc/system.dat.tsumugi-orig").read_bytes())


def test_nothing_to_extract_names_the_archives():
    assert adapter().nothing_to_extract() == NOTHING_TO_EXTRACT
    assert "archives" in NOTHING_TO_EXTRACT


# --- error and reinstall branches -----------------------------------------


def replacement(tmp_path, body="Hello."):
    """A replace-existing game imported and built: `(game, work, result, patch, original_bytes)`."""
    game = write_game(tmp_path / "game",
                      archives=[("arc/system.dat", {"common.ks": DIALOGUE, "system_only.ks": RUBY}, True)],
                      init_text=REPLACE_INIT)
    original = (game / "arc/system.dat").read_bytes()
    work = tmp_path / "work"
    work.mkdir()
    result = adapter().import_scripts(game, None, work, {}, frozenset(), None)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", body)]})
    return game, work, result, patch, original


def test_build_refuses_a_missing_import_record(tmp_path):
    _, work, _ = imported(tmp_path)
    promote_source(work)
    (work / "source" / META_FILE).unlink()
    with pytest.raises(RuntimeError, match="no import record"):
        adapter().build_patch(tmp_path / "build/scripts", tmp_path / "build", work)


def test_build_refuses_an_unusable_import_record(tmp_path):
    _, work, _ = imported(tmp_path)
    promote_source(work)
    (work / "source" / META_FILE).write_text("{ not json", encoding="utf-8")
    with pytest.raises(RuntimeError, match="no import record"):
        adapter().build_patch(tmp_path / "build/scripts", tmp_path / "build", work)


def test_build_refuses_an_import_record_without_a_key(tmp_path):
    _, work, _ = imported(tmp_path)
    promote_source(work)
    (work / "source" / META_FILE).write_text(json.dumps({"slot_rel": "append7.dat"}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="not usable"):
        adapter().build_patch(tmp_path / "build/scripts", tmp_path / "build", work)


def test_build_refuses_a_key_that_is_not_hex(tmp_path):
    _, work, _ = imported(tmp_path)
    promote_source(work)
    (work / "source" / META_FILE).write_text(
        json.dumps({"key": "zz", "slot_rel": "append7.dat"}), encoding="utf-8")
    scripts = tmp_path / "build/scripts"
    scripts.mkdir(parents=True)
    (scripts / "common.ks").write_bytes(b"x")
    with pytest.raises(RuntimeError, match="not valid hex"):
        adapter().build_patch(scripts, tmp_path / "build", work)


def test_install_refuses_a_replace_record_without_an_original_hash(tmp_path):
    game, _work, _result, patch, _original = replacement(tmp_path)
    record = json.loads((patch.parent / BUILD_MANIFEST).read_text(encoding="utf-8"))
    record["original_sha256"] = None
    (patch.parent / BUILD_MANIFEST).write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="build the patch again"):
        install(game, patch)
    assert not (game / "arc/system.dat.tsumugi-orig").exists()


def test_import_refuses_a_script_that_is_not_cp932(tmp_path):
    game = write_game(tmp_path / "game", archives=[("arc/system.dat", {"bad.ks": b"\x81"}, True)],
                      init_text=REPLACE_INIT)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(ImportFailed, match="is not CP932 text"):
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert not (work / "source.new").exists()


def test_import_refuses_an_unsafe_entry_name(tmp_path):
    game = write_game(tmp_path / "game", archives=[("arc/system.dat", {"../evil.ks": DIALOGUE}, True)],
                      init_text=REPLACE_INIT)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(ImportFailed, match="unsafe entry name"):
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert not (work / "source.new").exists()


def test_export_refuses_when_there_are_no_messages(tmp_path):
    _, work, _ = imported(tmp_path)
    promote_source(work)
    with pytest.raises(ValueError, match="nothing to export"):
        adapter().export_scripts(work, {}, {}, tmp_path / "build/scripts")


def test_reinstall_over_our_own_new_slot_succeeds(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    first = install(game, patch)

    again = install(game, patch, first)

    assert again.name == "append7.dat"
    assert (game / "append7.dat").read_bytes() == patch.read_bytes()


def test_reinstall_over_our_own_replacement_succeeds(tmp_path):
    game, _work, _result, patch, original = replacement(tmp_path)
    first = install(game, patch)

    again = install(game, patch, first)

    assert again.name == "arc/system.dat"
    assert again.files["arc/system.dat"] == sha(patch.read_bytes())
    assert (game / "arc/system.dat").read_bytes() == patch.read_bytes()
    assert (game / "arc/system.dat.tsumugi-orig").read_bytes() == original


def test_uninstall_a_vanished_new_slot_returns_silently(tmp_path):
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    installed = install(game, patch)
    (game / "append7.dat").unlink()

    uninstall(game, installed)  # no error

    assert not (game / "append7.dat").exists()


def test_uninstall_a_replacement_without_the_backup_key_removes_our_file(tmp_path):
    """An `installed_files` that lost its backup key (a restored project.db) clears our file only; the brief's
    behaviour, and the backup is left in place rather than silently restoring the wrong archive."""
    game, _work, _result, patch, original = replacement(tmp_path)
    installed = install(game, patch)

    adapter().uninstall_patch(game, installed.name, installed.sha256, False, {})

    assert not (game / "arc/system.dat").exists()
    assert (game / "arc/system.dat.tsumugi-orig").read_bytes() == original


def test_a_reimport_refuses_when_a_replacement_backup_is_gone(tmp_path):
    """Our patch is in place but its backup was deleted: a re-import must refuse, never read our English patch."""
    game, work, _result, patch, _original = replacement(tmp_path)
    install(game, patch)
    (game / "arc/system.dat.tsumugi-orig").unlink()

    with pytest.raises(ImportFailed, match="backup is missing"):
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert (game / "arc/system.dat").read_bytes() == patch.read_bytes()


# --- exclude_archives (the project's own installed-set check) ---------------


def test_exclude_archives_skips_a_rebuilt_new_slot(tmp_path):
    """build(H1) -> install(H1) -> build(H2): the project passes our slot; the new slot is skipped, not read as the game."""
    game, work, result = imported(tmp_path)
    promote_source(work)
    patch, _ = build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello.")]})
    install(game, patch)
    h1 = (game / "append7.dat").read_bytes()
    build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello again.")]})  # H2 overwrites the record

    again = adapter().import_scripts(game, None, work, {}, frozenset(["append7.dat"]), None)

    assert file_of(again, "common.ks").messages[0].source_raw == "こんにちは"
    meta = json.loads((work / "source.new" / META_FILE).read_text(encoding="utf-8"))
    assert meta["slot_rel"] == "append7.dat"  # the skipped new slot still counts as free
    assert meta["replaces_existing"] is False
    assert (game / "append7.dat").read_bytes() == h1  # H1 was not touched


def test_exclude_archives_reads_a_rebuilt_replacement_from_its_backup(tmp_path):
    """build(H1) -> install(H1) -> build(H2): the replacement's own archive is read from `.tsumugi-orig`, not H1."""
    game, work, result, patch, original = replacement(tmp_path)
    install(game, patch)
    build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello again.")]})  # H2

    again = adapter().import_scripts(game, None, work, {}, frozenset(["arc/system.dat"]), None)

    assert file_of(again, "common.ks").messages[0].source_raw == "こんにちは"
    meta = json.loads((work / "source.new" / META_FILE).read_text(encoding="utf-8"))
    assert meta["replaces_existing"] is True
    assert meta["original_sha256"] == sha(original)


def test_exclude_archives_refuses_a_replacement_whose_backup_is_gone(tmp_path):
    """build(H1) -> install(H1) -> build(H2) -> backup deleted: the project's exclude set must refuse, not read H1."""
    game, work, result, patch, _original = replacement(tmp_path)
    install(game, patch)
    h1 = (game / "arc/system.dat").read_bytes()
    build(tmp_path, work, {"common.ks": [message(result, "common.ks", "Hello again.")]})  # H2
    (game / "arc/system.dat.tsumugi-orig").unlink()

    with pytest.raises(ImportFailed, match="backup is missing"):
        adapter().import_scripts(game, None, work, {}, frozenset(["arc/system.dat"]), None)
    assert (game / "arc/system.dat").read_bytes() == h1


def test_import_wraps_a_parse_error_from_a_command_line(tmp_path):
    """An unclosed quote on an `@` line is a `ParseError`; the import reports it as an `ImportFailed`."""
    game = write_game(tmp_path / "game",
                      archives=[("arc/system.dat", {"bad.ks": '@nm t="愛子\nこんにちは[np]\n'}, True)],
                      init_text=REPLACE_INIT)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(ImportFailed) as exc:
        adapter().import_scripts(game, None, work, {}, frozenset(), None)
    assert exc.value.relative_path == "bad.ks"
    assert "unclosed quote" in exc.value.reason
    assert not (work / "source.new").exists()


# --- registry wiring -------------------------------------------------------


def test_hibiki_is_registered_and_detected_before_advhd(tmp_path):
    """Hibiki's `IDI_ARC` check must run before AdvHD's loose `.exe` + `.arc` check, which would otherwise claim any
    hibiki folder; `detect` returns the first adapter that accepts it."""
    assert BY_ENGINE["hibiki"] is HibikiAdapter
    assert ADAPTERS.index(HibikiAdapter) < ADAPTERS.index(AdvhdAdapter)
    assert isinstance(detect(load_settings(), write_game(tmp_path / "game")), HibikiAdapter)


@pytest.mark.parametrize("route", ["extract", "dump/start"])
def test_agent_extract_and_dump_still_refuse_a_hibiki_project(app, client, tmp_path, route):
    """Hibiki has its own streaming import job at `/extract/cxdec`; Kirikiri's dump and agent extraction still refuse it,
    from the host, with the adapter's own reason."""
    game = write_game(tmp_path / "game")
    create_project(load_settings(), title="hibiki", game_path=game, extracted_dir=None,
                   game_exe="bride.exe", engine="hibiki")
    r = client.post(f"/api/projects/hibiki/{route}")
    assert (r.status_code, r.json()) == (409, {"detail": NOTHING_TO_EXTRACT})
