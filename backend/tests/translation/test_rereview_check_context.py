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
    assert "噛み" in bigrams("噛[x]み")  # a tag in the middle of text is removed, joining its neighbours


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
    # every filler shares the common bigram 時か with the target; only the last line of the file shares the rare 噛み
    prev = [f"その時か{i}" for i in range(20)] + ["俺は女の手に噛みついた。"]
    first = _file(db, "a.ks", prev)
    target = _file(db, "b.ks", ["あの噛みついた時か。"])[0]
    rows = recall_block(db, target, frozenset()).split("\n")
    # exactly 4 entries (top-4 cut); the rare line made it in although 20 common ones come before it; and it is
    # listed last because the order is story order, not score order
    assert len(rows) == 8
    assert rows[0::2] == ["その時か0", "その時か1", "その時か2", "俺は女の手に噛みついた。"]
    assert rows[1::2] == [f"      EN: en a.ks {i}" for i in (0, 1, 2, 20)]
    assert first[20].source_raw == rows[6]


def test_recall_orders_previous_file_before_current_file(db):
    _file(db, "a.ks", ["噛みつく話"])
    cur = _file(db, "b.ks", ["噛みつく話その二"] + ["無関係"] * 20 + ["噛みつく話か"])
    rows = recall_block(db, cur[-1], frozenset()).split("\n")
    assert rows[0::2] == ["噛みつく話", "噛みつく話その二"]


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
