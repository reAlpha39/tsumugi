from dataclasses import dataclass
from pathlib import Path

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.catsystem2 import adapter as catsystem2
from app.engines.catsystem2.adapter import META_FILE, CatSystem2Adapter
from app.engines.catsystem2.cst import read_strings
from app.engines.catsystem2.kif import OUR_KEY_SEED, build_archive, open_archive, toc_seed
from tests.engines.catsystem2.helpers import PASSPHRASE, make_cst, write_game

T, S, W = 0x20, 0x21, 0x02
SEED = toc_seed(PASSPHRASE)
SCRIPTS = {
    "b.cst": make_cst([(T, "雨だ。"), (W, "")]),
    "a.cst": make_cst([(S, "りんか"), (T, "雪だ。"), (W, "")]),
}


@dataclass(frozen=True)
class Project:
    adapter: CatSystem2Adapter
    dir: Path
    hashes: dict[str, str]

    @property
    def build(self) -> Path:
        return self.dir / "build"

    @property
    def scripts(self) -> Path:
        return self.build / "scripts"

    @property
    def patch(self) -> Path:
        return self.build / "patch.int"

    def export(self, *rels: str) -> list[Path]:
        lines = {"a.cst": ("Rinka", "Hi there"), "b.cst": (None, "Rain.")}
        messages = {rel: [ExportMessage(0, self.hashes[rel], *lines[rel])] for rel in rels}
        return self.adapter.export_scripts(self.dir, {}, messages, self.scripts, names={})

    def pack(self) -> Path:
        return self.adapter.build_patch(self.scripts, self.build, self.dir)

    def read(self, name: str) -> bytes:
        archive = open_archive(self.patch, SEED)
        return archive.read(next(e for e in archive.entries if e.name == name))


@pytest.fixture
def project(tmp_path) -> Project:
    adapter = CatSystem2Adapter(load_settings())
    game = write_game(tmp_path / "g", SCRIPTS)
    workdir = tmp_path / "w"
    result = adapter.import_scripts(game, None, workdir, {}, frozenset(), None)
    promote_source(workdir)
    return Project(adapter, workdir, {f.relative_path: f.messages[0].source_hash for f in result.files})


@pytest.fixture
def built(project) -> Project:
    project.export("a.cst")
    project.pack()
    return project


def test_the_archive_holds_only_the_translated_script(built):
    archive = open_archive(built.patch, SEED)
    assert archive.key_seed == OUR_KEY_SEED
    assert [e.name for e in archive.entries] == ["a.cst"]


def test_only_the_translated_strings_differ_from_the_game(built):
    before, after = read_strings(SCRIPTS["a.cst"]), read_strings(built.read("a.cst"))
    assert {i: b.text for i, (a, b) in enumerate(zip(before, after)) if a != b} == {0: "Rinka", 1: "[Hi] [there]"}


def test_scripts_are_packed_in_name_order(project):
    project.export("b.cst", "a.cst")
    project.pack()
    assert [e.name for e in open_archive(project.patch, SEED).entries] == ["a.cst", "b.cst"]


def test_a_second_build_drops_a_script_with_no_translation_left(built):
    assert built.export("b.cst") == [built.scripts / "b.cst"]
    built.pack()
    assert [e.name for e in open_archive(built.patch, SEED).entries] == ["b.cst"]


def test_a_build_with_nothing_translated_says_so(project):
    assert project.adapter.export_scripts(project.dir, {}, {}, project.scripts, names={}) == []
    with pytest.raises(ValueError, match="^nothing to export$"):
        project.pack()


def test_the_build_keeps_the_import_record_it_was_made_from(built):
    assert (built.build / META_FILE).read_bytes() == (built.dir / "source" / META_FILE).read_bytes()


def test_a_project_with_no_import_record_is_told_to_import_again(project):
    (project.dir / "source" / META_FILE).unlink()
    project.export("a.cst")
    with pytest.raises(RuntimeError, match="import the game again"):
        project.pack()


def test_a_missing_staged_script_is_a_stale_export(project):
    (project.dir / "source/a.cst").unlink()
    with pytest.raises(StaleExport, match="a.cst"):
        project.export("a.cst")


def test_a_written_script_that_does_not_read_back_is_refused(project, monkeypatch):
    monkeypatch.setattr(catsystem2, "write_strings", lambda data, changes: data)
    with pytest.raises(RuntimeError, match="^a.cst: the written script does not read back$"):
        project.export("a.cst")


def test_an_archive_that_does_not_read_back_leaves_no_patch(project, monkeypatch):
    def damaged(files, seed):
        return build_archive([(name, data + b"x") for name, data in files], seed)

    project.export("a.cst")
    monkeypatch.setattr(catsystem2, "build_archive", damaged)
    with pytest.raises(RuntimeError, match="^patch.int does not read back$"):
        project.pack()
    assert not project.patch.exists()
