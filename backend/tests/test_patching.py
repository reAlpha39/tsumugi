"""The engine registry: which adapter class an engine name picks, and what Kirikiri answers about its scripts."""

import inspect

import pytest

from app.core.config import load_settings
from app.db.models import Line, Project, ScriptFile
from app.engines import ADAPTERS, BY_ENGINE
from app.engines.base import InstallResult
from app.engines.kirikiri.adapter import KirikiriAdapter
from app.patching import _adapter, adapter_for, collect_exports, install
from app.projects import create_project


def test_adapter_for_picks_the_class_by_engine_name():
    assert adapter_for("kirikiri") is KirikiriAdapter


@pytest.mark.parametrize("engine", ["nope", "", None])
def test_an_unknown_or_missing_engine_falls_back_to_kirikiri(engine):
    assert adapter_for(engine) is KirikiriAdapter


def test_every_adapter_is_reachable_by_its_own_engine_name():  # a new engine that forgot to register is caught here
    assert {cls.engine_name() for cls in ADAPTERS} == set(BY_ENGINE)


def test_no_two_adapters_share_an_engine_name():  # the map would keep only the last of them, silently
    assert len({cls.engine_name() for cls in ADAPTERS}) == len(ADAPTERS)


def test_engine_name_is_a_classmethod_on_every_adapter():  # the registry calls it on the class, at import
    for cls in ADAPTERS:
        assert isinstance(inspect.getattr_static(cls, "engine_name"), classmethod), cls.__name__


def test_an_unknown_engine_name_is_logged(caplog):  # a hand-edited row must not silently build for Kirikiri
    with caplog.at_level("WARNING"):
        assert adapter_for("nope") is KirikiriAdapter
    assert "nope" in caplog.text and "Kirikiri" in caplog.text
    caplog.clear()
    with caplog.at_level("WARNING"):  # a missing engine is the ordinary case, not a surprise
        assert adapter_for(None) is KirikiriAdapter
    assert caplog.text == ""


@pytest.mark.parametrize("engine", ["nope", None])
def test_adapter_falls_back_to_kirikiri(engine):
    assert isinstance(_adapter(load_settings(), engine), KirikiriAdapter)


@pytest.mark.parametrize(("rel", "expected"), [
    ("scenario/a.ks.scn", True),
    ("scenario/A.KS.SCN", True),
    ("scenario/first.ks", False),
    ("scenario/a.ybn", False),
])
def test_kirikiri_sidecar_is_exactly_is_scn(rel, expected):
    assert KirikiriAdapter(load_settings()).is_sidecar(rel) is expected


def test_a_binary_sidecar_script_does_not_crash_the_export(db, project_ctx):
    """A .ybn entry is binary, so the region path would raise NotText; a sidecar must skip it."""

    class StubAdapter(KirikiriAdapter):  # stands in for the Yu-ris adapter until Task 5 lands
        @classmethod
        def engine_name(cls) -> str:
            return "yuris"

        def is_sidecar(self, rel: str) -> bool:
            return rel.endswith(".ybn")

    script = ScriptFile(relative_path="scenario/opening.ybn", source_sha256="x")
    db.add(script)
    db.flush()
    db.add(Line(file_id=script.id, ordinal=0, line_type="dialogue", source_raw="こんにちは", source_hash="h0",
                translation="Hello.", status="accepted"))
    db.flush()
    source = project_ctx.dir / "source/scenario/opening.ybn"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"YSTB\x00\x00\x00\x00\x01\x02")  # not KAG text: decode_script raises NotText

    messages = collect_exports(db, db.get_one(Project, project_ctx.slug), StubAdapter(load_settings()))
    assert [(m.ordinal, m.body) for m in messages["scenario/opening.ybn"]] == [(0, "Hello.")]


def test_kirikiri_patch_filename():
    assert KirikiriAdapter(load_settings()).patch_filename() == "patch.xp3"


def test_install_looks_for_the_engines_own_artefact_name(tmp_path, monkeypatch):
    """A build that holds patch.ypf installs instead of raising "build the patch first"."""
    calls = []

    class StubAdapter(KirikiriAdapter):  # stands in for the Yu-ris adapter until Task 5 lands
        @classmethod
        def engine_name(cls) -> str:
            return "yuris"

        def patch_filename(self) -> str:
            return "patch.ypf"

        def install_patch(self, patch, game_path, needs_dll, installed_name, installed_sha):
            calls.append(patch.name)
            return InstallResult(name=patch.name, sha256="0", dll_installed=False)

    monkeypatch.setitem(BY_ENGINE, "yuris", StubAdapter)
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="T", game_path=game, extracted_dir=None, game_exe=None, engine="yuris")
    (ctx.dir / "build").mkdir()
    (ctx.dir / "build" / "patch.ypf").write_bytes(b"YPF\x00")

    assert install(ctx, load_settings()).name == "patch.ypf"
    assert calls == ["patch.ypf"]


def test_install_still_refuses_a_missing_artefact(tmp_path):
    game = tmp_path / "g"
    game.mkdir()
    ctx = create_project(load_settings(), title="T", game_path=game, extracted_dir=None, game_exe=None)
    with pytest.raises(ValueError, match="build the patch first"):
        install(ctx, load_settings())
