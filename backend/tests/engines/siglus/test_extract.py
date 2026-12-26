"""The three `siglus-ssu` calls an extraction makes: verify the archive, unpack it, write its text maps.

The round-trip `test` call is what finds the game's const profile, and `-x` and `-m` both need it, so a report that
does not say the archive round-trips unchanged ends the extraction before anything is unpacked.
"""

import inspect
import json
from pathlib import Path

import pytest

from app.engines.base import ImportFailed
from app.engines.bgi.extract import subprocess_run
from app.engines.siglus.extract import Unpacked, extract_scenes

SCENES = {
    "a": {"ss": '@T("一")R', "csv": [[0, 1, "一", ""]]},
    "b": {"ss": '@T("二")R', "csv": [[0, 1, "二", ""]]},
}


def a_pck(tmp_path, folder="game"):
    pck = tmp_path / folder / "Scene.pck"
    pck.parent.mkdir(parents=True, exist_ok=True)
    pck.write_bytes(b"PCK")
    return pck


def report_run(report, rc=1, lines=("boom",)):
    """A `run` that writes `report` to the `--report-json` path (when it is not None) and returns `rc`."""
    def run(command, cwd):
        if report is not None:
            Path(command[command.index("--report-json") + 1]).write_text(json.dumps(report), encoding="utf-8")
        return rc, list(lines)
    return run


def test_happy_path(siglus_fake, tmp_path):
    siglus_fake.plan(profile=2, scenes=SCENES)
    pck, work = a_pck(tmp_path), tmp_path / "work"
    logged = []
    got = extract_scenes(pck, work, logged.append, siglus_fake.run)
    assert got == Unpacked(got.folder, 2, 2)
    assert got.folder.parent == work / "unpacked"
    assert got.folder.name.startswith("output_")
    for stem in SCENES:
        assert (got.folder / f"{stem}.dat.csv").is_file()
    assert siglus_fake.calls() == [
        ["test", "--report-json", str(work / "report.json"), str(pck)],
        ["--const-profile", "2", "-x", str(pck), str(work / "unpacked")],
        ["--const-profile", "2", "-m", str(got.folder), "--angou", str(pck)],
    ]
    assert logged == ["Const profile 2", "Extracted 2 scenes"]


def test_profile_zero_is_passed(siglus_fake, tmp_path):
    """The second test game's archive reports profile 0, which must reach `-x` and `-m` as "0" and not be dropped."""
    siglus_fake.plan(profile=0, scenes=SCENES)
    pck, work = a_pck(tmp_path), tmp_path / "work"
    extract_scenes(pck, work, lambda _: None, siglus_fake.run)
    calls = siglus_fake.calls()
    assert calls[1] == ["--const-profile", "0", "-x", str(pck), str(work / "unpacked")]
    assert calls[2][:2] == ["--const-profile", "0"]


def test_a_non_identical_status_fails_with_status_detail_and_the_embedded_sources_hint(siglus_fake, tmp_path):
    siglus_fake.plan(profile=2, status="PAYLOAD_DIFF", detail="profile=2 same=0 text_only=0 real_diff=79",
                     scenes=SCENES)
    with pytest.raises(ImportFailed) as e:
        extract_scenes(a_pck(tmp_path), tmp_path / "work", lambda _: None, siglus_fake.run)
    reason = e.value.reason
    assert "PAYLOAD_DIFF" in reason
    assert "real_diff=79" in reason
    assert "embedded" in reason
    assert len(siglus_fake.calls()) == 1  # nothing was unpacked


def test_an_exact_round_trip_is_accepted(siglus_fake, tmp_path):
    """`test` reports `EXACT` when the rebuilt archive is byte-identical: the best result, not a refusal."""
    siglus_fake.plan(profile=2, status="EXACT", detail="pck bytes identical", scenes=SCENES)
    got = extract_scenes(a_pck(tmp_path), tmp_path / "work", lambda _: None, siglus_fake.run)
    assert got.profile == 2 and got.scenes == 2
    assert siglus_fake.calls()[1][:2] == ["--const-profile", "2"]


@pytest.mark.parametrize("status", ["PAYLOAD_DIFF", "SKIP", "FAIL"])
def test_any_other_status_fails_with_the_embedded_sources_hint(siglus_fake, tmp_path, status):
    siglus_fake.plan(profile=2, status=status, detail="real_diff=79", scenes=SCENES)
    with pytest.raises(ImportFailed) as e:
        extract_scenes(a_pck(tmp_path), tmp_path / "work", lambda _: None, siglus_fake.run)
    assert f"status {status}" in e.value.reason and "real_diff=79" in e.value.reason
    assert "embedded" in e.value.reason
    assert len(siglus_fake.calls()) == 1  # nothing was unpacked


def test_a_report_with_no_status_fails(tmp_path):
    report = {"results": [{"detail": "nothing", "profile": 2}]}
    with pytest.raises(ImportFailed) as e:
        extract_scenes(a_pck(tmp_path), tmp_path / "work", lambda _: None, report_run(report))
    assert "status no result" in e.value.reason and "embedded" in e.value.reason


def test_report_problems_fail(siglus_fake, tmp_path):
    pck = a_pck(tmp_path)
    same = {"status": "PAYLOAD_SAME", "detail": "profile=2 same=79"}
    cases = [
        (None, "boom"),  # no report at all, whatever the exit code
        ({"decompile": False, "results": []}, None),
        ({"results": [same]}, None),  # no profile
        ({"results": [{**same, "profile": True}]}, None),  # a bool is not a profile
        ({"results": [{**same, "profile": 19}]}, None),  # out of range
    ]
    for i, (report, needle) in enumerate(cases):
        with pytest.raises(ImportFailed) as e:
            extract_scenes(pck, tmp_path / f"work{i}", lambda _: None, report_run(report))
        if needle:
            assert needle in e.value.reason


def test_the_highest_profile_is_accepted(siglus_fake, tmp_path):
    siglus_fake.plan(profile=18, scenes=SCENES)
    assert extract_scenes(a_pck(tmp_path), tmp_path / "work", lambda _: None, siglus_fake.run).profile == 18


def test_wrong_output_folders_fail(siglus_fake, tmp_path):
    for folders in (0, 2):
        siglus_fake.plan(profile=2, scenes=SCENES, folders=folders)
        with pytest.raises(ImportFailed, match="exactly one"):
            extract_scenes(a_pck(tmp_path), tmp_path / f"work{folders}", lambda _: None, siglus_fake.run)
    siglus_fake.plan(profile=2, scenes={})
    with pytest.raises(ImportFailed, match="no .ss"):
        extract_scenes(a_pck(tmp_path), tmp_path / "worknone", lambda _: None, siglus_fake.run)


def test_a_failing_step_names_the_step_and_the_tool_output(siglus_fake, tmp_path):
    siglus_fake.plan(profile=2, scenes=SCENES, fail="x")
    with pytest.raises(ImportFailed) as e:
        extract_scenes(a_pck(tmp_path), tmp_path / "wx", lambda _: None, siglus_fake.run)
    assert "siglus-ssu -x failed (exit 2): " in e.value.reason
    assert e.value.relative_path == "Scene.pck"  # the error names what could not be extracted
    assert "cannot unpack" in e.value.reason
    siglus_fake.plan(profile=2, scenes=SCENES, fail="m")
    with pytest.raises(ImportFailed) as e:
        extract_scenes(a_pck(tmp_path), tmp_path / "wm", lambda _: None, siglus_fake.run)
    assert "siglus-ssu -m failed (exit 2): " in e.value.reason
    assert "cannot write the text maps" in e.value.reason


def test_the_path_reaches_the_tool_intact(siglus_fake, tmp_path):
    siglus_fake.plan(profile=2, scenes=SCENES)
    pck = a_pck(tmp_path, "ゲーム フォルダ")
    extract_scenes(pck, tmp_path / "work", lambda _: None, siglus_fake.run)
    assert siglus_fake.calls()[0][-1] == str(pck)
    assert "ゲーム フォルダ" in str(pck)


def test_key_lines_never_reach_a_message(siglus_fake, tmp_path):
    """The tool prints the game's key on every call; it must never reach a log or an error the owner can read."""
    siglus_fake.plan(profile=2, scenes=SCENES, fail="m")
    with pytest.raises(ImportFailed) as e:
        extract_scenes(a_pck(tmp_path), tmp_path / "work", lambda _: None, siglus_fake.run)
    assert "00112233" not in e.value.reason
    assert "key source" not in e.value.reason.lower()


def test_tool_output_is_decoded_as_utf8(siglus_fake, tmp_path):
    siglus_fake.plan(profile=2, scenes=SCENES, fail="x")
    pck = a_pck(tmp_path, "anemoi 体験版")
    with pytest.raises(ImportFailed) as e:
        extract_scenes(pck, tmp_path / "work", lambda _: None, siglus_fake.run)
    assert "体験版" in e.value.reason


def test_default_run_is_subprocess_run():
    assert inspect.signature(extract_scenes).parameters["run"].default is subprocess_run
