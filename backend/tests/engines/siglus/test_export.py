"""The Siglus export: each scene's `.dat.csv` gets its translated rows filled, and nothing else changes.

The CSV is the game's own string table, so the export writes only a row's `replacement` and hands every other field
back exactly as it was read: `siglus-ssu -m --apply` refuses a whole `.dat` when a row's `original` no longer matches
it, and a `.ss` or `.dat.csv` that no longer agrees with the import is a `StaleExport`, never a wrong file. A macro
message owns one kind 3 row holding `【name】text`, so its replacement is the whole row; a native message owns a kind 2
speaker row and the kind 1 row its text sits in. No wrapping: `[r]` is Kirikiri markup and `NLI` is this engine's
line break, which a macro row gets and a native row gets as a real newline the CSV writer escapes.
"""

import csv
import io
import json
import logging

import pytest

from app.core.config import load_settings
from app.engines.base import ExportMessage, StaleExport
from app.engines.siglus.adapter import SiglusAdapter
from app.engines.siglus.textmap import CsvRow, read_rows
from app.engines.yuris.adapter import _hash

SANA = 'KOE(000100020,001)@T("【サナ】「さむっ…」")R'
SANA_ROWS = [(0, 3, "_00ef_ny"), (1, 3, "【サナ】「さむっ…」")]
ANEMOI = "KOE(000400009,005)【六花】「おはようございます、兄さん」R"
# A kind 2 row's replacement already holds its own name, as the tool writes it; the export leaves it alone.
ANEMOI_ROWS = [(4, 2, "六花", "六花"), (5, 1, "「おはようございます、兄さん」")]


def adapter():
    return SiglusAdapter(load_settings())


def rows_text(rows) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["index", "kind", "original", "replacement"])
    for row in rows:
        # An untouched row's `replacement` holds its own text, which is what `-m` writes; an empty one is a change.
        writer.writerow(row if len(row) == 4 else (*row, row[2]))
    return out.getvalue()


def staged(tmp_path, spec):
    """`workdir/source/<stem>.ss` (cp932) and `<stem>.dat.csv` (UTF-8 with BOM) for every stem.

    A spec value is `(ss, rows)`; `rows` is a list of `(index, kind, original[, replacement])` written verbatim, or
    None for no text map at all.
    """
    source = tmp_path / "w" / "source"
    source.mkdir(parents=True, exist_ok=True)
    for stem, (ss, rows) in spec.items():
        scene = source / f"{stem}.ss"
        scene.parent.mkdir(parents=True, exist_ok=True)
        scene.write_bytes(ss.encode("cp932"))
        if rows is not None:
            (source / f"{stem}.dat.csv").write_bytes(rows_text(rows).encode("utf-8-sig"))
    return tmp_path / "w"


def message(ordinal, speaker, text, body, english=None):
    """An exported line: the parsed message's speaker and text hash to the import's `source_hash`."""
    return ExportMessage(ordinal, _hash(speaker, text), english, body)


def export(workdir, messages, out, config=None):
    return adapter().export_scripts(workdir, {"siglus_const_profile": 2} if config is None else config, messages, out)


def rows_of(path):
    return read_rows(path.read_text("utf-8-sig"))


def raw_fields(text, index):
    """The row's fields as the file spells them, escapes and all."""
    for fields in csv.reader(io.StringIO(text, newline="")):
        if fields and fields[0] == str(index):
            return fields
    raise AssertionError(f"no row {index}")


def test_macro_row_gets_the_speaker_and_body(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    out = tmp_path / "out"
    written = export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", '"So cold..."', "Sana")]}, out)
    assert written == [out / "a.dat.csv"]
    assert (out / "a.dat.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    rows = rows_of(out / "a.dat.csv")
    assert rows[1].replacement == '【Sana】"So cold..."'
    assert rows[1].original == "【サナ】「さむっ…」"
    assert rows[0] == CsvRow(0, 3, "_00ef_ny", "_00ef_ny")  # an asset row is never touched
    assert json.loads((out / "siglus-export.json").read_text("utf-8")) == {"const_profile": 2, "warnings": [], "font": None, "font_scene": None}
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")]}, out,
           {"siglus_const_profile": 0})
    assert json.loads((out / "siglus-export.json").read_text("utf-8")) == {"const_profile": 0, "warnings": [], "font": None, "font_scene": None}  # 0 is a profile


def test_macro_without_an_english_name_keeps_the_japanese_one(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, out)
    assert rows_of(out / "a.dat.csv")[1].replacement == "【サナ】So cold..."


def test_macro_narration_has_no_prefix(tmp_path):
    workdir = staged(tmp_path, {"a": ('@T("地の文")R', [(0, 3, "地の文")])})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, None, "地の文", "Somewhere in town")]}, out)
    assert rows_of(out / "a.dat.csv")[0].replacement == "Somewhere in town"


def test_a_newline_becomes_nli_in_a_macro_row(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "a\nb")]}, out)
    replacement = rows_of(out / "a.dat.csv")[1].replacement
    assert replacement == "【サナ】aNLIb"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "a\r\nb")]}, out)
    assert rows_of(out / "a.dat.csv")[1].replacement == "【サナ】aNLIb"


def test_a_macro_row_keeps_its_z_marker(tmp_path):
    """The game's own row keeps `#Z` in 470 of Sana-chan's 471 `#Z` bodies; the replacement keeps it wherever the
    row's `original` has it, so the `@T` macro gets the marker it was written with."""
    ss = '@T("#Z【サナ】「さむっ…」")R'
    workdir = staged(tmp_path, {"a": (ss, [(0, 3, "#Z【サナ】「さむっ…」")]), "b": (ss, [(0, 3, "【サナ】「さむっ…」")])})
    out = tmp_path / "out"
    line = [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")]
    export(workdir, {"a.ss": line, "b.ss": line}, out)
    assert rows_of(out / "a.dat.csv")[0].replacement == "#Z【Sana】So cold..."
    assert rows_of(out / "b.dat.csv")[0].replacement == "【Sana】So cold..."  # the one row that dropped it


def test_native_rows(tmp_path):
    workdir = staged(tmp_path, {"a": (ANEMOI, ANEMOI_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "六花", "「おはようございます、兄さん」", "Good morning,\nbrother", "Rikka")]},
           out)
    text = (out / "a.dat.csv").read_text("utf-8-sig")
    rows = read_rows(text)
    assert (rows[0].original, rows[0].replacement) == ("六花", "Rikka")  # the bare name, no brackets
    assert rows[1].replacement == "Good morning,\nbrother"
    assert "Good morning,\\nbrother" in text  # the writer escaped the newline: one field, two characters


def test_a_native_line_without_an_english_name_leaves_the_name_row_alone(tmp_path):
    workdir = staged(tmp_path, {"a": (ANEMOI, ANEMOI_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "六花", "「おはようございます、兄さん」", "Good morning")]}, out)
    rows = rows_of(out / "a.dat.csv")
    assert rows[0].replacement == rows[0].original == "六花"
    assert rows[1].replacement == "Good morning"


def test_a_speaker_on_a_narration_line_is_ignored(tmp_path):
    workdir = staged(tmp_path, {"b": ("駅前で震えるR", [(0, 1, "駅前で震える")])})
    out = tmp_path / "out"
    export(workdir, {"b.ss": [message(0, None, "駅前で震える", "Shivering in front of the station", "Rikka")]}, out)
    assert rows_of(out / "b.dat.csv") == [CsvRow(0, 1, "駅前で震える", "Shivering in front of the station")]


def test_merged_rows_first_translation_wins(tmp_path, caplog):
    ss = '@T("【麦】「ふぁぁ」")R\n@T("【麦】「ふぁぁ」")R\n'
    workdir = staged(tmp_path, {"a": (ss, [(0, 3, "【麦】「ふぁぁ」")])})
    out = tmp_path / "out"
    lines = [message(0, "麦", "「ふぁぁ」", "A"), message(1, "麦", "「ふぁぁ」", "B")]
    with caplog.at_level(logging.WARNING):
        export(workdir, {"a.ss": lines}, out)
    assert rows_of(out / "a.dat.csv")[0].replacement == "【麦】A"
    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "a.ss:0" in warnings[0] and "a.ss:1" in warnings[0]


def test_equal_translations_of_a_merged_row_log_nothing(tmp_path, caplog):
    ss = '@T("【麦】「ふぁぁ」")R\n@T("【麦】「ふぁぁ」")R\n'
    workdir = staged(tmp_path, {"a": (ss, [(0, 3, "【麦】「ふぁぁ」")])})
    with caplog.at_level(logging.WARNING):
        export(workdir, {"a.ss": [message(0, "麦", "「ふぁぁ」", "A"), message(1, "麦", "「ふぁぁ」", "A")]},
               tmp_path / "out")
    assert [record for record in caplog.records if record.levelno == logging.WARNING] == []


def test_untouched_rows_and_scenes(tmp_path):
    rows = [(0, 3, "_00ef_ny"), (1, 3, "abc\\x41"), (2, 3, "【サナ】「さむっ…」")]
    workdir = staged(tmp_path, {"a": (SANA, rows), "b": (SANA, rows)})
    out = tmp_path / "out"
    written = export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")], "b.ss": []}, out)
    assert written == [out / "a.dat.csv"]  # a scene with nothing translated writes no CSV
    text = (out / "a.dat.csv").read_text("utf-8-sig")
    # An unknown escape survives verbatim, and an untouched row's every field comes back as it was read.
    assert raw_fields(text, 1) == raw_fields(rows_text(rows), 1) == ["1", "3", "abc\\x41", "abc\\x41"]


def test_a_ruby_split_line_blanks_the_rows_it_does_not_use(tmp_path, caplog):
    ruby = "【愛乃】「総羽愛乃（ふさばあいの）です」R"
    rows = [(0, 2, "愛乃"), (1, 1, "「"), (2, 3, "ふさばあいの"), (3, 1, "総羽愛乃"), (4, 1, "です」")]
    workdir = staged(tmp_path, {"a": (ruby, rows)})
    out = tmp_path / "out"
    line = message(0, "愛乃", "「総羽愛乃（ふさばあいの）です」", "Aino Fusabai's line.", "Aino")
    with caplog.at_level(logging.WARNING):
        export(workdir, {"a.ss": [line]}, out)
    written = rows_of(out / "a.dat.csv")
    assert [(row.index, row.replacement) for row in written] == [
        (0, "Aino"), (1, "Aino Fusabai's line."), (2, ""), (3, ""), (4, "")]
    assert [row.original for row in written] == ["愛乃", "「", "ふさばあいの", "総羽愛乃", "です」"]
    assert json.loads((out / "siglus-export.json").read_text("utf-8")) == {
        "const_profile": 2, "warnings": ["a.ss:0 spans 4 rows; 3 were blanked"], "font": None, "font_scene": None}
    assert [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING] == [
        "a.ss:0 spans 4 rows; 3 were blanked"]


def test_a_ruby_split_line_with_no_english_name_keeps_the_name_row(tmp_path):
    ruby = "【愛乃】「総羽愛乃（ふさばあいの）です」R"
    rows = [(0, 2, "愛乃"), (1, 1, "「"), (2, 3, "ふさばあいの"), (3, 1, "総羽愛乃"), (4, 1, "です」")]
    workdir = staged(tmp_path, {"a": (ruby, rows)})
    out = tmp_path / "out"
    line = message(0, "愛乃", "「総羽愛乃（ふさばあいの）です」", "Aino Fusabai's line.")
    export(workdir, {"a.ss": [line]}, out)
    # The kind 2 row is not part of the run, so it keeps its own text: only the run's own rows are blanked.
    assert [(row.index, row.replacement) for row in rows_of(out / "a.dat.csv")] == [
        (0, "愛乃"), (1, "Aino Fusabai's line."), (2, ""), (3, ""), (4, "")]


def test_a_single_row_line_writes_no_warning(tmp_path):
    workdir = staged(tmp_path, {"a": (ANEMOI, ANEMOI_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "六花", "「おはようございます、兄さん」", "Good morning")]}, out)
    assert json.loads((out / "siglus-export.json").read_text("utf-8")) == {"const_profile": 2, "warnings": [], "font": None, "font_scene": None}


def test_a_csv_listed_out_of_index_order_writes_the_message_row_only(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, [(1, 3, "【サナ】「さむっ…」"), (0, 3, "_00ef_ny")])})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")]}, out)
    assert [(row.index, row.replacement) for row in rows_of(out / "a.dat.csv")] == [
        (1, "【Sana】So cold..."), (0, "_00ef_ny")]  # the asset row keeps its own text, not the translation


def test_stale_hash_raises(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with pytest.raises(StaleExport) as raised:
        export(workdir, {"a.ss": [ExportMessage(0, "0" * 40, "Sana", "So cold...")]}, tmp_path / "out")
    assert raised.value.relative_path == "a.ss"


def test_ordinal_out_of_range_raises(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with pytest.raises(StaleExport) as raised:
        export(workdir, {"a.ss": [message(5, "サナ", "「さむっ…」", "So cold...")]}, tmp_path / "out")
    assert raised.value.relative_path == "a.ss"


def test_missing_csv_raises_stale(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, None)})
    with pytest.raises(StaleExport):
        export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, tmp_path / "out")


def test_a_csv_that_no_longer_matches_raises_stale(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, [(0, 3, "_00ef_ny")])})  # the message's row is gone
    with pytest.raises(StaleExport):
        export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, tmp_path / "out")


@pytest.mark.parametrize("config", [{}, {"siglus_const_profile": None}, {"siglus_const_profile": True}])
def test_no_profile_raises_runtime_error(tmp_path, config):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with pytest.raises(RuntimeError, match="Extract with bundled tools"):
        adapter().export_scripts(workdir, config, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]},
                                 tmp_path / "out")


def test_nothing_translated_is_a_value_error(tmp_path):
    with pytest.raises(ValueError, match="nothing to export"):
        export(tmp_path / "w", {}, tmp_path / "out")
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with pytest.raises(ValueError, match="nothing to export"):
        export(workdir, {"a.ss": []}, tmp_path / "out")


def test_duplicate_basenames_raise(tmp_path):
    workdir = staged(tmp_path, {"x/a": (SANA, SANA_ROWS), "y/a": (SANA, SANA_ROWS)})
    with pytest.raises(RuntimeError, match="x/a.ss and y/a.ss"):
        export(workdir, {"x/a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")],
                         "y/a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, tmp_path / "out")


def test_out_dir_is_recreated(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    out = tmp_path / "out"
    out.mkdir()
    (out / "stale.dat.csv").write_bytes(b"old")
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")]}, out)
    assert not (out / "stale.dat.csv").exists()
    assert sorted(p.name for p in out.iterdir()) == ["a.dat.csv", "siglus-export.json"]


NLI_WARNING = 'a.ss:0 holds "nli", which this game\'s text routine reads as a line break'


def with_routine(workdir, text=None):
    from tests.engines.siglus.test_routine_fix import ROUTINE

    (workdir / "source" / "_00_fkds.ss").write_bytes((ROUTINE if text is None else text).encode("cp932"))


def nli_warnings(out):
    return [w for w in json.loads((out / "siglus-export.json").read_text("utf-8"))["warnings"] if '"nli"' in w]


def test_english_nli_in_a_macro_line_is_warned_when_the_routine_is_present(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with_routine(workdir)
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "In the moonlight")]}, tmp_path / "out")
    assert nli_warnings(tmp_path / "out") == [NLI_WARNING]


def test_no_routine_no_nli_warning(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "In the moonlight")]}, tmp_path / "out")
    assert nli_warnings(tmp_path / "out") == []


def test_an_unknown_routine_gets_no_nli_warning(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with_routine(workdir, "something else entirely")
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "In the moonlight")]}, tmp_path / "out")
    assert nli_warnings(tmp_path / "out") == []


def test_a_macro_line_without_nli_gets_no_warning(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with_routine(workdir)
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "Night falls")]}, tmp_path / "out")
    assert nli_warnings(tmp_path / "out") == []


def test_a_native_line_gets_no_nli_warning(tmp_path):
    workdir = staged(tmp_path, {"a": (ANEMOI, ANEMOI_ROWS)})
    with_routine(workdir)
    export(workdir, {"a.ss": [message(0, "六花", "「おはようございます、兄さん」", "In the moonlight")]}, tmp_path / "out")
    assert nli_warnings(tmp_path / "out") == []


def test_the_chosen_font_is_recorded(tmp_path):
    workdir, out = staged(tmp_path, {"a": (SANA, SANA_ROWS)}), tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")]}, out,
           {"siglus_const_profile": 2, "siglus_font": "ＭＳ ゴシック"})
    assert json.loads((out / "siglus-export.json").read_text("utf-8"))["font"] == "ＭＳ ゴシック"


# --- font A: the scene that picks the game's own font gets its text-map row renamed ---

OLD_A, OLD_B, NEW_A = "Noto Sans CJK JP DemiLight", "FOT-キアロ Std B", "ＭＳ ゴシック"
FONT_CALLS = f'$$set_config_prefont_name(0, "{OLD_A}")\n$$set_config_prefont_name(1, "{OLD_B}")\n'
FONT_ROWS = [(0, 3, OLD_A), (1, 3, OLD_B)]
NO_CALL = "no $$set_config_prefont_name(0, …) found; the game's own font setting may still pick its old font"


def record_of(out):
    return json.loads((out / "siglus-export.json").read_text("utf-8"))


def test_a_font_renames_font_a(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS), "_config_text": (FONT_CALLS, FONT_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, out,
           {"siglus_const_profile": 2, "siglus_font": NEW_A})
    rows = rows_of(out / "_config_text.dat.csv")
    assert rows == [CsvRow(0, 3, OLD_A, NEW_A), CsvRow(1, 3, OLD_B, OLD_B)]
    record = record_of(out)
    assert record["font_scene"] == "_config_text.ss" and record["warnings"] == []


def test_a_font_alone_is_enough_to_export(tmp_path):
    workdir = staged(tmp_path, {"_config_text": (FONT_CALLS, FONT_ROWS)})
    out = tmp_path / "out"
    written = export(workdir, {}, out, {"siglus_const_profile": 2, "siglus_font": NEW_A})
    assert written == [out / "_config_text.dat.csv"]
    assert rows_of(written[0])[0].replacement == NEW_A


def test_font_a_merges_with_translated_rows(tmp_path):
    ss = FONT_CALLS + SANA
    rows = [*FONT_ROWS, (2, 3, "【サナ】「さむっ…」")]
    workdir = staged(tmp_path, {"_config_text": (ss, rows)})
    out = tmp_path / "out"
    export(workdir, {"_config_text.ss": [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")]}, out,
           {"siglus_const_profile": 2, "siglus_font": NEW_A})
    got = rows_of(out / "_config_text.dat.csv")
    assert [r.replacement for r in got] == [NEW_A, OLD_B, "【Sana】So cold..."]


def test_a_translated_value_for_the_font_row_wins(tmp_path):
    ss = FONT_CALLS + '@T("' + OLD_A + '")R'
    workdir = staged(tmp_path, {"_config_text": (ss, FONT_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"_config_text.ss": [message(0, None, OLD_A, "Mine")]}, out,
           {"siglus_const_profile": 2, "siglus_font": NEW_A})
    assert rows_of(out / "_config_text.dat.csv")[0].replacement == "Mine"


def test_only_the_calls_scene_changes(tmp_path):
    workdir = staged(tmp_path, {"_config_text": (FONT_CALLS, FONT_ROWS), "other": ("", [(0, 3, OLD_A)])})
    out = tmp_path / "out"
    written = export(workdir, {}, out, {"siglus_const_profile": 2, "siglus_font": NEW_A})
    assert written == [out / "_config_text.dat.csv"]
    assert not (out / "other.dat.csv").exists()


def test_no_font_renames_nothing(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS), "_config_text": (FONT_CALLS, FONT_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, out)
    assert not (out / "_config_text.dat.csv").exists()
    assert record_of(out)["font_scene"] is None


def test_a_font_without_the_call_warns(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, out,
           {"siglus_const_profile": 2, "siglus_font": NEW_A})
    record = record_of(out)
    assert record["warnings"] == [NO_CALL] and record["font_scene"] is None


def test_a_font_without_the_call_and_nothing_translated_exports_nothing(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS)})
    with pytest.raises(ValueError, match="nothing to export"):
        export(workdir, {}, tmp_path / "out", {"siglus_const_profile": 2, "siglus_font": NEW_A})


def test_an_empty_font_a_name_is_no_call(tmp_path):
    ss = '$$set_config_prefont_name(0, "")\n'
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS), "_config_text": (ss, [(0, 3, "")])})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, out,
           {"siglus_const_profile": 2, "siglus_font": NEW_A})
    assert not (out / "_config_text.dat.csv").exists()
    record = record_of(out)
    assert record["warnings"] == [NO_CALL] and record["font_scene"] is None


def test_a_font_equal_to_the_old_name_renames_nothing(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS), "_config_text": (FONT_CALLS, FONT_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, out,
           {"siglus_const_profile": 2, "siglus_font": OLD_A})
    assert not (out / "_config_text.dat.csv").exists()
    record = record_of(out)
    assert record["warnings"] == [NO_CALL] and record["font_scene"] is None


def test_a_call_with_no_matching_row_renames_nothing(tmp_path):
    workdir = staged(tmp_path, {"a": (SANA, SANA_ROWS), "_config_text": (FONT_CALLS, [(0, 3, "other"), (1, 3, OLD_B)])})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "サナ", "「さむっ…」", "So cold...")]}, out,
           {"siglus_const_profile": 2, "siglus_font": NEW_A})
    assert not (out / "_config_text.dat.csv").exists()
    record = record_of(out)
    assert record["warnings"] == [NO_CALL] and record["font_scene"] is None


def test_a_font_scene_without_its_text_map_is_stale(tmp_path):
    workdir = staged(tmp_path, {"_config_text": (FONT_CALLS, None)})
    with pytest.raises(StaleExport) as raised:
        export(workdir, {}, tmp_path / "out", {"siglus_const_profile": 2, "siglus_font": NEW_A})
    assert raised.value.relative_path == "_config_text.ss"


def test_a_differently_cased_key_does_not_visit_the_font_scene_twice(tmp_path):
    ss = FONT_CALLS + SANA
    rows = [*FONT_ROWS, (2, 3, "【サナ】「さむっ…」")]
    workdir = staged(tmp_path, {"_config_text": (ss, rows)})
    out = tmp_path / "out"
    written = export(workdir, {"_CONFIG_TEXT.ss": [message(0, "サナ", "「さむっ…」", "So cold...", "Sana")]}, out,
                     {"siglus_const_profile": 2, "siglus_font": NEW_A})
    assert written == [out / "_config_text.dat.csv"]
    assert [r.replacement for r in rows_of(written[0])] == [NEW_A, OLD_B, "【Sana】So cold..."]


NAMELESS_WARNING = ("a.ss: {n} line(s) name a speaker this scene's text map has no row for; "
                    "their name box stays as the game draws it")
# The spec's row 111 (`【有村さん】「妹にチャイナ服を…」`: no row names the speaker); row 110 is invented.
NAMELESS_SS = "【麦】「あ」R\n【有村さん】「妹にチャイナ服を…」R\n【有村さん】「ええ」R\n"
NAMELESS_ROWS = [(109, 2, "麦"), (110, 1, "「あ」"), (111, 1, "「妹にチャイナ服を…」"), (112, 1, "「ええ」")]


def nameless_lines():
    return [
        message(0, "麦", "「あ」", "Ah.", "Mugi"),
        message(1, "有村さん", "「妹にチャイナ服を…」", "A Chinese dress for my sister...", "Arimura"),
        message(2, "有村さん", "「ええ」", "Yes.", "Arimura"),
    ]


def test_a_line_whose_speaker_has_no_name_row_writes_its_text_row_and_no_speaker(tmp_path):
    workdir = staged(tmp_path, {"a": (NAMELESS_SS, NAMELESS_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": nameless_lines()}, out)
    rows = {row.index: row for row in rows_of(out / "a.dat.csv")}
    # The first text row is the line's own, not mistaken for a speaker row and dropped.
    assert rows[111].replacement == "A Chinese dress for my sister..."
    assert rows[112].replacement == "Yes."
    assert rows[109].replacement == "Mugi" and rows[110].replacement == "Ah."


def test_the_nameless_warning_is_written_once_per_scene_with_the_count(tmp_path):
    workdir = staged(tmp_path, {"a": (NAMELESS_SS, NAMELESS_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": nameless_lines()}, out)
    warnings = json.loads((out / "siglus-export.json").read_text("utf-8"))["warnings"]
    assert warnings == [NAMELESS_WARNING.format(n=2)]


def test_untranslated_nameless_lines_are_not_counted(tmp_path):
    workdir = staged(tmp_path, {"a": (NAMELESS_SS, NAMELESS_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": nameless_lines()[:2]}, out)
    warnings = json.loads((out / "siglus-export.json").read_text("utf-8"))["warnings"]
    assert warnings == [NAMELESS_WARNING.format(n=1)]


def test_a_scene_without_nameless_lines_has_no_such_warning(tmp_path):
    workdir = staged(tmp_path, {"a": (ANEMOI, ANEMOI_ROWS)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "六花", "「おはようございます、兄さん」", "Good morning", "Rikka")]}, out)
    assert json.loads((out / "siglus-export.json").read_text("utf-8"))["warnings"] == []


def test_a_choice_writes_its_english_into_its_kind_3_row(tmp_path):
    ss = "@選択肢 = selbtn(\r\nい,\r\nろ\r\n)@選択肢終了\r\n"
    rows = [(0, 3, "選択肢"), (1, 3, "い"), (2, 3, "ろ"), (3, 1, "い")]  # a kind 1 row with the same text stays alone
    workdir = staged(tmp_path, {"a": (ss, rows)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, None, "い", "Yes"), message(1, None, "ろ", "No")]}, out)
    written = {row.index: row.replacement for row in rows_of(out / "a.dat.csv")}
    assert (written[1], written[2], written[3]) == ("Yes", "No", "い")
    assert json.loads((out / "siglus-export.json").read_text("utf-8"))["warnings"] == []


def test_a_merged_native_row_keeps_the_first_translation(tmp_path):
    ss = "【麦】「はい……」R\n【愛】「はい……」R\n"
    rows = [(0, 2, "麦"), (1, 1, "「はい……」"), (2, 2, "愛")]
    workdir = staged(tmp_path, {"a": (ss, rows)})
    out = tmp_path / "out"
    lines = [message(0, "麦", "「はい……」", "Yes...", "Mugi"), message(1, "愛", "「はい……」", "Yeah...", "Ai")]
    export(workdir, {"a.ss": lines}, out)
    written = {row.index: row.replacement for row in rows_of(out / "a.dat.csv")}
    assert (written[0], written[1], written[2]) == ("Mugi", "Yes...", "Ai")  # the shared row: the first one ships
    warnings = json.loads((out / "siglus-export.json").read_text("utf-8"))["warnings"]
    assert len(warnings) == 1 and "row 1 of a.ss is shared" in warnings[0]


def test_a_line_break_run_writes_the_body_in_the_first_row_and_blanks_the_rest(tmp_path):
    rows = [(0, 2, "麦"), (1, 1, "「あ"), (2, 1, "い」")]
    workdir = staged(tmp_path, {"a": ("【麦】「あnlい」R", rows)})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, "麦", "「あ\nい」", "Ah\nuh", "Mugi")]}, out)
    assert [(r.index, r.replacement) for r in rows_of(out / "a.dat.csv")] == [(0, "Mugi"), (1, "Ah\nuh"), (2, "")]



# Task 8, R9: the export reads scenes by the vocabulary the import recorded (`source/siglus-tags.json`), not by one it
# recomputes over the scenes that were readable. Scene `a` writes `@大声` alone but cannot be read (a row nothing
# claims), so only the record still says `大声` is a tag name for scene `b`'s `@大声なんかいた！`.
UNREADABLE_A = ("【麦】@大声「あ」@声リセットR", [(0, 2, "麦"), (1, 1, "「あ」"), (2, 1, "どこにもない")])
FUSED_B = ("@大声なんかいた！@声リセットR", [(0, 1, "なんかいた！")])
FUSED_MESSAGE = {"b.ss": [message(0, None, "なんかいた！", "Someone was here!", None)]}


def import_then_stage(tmp_path):
    """Runs the real import over `a` (unreadable) and `b`, and promotes its stage to `workdir/source`."""
    from .test_import import import_folder, scenes

    folder = scenes(tmp_path, {stem: (ss, [(*row, "") for row in rows]) for stem, (ss, rows) in
                               {"a": UNREADABLE_A, "b": FUSED_B}.items()})
    result = import_folder(folder, tmp_path)
    assert result.unreadable == ["a.ss"]
    (tmp_path / "w/source.new").rename(tmp_path / "w/source")
    return tmp_path / "w"


def test_the_export_reads_a_scene_by_the_vocabulary_the_import_recorded_even_when_its_writer_was_unreadable(tmp_path):
    workdir = import_then_stage(tmp_path)
    record = json.loads((workdir / "source/siglus-tags.json").read_text("utf-8"))
    assert record == {"tags": ["声リセット", "大声"], "commands": [], "names": {}}  # no `.inc` in this game
    assert not (workdir / "source/a.ss").exists()  # the only scene writing `大声` alone was never staged
    out = tmp_path / "out"
    export(workdir, FUSED_MESSAGE, out)
    assert rows_of(out / "b.dat.csv")[0].replacement == "Someone was here!"


def test_a_project_staged_before_the_record_existed_is_read_by_each_scenes_own_names(tmp_path):
    workdir = staged(tmp_path, {"b": FUSED_B})  # no siglus-tags.json: `大声` is unknown in `b`, which has no message
    with pytest.raises(StaleExport):
        export(workdir, FUSED_MESSAGE, tmp_path / "out")
    own = ("【麦】@大声「あ」@声リセットR\n@大声なんかいた！@声リセットR", [(0, 2, "麦"), (1, 1, "「あ」"), (2, 1, "なんかいた！")])
    workdir = staged(tmp_path / "own", {"c": own})  # a scene that writes the name alone itself reads as it always did
    export(workdir, {"c.ss": [message(1, None, "なんかいた！", "Someone was here!", None)]}, tmp_path / "out2")
    assert rows_of(tmp_path / "out2/c.dat.csv")[2].replacement == "Someone was here!"


MALFORMED_RECORDS = [
    "{not json", '{"a": 1}', "[1, 2]", '["大声", null]', "\"大声\"",
    '["大声"]',  # the record's first format, a bare list of tag names: only on this unmerged branch, so no migration
    '{"tags": ["大声"]}', '{"tags": ["大声"], "commands": "揺れ", "names": {}}',
    '{"tags": [1], "commands": [], "names": {}}', '{"tags": [], "commands": [null], "names": {}}',
    '{"tags": [], "commands": [], "names": ["a"]}', '{"tags": [], "commands": [], "names": {"a": 1}}',
]


@pytest.mark.parametrize("content", MALFORMED_RECORDS)
def test_a_tag_record_that_is_not_tags_commands_and_names_raises_naming_the_file(tmp_path, content):
    workdir = staged(tmp_path, {"b": FUSED_B})
    (workdir / "source/siglus-tags.json").write_text(content, "utf-8")
    with pytest.raises(RuntimeError, match="siglus-tags.json"):
        export(workdir, FUSED_MESSAGE, tmp_path / "out")


# Task 9, D5: the record also holds the `.inc` dictionary the import read the scenes by, and the export reads it back.
ARIMURA_SS = "KOE(609300150,051)【有村さん】「妹にチャイナ服を着せていたらしいわよ」R\n"
ARIMURA_ROWS = [(3, 2, "町民女性１"), (4, 1, "「妹にチャイナ服を着せていたらしいわよ」")]
ARIMURA_LINE = {"a.ss": [message(0, "町民女性１", "「妹にチャイナ服を着せていたらしいわよ」", "A Chinese dress for my sister...",
                                 "Townswoman 1")]}


def write_record(workdir, record):
    (workdir / "source/siglus-tags.json").write_text(json.dumps(record, ensure_ascii=False), "utf-8")


def test_the_export_reads_a_speaker_the_game_defines_as_its_value_and_writes_its_name_row(tmp_path):
    workdir = staged(tmp_path, {"a": (ARIMURA_SS, ARIMURA_ROWS)})
    write_record(workdir, {"tags": [], "commands": [], "names": {"有村さん": "町民女性１"}})
    out = tmp_path / "out"
    export(workdir, ARIMURA_LINE, out)
    assert [(r.index, r.replacement) for r in rows_of(out / "a.dat.csv")] == [
        (3, "Townswoman 1"), (4, "A Chinese dress for my sister...")]
    assert json.loads((out / "siglus-export.json").read_text("utf-8"))["warnings"] == []  # no nameless warning


def test_without_the_defined_name_in_the_record_the_speaker_is_the_alias_and_the_line_is_stale(tmp_path):
    workdir = staged(tmp_path, {"a": (ARIMURA_SS, ARIMURA_ROWS)})
    write_record(workdir, {"tags": [], "commands": [], "names": {}})
    with pytest.raises(StaleExport):  # the line was imported as speaker `町民女性１`; the scene now reads `有村さん`
        export(workdir, ARIMURA_LINE, tmp_path / "out")


def test_the_export_splits_a_command_by_the_recorded_commands(tmp_path):
    ss, rows = "@揺れ弱雑にR\n", [(0, 1, "雑に")]
    workdir = staged(tmp_path, {"a": (ss, rows)})
    write_record(workdir, {"tags": [], "commands": ["揺れ", "揺れ弱"], "names": {}})
    out = tmp_path / "out"
    export(workdir, {"a.ss": [message(0, None, "雑に", "Roughly", None)]}, out)
    assert rows_of(out / "a.dat.csv")[0].replacement == "Roughly"
