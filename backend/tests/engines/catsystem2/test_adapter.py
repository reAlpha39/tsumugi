import json

import pytest

from app.core.config import load_settings
from app.engines import detect
from app.engines.base import ImportFailed
from app.engines.catsystem2.adapter import META_FILE, CatSystem2Adapter
from app.engines.catsystem2.kif import OUR_KEY_SEED, toc_seed
from app.engines.import_log import ImportCancelled
from tests.engines.catsystem2.helpers import PASSPHRASE, make_cst, write_archive, write_game

T, S, C, W = 0x20, 0x21, 0x30, 0x02
NOT_BUILT = "Build does not support CatSystem2 games yet."
SCENE = make_cst([
    (S, "りんか"), (T, "「なにが！？」"), (W, ""), (T, "雪だ。"), (W, ""), (C, "fselect"), (C, "0 a 行く"),
])


def line(text: str) -> bytes:
    return make_cst([(T, text), (W, "")])


LINE = line("あ")


@pytest.fixture
def settings():
    return load_settings()


def run_import(settings, game, workdir, *, exclude=frozenset(), **hooks):
    return CatSystem2Adapter(settings).import_scripts(game, None, workdir, {}, exclude, None, **hooks)


def sources(result) -> list[str]:
    return [m.source_raw for f in result.files for m in f.messages]


def record(workdir) -> dict:
    return json.loads((workdir / "source.new" / META_FILE).read_text("utf-8"))


def messages_of(result, kind: str) -> list[str]:
    return [event["message"] for event in result.events if event["kind"] == kind]


def test_a_folder_with_a_kif_scene_archive_is_catsystem2(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": LINE})
    (game / "scene.int").rename(game / "SCENE.INT")
    assert isinstance(detect(settings, game), CatSystem2Adapter)
    (game / "game.exe").unlink()
    assert detect(settings, game).engine_name() == "catsystem2"   # a missing key is the import's to report
    (game / "SCENE.INT").write_bytes(b"other")
    assert detect(settings, game) is None


def test_identify_never_raises_on_a_missing_folder(tmp_path, settings):
    assert CatSystem2Adapter(settings).identify(tmp_path / "nowhere") is False


def test_lines_choices_and_the_record(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": SCENE, "empty.cst": make_cst([(C, "wait 1")])})
    result = run_import(settings, game, tmp_path / "w")
    assert [f.relative_path for f in result.files] == ["a.cst"]
    assert [(m.ordinal, m.line_type, m.speaker_raw, m.source_raw) for m in result.files[0].messages] == [
        (0, "dialogue", "りんか", "「なにが！？」"), (1, "narration", None, "雪だ。"), (2, "choice", None, "行く")]
    assert (tmp_path / "w/source.new/a.cst").read_bytes() == SCENE
    assert not (tmp_path / "w/source.new/empty.cst").exists()
    assert record(tmp_path / "w") == {
        "seed": toc_seed(PASSPHRASE), "exe": "game.exe",
        "archives": [{"name": "scene.int", "size": (game / "scene.int").stat().st_size}]}
    assert "found game executable game.exe" in messages_of(result, "info")


def test_a_later_update_replaces_a_script_of_the_same_name(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": line("古い")},
                      {"UPDATE01.INT": {"A.cst": line("中")}, "update10.int": {"a.cst": line("新しい")}})
    result = run_import(settings, game, tmp_path / "w")
    assert sources(result) == ["新しい"]
    assert [f.relative_path for f in result.files] == ["a.cst"]
    assert [a["name"] for a in record(tmp_path / "w")["archives"]] == ["scene.int", "UPDATE01.INT", "update10.int"]


@pytest.mark.parametrize("recorded", [True, False])
def test_our_own_archives_are_never_read_as_the_source(tmp_path, settings, recorded):
    game = write_game(tmp_path / "g", {"a.cst": line("日本語")})
    write_archive(game / "update05.int", {"a.cst": line("English")}, key_seed=1 if recorded else OUR_KEY_SEED)
    exclude = frozenset({"Update05.INT"}) if recorded else frozenset()
    result = run_import(settings, game, tmp_path / "w", exclude=exclude)
    assert sources(result) == ["日本語"]
    assert [a["name"] for a in record(tmp_path / "w")["archives"]] == ["scene.int"]
    assert any("update05.int" in message for message in messages_of(result, "info"))


def test_one_damaged_script_does_not_stop_the_rest(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": line("あ"), "b.cst": b"CatScene broken", "c.cst": line("[word]")})
    result = run_import(settings, game, tmp_path / "w")
    assert [f.relative_path for f in result.files] == ["a.cst"]
    assert result.unreadable == ["b.cst", "c.cst"]
    [guard] = messages_of(result, "guard")
    assert "b.cst: not a CatSystem2 script" in guard and "c.cst: unknown markup" in guard


def test_an_update_that_is_not_an_archive_fails_naming_it(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": LINE})
    (game / "update01.int").write_bytes(b"not an archive")
    with pytest.raises(ImportFailed, match="update01.int") as failed:
        run_import(settings, game, tmp_path / "w")
    assert failed.value.events[-1]["kind"] == "failed"


def test_no_key_fails_with_the_reason(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": LINE})
    (game / "game.exe").unlink()
    with pytest.raises(ImportFailed, match="no exe in the game folder holds this game's archive key"):
        run_import(settings, game, tmp_path / "w")


def test_a_game_with_no_line_at_all_fails_and_keeps_the_reasons(tmp_path, settings):
    game = write_game(tmp_path / "g", {"b.cst": b"CatScene broken"})
    with pytest.raises(ImportFailed) as failed:
        run_import(settings, game, tmp_path / "w")
    assert failed.value.reason == "no script with any text found"
    assert [e["kind"] for e in failed.value.events][-2:] == ["guard", "failed"]
    assert not (tmp_path / "w/source.new").exists()


@pytest.mark.parametrize("name", ["../evil.cst", "/evil.cst"])
def test_an_entry_name_cannot_leave_the_stage(tmp_path, settings, name):
    game = write_game(tmp_path / "g", {name: LINE})
    with pytest.raises(ImportFailed, match="unsafe entry name"):
        run_import(settings, game, tmp_path / "w")
    assert not (tmp_path / "w/evil.cst").exists() and not (tmp_path / "w/source.new").exists()


def test_names_shown_instead_of_a_speaker_are_listed_once(tmp_path, settings):
    scene = make_cst([(S, "りんか＠巫女"), (T, "あ"), (W, ""), (S, "りんか＠？？？"), (T, "い"), (W, "")])
    result = run_import(settings, write_game(tmp_path / "g", {"a.cst": scene}), tmp_path / "w")
    [shown] = [m for m in messages_of(result, "info") if m.startswith("Names shown")]
    assert shown == ("Names shown instead of a speaker's own: 巫女. "
                     "Add them to the glossary to translate them in the name box.")
    assert [m.speaker_raw for m in result.files[0].messages] == ["りんか", "りんか"]


def test_a_stop_part_way_leaves_no_stage(tmp_path, settings):
    game = write_game(tmp_path / "g", {f"{i:02}.cst": LINE for i in range(60)})
    seen: list[dict] = []
    stage = tmp_path / "w/source.new"

    def stop_once_staged() -> bool:
        return stage.is_dir() and any(stage.iterdir())

    with pytest.raises(ImportCancelled):
        run_import(settings, game, tmp_path / "w", cancelled=stop_once_staged, on_event=seen.append)
    assert not stage.exists()
    assert [e["message"] for e in seen][-1] == "parsed 50/60 scripts"  # stopped at the next check, nothing imported


def test_progress_is_logged_every_50_scripts(tmp_path, settings):
    game = write_game(tmp_path / "g", {f"{i:02}.cst": LINE for i in range(60)})
    assert "parsed 50/60 scripts" in messages_of(run_import(settings, game, tmp_path / "w"), "info")


def test_importing_twice_gives_the_same_ordinals_and_hashes(tmp_path, settings):
    game = write_game(tmp_path / "g", {"a.cst": SCENE})
    first, second = (run_import(settings, game, tmp_path / name) for name in ("w1", "w2"))
    assert first.files == second.files


def test_export_build_and_install_are_refused(tmp_path, settings):
    adapter = CatSystem2Adapter(settings)
    with pytest.raises(RuntimeError, match=NOT_BUILT):
        adapter.export_scripts(tmp_path, {}, {}, tmp_path / "out")
    with pytest.raises(RuntimeError, match=NOT_BUILT):
        adapter.build_patch(tmp_path, tmp_path, tmp_path)
    with pytest.raises(RuntimeError, match=NOT_BUILT):
        adapter.install_patch(tmp_path / "patch.int", tmp_path, False, None, None)


def test_uninstall_with_nothing_recorded_does_nothing(tmp_path, settings):
    adapter = CatSystem2Adapter(settings)
    adapter.uninstall_patch(tmp_path, None, None, False)
    with pytest.raises(RuntimeError, match=NOT_BUILT):
        adapter.uninstall_patch(tmp_path, "patch.int", "0" * 64, False)
