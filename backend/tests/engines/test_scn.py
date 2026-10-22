import json

import pytest

from app.core.config import load_settings
from app.engines.kirikiri.ks_parser import ParserConfig
from app.engines.kirikiri.scn import VNTEXTPATCH, entry_hash, extract, from_kag, insert, to_kag, to_psb
from app.engines.kirikiri.tags import mask, unmask
from tests.fakes import fake_scn, fake_vntextpatch


def test_to_kag_ruby_and_breaks():
    assert to_kag("　少女は[とう]滔[とう]々と\r\n旋律") == '　少女は[ruby text="とう"]滔[ruby text="とう"]々と[r]旋律'


def test_to_kag_masks_codes_and_ruby():
    msg = "%f明朝;「#ff0000;はい%r」[とう]滔"
    m = mask(to_kag(msg), ParserConfig())
    assert len(m.tags) == 3 and m.view.count("[[T") == 3  # ruby and breaks are never placeholders
    assert "滔《とう》" in m.view


@pytest.mark.parametrize(
    "code",
    [
        r"\x", r"\n", "%f明朝;", "%bx", "%i1", "%s0", "%e1", "%12;", "%B", "%S", "#ff0000;", "%r", "%C", "%R", "%L",
        "%p;", "%p50;", "%d;", "%d20;", "%w;", "%w10;", "%D;", "%D500;", "%D$label;", "$eval(1);", "&img;",
    ],
)
def test_to_kag_turns_each_control_code_into_one_keep_tag(code):  # the list of VNTextPatch's ControlCodeRegex
    m = mask(to_kag(f"あ{code}い"), ParserConfig())
    assert m.view == "あ[[T0]]い" and len(m.tags) == 1


@pytest.mark.parametrize(
    "s",
    ["a\r\nb", "%p50;x%r", "$eval(1);y", "&img;z", "\\nq", '#ff0000;"q"]', "a[b", "a\nb", "a\rb", '%f"a]%b;x', "50%25"],
)
def test_from_kag_round_trip(s):
    assert from_kag(to_kag(s)) == s


def test_from_kag_drops_ruby_and_restores_breaks():
    assert from_kag('A[ruby text="とう"]B[r]C') == "AB\r\nC"


def test_to_psb_writes_a_break_as_the_psbs_own_backslash_n():
    assert to_psb("a\r\nb\r\nc") == "a\\nb\\nc"


@pytest.mark.parametrize("s", ["ab", "", "a\nb", "a\rb", "a\\nb"])  # a lone one, or an escape already there, stays
def test_to_psb_leaves_everything_but_cr_lf_alone(s):
    assert to_psb(s) == s


@pytest.mark.parametrize("s", ["*注", ";x", "@y", "\t字", "\t*z", "a[b", "「%f明朝;」"])
def test_scn_text_survives_the_mask_unmask_round_trip(s):  # a leading `*;@` or tab would parse as KAG syntax
    m = mask(to_kag(s), ParserConfig())
    assert from_kag(unmask(m.view, m)) == s


def test_entry_hash_covers_speaker():
    assert entry_hash("少女", "x") != entry_hash(None, "x")


def test_extract_passes_paths_as_single_arguments(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda settings, name, args: calls.append((name, args)))
    extract(load_settings(), tmp_path / "ゲーム フォルダ", tmp_path / "j")
    assert calls == [(VNTEXTPATCH, ["extractlocal", str(tmp_path / "ゲーム フォルダ"), str(tmp_path / "j")])]


def test_insert_passes_paths_as_single_arguments(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda settings, name, args: calls.append((name, args)))
    scn, js, out = tmp_path / "ゲーム フォルダ", tmp_path / "j", tmp_path / "o ut"
    insert(load_settings(), scn, js, out)
    assert calls == [(VNTEXTPATCH, ["insertlocal", str(scn), str(js), str(out)])]


def test_extract_and_insert_create_the_folders_vntextpatch_writes_to(tmp_path, monkeypatch):  # it fails without them
    monkeypatch.setattr("app.engines.kirikiri.scn.run_tool", lambda settings, name, args: None)
    extract(load_settings(), tmp_path / "s", tmp_path / "j")
    insert(load_settings(), tmp_path / "s", tmp_path / "j", tmp_path / "o")
    assert (tmp_path / "j").is_dir() and (tmp_path / "o").is_dir()


def test_fake_vntextpatch_extracts_and_inserts(tmp_path):
    entries = [{"message": "a"}, {"name": "少女", "message": "「え？」"}]
    scn, js, out = tmp_path / "scn", tmp_path / "json", tmp_path / "out"
    for folder in (scn, js, out):
        folder.mkdir()
    (scn / "a.ks.scn").write_bytes(fake_scn(entries))
    (scn / "empty.scn").write_bytes(fake_scn([]))
    settings = load_settings()

    fake_vntextpatch(settings, VNTEXTPATCH, ["extractlocal", str(scn), str(js)])
    assert [p.name for p in js.iterdir()] == ["a.ks.json"]  # a script without strings gets no JSON, like the real tool
    assert json.loads((js / "a.ks.json").read_text("utf-8")) == entries

    fake_vntextpatch(settings, VNTEXTPATCH, ["insertlocal", str(scn), str(js), str(out)])
    assert (out / "a.ks.scn").read_bytes() == fake_scn(entries)
    assert (out / "empty.scn").read_bytes() == fake_scn([])  # an input script with no JSON is copied unchanged
