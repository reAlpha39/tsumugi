from pathlib import Path

from app.engines.siglus.routine_fix import find_routine, nli_warning, patch_routine, patched_routine

SITE_BUBBLE = 'IF($stmp[00]=="N"){'
SITE_WINDOW = 'case("N")\tIF($msg_org.mid($tmp[00],3) == "NLI"){$tmp[00] += 2}'
ROUTINE = ("\t//head\r\n\t\t" + SITE_BUBBLE + "\t//##NLI\r\n"
           "\t\t\t" + SITE_WINDOW + "\t//tail\r\n")


def test_both_sites_are_rewritten() -> None:
    out = patch_routine(ROUTINE)

    assert out is not None
    assert 'IF(($stmp[00]=="N")&&($msg_fk.mid($count[00],3)=="NLI")){' in out
    assert SITE_WINDOW + "else{$msg_bl += $msg_org.mid($tmp[00],1)}" in out
    assert SITE_BUBBLE not in out


def test_line_endings_are_kept() -> None:
    out = patch_routine(ROUTINE)

    assert out is not None
    assert out.count("\r\n") == ROUTINE.count("\r\n")
    assert out.count("\n") == out.count("\r\n")


def test_a_missing_or_doubled_site_is_not_the_known_routine() -> None:
    assert patch_routine(ROUTINE.replace(SITE_WINDOW, "")) is None
    assert patch_routine(ROUTINE.replace(SITE_BUBBLE, "")) is None
    assert patch_routine(ROUTINE + SITE_BUBBLE) is None
    assert patch_routine(ROUTINE + SITE_WINDOW) is None


def test_find_routine_ignores_case_and_returns_none_without_it(tmp_path: Path) -> None:
    (tmp_path / "_00_FKDS.ss").write_text("x")
    assert find_routine(tmp_path) == tmp_path / "_00_FKDS.ss"

    other = tmp_path / "other"
    other.mkdir()
    (other / "a.ss").write_text("x")
    assert find_routine(other) is None


def test_nli_warning() -> None:
    assert nli_warning("a.ss", 3, "In the moonlight") == (
        'a.ss:3 holds "nli", which this game\'s text routine reads as a line break'
    )
    assert nli_warning("a.ss", 4, "ONLINE") is not None
    assert nli_warning("a.ss", 5, "Night falls") is None


def test_patched_routine_reads_and_patches_a_file_or_gives_none(tmp_path: Path) -> None:
    known, other, bad = tmp_path / "k.ss", tmp_path / "o.ss", tmp_path / "b.ss"
    known.write_bytes(ROUTINE.encode("cp932"))
    other.write_bytes(b"nothing")
    bad.write_bytes(b"\xff\xff\xff")
    assert patched_routine(known) == patch_routine(ROUTINE)
    assert patched_routine(other) is None
    assert patched_routine(bad) is None
