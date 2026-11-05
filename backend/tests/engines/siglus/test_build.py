"""The build: stage, apply, repack, then check the archive three ways, because an exit code proves nothing.

The tool exits 0 for an archive that dropped its `.inc` tables, for a comparison it could not finish and for a
read-back of garbage. So every output is parsed (`report.py`) and the build refuses what it cannot vouch for: the
counts must equal the original's, every scene row of the payload comparison must be `same` or `text_only` with the
summary line agreeing, the applied count must equal the rows the CSVs changed, and one translated row must read back
from the built archive exactly as it was written.

Measured on 0.5.8 (Sana-chan, profile 2), and encoded here: `-m --apply` needs a `.dat.csv` beside **every** `.dat` in
the stage (a missing one prints `textmap: map file not found` and exits 1), `applied N changes` counts rows whose
replacement differs, and `-a` prints a `counts:` block and a `==== Compare ====` report. Every call prints the key in
`key source` lines, which never reach a message.
"""

import hashlib
import json
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.siglus import build, report
from app.engines.siglus.adapter import SiglusAdapter
from app.engines.siglus.build import build_scene_pck
from app.engines.siglus.routine_fix import patch_routine

SCENES = {"a": [[0, 1, "一"], [1, 1, "二"]], "b": [[0, 1, "三"]]}
FILLED = {"a": {0: "One"}}
PROFILE = "2"
NO_INPUTS = "run Extract with bundled tools and import again"


@pytest.fixture
def project(tmp_path, make_source, make_scripts, siglus_fake):
    """A `source/`, a `scripts/` and a `build/`, with the fake planned for a successful build."""

    def make(scenes=None, filled=None, *, inc=True, warnings=None, profile=2, font=None, font_scene=None,
             gameexe=None, **plan) -> Path:
        work = make_source(scenes if scenes is not None else SCENES, inc=inc)
        make_scripts(FILLED if filled is None else filled, warnings=warnings, profile=profile, font=font,
                     font_scene=font_scene)
        if gameexe is not None:  # the staged original: encrypted, as the game's own is
            (work / "source" / "Gameexe.original.dat").write_text(
                json.dumps({"ini": gameexe, "encrypted": True}, ensure_ascii=False), encoding="utf-8")
        siglus_fake.plan(profile=profile, **plan)
        return work

    return make


SITE_BUBBLE = 'IF($stmp[00]=="N"){'
SITE_WINDOW = 'case("N")\tIF($msg_org.mid($tmp[00],3) == "NLI"){$tmp[00] += 2}'
ROUTINE = ("\t//head\r\n\t\t" + SITE_BUBBLE + "\t//##NLI\r\n"
           "\t\t\t" + SITE_WINDOW + "\t//tail\r\n")
ROUTINE_SCENES = {**SCENES, "_00_fkds": [[0, 3, "NLI"]]}


FONT = "ＭＳ ゴシック"
GAMEEXE_INI = '#CONFIG.FONT.TYPE = 3\r\n#CONFIG.FONT.NAME = "Noto Sans CJK JP DemiLight"\r\n'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def with_routine(project, name="_00_fkds.ss", data=None, **plan) -> Path:
    """A project whose `source/` holds the text routine's `.ss` (cp932 bytes, CRLF kept) beside its `.dat`."""
    work = project(ROUTINE_SCENES, **plan)
    (work / "source" / name).write_bytes(ROUTINE.encode("cp932") if data is None else data)
    return work


REAL_DIFF = {"_00_fkds": "real_diff"}  # how the real tool reports the one scene the fix recompiled


def run_build(work, fake) -> Path:
    return build_scene_pck(work / "source", work / "scripts", work / "build", work / "siglus-build-work", fake.run)


def test_happy_path(project, siglus_fake):
    work = project()
    patch = run_build(work, siglus_fake)
    source, scripts, out = work / "source", work / "scripts", work / "build"
    build_work = work / "siglus-build-work"
    orig, stage, built_pck = source / "Scene.original.pck", build_work / "stage", out / "Scene.pck"
    assert patch == built_pck
    assert siglus_fake.calls() == [
        ["--const-profile", PROFILE, "-a", str(orig), "--angou", str(orig)],
        ["--const-profile", PROFILE, "-m", "--apply", str(stage), "--angou", str(orig)],
        ["--const-profile", PROFILE, "-c", "--dat-repack", str(stage), str(built_pck)],
        ["--const-profile", PROFILE, "-a", str(built_pck), "--angou", str(orig)],
        ["--const-profile", PROFILE, "-a", "--payload", str(orig), str(built_pck), "--angou", str(orig)],
        ["--const-profile", PROFILE, "-x", str(built_pck), str(build_work / "readback")],
        ["--const-profile", PROFILE, "-m", str(build_work / "readback" / "output_20261103_120000_000000000"
                                         / "a.dat"), "--angou", str(orig)],
    ]
    applied, repacked = siglus_fake.stages()
    assert "a.dat.csv" in applied and "x.inc" in applied and "暗号.dat" in applied and "a.dat" in applied
    assert not any(name.endswith(".dat.csv") for name in repacked)  # the CSVs never reach the repack
    assert built_pck.is_file()
    assert sorted(p.name for p in out.iterdir()) == ["Scene.pck", "siglus-build.json"]  # no Gameexe.dat
    manifest = json.loads((out / "siglus-build.json").read_text(encoding="utf-8"))
    assert manifest["original_sha256"] == hashlib.sha256(orig.read_bytes()).hexdigest()
    assert manifest["patch_sha256"] == hashlib.sha256(built_pck.read_bytes()).hexdigest()  # what Install checks
    assert manifest["const_profile"] == 2
    assert not build_work.exists()
    assert sorted(p.name for p in scripts.iterdir()) == ["a.dat.csv", "b.dat.csv", "siglus-export.json"]


def test_the_staged_tag_record_is_not_a_build_input(project, siglus_fake):
    work = project()
    (work / "source" / "siglus-tags.json").write_text('["大声"]', "utf-8")
    run_build(work, siglus_fake)
    applied, repacked = siglus_fake.stages()
    assert "siglus-tags.json" not in applied and "siglus-tags.json" not in repacked


def test_profile_zero_is_passed(project, siglus_fake):
    work = project(profile=0)
    run_build(work, siglus_fake)
    assert all(call[:2] == ["--const-profile", "0"] for call in siglus_fake.calls())


def test_the_export_warnings_reach_the_log(project, siglus_fake, caplog):
    """A ruby-split line is blanked by the export; the owner only sees it if the build says so."""
    work = project(warnings=["a.ss:0 spans 3 rows; 2 were blanked"])
    with caplog.at_level("INFO"):
        run_build(work, siglus_fake)
    assert "a.ss:0 spans 3 rows; 2 were blanked" in caplog.text


def test_a_blank_row_inside_the_payload_table_fails(project, siglus_fake):
    """A blank line ends the table reader, so only the summary line catches a table that was cut short."""
    work = project({"a": [[0, 1, "一"]], "b": [[0, 1, "三"]]}, {"a": {0: "One"}, "b": {0: "Three"}},
                   payload_blank_row=True)
    with pytest.raises(RuntimeError, match="payload"):
        run_build(work, siglus_fake)


def test_missing_inc_tables_fail_the_counts(project, siglus_fake):
    work = project(inc=False)
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "inc_prop" in str(e.value) and "356" in str(e.value) and "0" in str(e.value)
    assert ".inc" in str(e.value)


def test_a_payload_real_diff_names_the_scene(project, siglus_fake):
    work = project(payload_overrides={"a": "real_diff"})
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "a: real_diff" in str(e.value)


def test_a_payload_dash_row_fails(project, siglus_fake):
    """A scene the tool could not compare prints `-`; the summary counts it as `unavailable`, and the build refuses."""
    work = project(payload_overrides={"a": "-"})
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "unavailable=1" in str(e.value)


def test_a_payload_incomplete_row_fails(project, siglus_fake):
    work = project(payload_incomplete=1)
    with pytest.raises(RuntimeError, match="INCOMPLETE"):
        run_build(work, siglus_fake)


def test_the_embedded_source_rows_are_ignored(project, siglus_fake):
    """The `.ss` and `Gameexe.ini` rows are embedded sources: their `-` is expected and must not fail the build."""
    work = project()
    assert run_build(work, siglus_fake).name == "Scene.pck"


def test_a_source_row_is_counted_as_no_scene(project, siglus_fake):
    """The summary counts scenes only, so the source rows must not enter the cross-check either.

    Measured: one `text_only` scene row plus two source rows still print `text_only=1`. A cross-check counting every
    table row would refuse every real archive.
    """
    work = project()
    assert run_build(work, siglus_fake).name == "Scene.pck"


def test_a_scene_row_missing_from_the_table_fails_the_cross_check(project, siglus_fake):
    """A table cut short (a blank line ends the reader) lists fewer scenes than the summary counted."""
    work = project({"a": [[0, 1, "一"]], "b": [[0, 1, "三"]]}, {"a": {0: "One"}, "b": {0: "Three"}},
                   payload_blank_row=True)
    with pytest.raises(RuntimeError, match="counts 2 scenes and its table lists 1"):
        run_build(work, siglus_fake)


def test_no_comparison_in_the_output_fails(project, siglus_fake):
    work = project(payload_no_compare=True)
    with pytest.raises(RuntimeError, match="no comparison"):
        run_build(work, siglus_fake)


def test_apply_refusal_names_the_scene(project, siglus_fake):
    """A `.dat.csv` whose `original` no longer matches: the tool's own line reaches the message, without the key."""
    work = project(apply_mismatch={"a": 0})
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    message = str(e.value)
    assert "a.dat" in message and "text mismatch" in message
    assert "00112233" not in message and "key source" not in message.lower()


def test_a_map_file_not_found_line_fails_even_at_exit_zero(project, siglus_fake):
    """Measured: a `.dat` with no CSV beside it prints this and exits 1; a build must refuse the line itself."""
    work = project(apply_map_missing_zero=True)
    with pytest.raises(RuntimeError, match="map file not found"):
        run_build(work, siglus_fake)


def test_a_no_changes_line_is_not_a_refusal(project, siglus_fake):
    """`textmap: <scene>.dat: no changes to apply` holds "changes" and is printed for every untouched scene, so a
    problem check that matched on that word would refuse every real build (measured: 91 such lines for 92 scenes)."""
    work = project()
    assert run_build(work, siglus_fake).name == "Scene.pck"


def test_a_short_applied_count_fails(project, siglus_fake):
    work = project(applied=0)
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "applied 0" in str(e.value) and "1" in str(e.value)


def test_a_wrong_read_back_fails(project, siglus_fake):
    work = project(readback="Garbage")
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "does not read back a" in str(e.value) and "row 0" in str(e.value)


# A ruby-split message: the body goes into the run's first row, the extra rows are blanked, and the tool drops them.
RUBY = {"a": [[0, 1, "「"], [1, 1, "あ"], [2, 1, "」"]]}


def test_a_blanked_row_first_in_index_order_still_reads_back(project, siglus_fake):
    """Measured: a blanked row is dropped from the built table, so the read-back must pick a row that survives.

    Row 0 keeps its own text (so it is not changed), rows 1 and 2 are blanked, and only row 2 holds the body: the
    lowest-index changed row is gone from the built archive, which used to fail a perfectly good build.
    """
    work = project(RUBY, {"a": {1: "", 2: "Good morning"}})
    assert run_build(work, siglus_fake).is_file()
    assert siglus_fake.calls()[-1][3].endswith("a.dat")  # the read-back still ran, on the surviving row
    assert json.loads((work / "build" / "Scene.pck").read_text(encoding="utf-8"))["scenes"]["a"] == [
        [0, 1, "「"], [2, 1, "Good morning"]]


def test_the_read_back_probes_the_first_row_that_survives(project, siglus_fake, monkeypatch):
    """The first non-empty changed row is the probe; the blanked rows before it are never demanded."""
    probed = []
    real = build._read_back
    monkeypatch.setattr(build, "_read_back", lambda *args: probed.append(args[-1]) or real(*args))
    work = project(RUBY, {"a": {1: "", 2: "Good morning"}})
    run_build(work, siglus_fake)
    assert probed == [build.Changed("a", 2, "Good morning")]


def test_a_change_set_of_blanks_skips_the_read_back(project, siglus_fake, caplog):
    """Every changed row is blank, so the tool drops them all: there is nothing to prove and no failure."""
    work = project(RUBY, {"a": {1: "", 2: ""}})
    with caplog.at_level("WARNING"):
        assert run_build(work, siglus_fake).is_file()
    assert not any(call[2:4] == ["-x", str(work / "siglus-build-work" / "readback")]
                   for call in siglus_fake.calls())
    assert "skipping the read-back" in caplog.text


def test_a_repack_that_writes_nothing_fails(project, siglus_fake):
    work = project(repack_empty=True)
    with pytest.raises(RuntimeError, match="Scene.pck"):
        run_build(work, siglus_fake)


def test_a_repack_that_never_wrote_the_archive_fails(project, siglus_fake):
    work = project(fail="c")
    with pytest.raises(RuntimeError, match="repack"):
        run_build(work, siglus_fake)


@pytest.mark.parametrize("missing", ["source/暗号.dat", "source/Scene.original.pck", "source/a.dat",
                                    "scripts/siglus-export.json"])
def test_missing_inputs_fail(project, siglus_fake, missing):
    work = project()
    (work / missing).unlink()
    with pytest.raises(RuntimeError, match=NO_INPUTS):
        run_build(work, siglus_fake)


def test_a_text_map_beside_its_dat_is_found_whatever_its_case(project, siglus_fake):
    """The staged map is matched by folder and case-folded name, which is what the one scan of the source builds."""
    work = project()
    (work / "source" / "b.dat.csv").rename(work / "source" / "B.DAT.CSV")
    assert run_build(work, siglus_fake).is_file()


def test_a_scene_with_no_text_map_anywhere_fails(project, siglus_fake):
    """Measured: `-m --apply` refuses the whole stage over one `.dat` with no CSV, so the build refuses first.

    The staged map is looked up in one scan of the source now, so this is the failure a missing map must still get.
    """
    work = project()
    (work / "source" / "b.dat.csv").unlink()
    (work / "scripts" / "b.dat.csv").unlink()
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "b.dat" in str(e.value) and NO_INPUTS in str(e.value)


def test_a_csv_with_no_dat_fails(project, siglus_fake):
    work = project()
    (work / "source" / "a.dat").unlink()
    with pytest.raises(RuntimeError, match=NO_INPUTS):
        run_build(work, siglus_fake)


def test_zero_changes_fail(project, siglus_fake):
    work = project(filled={})
    with pytest.raises(RuntimeError, match="nothing to apply"):
        run_build(work, siglus_fake)


def test_duplicate_basenames_fail(project, siglus_fake):
    """The stage is flat, so two scenes of one basename would overwrite one another and lose a scene's text."""
    work = project()
    for folder in (work / "source", work / "source" / "sub"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "x.dat").write_text(json.dumps({"rows": [[0, 1, "四"]]}), encoding="utf-8")
        (folder / "x.dat.csv").write_text("index,kind,original,replacement\n0,1,四,四\n", encoding="utf-8-sig")
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "x.dat" in str(e.value) and "rename" in str(e.value)


@pytest.mark.parametrize("plan", [{"payload_overrides": {"a": "real_diff"}}, {"readback": "Garbage"}],
                         ids=["payload", "read_back"])
def test_a_refused_check_leaves_no_archive_and_no_record(project, siglus_fake, plan):
    """A check that refuses the archive must take it away: a `Scene.pck` left in `build/` is what Install takes."""
    work = project(**plan)
    with pytest.raises(RuntimeError):
        run_build(work, siglus_fake)
    assert not (work / "build" / "Scene.pck").exists()
    assert not (work / "build" / "siglus-build.json").exists()


def test_a_refused_check_after_a_good_build_leaves_no_archive(project, siglus_fake):
    """The previous manifest's `original_sha256` still matches the game, so a refused archive beside it would pass
    Install's first check; only deleting the archive keeps it out."""
    work = project()
    run_build(work, siglus_fake)
    siglus_fake.plan(profile=2, payload_overrides={"a": "real_diff"})
    with pytest.raises(RuntimeError):
        run_build(work, siglus_fake)
    assert not (work / "build" / "Scene.pck").exists()


@pytest.mark.parametrize("case", ["apply_refusal", "short_applied", "payload", "counts", "read_back", "repack",
                                  "compile"])
def test_key_bytes_never_reach_a_message(project, siglus_fake, case):
    plans = {"apply_refusal": {"apply_mismatch": {"a": 0}}, "short_applied": {"applied": 0},
             "payload": {"payload_overrides": {"a": "real_diff"}}, "counts": {"inc": False},
             "read_back": {"readback": "Garbage"}, "repack": {"fail": "c"}, "compile": {"fail": "compile"}}
    inc = plans[case].pop("inc", True)
    work = with_routine(project, inc=inc, **plans[case]) if case == "compile" else project(inc=inc, **plans[case])
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    message = str(e.value)
    assert "00112233" not in message and "key source" not in message.lower()


@pytest.mark.parametrize("case", ["apply_refusal", "payload", "counts", "read_back", "repack", "no_comparison",
                                  "compile"])
def test_the_work_folder_is_removed_on_failure(project, siglus_fake, case):
    plans = {"apply_refusal": {"apply_mismatch": {"a": 0}}, "payload": {"payload_overrides": {"a": "real_diff"}},
             "counts": {"inc": False}, "read_back": {"readback": "Garbage"}, "repack": {"fail": "c"},
             "no_comparison": {"payload_no_compare": True}, "compile": {"fail": "compile"}}
    inc = plans[case].pop("inc", True)
    work = with_routine(project, inc=inc, **plans[case]) if case == "compile" else project(inc=inc, **plans[case])
    with pytest.raises(RuntimeError):
        run_build(work, siglus_fake)
    assert not (work / "siglus-build-work").exists()


def test_a_failed_repack_removes_an_old_built_archive(project, siglus_fake):
    """An old `Scene.pck` must not survive a failed build: installing it would ship the previous translation."""
    work = project(fail="c")
    out = work / "build"
    out.mkdir(parents=True, exist_ok=True)
    (out / "Scene.pck").write_bytes(b"OLD")
    with pytest.raises(RuntimeError):
        run_build(work, siglus_fake)
    assert not (out / "Scene.pck").exists()


def test_a_repack_that_fails_after_writing_part_of_the_archive_leaves_neither_archive_nor_record(project,
                                                                                                  siglus_fake,
                                                                                                  monkeypatch):
    """A killed repack can leave a truncated `Scene.pck`; beside a previous manifest it would install as a success."""
    work = project()
    out = work / "build"
    out.mkdir(parents=True)
    (out / "Scene.pck").write_bytes(b"OLD")
    (out / "siglus-build.json").write_text(json.dumps({"original_sha256": "old", "const_profile": 2}),
                                            encoding="utf-8")
    real = siglus_fake.run

    def run(argv, cwd):
        if "--dat-repack" in argv:
            Path(argv[-1]).write_bytes(b"PK\x03\x04 truncated")  # the tool died part-way through the archive
            raise RuntimeError("the tool was killed")
        return real(argv, cwd)

    with pytest.raises(RuntimeError):
        build_scene_pck(work / "source", work / "scripts", out, work / "siglus-build-work", run)
    assert not (out / "Scene.pck").exists() and not (out / "siglus-build.json").exists()


def test_an_old_built_archive_is_replaced(project, siglus_fake):
    """Step 5 deletes an old `Scene.pck` first: a repack that fails later must not leave the previous one to install."""
    work = project()
    out = work / "build"
    out.mkdir(parents=True)
    (out / "Scene.pck").write_bytes(b"OLD")
    patch = run_build(work, siglus_fake)
    assert patch.read_bytes() != b"OLD"
    assert json.loads(patch.read_text(encoding="utf-8"))["scenes"]["a"][0][2] == "One"


def test_the_adapter_builds_into_the_projects_build_folder(project, siglus_fake):
    work = project()
    adapter = SiglusAdapter(load_settings())
    patch = adapter.build_patch(work / "scripts", work / "build", work)
    assert patch == work / "build" / "Scene.pck" and patch.is_file()
    assert siglus_fake.calls()[0][2:4] == ["-a", str(work / "source" / "Scene.original.pck")]


def test_a_manifest_without_a_profile_is_a_missing_input(project, siglus_fake):
    work = project()
    (work / "scripts" / "siglus-export.json").write_text(json.dumps({"warnings": []}), encoding="utf-8")
    with pytest.raises(RuntimeError, match=NO_INPUTS):
        run_build(work, siglus_fake)


def test_report_errors_are_runtime_errors(project, siglus_fake, monkeypatch):
    """A tool output the parsers refuse is the tool not doing what the build asked, never a value to guess."""
    work = project()

    def broken(lines):
        raise report.ReportError("no counts in the output")

    monkeypatch.setattr("app.engines.siglus.build.report.parse_counts", broken)
    with pytest.raises(RuntimeError, match="no counts"):
        run_build(work, siglus_fake)


def compiles(fake) -> list[list[str]]:
    return [call for call in fake.calls() if "-c" in call and "--dat-repack" not in call]


def test_a_known_routine_is_compiled_and_swapped(project, siglus_fake, caplog):
    work = with_routine(project, payload_overrides=REAL_DIFF)
    with caplog.at_level("INFO"):
        built = run_build(work, siglus_fake)
    [call] = compiles(siglus_fake)
    assert call[:2] == ["--const-profile", PROFILE] and call[2] == "-c"
    rows = json.loads(built.read_text(encoding="utf-8"))["scenes"]["_00_fkds"]
    assert rows == [[0, 0, hashlib.sha256(patch_routine(ROUTINE).encode("cp932")).hexdigest()]]
    manifest = json.loads((work / "build" / "siglus-build.json").read_text(encoding="utf-8"))
    assert manifest["routine_fixed"] == "_00_fkds"
    assert any("_00_fkds" in r.message and "text routine" in r.message for r in caplog.records)


def test_a_differently_cased_routine_replaces_the_staged_scene(project, siglus_fake):
    work = with_routine(project, name="_00_FKDS.ss", payload_overrides=REAL_DIFF)
    scenes = json.loads(run_build(work, siglus_fake).read_text(encoding="utf-8"))["scenes"]
    assert [stem for stem in scenes if stem.lower() == "_00_fkds"] == ["_00_fkds"]
    assert scenes["_00_fkds"] == [[0, 0, hashlib.sha256(patch_routine(ROUTINE).encode("cp932")).hexdigest()]]


def test_the_patched_scene_may_really_differ(project, siglus_fake):
    run_build(with_routine(project, payload_overrides=REAL_DIFF), siglus_fake)


def test_the_patched_scene_must_really_differ(project, siglus_fake):
    work = with_routine(project)
    with pytest.raises(RuntimeError, match="did not reach _00_fkds"):
        run_build(work, siglus_fake)
    assert not (work / "build" / "Scene.pck").exists()


def test_another_real_diff_still_fails_with_the_fix(project, siglus_fake):
    work = with_routine(project, payload_overrides={**REAL_DIFF, "a": "real_diff"})
    with pytest.raises(RuntimeError) as e:
        run_build(work, siglus_fake)
    assert "a: real_diff" in str(e.value) and "_00_fkds" not in str(e.value)


def test_no_routine_compiles_nothing(project, siglus_fake):
    work = project(ROUTINE_SCENES)
    run_build(work, siglus_fake)
    assert compiles(siglus_fake) == []
    assert json.loads((work / "build" / "siglus-build.json").read_text(encoding="utf-8"))["routine_fixed"] is None


def test_a_known_routine_with_no_compiled_scene_is_logged_and_left_alone(project, siglus_fake, caplog):
    work = project(SCENES)  # no `_00_fkds` scene staged, only the routine's source
    (work / "source" / "_00_fkds.ss").write_bytes(ROUTINE.encode("cp932"))
    with caplog.at_level("WARNING"):
        run_build(work, siglus_fake)
    assert compiles(siglus_fake) == []
    assert json.loads((work / "build" / "siglus-build.json").read_text(encoding="utf-8"))["routine_fixed"] is None
    assert "no compiled _00_fkds.dat" in caplog.text


@pytest.mark.parametrize("data", [ROUTINE.replace(SITE_WINDOW, "").encode("cp932"), b"\x81\x00"],
                         ids=["missing_site", "undecodable"])
def test_an_unknown_routine_is_logged_and_left_alone(project, siglus_fake, caplog, data):
    work = with_routine(project, data=data)
    with caplog.at_level("WARNING"):
        built = run_build(work, siglus_fake)
    assert compiles(siglus_fake) == []
    assert json.loads(built.read_text(encoding="utf-8"))["scenes"]["_00_fkds"] == [[0, 3, "NLI"]]
    assert "_00_fkds.ss" in caplog.text


def test_a_translated_line_in_the_routine_scene_refuses(project, siglus_fake, make_scripts):
    work = with_routine(project)
    make_scripts({"_00_fkds": {0: "x"}})
    with pytest.raises(RuntimeError, match="_00_fkds"):
        run_build(work, siglus_fake)
    assert compiles(siglus_fake) == []


def test_a_failed_compile_fails_the_build(project, siglus_fake):
    work = with_routine(project, fail="compile")
    with pytest.raises(RuntimeError, match="-c"):
        run_build(work, siglus_fake)
    assert not (work / "build" / "Scene.pck").exists()
    assert not (work / "build" / "siglus-build.json").exists()


def test_a_font_a_row_is_applied_and_reads_back(project, siglus_fake, caplog):
    """The font row alone is a change: nothing is translated, yet the build applies it and the archive holds it."""
    scenes = {**SCENES, "_config_text": [[0, 3, "Noto Sans CJK JP DemiLight"], [1, 3, "FOT-キアロ Std B"]]}
    work = project(scenes, {"_config_text": {0: FONT}}, font=FONT, font_scene="_config_text.ss", gameexe=GAMEEXE_INI)
    with caplog.at_level("INFO"):
        built = run_build(work, siglus_fake)
    rows = json.loads(built.read_text("utf-8"))["scenes"]["_config_text"]
    assert rows == [[0, 3, FONT], [1, 3, "FOT-キアロ Std B"]]
    assert "Siglus build: renamed font A in _config_text.ss" in caplog.text


def test_no_font_scene_logs_no_rename(project, siglus_fake, caplog):
    with caplog.at_level("INFO"):
        run_build(project(), siglus_fake)
    assert "renamed font A" not in caplog.text


def test_a_font_writes_gameexe(project, siglus_fake):
    work = project(font=FONT, gameexe=GAMEEXE_INI)
    run_build(work, siglus_fake)
    out, original = work / "build", work / "source" / "Gameexe.original.dat"
    built = json.loads((out / "Gameexe.dat").read_text("utf-8"))
    assert built == {"ini": GAMEEXE_INI.replace("Noto Sans CJK JP DemiLight", FONT), "encrypted": True}
    manifest = json.loads((out / "siglus-build.json").read_text("utf-8"))
    assert manifest["font"] == FONT
    assert manifest["gameexe_sha256"] == sha(out / "Gameexe.dat")
    assert manifest["gameexe_original_sha256"] == sha(original)
    assert sorted(p.name for p in out.iterdir()) == ["Gameexe.dat", "Scene.pck", "siglus-build.json"]
    assert not any("Gameexe" in name for stage in siglus_fake.stages() for name in stage)  # not a scene, not archived


def test_no_font_writes_no_gameexe_and_removes_a_stale_one(project, siglus_fake):
    work = project(gameexe=GAMEEXE_INI)
    (work / "build").mkdir()
    (work / "build" / "Gameexe.dat").write_bytes(b"stale")
    run_build(work, siglus_fake)
    assert not (work / "build" / "Gameexe.dat").exists()
    manifest = json.loads((work / "build" / "siglus-build.json").read_text("utf-8"))
    assert not {"font", "gameexe_sha256", "gameexe_original_sha256"} & manifest.keys()
    assert not any("--gei" in call for call in siglus_fake.calls())


def test_a_font_without_a_staged_gameexe_refuses(project, siglus_fake):
    work = project(font=FONT)
    with pytest.raises(RuntimeError, match=NO_INPUTS):
        run_build(work, siglus_fake)
    assert siglus_fake.calls() == []  # before any tool runs


def test_a_failed_gameexe_build_leaves_no_archive_and_no_record(project, siglus_fake):
    work = project(font=FONT, gameexe=GAMEEXE_INI, fail="gei")
    with pytest.raises(RuntimeError, match="gei"):
        run_build(work, siglus_fake)
    assert not any((work / "build" / name).exists() for name in ("Scene.pck", "Gameexe.dat", "siglus-build.json"))


def test_a_failed_gameexe_build_removes_an_old_gameexe(project, siglus_fake):
    work = project(font=FONT, gameexe=GAMEEXE_INI)
    run_build(work, siglus_fake)
    siglus_fake.plan(profile=2, fail="gei")
    with pytest.raises(RuntimeError):
        run_build(work, siglus_fake)
    assert not (work / "build" / "Gameexe.dat").exists()


EXE_KEY_WARNING = "Gameexe.dat uses the engine's own key, which siglus-ssu cannot write back; only font A is renamed"


def test_a_gameexe_the_archive_key_cannot_read_is_skipped_with_a_warning(project, siglus_fake, caplog):
    work = project(font=FONT, font_scene="_config_text.ss", gameexe=GAMEEXE_INI, gei_exe_key=True)
    with caplog.at_level("INFO"):
        run_build(work, siglus_fake)
    out = work / "build"
    assert sorted(p.name for p in out.iterdir()) == ["Scene.pck", "siglus-build.json"]  # no Gameexe.dat written
    manifest = json.loads((out / "siglus-build.json").read_text("utf-8"))
    assert not {"font", "gameexe_sha256", "gameexe_original_sha256"} & manifest.keys()
    assert EXE_KEY_WARNING in caplog.text
    assert "renamed font A in _config_text.ss" in caplog.text  # font A is the scene's own text map, not Gameexe
    assert not any("-c" in call and "--gei" in call for call in siglus_fake.calls())  # nothing compiled


def test_a_readable_gameexe_still_warns_of_nothing(project, siglus_fake, caplog):
    work = project(font=FONT, gameexe=GAMEEXE_INI)
    with caplog.at_level("INFO"):
        run_build(work, siglus_fake)
    assert EXE_KEY_WARNING not in caplog.text
    assert (work / "build" / "Gameexe.dat").is_file()
