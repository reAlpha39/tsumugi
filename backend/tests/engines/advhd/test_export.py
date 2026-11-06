"""`advhd.export_scripts`: the sidecar's translated entries written by VNTextPatch, then read back to prove they landed.

`insertlocal` exits 0 when it fails, so the written script is the only signal: each one is read back with
`extractlocal` and compared entry by entry. The fake (`fake_tool.py`) stands in for both subcommands, and the tool
folder is the real bundled one, because `_nowrap_settings` rewrites a copy of its config.

Every script here is invented text (`tests/fixtures/advhd`), never a line from a game.
"""

import json
import shutil
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.advhd import export as advhd_export
from app.engines.advhd.adapter import AdvhdAdapter
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.kirikiri import scn
from tests import fake_advhd_readers as readers
from tests.engines.advhd import fake_tool as fake
from tests.engines.advhd.helpers import FIXTURES, advhd_game
from tests.engines.advhd.test_import import dump

SCENE_A = (FIXTURES / "scene_a.ws2").read_bytes()
SCENE_B = (FIXTURES / "scene_b.ws2").read_bytes()
ENTRIES_A = json.loads((FIXTURES / "scene_a.json").read_text(encoding="utf-8"))
ENTRIES_B = json.loads((FIXTURES / "scene_b.json").read_text(encoding="utf-8"))

REL = "Rio1/01_00.ws2"
REL_B = "Rio1/02_00.ws2"


@pytest.fixture(autouse=True)
def tool(monkeypatch):
    """The fake in place of the real tool, and its failure flags reset before and after each test."""
    monkeypatch.setattr(scn, "run_tool", fake.run_tool)
    fake.TRUNCATE = fake.SKIP_WRITE = fake.MANGLED = fake.WRONG_NAME = False
    yield fake
    fake.TRUNCATE = fake.SKIP_WRITE = fake.MANGLED = fake.WRONG_NAME = False


@pytest.fixture
def workdir(tmp_path):
    """`source/` as the import leaves it: each script with its JSON sidecar beside it."""
    game = advhd_game(tmp_path, {"Rio1.arc": {"01_00.ws2": SCENE_A, "02_00.ws2": SCENE_B}})
    folder = dump(tmp_path, {REL: (SCENE_A, ENTRIES_A), REL_B: (SCENE_B, ENTRIES_B)})
    work = tmp_path / "w"
    AdvhdAdapter(load_settings()).import_scripts(game, folder, work, {}, frozenset(), None)
    promote_source(work)
    return work


def export(workdir: Path, out: Path, messages: dict[str, list[ExportMessage]], reader: str | None = "cp932-3") -> list[Path]:
    return advhd_export.export_scripts(load_settings(), workdir, messages, out, reader)


def message(entries: list[dict], ordinal: int, body: str, speaker: str | None = None) -> ExportMessage:
    entry = entries[ordinal]
    return ExportMessage(ordinal, scn.entry_hash(entry.get("name"), entry["message"]), speaker, body)


def test_a_translated_message_is_written_and_read_back(tmp_path, workdir):
    out = tmp_path / "build/scripts"
    assert export(workdir, out, {REL: [message(ENTRIES_A, 0, "Good morning.")]}) == [out / REL]
    written = fake.read_back(out / REL)
    assert written[0] == {"name": "少女", "message": "Good morning."}
    assert written[1:] == ENTRIES_A[1:]


def test_a_break_is_a_real_crlf_and_the_tool_space_is_tolerated(tmp_path, workdir):
    """The tool writes `" \\r\\n"` where the source had a break. Measured on a real game: the game draws it as a
    break, so the space is normalised away on both sides rather than fought."""
    source = [{"message": "「おはよう」\r\n「またね」"}, *ENTRIES_A[1:]]
    sidecar = workdir / "source" / f"{REL}.json"
    sidecar.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "build/scripts"
    assert export(workdir, out, {REL: [message(source, 0, "A\r\nB")]}) == [out / REL]
    assert fake.read_back(out / REL)[0]["message"] == "A \r\nB"  # the tool's own write, kept as it came


def test_a_control_code_comes_back_and_the_ruby_hint_is_dropped(tmp_path, workdir):
    source = [{"name": "少女", "message": "%XS20「{茜:あかね}だ」"}, *ENTRIES_A[1:]]
    (workdir / "source" / f"{REL}.json").write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "build/scripts"
    export(workdir, out, {REL: [message(source, 0, '[T0]"Akane《あかね》"')]})
    assert fake.read_back(out / REL)[0]["message"] == '%XS20"Akane"'


def test_a_speaker_replaces_the_name_and_a_macro_name_stays(tmp_path, workdir):
    """`<@FIRNAME>` is the game's own substitution, so no speaker reaches it and the macro survives."""
    source = [{"name": "少女", "message": "「おはよう」"}, {"name": "<@FIRNAME>", "message": "「行こう」"}]
    (workdir / "source" / f"{REL}.json").write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "build/scripts"
    export(workdir, out, {REL: [message(source, 0, "Morning.", speaker="Shoujo"), message(source, 1, "Let's go.")]})
    written = fake.read_back(out / REL)
    assert written[0]["name"] == "Shoujo"
    assert written[1]["name"] == "<@FIRNAME>"


def test_a_changed_source_is_stale(tmp_path, workdir):
    stale = ExportMessage(0, "0" * 40, None, "Good morning.")
    with pytest.raises(StaleExport) as failed:
        export(workdir, tmp_path / "build/scripts", {REL: [stale]})
    assert failed.value.relative_path == REL


def test_a_truncated_write_fails_naming_the_script(tmp_path, workdir):
    fake.TRUNCATE = True
    with pytest.raises(RuntimeError, match="01_00.ws2"):
        export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.")]})
    assert not (tmp_path / "build/scripts" / REL).exists()


def test_a_missing_write_fails_naming_the_script(tmp_path, workdir):
    fake.SKIP_WRITE = True
    with pytest.raises(RuntimeError, match="01_00.ws2"):
        export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.")]})


def test_only_scripts_with_translations_are_written(tmp_path, workdir):
    out = tmp_path / "build/scripts"
    assert export(workdir, out, {REL: [message(ENTRIES_A, 0, "Good morning.")], REL_B: []}) == [out / REL]
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*.ws2")) == [REL]


def test_nothing_translated_is_nothing_to_export(tmp_path, workdir):
    """A `ValueError`, so the build route answers 409 `nothing_to_export` (the same as Siglus) rather than 424."""
    with pytest.raises(ValueError, match="nothing to export"):
        export(workdir, tmp_path / "build/scripts", {REL: [], REL_B: []})


def test_a_message_the_tool_did_not_replace_fails_naming_the_script(tmp_path, workdir):
    """The tool exits 0 and writes the right number of entries, so only the per-entry message comparison catches it."""
    fake.MANGLED = True
    with pytest.raises(RuntimeError, match=r"no translation into Rio1/01_00\.ws2"):
        export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.")]})
    assert not (tmp_path / "build/scripts" / REL).exists()


def test_a_lost_speaker_name_fails_naming_the_script(tmp_path, workdir):
    """The messages land, so only the per-entry name comparison catches a lost English speaker."""
    fake.WRONG_NAME = True
    with pytest.raises(RuntimeError, match=r"wrong name into Rio1/01_00\.ws2"):
        export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.", speaker="Shoujo")]})
    assert not (tmp_path / "build/scripts" / REL).exists()


def test_the_bundled_tool_folder_is_untouched(tmp_path, workdir):
    """`_nowrap_settings` rewrites a copy: the bundled folder a fresh checkout ships must stay byte-identical."""
    config = load_settings().tool_dir / "VNTextPatch/VNTextPatch.exe.config"
    before = config.read_bytes()
    export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.")]})
    assert config.read_bytes() == before


def spy_on_pins(monkeypatch) -> list[tuple[str, str]]:
    """Every tool call the export makes, as (subcommand, the `AdvHdReader` the copy's config pinned at that call)."""
    calls: list[tuple[str, str]] = []

    def spy(settings, name, args, cwd=None):
        calls.append((args[0], readers.pinned(Path(settings.tool_dir) / fake.CONFIG)))
        return fake.run_tool(settings, name, args, cwd)

    monkeypatch.setattr(scn, "run_tool", spy)
    return calls


def track_stages(monkeypatch) -> list[Path]:
    """The tool copies `_nowrap_settings` makes during the test."""
    stages: list[Path] = []
    real = advhd_export._nowrap_settings

    def keep_track(settings):
        nowrap, stage = real(settings)
        stages.append(stage)
        return nowrap, stage

    monkeypatch.setattr(advhd_export, "_nowrap_settings", keep_track)
    return stages


def test_the_write_and_the_read_back_both_see_the_pinned_reader(tmp_path, workdir, monkeypatch):
    calls = spy_on_pins(monkeypatch)
    shutil.copyfile(FIXTURES / "scene_d.ws2", workdir / "source" / REL)  # accepted by utf16-2, as its sidecar says
    entries = json.loads((FIXTURES / "scene_d.json").read_text(encoding="utf-8"))
    (workdir / "source" / f"{REL}.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(fake, "WRITTEN_ACCEPTED", ("utf16-2",))
    out = tmp_path / "build/scripts"
    assert export(workdir, out, {REL: [message(entries, 0, "Good morning.")]}, reader="utf16-2") == [out / REL]
    assert calls == [("insertlocal", "utf16-2"), ("extractlocal", "utf16-2")]


def test_the_bundled_config_stays_unpinned_and_the_copy_is_deleted(tmp_path, workdir, monkeypatch):
    stages = track_stages(monkeypatch)
    bundled = load_settings().tool_dir / fake.CONFIG
    before = bundled.read_bytes()
    export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.")]})
    assert bundled.read_bytes() == before and readers.pinned(bundled) == ""
    assert len(stages) == 1 and not stages[0].exists()


def test_the_copy_is_deleted_when_the_export_fails(tmp_path, workdir, monkeypatch):
    stages = track_stages(monkeypatch)
    fake.SKIP_WRITE = True
    with pytest.raises(RuntimeError):
        export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.")]})
    assert stages and not any(stage.exists() for stage in stages)


def test_a_script_the_pinned_reader_cannot_read_fails_naming_the_script(tmp_path, workdir):
    with pytest.raises(RuntimeError, match=r"01_00\.ws2"):  # scene_a is accepted by cp932-3 only
        export(workdir, tmp_path / "build/scripts", {REL: [message(ENTRIES_A, 0, "Good morning.")]}, reader="cp932-1")
    assert not (tmp_path / "build/scripts" / REL).exists()


def test_the_read_back_uses_the_pinned_reader(tmp_path, workdir, monkeypatch):
    """The `scene_A15` case: the written script is also accepted by cp932-2, which reads one entry fewer. Unpinned, the
    read-back takes cp932-2 (the first that reaches the end) and the count check fails; pinned, cp932-3 reads it."""
    monkeypatch.setattr(fake, "WRITTEN_ACCEPTED", ("cp932-2", "cp932-3"))
    out = tmp_path / "build/scripts"
    assert export(workdir, out, {REL: [message(ENTRIES_A, 0, "Good morning.")]}, reader="cp932-3") == [out / REL]
    assert len(fake.read_back(out / REL)) == len(ENTRIES_A)


@pytest.mark.parametrize("reader", [None, "", "cp932-9"])
def test_without_a_known_reader_the_export_says_extract_again_and_runs_no_tool(tmp_path, workdir, monkeypatch, reader):
    calls = spy_on_pins(monkeypatch)
    out = tmp_path / "build/scripts"
    with pytest.raises(RuntimeError, match="extract again"):
        export(workdir, out, {REL: [message(ENTRIES_A, 0, "Good morning.")]}, reader=reader)
    assert calls == [] and not out.exists()


def test_nothing_translated_without_a_reader_is_still_nothing_to_export(tmp_path, workdir):
    with pytest.raises(ValueError, match="nothing to export"):
        export(workdir, tmp_path / "build/scripts", {REL: [], REL_B: []}, reader=None)


def test_the_shared_nowrap_copy_leaves_the_reader_unpinned():
    """Yu-ris shares `_nowrap_settings`: it must not pin an AdvHD reader."""
    from app.engines.yuris.adapter import _nowrap_settings

    nowrap, stage = _nowrap_settings(load_settings())
    try:
        assert readers.pinned(Path(nowrap.tool_dir) / fake.CONFIG) == ""
    finally:
        shutil.rmtree(stage, ignore_errors=True)
