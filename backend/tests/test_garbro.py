import json
import subprocess
import sys
from pathlib import Path

from app.core.config import Settings
from app.garbro import (
    COMMAND_LIMIT,
    GARBRO,
    extract_commands,
    list_command,
    parse_listing,
    pick_scripts,
    unsafe_names,
)

FAKE = Path(__file__).with_name("fake_garbro.py")


def _settings(tmp_path: Path) -> Settings:
    exe = tmp_path / GARBRO
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    return Settings(tool_dir=tmp_path)


def test_parse_listing_reads_names_with_spaces_and_japanese():
    lines = [
        "   248880 [1DA43BB1] scn/01_pro01.txt.scn",
        "      414 [000003B6] AppConfig.tjs",
        "  12 [0000AAAA] scn/恋 1.ks",
        "Extracting x ...",
    ]
    assert parse_listing(lines) == ["scn/01_pro01.txt.scn", "AppConfig.tjs", "scn/恋 1.ks"]


def test_unsafe_names():
    names = ["scn/a.scn", "../a.ks", "scn/../../a.ks", "C:/a.ks", "\\\\host\\s\\a.ks", "/a.ks", "scn\\..\\..\\a.ks"]
    assert unsafe_names(names) == names[1:]


def test_unsafe_names_windows_forms():
    unsafe = ["C:a.ks", "\\\\?\\C:\\a", "scn/..", "a/.. /b", "a/.../b", "a/.. ./b", "scn/C:a.ks", "a.ks:x", "a\x00b"]
    safe = ["scn\\a.scn", "scn/./a.ks", "..a.ks"]
    assert unsafe_names(unsafe) == unsafe
    assert unsafe_names(safe) == []


def test_pick_scripts_prefers_scn():
    assert pick_scripts(["a.ks", "B.SCN", "c.tjs"]) == ["B.SCN"]
    assert pick_scripts(["a.ks", "c.tjs"]) == ["a.ks"]
    assert pick_scripts(["c.tjs"]) == []


def test_list_command_names_the_exe_and_archive(tmp_path):
    settings = _settings(tmp_path)
    archive = tmp_path / "data.xp3"
    assert list_command(settings, archive) == [str(tmp_path / GARBRO), str(archive)]


def test_extract_commands_split_under_the_limit(tmp_path):
    settings = _settings(tmp_path)
    names = [f"scn/{i:04d}_" + "x" * 27 + ".scn" for i in range(3000)]
    assert all(len(n) == 40 for n in names)
    commands = extract_commands(settings, tmp_path / "data.xp3", names)
    assert len(commands) > 1
    assert all(len(subprocess.list2cmdline(c)) <= COMMAND_LIMIT for c in commands)
    assert [n for c in commands for n in c[2:]] == names
    assert all(c[:2] == [str(tmp_path / GARBRO), str(tmp_path / "data.xp3")] for c in commands)


def _run(tmp_path, plan, *args):
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    env = {"FAKE_GARBRO_PLAN": str(plan_file), "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(
        [sys.executable, str(FAKE), *args], cwd=work, env=env, capture_output=True, text=True, encoding="utf-8"
    )


def test_fake_garbro_lists_extracts_and_says_unknown(tmp_path):
    plan = {
        "data.xp3": {"entries": {"scn/a.scn": "hello", "b.ks": [104, 105]}},
        "bad.xp3": "unknown",
    }
    listed = _run(tmp_path, plan, "C:/game/data.xp3")
    assert listed.returncode == 0
    assert parse_listing(listed.stdout.splitlines()) == ["scn/a.scn", "b.ks"]

    extracted = _run(tmp_path, plan, "C:/game/data.xp3", "scn/a.scn", "b.ks")
    assert extracted.returncode == 0
    assert "Extracting scn/a.scn" in extracted.stdout
    assert (tmp_path / "work" / "scn" / "a.scn").read_text() == "hello"
    assert (tmp_path / "work" / "b.ks").read_bytes() == b"hi"

    unknown = _run(tmp_path, plan, "C:/game/bad.xp3")
    assert unknown.returncode == 0
    assert unknown.stdout == ""
    assert unknown.stderr.strip() == "C:/game/bad.xp3: unknown format"
