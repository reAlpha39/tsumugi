from app.db.models import Line, ScriptFile
from app.translation.rereview_check import bigrams, recall_block, scene_block


def _file(db, name: str, sources: list[str]) -> list[Line]:
    script = ScriptFile(relative_path=name, source_sha256="x")
    db.add(script)
    db.flush()
    lines = [
        Line(file_id=script.id, ordinal=i, line_type="narration", source_raw=src, source_hash=f"{name}{i}",
             translation=f"en {name} {i}")
        for i, src in enumerate(sources)
    ]
    db.add_all(lines)
    db.flush()
    return lines


def test_bigrams_keep_kanji_katakana_pairs_only():
    grams = bigrams("あの噛みついた時か")
    assert "噛み" in grams and "時か" in grams
    assert "つい" not in grams
    tagged = bigrams("[r]女の手《て》")
    assert "女の" in tagged
    assert not any("r" in g or "て" in g for g in tagged)


def test_scene_marks_target_and_hides_listed_english(db):
    lines = _file(db, "a.ks", [f"行{i}" for i in range(40)])
    block = scene_block(db, lines[20], frozenset({lines[18].id}))
    assert block.count("EN: ") == 30
    target = [e for e in block.split("\n") if e.startswith(">> ")]
    assert target == [">> 行20"]
    assert block.count("EN: (line under review)") == 1
    assert block.count("EN: (English not shown)") == 1
    assert "      EN: en a.ks 19" in block


def test_scene_at_file_start_is_shorter(db):
    lines = _file(db, "a.ks", [f"行{i}" for i in range(40)])
    block = scene_block(db, lines[1], frozenset())
    assert block.count("EN: ") == 1 + 1 + 14


def test_scene_skips_orphans_and_prints_speaker(db):
    lines = _file(db, "a.ks", ["零", "壱", "弐"])
    lines[0].status = "orphaned"
    lines[1].speaker_raw = "A"
    block = scene_block(db, lines[1], frozenset())
    assert block.split("\n")[0] == ">> A: 壱"
    assert "零" not in block


def test_recall_in_first_file_has_no_previous_pool(db):
    sources = ["あの噛みついた時か。"] + ["無関係"] * 40 + ["あの噛みついた時か。"]
    lines = _file(db, "a.ks", sources)
    # the earlier match sits before the 15-line scene window; no other file exists, so it is the only pool
    assert recall_block(db, lines[-1], frozenset()) == "あの噛みついた時か。\n      EN: en a.ks 0"


def test_recall_reaches_previous_file_and_ranks_rare_shared_words(db):
    prev = ["俺は女の手に噛みついた。"] + [f"その時は{i}" for i in range(20)] + ["別の話"] * 3
    _file(db, "a.ks", prev)
    target = _file(db, "b.ks", ["あの噛みついた時か。"])[0]
    block = recall_block(db, target, frozenset())
    assert block.startswith("俺は女の手に噛みついた。\n      EN: en a.ks 0")
    assert len(block.split("\n")) <= 8  # at most 4 entries of two lines


def test_recall_hides_listed_english_and_keeps_story_order(db):
    prev = ["噛みつく話", "噛みつく話その二"] + ["無関係"] * 20
    first = _file(db, "a.ks", prev)
    target = _file(db, "b.ks", ["噛みつく話か"])[0]
    block = recall_block(db, target, frozenset({first[0].id}))
    rows = block.split("\n")
    assert rows[0] == "噛みつく話" and rows[1] == "      EN: (English not shown)"
    assert rows[2] == "噛みつく話その二" and rows[3] == "      EN: en a.ks 1"


def test_recall_with_no_shared_words_says_none(db):
    _file(db, "a.ks", ["全然違う話", "さようなら"])
    target = _file(db, "b.ks", ["噛みついた"])[0]
    assert recall_block(db, target, frozenset()) == "(none)"
