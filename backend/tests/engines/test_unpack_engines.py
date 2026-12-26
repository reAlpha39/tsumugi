"""Each engine that reads its own archives asks GARbro and msg-tool when its reader fails, and names what stays unread."""

import struct
import sys
from types import SimpleNamespace

import pytest

from app import advhd_extract, cxdec_extract, yuris_extract
from app.bgi_extract import Stopped
from app.core.proc import ToolStillRunning
from app.db.models import Job, JobEvent, ScriptFile
from app.dumping import dump_dir
from app.engines import unpack
from app.engines.advhd import build as advhd_build
from app.engines.advhd.extract import extract_scripts as extract_advhd
from app.engines.base import ImportFailed
from app.engines.catsystem2.adapter import CatSystem2Adapter
from app.engines.catsystem2.kif import OUR_KEY_SEED
from app.engines.hibiki.adapter import HibikiAdapter
from app.engines.nscripter2 import install as nscripter2_install
from app.engines.nscripter2.adapter import NScripter2Adapter
from app.engines.yuris.adapter import YurisAdapter
from app.engines.yuris.extract import extract_scripts as extract_yuris
from app.projects import create_project
from tests import fake_msg_tool, tool_fallback
from tests.engines.advhd.helpers import advhd_game, build_ws2, message
from tests.engines.catsystem2 import helpers as cs2
from tests.engines.hibiki.test_adapter import DIALOGUE, write_game as hibiki_game
from tests.engines.nscripter2 import helpers as ns2
from tests.helpers.ybn import build_ysc, story
from tests.helpers.ypf import build_ypf

BAD_YPF = b"YPF\0" + struct.pack("<3I", 479, 1, 64) + bytes(16) + b"\xff" * 64  # a good header, a broken directory
YBN = {"ysbin/ysc.ybn": build_ysc(), "ysbin/yst00001.ybn": story([{"message": "こんにちは"}])}
WS2 = build_ws2(message("「おはよう」"))


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = tool_fallback.World(tmp_path, monkeypatch)
    monkeypatch.setattr(unpack, "stoppable", lambda cancelled: world.run)  # the imports that have no job
    real = cxdec_extract._run_tool

    def run_tool(ctx, job_id, command, **kw):
        fake = fake_msg_tool.script_for(command, tool_fallback.FAKE_GARBRO)
        return real(ctx, job_id, [sys.executable, str(fake), *command[1:]], **kw)

    monkeypatch.setattr(cxdec_extract, "_run_tool", run_tool)
    return world


def events(result, kind):
    return [event["message"] for event in result.events if event["kind"] == kind]


# --- Yu-ris ------------------------------------------------------------------------------


def yuris_game(tmp_path, **archives):
    game = tmp_path / "game"
    (game / "pac").mkdir(parents=True)
    (game / "game.exe").write_bytes(b"MZ")
    for name, content in archives.items():
        path = game / "pac" / f"{name}.ypf"
        build_ypf(path, content) if isinstance(content, dict) else path.write_bytes(content)
    return game


def test_yuris_takes_the_scripts_a_tool_opened(tmp_path, world):
    game = yuris_game(tmp_path, data=BAD_YPF)
    world.garbro({})
    world.msg_tool({"data.ypf": {"entries": YBN}})
    got = extract_yuris(game, frozenset(), world.said.append, world.tools())
    assert got.scripts == {"ysbin/yst00001.ybn": YBN["ysbin/yst00001.ybn"]}
    assert got.command_list == ("ysbin/ysc.ybn", YBN["ysbin/ysc.ybn"])
    assert [p.name for p in got.archives] == ["data.ypf"] and got.by_tool == ["data.ypf"]


def test_yuris_asks_no_tool_while_its_own_reader_works(tmp_path, world):
    got = extract_yuris(yuris_game(tmp_path, data=YBN), frozenset(), world.said.append, world.tools())
    assert world.commands == [] and got.by_tool == []


def test_yuris_asks_a_tool_when_only_the_contents_are_damaged(tmp_path, world):
    game = yuris_game(tmp_path, data=YBN)
    path = game / "pac" / "data.ypf"
    path.write_bytes(path.read_bytes()[:-40] + bytes(40))
    world.garbro({"data.ypf": {"entries": YBN}})
    got = extract_yuris(game, frozenset(), world.said.append, world.tools())
    assert got.scripts == {"ysbin/yst00001.ybn": YBN["ysbin/yst00001.ybn"]} and got.by_tool == ["data.ypf"]


def test_yuris_names_every_archive_nothing_could_open(tmp_path, world):
    world.garbro({})
    world.msg_tool({})
    game = yuris_game(tmp_path, data=YBN, update1=BAD_YPF, update2=BAD_YPF)
    with pytest.raises(ImportFailed) as failed:
        extract_yuris(game, frozenset(), world.said.append, world.tools())
    assert "2 archives could not be read" in failed.value.reason
    assert "update1.ypf (cannot read archive" in failed.value.reason and "update2.ypf" in failed.value.reason
    assert "GARbro could not open it; msg-tool could not open it" in failed.value.reason


def test_yuris_names_damaged_contents_beside_an_archive_it_cannot_list(tmp_path, world):
    game = yuris_game(tmp_path, data=YBN, update1=BAD_YPF)
    path = game / "pac" / "data.ypf"
    path.write_bytes(path.read_bytes()[:-40] + bytes(40))
    with pytest.raises(ImportFailed) as failed:
        extract_yuris(game, frozenset(), world.said.append, world.tools())
    assert "data.ypf (cannot read its contents" in failed.value.reason and "update1.ypf (" in failed.value.reason


def test_yuris_still_refuses_a_story_in_txt_files_a_tool_found(tmp_path, world):
    world.garbro({"sc.ypf": {"entries": {**YBN, "scenario\\01.txt": "text"}}})
    with pytest.raises(ImportFailed, match="the story is in 1 .txt files"):
        extract_yuris(yuris_game(tmp_path, sc=BAD_YPF), frozenset(), world.said.append, world.tools())


def queued(module, name, settings, game, monkeypatch):
    ctx = create_project(settings, title=name, game_path=game, extracted_dir=None, game_exe=next(game.glob("*.exe")).name)
    with monkeypatch.context() as m:
        m.setattr("threading.Thread", lambda **kw: SimpleNamespace(start=lambda: None))
        return ctx, getattr(module, f"start_{name}_extract")(ctx, settings)


def outcome(ctx, job_id):
    with ctx.Session() as db:
        said = [(e.kind, e.message) for e in db.query(JobEvent).filter(JobEvent.job_id == job_id).order_by(JobEvent.id)]
        return db.get_one(Job, job_id).status, said, db.query(ScriptFile).count()


def run(module, name, settings, game, monkeypatch):
    ctx, job_id = queued(module, name, settings, game, monkeypatch)
    getattr(module, f"run_{name}_extract")(ctx, settings, job_id)
    return ctx, *outcome(ctx, job_id)


def test_the_yuris_job_imports_and_warns_that_build_will_refuse(tmp_path, world, monkeypatch):
    world.garbro({})
    world.msg_tool({"data.ypf": {"entries": YBN}})
    ctx, status, said, files = run(yuris_extract, "yuris", world.settings, yuris_game(tmp_path, data=BAD_YPF), monkeypatch)
    assert (status, files) == ("done", 1)
    assert any(kind == "guard" and "Build will refuse" in text and "data.ypf" in text for kind, text in said)
    assert not (ctx.dir / yuris_extract.WORK).exists()


def test_a_yuris_game_whose_header_our_reader_rejects_reaches_the_tools(tmp_path, world, monkeypatch):
    game = yuris_game(tmp_path, data=b"YPF\0" + bytes(28))
    world.garbro({})
    world.msg_tool({"data.ypf": {"entries": YBN}})
    ctx, status, said, files = run(yuris_extract, "yuris", world.settings, game, monkeypatch)
    assert (status, files) == ("done", 1)


def test_one_yuris_archive_only_a_tool_can_open_makes_build_refuse(tmp_path, world, monkeypatch):
    game = yuris_game(tmp_path, data=YBN, update1=BAD_YPF)
    world.garbro({})
    world.msg_tool({"update1.ypf": {"entries": {"ysbin/yst00002.ybn": YBN["ysbin/yst00001.ybn"]}}})
    ctx, status, said, files = run(yuris_extract, "yuris", world.settings, game, monkeypatch)
    assert (status, files) == ("done", 2)
    [warning] = [text for kind, text in said if kind == "guard"]
    assert warning == "Build will refuse: it has to read update1.ypf itself, and only another tool could open it"
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "yst00001.ybn").write_bytes(YBN["ysbin/yst00001.ybn"])  # one from the readable archive
    with pytest.raises(RuntimeError, match="update1.ypf") as refused:
        YurisAdapter(world.settings).build_patch(scripts, tmp_path / "out", ctx.dir)
    assert "re-import" not in str(refused.value)  # that would end in the same refusal


def test_the_yuris_job_names_the_archive_and_leaves_dump_alone(tmp_path, world, monkeypatch):
    ctx, status, said, files = run(yuris_extract, "yuris", world.settings, yuris_game(tmp_path, data=BAD_YPF), monkeypatch)
    assert (status, files) == ("done_with_errors", 0) and not dump_dir(ctx).exists()
    [failed] = [text for kind, text in said if kind == "failed"]
    assert failed.startswith("data.ypf: ") and "GARbro is missing" in failed


# --- AdvHD -------------------------------------------------------------------------------


def advhd(tmp_path):
    """`Rio.arc` is fine and `Rio1.arc` is cut short."""
    game = advhd_game(tmp_path, {"Rio.arc": {"a.ws2": WS2}, "Rio1.arc": {"b.ws2": WS2}})
    path = game / "Rio1.arc"
    path.write_bytes(path.read_bytes()[:-5])
    return game


def test_advhd_takes_the_scripts_a_tool_opened(tmp_path, world):
    game = advhd(tmp_path)
    world.garbro({"Rio1.arc": {"entries": {"b.ws2": WS2, "a.png": b"x"}}})
    got = extract_advhd(game, world.said.append, unpack=world.tools())
    assert got.scripts == {"Rio/a.ws2": WS2, "Rio1/b.ws2": WS2}
    assert [p.name for p in got.archives] == ["Rio.arc", "Rio1.arc"] and got.by_tool == ["Rio1.arc"]
    assert got.originals["Rio1"] == (game / "Rio1.arc").read_bytes()


def test_advhd_skips_a_picture_archive_only_a_tool_can_open(tmp_path, world):
    world.garbro({"Rio1.arc": {"entries": {"a.png": b"x"}}})
    got = extract_advhd(advhd(tmp_path), world.said.append, unpack=world.tools())
    assert list(got.scripts) == ["Rio/a.ws2"] and got.by_tool == []


def test_advhd_does_not_drop_a_known_story_archive_a_tool_finds_empty(tmp_path, world):
    world.garbro({"Rio1.arc": {"entries": {"a.png": b"x"}}})
    with pytest.raises(ImportFailed) as failed:
        extract_advhd(advhd(tmp_path), world.said.append, known=frozenset({"Rio1.arc"}), unpack=world.tools())
    assert failed.value.relative_path == "Rio1.arc" and "no script" in failed.value.reason


def test_the_advhd_job_starts_with_a_broken_archive_and_names_it(tmp_path, world, monkeypatch):
    ctx, status, said, files = run(advhd_extract, "advhd", world.settings, advhd(tmp_path), monkeypatch)
    assert (status, files) == ("done_with_errors", 0) and not dump_dir(ctx).exists()
    [failed] = [text for kind, text in said if kind == "failed"]
    assert failed.startswith("Rio1.arc: ") and "runs past the end" in failed


def test_the_advhd_job_imports_and_build_says_what_it_cannot_read(tmp_path, world, monkeypatch):
    world.garbro({"Rio1.arc": {"entries": {"b.ws2": WS2}}})
    ctx, status, said, files = run(advhd_extract, "advhd", world.settings, advhd(tmp_path), monkeypatch)
    assert (status, files) == ("done", 2)
    assert any(kind == "guard" and "Build will refuse" in text and "Rio1.arc" in text for kind, text in said)
    scripts = tmp_path / "scripts"
    (scripts / "Rio1").mkdir(parents=True)
    (scripts / "Rio1" / "b.ws2").write_bytes(WS2)
    with pytest.raises(RuntimeError, match="Rio1.arc"):
        advhd_build.build_archives(scripts, ctx.dir)


# --- NScripter2 --------------------------------------------------------------------------

STORY = {"system.lua": ns2.SYSTEM, "root.lua": ns2.ROOT, "00.txt": ns2.UI, "01.txt": ns2.script("こんにちは")}


def nscripter2(tmp_path, world, extra=()):
    game = ns2.write_game(tmp_path / "game", loose={"00.ns2": b"\xa1\xd6\x81#", **dict(extra)})
    work = tmp_path / "project"
    work.mkdir()
    return game, work, lambda: NScripter2Adapter(world.settings).import_scripts(game, None, work, {}, frozenset(), None)


def test_nscripter2_takes_the_scripts_a_tool_opened_and_installs(tmp_path, world):
    game, work, run_import = nscripter2(tmp_path, world)
    world.garbro({"00.ns2": {"entries": {"SYSTEM.LUA" if n == "system.lua" else n: d for n, d in STORY.items()}}})
    result = run_import()
    assert [m.source_raw for f in result.files for m in f.messages] == ["こんにちは"]
    assert not (work / "unpack").exists()
    record = work / "source.new" / "nscripter2-import.json"
    patch = tmp_path / "build" / "scripts"
    patch.mkdir(parents=True)
    (patch / "system.lua").write_bytes(ns2.SYSTEM)
    (patch.parent / record.name).write_bytes(record.read_bytes())
    nscripter2_install.install(patch, game, {})  # the archive is not needed: the patch is loose files
    assert (game / "system.lua").read_bytes() == ns2.SYSTEM


def test_nscripter2_names_every_archive_nothing_could_open(tmp_path, world):
    world.garbro({})
    world.msg_tool({})
    _, _, run_import = nscripter2(tmp_path, world, {"01.ns2": b"\xa1\xd6\x81#"}.items())
    with pytest.raises(ImportFailed) as failed:
        run_import()
    assert "00.ns2 (" in failed.value.reason and "01.ns2 (" in failed.value.reason


# --- CatSystem2 --------------------------------------------------------------------------

CST = cs2.make_cst([(0x20, "あ"), (0x02, "")])


def catsystem2(tmp_path, world, change):
    game = cs2.write_game(tmp_path / "game", {"a.cst": CST}, {"update01.int": {"b.cst": CST}})
    change(game)
    work = tmp_path / "project"
    work.mkdir()
    return game, work, lambda: CatSystem2Adapter(world.settings).import_scripts(game, None, work, {}, frozenset(), None)


def cut(path):
    path.write_bytes(path.read_bytes()[:-3])


def test_catsystem2_takes_an_update_a_tool_opened_and_can_build(tmp_path, world):
    world.garbro({"update01.int": {"entries": {"b.cst": CST, "x.png": b"x"}}})
    _, work, run_import = catsystem2(tmp_path, world, lambda game: cut(game / "update01.int"))
    result = run_import()
    assert [f.relative_path for f in result.files] == ["a.cst", "b.cst"]
    assert not any("Build will refuse" in text for text in events(result, "guard"))


def test_catsystem2_without_the_key_imports_and_build_says_why_it_refuses(tmp_path, world):
    world.garbro({"scene.int": {"entries": {"a.cst": CST}}, "update01.int": {"entries": {"b.cst": CST}}})
    _, work, run_import = catsystem2(tmp_path, world, lambda game: (game / "game.exe").write_bytes(b"MZ"))
    result = run_import()
    assert [f.relative_path for f in result.files] == ["a.cst", "b.cst"]
    assert any("Build will refuse" in text and "scene.int" in text for text in events(result, "guard"))
    (work / "source.new").rename(work / "source")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "a.cst").write_bytes(CST)
    with pytest.raises(RuntimeError, match="archive key"):
        CatSystem2Adapter(world.settings).build_patch(scripts, tmp_path / "out", work)


def test_catsystem2_does_not_go_on_without_its_scene_archive(tmp_path, world):
    world.garbro({"scene.int": {"entries": {"a.png": b"x"}}})
    _, _, run_import = catsystem2(tmp_path, world, lambda game: cut(game / "scene.int"))
    with pytest.raises(ImportFailed) as failed:
        run_import()
    assert failed.value.relative_path == "scene.int" and "no script" in failed.value.reason


def test_catsystem2_names_every_archive_nothing_could_open(tmp_path, world):
    world.garbro({})
    world.msg_tool({})
    _, _, run_import = catsystem2(tmp_path, world, lambda game: (cut(game / "scene.int"), cut(game / "update01.int")))
    with pytest.raises(ImportFailed) as failed:
        run_import()
    assert "scene.int (" in failed.value.reason and "update01.int (" in failed.value.reason


def test_catsystem2_never_reads_a_damaged_patch_of_ours_with_a_tool(tmp_path, world):
    def ours(game):
        cs2.write_archive(game / "update02.int", {"a.cst": CST}, key_seed=OUR_KEY_SEED)
        cut(game / "update02.int")

    world.garbro({"update02.int": {"entries": {"a.cst": cs2.make_cst([(0x20, "English"), (0x02, "")])}}})
    _, _, run_import = catsystem2(tmp_path, world, ours)
    assert [m.source_raw for m in run_import().files[0].messages] == ["あ"]
    assert world.commands == []


# --- Hibiki ------------------------------------------------------------------------------


def hibiki(tmp_path, world):
    """`arc/add0.dat` claims more entries than it has room for."""
    game = hibiki_game(tmp_path / "game")
    (game / "arc" / "add0.dat").write_bytes(b"\x00\x00")
    work = tmp_path / "project"
    work.mkdir()
    return lambda: HibikiAdapter(world.settings).import_scripts(game, None, work, {}, frozenset(), None)


def test_hibiki_takes_the_scripts_a_tool_opened(tmp_path, world):
    world.garbro({"add0.dat": {"entries": {"add0_only.ks": DIALOGUE.encode("cp932"), "a.png": b"x"}}})
    result = hibiki(tmp_path, world)()
    assert "add0_only.ks" in [f.relative_path for f in result.files] and result.unreadable == []


def test_hibiki_reports_an_archive_nothing_could_open_and_reads_the_rest(tmp_path, world):
    result = hibiki(tmp_path, world)()
    assert "base_only.ks" in [f.relative_path for f in result.files]
    assert result.unreadable == ["add0.dat"]
    assert any("add0.dat" in text and "GARbro is missing" in text for text in events(result, "guard"))


@pytest.mark.parametrize("name", ["yuris", "advhd"])
def test_a_stop_while_a_tool_runs_ends_the_job_as_stopped(tmp_path, world, monkeypatch, name):
    module = {"yuris": yuris_extract, "advhd": advhd_extract}[name]
    game = yuris_game(tmp_path, data=BAD_YPF) if name == "yuris" else advhd(tmp_path)

    def stopped(*args, **kw):
        raise Stopped

    monkeypatch.setattr(cxdec_extract, "_run_tool", stopped)
    world.garbro({})
    ctx, status, said, files = run(module, name, world.settings, game, monkeypatch)
    assert (status, files) == ("cancelled", 0) and not dump_dir(ctx).exists() and not (ctx.dir / module.WORK).exists()


@pytest.mark.parametrize("name", ["yuris", "advhd"])
def test_files_a_tool_may_still_hold_are_not_removed(tmp_path, world, monkeypatch, name):
    module = {"yuris": yuris_extract, "advhd": advhd_extract}[name]
    game = yuris_game(tmp_path, data=BAD_YPF) if name == "yuris" else advhd(tmp_path)

    def stuck(*args, **kw):
        raise ToolStillRunning("GARbro could not be stopped")

    monkeypatch.setattr(cxdec_extract, "_run_tool", stuck)
    world.garbro({})
    ctx, job_id = queued(module, name, world.settings, game, monkeypatch)
    with pytest.raises(ToolStillRunning):
        getattr(module, f"run_{name}_extract")(ctx, world.settings, job_id)
    assert outcome(ctx, job_id)[0] == "failed" and any((ctx.dir / module.WORK / "tools").iterdir())
