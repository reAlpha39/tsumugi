"""`advhd.build_archives`: each archive the export touched, repacked from the extraction's own copy, then checked.

The archive is the game's, so the build proves its own output: the written archive is re-read and compared entry by
entry against the original's, with only the exported scripts different. The record is written last, so a refused
build leaves nothing for Install to take.

Every script here is invented text, never a line from a game.
"""

import dataclasses
import hashlib
import json
from pathlib import Path

import pytest

from app.engines.advhd import build
from app.engines.advhd.arc import ArcEntry, read_arc
from tests.engines.advhd.helpers import build_arc

ENTRIES = {"01_00.ws2": b"scene one", "02_00.ws2": b"scene two", "a.png": b"png bytes"}
NEW = b"scene one, in English"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def workdir(tmp_path: Path, archives: dict[str, dict[str, bytes]] | None = None, *,
            records: list[dict] | None = None) -> Path:
    """`workdir/source` as Task 2's extraction leaves it: one copy per archive and the manifest naming them.
    `records` replaces the manifest's entries, so a test can make it a part-one dump or a changed original."""
    work = tmp_path / "work"
    source = work / "source"
    source.mkdir(parents=True)
    for rel, entries in (archives or {"Rio1.arc": ENTRIES}).items():
        raw = build_arc(entries)
        (source / f"{Path(rel).stem}.arc").write_bytes(raw)
    if records is None:
        records = [{"path": f"E:/game/{rel}", "folder": Path(rel).stem, "rel": rel, "sha256": sha(build_arc(entries))}
                   for rel, entries in (archives or {"Rio1.arc": ENTRIES}).items()]
    (source / "archives.json").write_text(json.dumps({"archives": records}), encoding="utf-8")
    return work


def scripts(tmp_path: Path, files: dict[str, bytes]) -> Path:
    """The export's folder: `build/scripts/<stem>/<name>.ws2` per changed script."""
    out = tmp_path / "build/scripts"
    for rel, data in files.items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
    return out


def record(out: Path) -> dict:
    return json.loads((out / build.BUILD_MANIFEST).read_text(encoding="utf-8"))


def test_one_changed_script_repacks_its_archive(tmp_path):
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW})
    assert build.build_archives(out, workdir(tmp_path)) == out
    written = read_arc(out / "arc/Rio1.arc")
    assert written[0] == ArcEntry("01_00.ws2", NEW)
    assert written[1:] == [ArcEntry("02_00.ws2", b"scene two"), ArcEntry("a.png", b"png bytes")]
    (entry,) = record(out)["archives"]
    assert entry == {"rel": "Rio1.arc", "original_sha256": sha(build_arc(ENTRIES)),
                     "patch_sha256": sha((out / "arc/Rio1.arc").read_bytes()), "patch": "arc/Rio1.arc"}


def test_an_archive_with_no_change_is_not_rebuilt(tmp_path):
    """The game keeps its own archive: a patch that carried it unchanged could only lose something."""
    other = {"T01.ws2": b"other scene"}
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW})
    work = workdir(tmp_path, {"Rio1.arc": ENTRIES, "Scn.arc": other})
    build.build_archives(out, work)
    assert not (out / "arc/Scn.arc").exists()
    assert [e["rel"] for e in record(out)["archives"]] == ["Rio1.arc"]


def test_an_archive_in_a_subfolder_keeps_its_relative_path(tmp_path):
    out = scripts(tmp_path, {"Scn/01_00.ws2": NEW})
    build.build_archives(out, workdir(tmp_path, {"data/Scn.arc": ENTRIES}))
    assert read_arc(out / "arc/data/Scn.arc")[0] == ArcEntry("01_00.ws2", NEW)
    assert record(out)["archives"][0]["rel"] == "data/Scn.arc"


def test_a_part_one_dump_says_extract_again(tmp_path):
    """A dump made before part 2 has a manifest without `rel`/`sha256`: the copies are there, but which game folder
    each came from is not, so the build cannot say where the patch goes."""
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW})
    work = workdir(tmp_path, records=[{"path": "E:/game/Rio1.arc", "folder": "Rio1"}])
    with pytest.raises(RuntimeError, match="extract again"):
        build.build_archives(out, work)
    assert not (out / build.BUILD_MANIFEST).exists()
    assert not (out / "arc").exists()


def test_a_changed_original_says_extract_again(tmp_path):
    """The copy no longer matches the hash the manifest recorded, so the patch would be built on a different game."""
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW})
    work = workdir(tmp_path, records=[{"path": "E:/game/Rio1.arc", "folder": "Rio1", "rel": "Rio1.arc",
                                       "sha256": sha(b"something else")}])
    with pytest.raises(RuntimeError, match="extract again"):
        build.build_archives(out, work)
    assert not (out / build.BUILD_MANIFEST).exists()


def test_an_exported_script_the_archive_lacks_fails(tmp_path):
    """The export and the archive disagree about what the project is: patching on would drop the translation."""
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW, "Rio1/99_99.ws2": b"gone"})
    with pytest.raises(RuntimeError, match="99_99.ws2"):
        build.build_archives(out, workdir(tmp_path))
    assert not (out / build.BUILD_MANIFEST).exists()
    assert not (out / "arc").exists()


def test_entry_names_match_case_insensitively(tmp_path):
    """Windows reads `01_00.WS2` and `01_00.ws2` as one name; the archive keeps the name it stored."""
    out = scripts(tmp_path, {"Rio1/01_00.WS2": NEW})
    build.build_archives(out, workdir(tmp_path))
    assert read_arc(out / "arc/Rio1.arc")[0] == ArcEntry("01_00.ws2", NEW)


def test_a_previous_build_is_cleared_and_the_exported_scripts_are_kept(tmp_path):
    """`scripts_dir` holds Task 3's export too: only the last build's `arc/` and record go. The stale archive is one
    this build does not rebuild, so nothing but `_clear` can remove it."""
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW})
    (out / "arc/Scn.arc").parent.mkdir(parents=True)
    (out / "arc/Scn.arc").write_bytes(b"stale")
    (out / build.BUILD_MANIFEST).write_text("{\"archives\": [{\"rel\": \"Scn.arc\"}]}", encoding="utf-8")
    work = workdir(tmp_path, {"Rio1.arc": ENTRIES, "Scn.arc": {"T01.ws2": b"other scene"}})
    build.build_archives(out, work)
    assert not (out / "arc/Scn.arc").exists()
    assert [e["rel"] for e in record(out)["archives"]] == ["Rio1.arc"]
    assert (out / "Rio1/01_00.ws2").read_bytes() == NEW


def test_an_exported_folder_the_manifest_does_not_name_is_refused(tmp_path):
    """The build walks the manifest, so an exported `<stem>/` the manifest never names would be dropped silently and
    its translation would ship as nothing. Refused before any archive is written, so nothing is left to Install."""
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW, "Gone/01_00.ws2": NEW})
    work = workdir(tmp_path, {"Rio1.arc": ENTRIES})
    with pytest.raises(RuntimeError, match=r"gone.*extract again"):
        build.build_archives(out, work)
    assert not (out / "arc").exists()
    assert not (out / build.BUILD_MANIFEST).exists()


def test_a_nested_entry_does_not_replace_a_root_one_of_the_same_name(tmp_path):
    """The archive may hold `01_00.ws2` at its root and in `data/`: the exported nested one must land in the nested
    entry and leave the root entry's bytes alone."""
    entries = {"01_00.ws2": b"root scene", "data/01_00.ws2": b"nested scene"}
    out = scripts(tmp_path, {"Rio1/data/01_00.ws2": NEW})
    build.build_archives(out, workdir(tmp_path, {"Rio1.arc": entries}))
    written = read_arc(out / "arc/Rio1.arc")
    assert written == [ArcEntry("01_00.ws2", b"root scene"), ArcEntry("data/01_00.ws2", NEW)]


def test_an_archive_whose_entries_come_out_of_order_names_the_entry(tmp_path, monkeypatch):
    """The order check is the last guard before the record, so its refusal has to say which entry moved."""
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW})
    written = build.write_arc
    monkeypatch.setattr(build, "write_arc", lambda target, entries: written(target, list(reversed(entries))))
    with pytest.raises(RuntimeError, match=r"Rio1\.arc.*01_00\.ws2"):
        build.build_archives(out, workdir(tmp_path))
    assert not (out / build.BUILD_MANIFEST).exists()


def test_the_original_is_never_mutated(tmp_path):
    """The extraction's copy is the baseline every build compares against, so it is read, never written."""
    work = workdir(tmp_path)
    before = (work / "source/Rio1.arc").read_bytes()
    out = scripts(tmp_path, {"Rio1/01_00.ws2": NEW})
    build.build_archives(out, work)
    assert (work / "source/Rio1.arc").read_bytes() == before
    assert dataclasses.replace(read_arc(work / "source/Rio1.arc")[0]).data == b"scene one"
