from pathlib import Path

import pytest

from app import extract_checks
from app.dumping import count_scripts
from tests.helpers.psb import build_psb


def test_counts_scripts_in_the_dump(tmp_path):
    dump = tmp_path / "dump"
    dump.mkdir()
    for name in ("a.ks.scn", "b.KS", "readme.txt"):
        (dump / name).write_bytes(b"")
    assert extract_checks.after_run_events(tmp_path / "agent-extract", dump, False)[0] == (
        "info", "dump\\ holds 2 script files", {"scripts": 2}
    )
    assert count_scripts(tmp_path / "missing") == 0


def test_stopped_run_says_not_imported(tmp_path):
    events = extract_checks.after_run_events(tmp_path / "agent-extract", tmp_path / "dump", True)
    assert events[0][1].endswith("; not imported: the run did not end on its own")


def test_possible_scenes_are_counted_by_header(tmp_path):
    output = tmp_path / "agent-extract" / "cxdec-out" / "data.xp3"
    output.mkdir(parents=True)
    for name, data in (("one", b"PSB\0"), ("two", b"mdf\0"), ("three", b"OggS"), ("x.scn", b"PSB\0")):
        (output / name).write_bytes(data)
    events = extract_checks.after_run_events(output.parent.parent, tmp_path / "dump", False)
    assert events[1] == ("guard", "2 possible scenes were left without a name in cxdec-out", {"unnamed_scenes": 2})


def test_an_unreadable_file_is_skipped(tmp_path, monkeypatch):
    agent = tmp_path / "agent-extract"
    output = agent / "cxdec-out"
    output.mkdir(parents=True)
    (output / "bad").write_bytes(b"PSB\0")
    (output / "good").write_bytes(b"PSB\0")
    original = Path.open

    def open_file(path, *args, **kwargs):
        if path.name == "bad":
            raise OSError("unreadable")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1][2] == {"unnamed_scenes": 1}


def test_scan_stops_at_the_limit(tmp_path, monkeypatch):
    agent = tmp_path / "agent-extract"
    output = agent / "cxdec-out"
    output.mkdir(parents=True)
    for name in ("one", "two", "three"):
        (output / name).write_bytes(b"PSB\0")
    monkeypatch.setattr(extract_checks, "SCAN_LIMIT", 2)
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1] == ("guard", "2 possible scenes were left without a name in cxdec-out (stopped counting at 2 files)", {"unnamed_scenes": 2})


def test_leftovers_are_removed_and_nothing_else(tmp_path):
    agent = tmp_path / "agent-extract"
    for name in (*extract_checks.LEFTOVERS, "downloads"):
        (agent / name).mkdir(parents=True)
    (agent / "downloads" / "x.zip").write_bytes(b"zip")
    (agent / "INSTRUCTIONS.md").write_text("keep")
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1:] == [("info", f"The app removed {name} (0 MB)", {"removed": name}) for name in extract_checks.LEFTOVERS]
    assert not (agent / "cxdec-in").exists() and not (agent / "cxdec-out").exists()
    assert (agent / "downloads" / "x.zip").exists() and (agent / "INSTRUCTIONS.md").exists()


@pytest.mark.parametrize("name", ["cxdec-in", "cxdec-out"])
def test_a_linked_leftover_is_unlinked_not_followed(tmp_path, name):
    agent = tmp_path / "agent-extract"
    agent.mkdir()
    game = tmp_path / "game"
    game.mkdir()
    (game / "game.exe").write_bytes(b"PSB\0")
    (game / "unnamed").write_bytes(b"PSB\0")
    try:
        (agent / name).symlink_to(game, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable")
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1:] == [("guard", f"{name} was a link; the app unlinked it and did not follow it", {"unlinked": name})]
    assert not (agent / name).is_symlink()
    assert (game / "game.exe").exists() and (game / "unnamed").exists()


def test_a_failed_removal_leaves_a_warning(tmp_path, monkeypatch):
    agent = tmp_path / "agent-extract"
    output = agent / "cxdec-out"
    output.mkdir(parents=True)
    monkeypatch.setattr(extract_checks.shutil, "rmtree", lambda *args, **kwargs: None)
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1] == ("guard", f"The app could not remove cxdec-out; delete it by hand: {output}", {"left": str(output)})


def test_nothing_left_means_only_the_count(tmp_path):
    assert extract_checks.after_run_events(tmp_path / "agent-extract", tmp_path / "dump", False) == [
        ("info", "dump\\ holds 0 script files", {"scripts": 0})
    ]


def test_size_is_rounded_and_nested_link_is_not_followed(tmp_path):
    agent = tmp_path / "agent-extract"
    folder = agent / "cxdec-in"
    folder.mkdir(parents=True)
    (folder / "data").write_bytes(b"x" * (1024 * 1024 + 1))
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep").write_bytes(b"x")
    try:
        (folder / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable")
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1] == ("info", "The app removed cxdec-in (1 MB)", {"removed": "cxdec-in"})
    assert (outside / "keep").exists()


def test_failed_link_removal_warns(tmp_path, monkeypatch):
    agent = tmp_path / "agent-extract"
    agent.mkdir()
    link = agent / "cxdec-out"
    try:
        link.symlink_to(tmp_path / "missing", target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable")
    monkeypatch.setattr(Path, "unlink", lambda self: (_ for _ in ()).throw(OSError("failed")))
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1] == ("guard", f"The app could not remove cxdec-out; delete it by hand: {link}", {"left": str(link)})


def test_scan_limit_counts_named_files_too(tmp_path, monkeypatch):
    agent = tmp_path / "agent-extract"
    output = agent / "cxdec-out"
    output.mkdir(parents=True)
    (output / "scene").write_bytes(b"PSB\0")
    (output / "named.scn").write_bytes(b"PSB\0")
    monkeypatch.setattr(extract_checks, "SCAN_LIMIT", 2)
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1][2] == {"unnamed_scenes": 1}
    assert events[1][1].endswith(" (stopped counting at 2 files)")


def test_junction_is_removed_with_rmdir_without_scanning(tmp_path, monkeypatch):
    agent = tmp_path / "agent-extract"
    junction = agent / "cxdec-out"
    junction.mkdir(parents=True)
    original = Path.is_junction
    monkeypatch.setattr(Path, "is_junction", lambda path: (path == junction and path.exists()) or original(path))
    events = extract_checks.after_run_events(agent, tmp_path / "dump", False)
    assert events[1:] == [("guard", "cxdec-out was a link; the app unlinked it and did not follow it", {"unlinked": "cxdec-out"})]
    assert not junction.exists()


def test_nested_junction_is_not_scanned_or_measured(tmp_path, monkeypatch):
    output = tmp_path / "cxdec-out"
    junction = output / "junction"
    junction.mkdir(parents=True)
    (junction / "scene").write_bytes(b"PSB\0" + b"x" * (1024 * 1024))
    original = Path.is_junction
    monkeypatch.setattr(Path, "is_junction", lambda path: path == junction or original(path))
    assert extract_checks._scan(output) == (0, False)
    assert extract_checks._size(output) == 0


def test_metadata_error_skips_one_file_and_continues(tmp_path, monkeypatch):
    output = tmp_path / "cxdec-out"
    output.mkdir()
    bad = output / "bad"
    bad.write_bytes(b"bad")
    (output / "good").write_bytes(b"PSB\0")
    original = Path.is_file

    def is_file(path):
        if path == bad:
            raise PermissionError("unreadable metadata")
        return original(path)

    monkeypatch.setattr(Path, "is_file", is_file)
    assert extract_checks._scan(output) == (1, False)


def test_public_scan_counts_unnamed_scene(tmp_path):
    (tmp_path / "scene").write_bytes(b"PSB\0")
    assert extract_checks.scan_unnamed(tmp_path) == (1, False)


def test_public_size_measures_folder(tmp_path):
    (tmp_path / "data").write_bytes(b"x" * (1024 * 1024))
    assert extract_checks.size_mb(tmp_path) == 1


def test_public_remove_leftover(tmp_path):
    assert extract_checks.remove_leftover(tmp_path, "x") is None
    (tmp_path / "x").mkdir()
    assert extract_checks.remove_leftover(tmp_path, "x") == (
        "info", "The app removed x (0 MB)", {"removed": "x"}
    )
    assert not (tmp_path / "x").exists()


def test_name_unnamed_scenes_reads_psb_and_mdf_root_dict(tmp_path):
    mdf = build_psb({"name": "s01_オープニング.txt"}, mdf=True)
    (tmp_path / "hash1").write_bytes(mdf)
    (tmp_path / "hash2").write_bytes(b"PSB\0not-a-scene")
    assert extract_checks.name_unnamed_scenes(tmp_path) == 1
    assert (tmp_path / "s01_オープニング.txt.scn").is_file()
    assert not (tmp_path / "hash1").exists()
    assert (tmp_path / "hash2").is_file()


def test_an_unsafe_scene_name_in_a_psb_gives_no_name():
    assert extract_checks.psb_scene_name(build_psb({"name": "..:x.ks"})) is None


def test_a_scene_name_with_a_backslash_keeps_its_last_part(tmp_path):
    from tests.helpers.psb import build_psb
    (tmp_path / "f0").write_bytes(build_psb({"name": "scenario\\s01.txt"}))
    assert extract_checks.name_unnamed_scenes(tmp_path) == 1
    assert [p.name for p in tmp_path.iterdir()] == ["s01.txt.scn"]


def test_a_name_the_system_refuses_leaves_the_file_as_it_is(tmp_path, monkeypatch):
    from tests.helpers.psb import build_psb
    (tmp_path / "f0").write_bytes(build_psb({"name": "s01.txt"}))
    monkeypatch.setattr(extract_checks.Path, "with_name", lambda self, name: (_ for _ in ()).throw(ValueError("Invalid name")))
    assert extract_checks.name_unnamed_scenes(tmp_path) == 0


def test_a_small_scene_that_points_at_one_line_too_many_times_is_unreadable(tmp_path):
    """A 2.4 KB scene that pointed at one line a million times took 437 MB and 7 seconds, and Stop does not end a read.
    This one is just over the limit, because writing a million takes the test itself that long."""
    from app.engines.kirikiri.scn import MAX_LINES
    from tests.helpers.psb import build_psb
    line = ["n", [[None, "text", 4, "text", "text"]], None, 0, {}]
    scene = {"texts": [line] * 1000}
    (tmp_path / "f0").write_bytes(build_psb({"scenes": [scene] * (MAX_LINES // 1000 + 1)}))
    assert extract_checks.unnamed_scenes_with_text(tmp_path) == (0, 1)


def test_an_mdf_that_claims_too_much_is_refused_before_it_is_unpacked(monkeypatch):
    import struct
    import zlib
    from app.engines.kirikiri import psb
    from tests.helpers.psb import build_psb
    raw = build_psb({"name": "a"})
    data = b"mdf\0" + struct.pack("<I", len(raw)) + zlib.compress(raw)
    assert psb.Psb(data).version
    monkeypatch.setattr(psb, "MAX_UNPACKED", len(raw) - 1)
    with pytest.raises(psb.PsbError, match="too large"):
        psb.Psb(data)


def test_a_file_too_large_for_a_scene_is_not_read(tmp_path, monkeypatch):
    from app.engines.kirikiri import psb
    from tests.helpers.psb import build_psb
    (tmp_path / "f0").write_bytes(build_psb({"name": "s01.txt"}))
    monkeypatch.setattr(psb, "MAX_UNPACKED", 8)
    monkeypatch.setattr(extract_checks.Path, "read_bytes", lambda self: pytest.fail("read whole"))
    assert extract_checks.name_unnamed_scenes(tmp_path) == 0
    assert extract_checks.unnamed_scenes_with_text(tmp_path) == (0, 1)
