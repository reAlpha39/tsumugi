"""`ArtemisAdapter.export_scripts`: the English name in the shown slot, and the read-back that proves it landed.

Slot one is the character's identity, so the export never writes it: a one-slot `{"鈴芽"}` becomes
`{"鈴芽","Suzume"}` and a two-slot keeps its slot one. VNTextPatch's `insertlocal` refuses a change in slot count by
writing an empty file and exiting 0, so the export hands it the source's names exactly as they were and sets slot two
itself on the written script. It then reads that script back, because the tool's exit code says nothing.

Every scene here is invented text (`tests.engines.artemis.helpers`), never a line from a game.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.artemis.adapter import ArtemisAdapter, entry_hash, slots
from app.engines.base import ExportMessage, StaleExport
from tests.engines.artemis.helpers import (
    FAKE_VNTEXTPATCH,
    SCENE_A,
    SCENE_B,
    parse,
    render,
    render_written,
)

REL = "script/scene_a.ast"
REL_B = "script/scene_b.ast"


def sidecar(entries: list[dict]) -> list[dict]:
    return entries


def hash_of(entries: list[dict], i: int) -> str:
    return entry_hash(entries[i])


@pytest.fixture
def fake_insert(monkeypatch):
    """`insertlocal` routed to the fake, which writes the `.ast` the JSON it was handed describes.

    `edit` lets a test break that write the way the real tool can: the source handed back unchanged, or the measured
    empty file. `sidecar_edit` lets a test hand the tool a JSON whose slot count differs from the source's.
    """
    state = {"edit": None, "sidecar_edit": None, "args": None}

    def fake(settings, name, args, cwd=None):
        state["args"] = list(args)
        command, script_dir, json_dir, out_dir = args[0], Path(args[1]), Path(args[2]), Path(args[3])
        assert command == "insertlocal"
        for script in sorted(script_dir.glob("*.ast")):
            target = out_dir / script.name
            path = json_dir / f"{script.stem}.json"
            if not path.is_file():
                target.write_bytes(script.read_bytes())
                continue
            entries = json.loads(path.read_text(encoding="utf-8"))
            if state["sidecar_edit"]:
                entries = state["sidecar_edit"](entries)
            source = parse(script.read_bytes()) or []
            if len(source) != len(entries) or any(len(slots(a)) != len(slots(b)) for a, b in zip(source, entries)):
                target.write_bytes(b"")  # measured: `Translation type mismatch`, an empty file, exit 0
                continue
            if state["edit"]:
                target.write_bytes(state["edit"](script.read_bytes(), render_written(entries)))
                continue
            target.write_bytes(render_written(entries))

    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", fake)
    return state


@pytest.fixture
def fake_read(monkeypatch):
    """The read-back routed to the fake `extractlocal`, which the export looks up at call time."""
    seen = []

    def run(command, cwd):
        seen.append(list(command))
        done = subprocess.run(
            [sys.executable, str(FAKE_VNTEXTPATCH), *command[1:]],
            cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return done.returncode, done.stdout.splitlines()

    monkeypatch.setattr("app.engines.artemis.extract.subprocess_run", run)  # the module the export looks it up on
    return seen


@pytest.fixture
def workdir(tmp_path):
    """`source/` as the import leaves it: each scene with its JSON sidecar beside it."""
    work = tmp_path / "w"
    for rel, entries in ((REL, SCENE_A), (REL_B, SCENE_B)):
        (work / "source" / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / "source" / rel).write_bytes(render(entries))
        (work / "source" / f"{rel}.json").write_text(
            json.dumps(sidecar(entries), ensure_ascii=False), encoding="utf-8"
        )
    return work


def export(workdir: Path, out: Path, messages: dict[str, list[ExportMessage]], names=None) -> list[Path]:
    return ArtemisAdapter(load_settings()).export_scripts(workdir, {}, messages, out, names=names)


def written(out: Path, rel: str = REL) -> list[dict]:
    return parse((out / rel).read_bytes())


def test_a_one_slot_speaker_gains_slot_two(tmp_path, workdir, fake_insert, fake_read):
    msg = ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?")
    out = tmp_path / "patch"
    assert export(workdir, out, {REL: [msg]}) == [out / REL]
    got = written(out)
    assert slots(got[1]) == ["鈴芽", "Suzume"]
    assert got[1]["message"] == "Going home already?"
    assert 'name={"鈴芽","Suzume"},' in (out / REL).read_text(encoding="utf-8")


def test_a_two_slot_speaker_keeps_slot_one_and_takes_the_glossary(tmp_path, workdir, fake_insert, fake_read):
    msg = ExportMessage(2, hash_of(SCENE_A, 2), "Suzume", "Hey, wait!")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]}, names={"幼い鈴芽": "Girl"})
    got = written(out)
    assert slots(got[2]) == ["鈴芽", "Girl"]  # slot one byte for byte
    assert got[2]["message"] == "Hey, wait!"


def test_a_two_slot_speaker_with_no_english_keeps_the_japanese_and_warns(
    tmp_path, workdir, fake_insert, fake_read, caplog
):
    msg = ExportMessage(2, hash_of(SCENE_A, 2), "Suzume", "Hey, wait!")
    out = tmp_path / "patch"
    with caplog.at_level("WARNING"):
        export(workdir, out, {REL: [msg]})
    assert slots(written(out)[2]) == ["鈴芽", "幼い鈴芽"]
    assert f"{REL} line 2: slot 2 '幼い鈴芽' has no glossary entry or character; kept in Japanese" in caplog.messages


def test_a_padded_slot_two_still_finds_its_english(tmp_path, workdir, fake_insert, fake_read):
    staged = [{**SCENE_A[2], "names": ["鈴芽", "幼い鈴芽 "]}]
    (workdir / "source" / REL).write_bytes(render(staged))
    (workdir / "source" / f"{REL}.json").write_text(json.dumps(staged, ensure_ascii=False), encoding="utf-8")
    msg = ExportMessage(0, hash_of(staged, 0), "Suzume", "Hey, wait!")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]}, names={"幼い鈴芽": "Girl"})
    assert slots(written(out)[0]) == ["鈴芽", "Girl"]


def test_no_speaker_keeps_the_names(tmp_path, workdir, fake_insert, fake_read):
    msg = ExportMessage(0, hash_of(SCENE_A, 0), None, "The wind was strong on the roof.")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]})
    assert written(out)[0] == {"message": "The wind was strong on the roof."}  # narration: no name table at all


def test_markup_goes_back(tmp_path, workdir, fake_insert, fake_read):
    font = ExportMessage(0, hash_of(SCENE_B, 0), None, '[T0]Hmph![T1]')
    ruby = ExportMessage(3, hash_of(SCENE_A, 3), None, "Suzume turned around.《すずめ》")
    out = tmp_path / "patch"
    export(workdir, out, {REL_B: [font], REL: [ruby]})
    assert written(out, REL_B)[0]["message"] == '[exfont size="f4"]Hmph![exfont]'
    assert written(out, REL)[3]["message"] == "Suzume turned around."  # the reading would draw over English


def test_untouched_entries_keep_their_names_and_message(tmp_path, workdir, fake_insert, fake_read):
    msg = ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [msg]})
    got = written(out)
    assert got[0] == SCENE_A[0] and got[2:] == SCENE_A[2:]


@pytest.mark.parametrize("ordinal, source_hash", [
    (1, "0" * 40),  # the entry changed
    (len(SCENE_A), hash_of(SCENE_A, 1)),  # the entry is gone
    (-1, hash_of(SCENE_A, 1)),  # not an index, though the last entry matches it
])
def test_a_stale_source_refuses(tmp_path, workdir, fake_insert, fake_read, ordinal, source_hash):
    with pytest.raises(StaleExport) as e:
        export(workdir, tmp_path / "patch", {REL: [ExportMessage(ordinal, source_hash, None, "Hi")]})
    assert e.value.relative_path == REL


def test_an_empty_write_fails_the_build(tmp_path, workdir, fake_insert, fake_read):
    # the measured `Translation type mismatch`: a JSON whose slot count differs makes the tool write an empty file
    fake_insert["sidecar_edit"] = lambda entries: [{**entries[1], "names": ["鈴芽", "Suzume"]}, *entries[1:]]
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match=r"cannot read back the script/scene_a\.ast"):
        export(workdir, out, {REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?")]})
    assert not (out / REL).exists()


def test_a_write_with_no_file_fails_the_build(tmp_path, workdir, fake_insert, fake_read):
    fake_insert["edit"] = lambda source, patched: b""  # a tool that exits 0 and writes nothing at all
    with pytest.raises(RuntimeError, match=r"cannot read back the script/scene_a\.ast"):
        export(workdir, tmp_path / "patch", {REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Hi")]})


def test_a_message_that_did_not_land_fails(tmp_path, workdir, fake_insert, fake_read):
    fake_insert["edit"] = lambda source, patched: source  # the tool writes the script it was given
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match=r"wrote script/scene_a\.ast without line 1"):
        export(workdir, out, {REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?")]})
    assert not (out / REL).exists()


def test_a_partially_wrong_write_fails(tmp_path, workdir, fake_insert, fake_read):
    # one message lands, the other does not: a check that only looks at the first would pass this
    def only_first(source: bytes, patched: bytes) -> bytes:
        kept, done = parse(source) or [], parse(patched) or []
        return render([*done[:2], *kept[2:]])

    fake_insert["edit"] = only_first
    msgs = [
        ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?"),
        ExportMessage(2, hash_of(SCENE_A, 2), "Suzume", "Hey, wait!"),
    ]
    with pytest.raises(RuntimeError, match=r"wrote script/scene_a\.ast without line 2"):
        export(workdir, tmp_path / "patch", {REL: msgs})


def test_a_name_it_cannot_write_fails(tmp_path, workdir, fake_insert, fake_read):
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match="is not measured"):
        export(workdir, out, {REL: [ExportMessage(1, hash_of(SCENE_A, 1), 'Su"zu', "Going home already?")]})
    assert not (out / REL).exists()


def test_a_three_slot_table_is_refused_rather_than_cut_down_to_two(tmp_path, workdir, fake_insert, fake_read):
    # the name box shows at most two slots, so a third would be dropped and the read-back could not tell
    staged = [{**SCENE_A[2], "names": ["鈴芽", "幼い鈴芽", "鈴芽２"]}]
    (workdir / "source" / REL).write_bytes(render(staged))
    (workdir / "source" / f"{REL}.json").write_text(json.dumps(staged, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match="name box holds at most two"):
        export(workdir, out, {REL: [ExportMessage(0, hash_of(staged, 0), "Suzume", "Hey, wait!")]},
               names={"幼い鈴芽": "Girl"})
    assert not (out / REL).exists()


def test_an_untouched_three_slot_table_is_carried_through_whole(tmp_path, workdir, fake_insert, fake_read):
    # it is not ours to write, so the refusal must not reach a table the export was never asked to change
    staged = [{"names": ["鈴芽", "少女", "鈴芽２"], "message": "「もう帰るの？」"}, *SCENE_A[1:]]
    (workdir / "source" / REL).write_bytes(render(staged))
    (workdir / "source" / f"{REL}.json").write_text(json.dumps(staged, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [ExportMessage(1, hash_of(staged, 1), "Suzume", "Going home already?")]})
    assert slots(written(out)[0]) == ["鈴芽", "少女", "鈴芽２"]


def test_a_script_written_short_fails_even_when_every_entry_it_kept_is_right(
    tmp_path, workdir, fake_insert, fake_read
):
    # the entries that land are exactly as asked; what went missing is a narration, so only the count can see it
    fake_insert["edit"] = lambda source, patched: render((parse(patched) or [])[:3])
    out = tmp_path / "patch"
    with pytest.raises(RuntimeError, match=r"wrote script/scene_a\.ast without line 3"):
        export(workdir, out, {REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Going home already?")]})
    assert not (out / REL).exists()


def test_a_name_table_that_reads_back_different_fails(tmp_path, workdir, fake_insert, fake_read, monkeypatch):
    # the text lands as asked and every message matches, but the tool reads slot two back as something else: the
    # slot half of the read-back is the only thing that can see this
    from app.engines.artemis import extract

    real = extract.read_one

    def shifted(settings, rel, data, work, run):
        entries, message = real(settings, rel, data, work, run)
        if entries and len(slots(entries[2])) == 2:
            entries[2] = {**entries[2], "names": [slots(entries[2])[0], "別名"]}
        return entries, message

    monkeypatch.setattr("app.engines.artemis.extract.read_one", shifted)
    out = tmp_path / "patch"
    msg = ExportMessage(2, hash_of(SCENE_A, 2), "Suzume", "Hey, wait!")
    with pytest.raises(RuntimeError, match=r"wrote script/scene_a\.ast without line 2"):
        export(workdir, out, {REL: [msg]}, names={"幼い鈴芽": "Girl"})
    assert not (out / REL).exists()


def test_an_untouched_entry_whose_name_holds_a_backslash_is_left_alone(tmp_path, workdir, fake_insert, fake_read):
    # it is not ours to write, so a slot the export could not write must not fail a build it never had to touch
    staged = [{"name": "a\\b", "message": "「静かに」"}, *SCENE_A[1:]]
    (workdir / "source" / REL).write_bytes(render(staged))
    (workdir / "source" / f"{REL}.json").write_text(json.dumps(staged, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "patch"
    export(workdir, out, {REL: [ExportMessage(1, hash_of(staged, 1), "Suzume", "Going home already?")]})
    assert slots(written(out)[0]) == ["a\\b"]


def test_a_failing_tool_is_a_runtime_error(tmp_path, workdir, fake_read, monkeypatch):
    def broken(settings, name, args, cwd=None):
        raise subprocess.CalledProcessError(1, "VNTextPatch", "", "boom")

    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", broken)
    with pytest.raises(RuntimeError, match=r"VNTextPatch failed on script/scene_a\.ast: boom"):
        export(workdir, tmp_path / "patch", {REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Hi")]})


def test_one_script_per_call_in_its_own_folders(tmp_path, workdir, fake_insert, fake_read):
    msgs = {
        REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Hi")],
        REL_B: [ExportMessage(0, hash_of(SCENE_B, 0), None, "Quiet, please.")],
    }
    out = tmp_path / "patch"
    assert export(workdir, out, msgs) == [out / REL, out / REL_B]
    assert fake_insert["args"][0] == "insertlocal"
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*.ast")) == [REL, REL_B]  # the game's own tree
    assert len(fake_read) == 2  # each written script is read back on its own


def test_out_dir_is_emptied_first(tmp_path, workdir, fake_insert, fake_read):
    out = tmp_path / "patch"
    out.mkdir()
    (out / "stale.ast").write_bytes(b"old")
    export(workdir, out, {REL: [ExportMessage(1, hash_of(SCENE_A, 1), "Suzume", "Hi")]})
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*.ast")) == [REL]


def test_a_file_with_no_messages_is_not_exported(tmp_path, workdir, fake_insert, fake_read):
    out = tmp_path / "patch"
    assert export(workdir, out, {REL: [], REL_B: []}) == []
    assert list(out.iterdir()) == []


def test_a_missing_sidecar_is_a_runtime_error(tmp_path, workdir, fake_insert, fake_read):
    (workdir / "source" / f"{REL}.json").unlink()
    with pytest.raises(RuntimeError, match=r"cannot read the script/scene_a\.ast sidecar"):
        export(workdir, tmp_path / "patch", {REL: [ExportMessage(1, hash_of(SCENE_A, 1), None, "Hi")]})
