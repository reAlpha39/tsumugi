"""Build: each translation written back into its own script and read back."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.engines.base import ExportMessage, StaleExport, promote_source
from app.engines.tyranoscript import build, english
from app.engines.tyranoscript.game_files import META_FILE
from tests.engines.tyranoscript.test_adapter import FILES, make_game, run

PAD = '[eval exp="0"]'
NO_RECORD = "the import record is missing; import the game again"
ScriptBytes = Mapping[str, str | bytes]


@dataclass(frozen=True)
class Project:
    source: Path
    hashes: dict[tuple[str, int], str]

    def messages(self, lines: Mapping[tuple[str, int], str]) -> dict[str, list[ExportMessage]]:
        out: dict[str, list[ExportMessage]] = {}
        for (script, ordinal), body in lines.items():
            source_hash = self.hashes.get((script, ordinal), "0")
            out.setdefault(script, []).append(ExportMessage(ordinal, source_hash, None, body))
        return out

    def patch(self, lines: Mapping[tuple[str, int], str], names: Mapping[str, str] = {}) -> dict[str, bytes]:
        return build.patch_files(self.source, self.messages(lines), names)


def import_game(tmp_path: Path, scripts: ScriptBytes) -> Project:
    """A made-up game of only these scripts, imported."""
    change = dict.fromkeys(FILES)
    for name, text in scripts.items():
        change[f"data/scenario/{name}"] = text.encode() if isinstance(text, str) else text
    result = run(make_game(tmp_path / "game", change), tmp_path / "work")
    promote_source(tmp_path / "work")
    hashes = {(f.relative_path, m.ordinal): m.source_hash for f in result.files for m in f.messages}
    return Project(tmp_path / "work" / "source", hashes)


def write(
    tmp_path: Path, scripts: ScriptBytes, lines: Mapping[tuple[str, int], str], names: Mapping[str, str] = {}
) -> dict[str, str]:
    patch = import_game(tmp_path, scripts).patch(lines, names)
    return {name: data.decode() for name, data in patch.items()}


@pytest.fixture
def project(tmp_path) -> Project:
    return import_game(tmp_path, {"a.ks": "あ[l]\nい[l]\n", "b.ks": "う[l]\n"})


@pytest.mark.parametrize(("before", "english", "after"), [
    ("あ[l]\n", ["Hi"], "Hi[l]\n"),
    ("#zi\n「あ」[r]\u3000い\n[l][cm]\n", ["Hi there"], f"#zi\nHi there{PAD}{PAD}\n[l][cm]\n"),
    ("\u3000あ\n; 注\n\u3000い[l]\n", ["Hi"], f"\u3000Hi{PAD}\n; 注\n\u3000[l]\n"),
    ("あ[l]\nい[l]\n", ["*thud*", "[[a]"], "_*thud*[l]\n［a］[l]\n"),
    ("_#あ[l]\n[font size=30]い[l]\n", ["#1", "@2"], "_#1[l]\n[font size=30]@2[l]\n"),
    ('あ[emb exp="f.a[0]"]い[wait time=1]う[l]\n', ['A [wait time=1]B[emb exp="f.a[0]"]'],
     f'A [wait time=1]B[emb exp="f.a[0]"]{PAD}[l]\n'),
    ('@emb exp="f.n"\nです[l]\n', ['*It* is [emb exp="f.n"]'], '_*It* is [emb exp="f.n"]\n[l]\n'),
    ('[ruby text="か"]漢字[l]\n漢[ruby text="じ"]字[l]\n', ["Kanji", "Kanji"], f"Kanji{PAD}[l]\nKanji{PAD}{PAD}[l]\n"),
    ('[emb exp="f.n"]は[l]\n', ['Hey, [emb exp="f.n"]!'], 'Hey, [emb exp="f.n"]![l]\n'),
    ("[link target=*a]はい[r]そう[endlink]\n[link target=*b]いや[endlink][s]\n", ["[[Yes]", "No"],
     f"[link target=*a]［Yes］{PAD}{PAD}[endlink]\n[link target=*b]No[endlink][s]\n"),
    ("[glink text=はい x=1][glink x=1 text='いや'][glink text=\"多分\"]\n@glink text=\"また\" x=1\n",
     ["a b", "don't", "=", "&"],
     "[glink text=\"a&Tab;b\" x=1][glink x=1 text=\"don't\"][glink text=\"=\"]\n@glink text=\"＆\" x=1\n"),
    ("あ[l]\nい[l]\n", [" ", "B"], "あ[l]\nB[l]\n"),
], ids=["one", "rows", "comment", "signs", "guarded", "tags", "value", "ruby", "value first", "link", "glink",
        "blank"])
def test_lines_are_written_where_they_were(tmp_path, before, english, after):
    lines = {("a.ks", n): text for n, text in enumerate(english)}
    assert write(tmp_path, {"a.ks": before}, lines) == {"a.ks": after}


@pytest.mark.parametrize("sign", ";#*@_/")
def test_a_sign_at_the_start_of_a_line_is_protected(tmp_path, sign):
    assert write(tmp_path, {"a.ks": "あ[l]\n"}, {("a.ks", 0): sign}) == {"a.ks": f"_{sign}[l]\n"}


# A blank outside the message would join the new text, or be trimmed away at a line's start; a fill tag keeps it apart.
@pytest.mark.parametrize(("before", "english", "after"), [
    ('[cm]\u3000[emb exp="f.n"]は[l]\n', 'Hey, [emb exp="f.n"]', f'[cm]\u3000{PAD}Hey, [emb exp="f.n"][l]\n'),
    ('[cm]\u3000[ruby text="か"]漢[l]\n', "Kan", f"[cm]\u3000{PAD}Kan[l]\n"),
    ('は[emb exp="f.n"]\u3000[l]\n', '[emb exp="f.n"] yes', f'[emb exp="f.n"] yes{PAD}\u3000[l]\n'),
    ('あ\nい[emb exp="f.n"]\u3000[l]\n', 'A [emb exp="f.n"]', f'A [emb exp="f.n"]\n{PAD}\u3000[l]\n'),
    ('[cm]\u3000[emb exp="f.n"]は[l]\n', '[emb exp="f.n"] yes', '[cm]\u3000[emb exp="f.n"] yes[l]\n'),
], ids=["before a value", "before ruby", "after a value", "first on its line", "not needed"])
def test_a_blank_beside_a_message_stays_apart(tmp_path, before, english, after):
    assert write(tmp_path, {"a.ks": before}, {("a.ks", 0): english}) == {"a.ks": after}


def test_a_macro_of_another_script_ends_a_message(tmp_path):
    scripts = {"a.ks": "あ[click]い[l]\n", "m.ks": "[macro name=click]\n[l][cm]\n[endmacro]\n"}
    assert write(tmp_path, scripts, {("a.ks", 1): "B"}) == {"a.ks": "あ[click]B[l]\n"}


@pytest.mark.parametrize(("mark", "encoding"), [(b"", "utf-8"), (b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le")],
                         ids=["utf-8", "utf-8 with a mark", "utf-16"])
def test_only_the_changed_text_differs(tmp_path, mark, encoding):
    before = mark + "#zi\r\nあ[l]\r\n  い[l]\r\n".encode(encoding)
    project = import_game(tmp_path, {"a.ks": before})
    after = mark + "#zi\r\nあ[l]\r\n  Hi[l]\r\n".encode(encoding)
    assert project.patch({("a.ks", 1): "Hi"}) == {"a.ks": after}


@pytest.mark.parametrize("lines", [{}, {("a.ks", 0): " ", ("b.ks", 0): ""}], ids=["none", "blank"])
def test_nothing_to_write_is_no_patch(project, lines):
    assert project.patch(lines) == {}


def test_a_script_with_no_changed_line_is_left_out(project):
    assert list(project.patch({("a.ks", 0): "A", ("b.ks", 0): " "})) == ["a.ks"]


@pytest.mark.parametrize(("script", "ordinal"), [("a.ks", 0), ("a.ks", 2), ("z.ks", 1)],
                         ids=["hash", "ordinal", "script"])
def test_a_line_that_is_not_the_imported_one_is_stale(project, script, ordinal):
    other = project.hashes["a.ks", 1]
    with pytest.raises(StaleExport) as stale:  # even with nothing to write
        build.patch_files(project.source, {script: [ExportMessage(ordinal, other, None, " ")]}, {})
    assert stale.value.relative_path == script


@pytest.mark.parametrize("saved", [None, b"not json", b"{}"], ids=["missing", "not json", "no scripts"])
def test_without_the_record_nothing_is_written(project, saved):
    record = project.source / META_FILE
    if saved is None:
        record.unlink()
    else:
        record.write_bytes(saved)
    with pytest.raises(RuntimeError) as refused:
        project.patch({("a.ks", 0): "A"})
    assert str(refused.value) == NO_RECORD


def test_a_script_that_reads_back_differently_is_refused(project, monkeypatch):
    monkeypatch.setattr(english, "message", lambda stored: (("text", "a[b"),))
    with pytest.raises(RuntimeError) as refused:
        project.patch({("a.ks", 0): "A"})
    assert str(refused.value) == "a.ks: the written script does not read back"


def test_a_translation_with_a_broken_tag_names_its_line(project):
    with pytest.raises(ValueError) as refused:
        project.patch({("a.ks", 1): "oh [no"})
    assert str(refused.value) == "a.ks line 2: the translation has a broken tag"


NB, ZW = "\u00a0", "\u200b"
DECLARED = ("[chara_new name=\"zi\" jname=\"ジク\"]\n@chara_new name='boss' jname='大 将' x=1\n"
            "[chara_new name=t jname=\"  \"]\n")


def test_names_change_in_every_script(tmp_path):
    scripts = {"a.ks": "#zi\nあ[l]\n#ジク:happy\nい[l]\n# 大将\nう[l]\n#村人\nえ[l]\n#\nお[l]\n",
               "names.ks": DECLARED, "z.ks": "#ジク\n……[l]\n"}
    names = {"ジク": "Young Knight", "大 将": 'Big "B"', "村人": "Villager"}
    assert write(tmp_path, scripts, {("a.ks", 0): "A"}, names) == {
        "a.ks": "#zi\nA[l]\n#zi:happy\nい[l]\n# boss\nう[l]\n#村人\nえ[l]\n#\nお[l]\n",
        "names.ks": (f"[chara_new name=\"zi\" jname=\"Young{NB}Knight\"]\n@chara_new name='boss' jname=\"Big{NB}”B”\" "
                     "x=1\n[chara_new name=t jname=\"  \"]\n"),
        "z.ks": "#zi\n……[l]\n",
    }


def test_a_name_without_english_stays_and_names_alone_are_no_patch(tmp_path):
    scripts = {"a.ks": "#ジク\nあ[l]\n", "names.ks": DECLARED}
    assert write(tmp_path / "1", scripts, {("a.ks", 0): "A"}) == {"a.ks": "#ジク\nA[l]\n"}
    assert write(tmp_path / "2", scripts, {("a.ks", 0): " "}, {"ジク": "Jikrid"}) == {}


def test_an_english_name_never_takes_the_place_of_another_id(tmp_path):
    a = '[chara_new name="Orc" jname="オーク"]\n[chara_new name="orc2" jname="オーク"]\n#Orc\nあ[l]\n'
    assert write(tmp_path, {"a.ks": a}, {("a.ks", 0): "A"}, {"オーク": "Orc"}) == {
        "a.ks": f'[chara_new name="Orc" jname="Orc"]\n[chara_new name="orc2" jname="Orc{ZW}"]\n#Orc\nA[l]\n'}


@pytest.mark.parametrize("scripts", [
    {"a.ks": '[chara_new name="zi" jname="ジク"]\nあ[l]\n', "b.ks": '[chara_new name="zi" jname="謎"]\nい[l]\n',
     "c.ks": "#ジク\nう[l]\n#謎\nえ[l]\n"},
    {"a.ks": ('[chara_new name="zi" jname="ジク"]\n[chara_new name="zi" jname="謎"]\n'
              "あ[l]\n#ジク\nい[l]\n#謎\nう[l]\n")},
], ids=["two scripts", "one script"])
def test_every_shown_name_an_id_had_becomes_the_id(tmp_path, scripts):
    out = write(tmp_path, scripts, {("a.ks", 0): "A"}, {"ジク": "Zi", "謎": "Riddle"})

    text = "".join(out.values())
    assert text.count("#zi\n") == 2
    assert 'jname="Zi"' in text and 'jname="Riddle"' in text


@pytest.mark.parametrize("names", [{"ボス": "Boss"}, {"ボス": "Boss", "Boss": "Boss"}],
                         ids=["no English", "the same"])
def test_an_english_name_never_takes_the_place_of_a_name_that_stays(tmp_path, names):
    scripts = {"a.ks": '[chara_new name="z1" jname="ボス"]\n[chara_new name="z2" jname="Boss"]\n#ボス\nあ[l]\n'}

    out = write(tmp_path, scripts, {("a.ks", 0): "A"}, names)

    assert out == {"a.ks": f'[chara_new name="z1" jname="Boss{ZW}"]\n[chara_new name="z2" jname="Boss"]\n#z1\nA[l]\n'}


def test_a_shown_name_of_two_ids_goes_to_the_scripts_own(tmp_path):
    scripts = {"a.ks": '[chara_new name="z1" jname="ジク"]\n#ジク\nあ[l]\n',
               "b.ks": '[chara_new name="z2" jname="ジク"]\n#ジク\nい[l]\n', "c.ks": "#ジク\nう[l]\n"}
    written = write(tmp_path, scripts, {("a.ks", 0): "A"}, {"ジク": "J"})
    assert [text.split("#")[1].split("\n")[0] for _, text in sorted(written.items())] == ["z1", "z2", "z1"]


def test_a_declaration_inside_a_message(tmp_path):
    a = {"a.ks": 'あ[chara_new name=zi jname="ジク"]い[l]\n'}
    english = {("a.ks", 0): 'A [chara_new name=zi jname="ジク"]B'}
    assert write(tmp_path, a, english, {"ジク": "J"}) == {"a.ks": 'A [chara_new name=zi jname="J"]B[l]\n'}
