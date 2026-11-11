import pytest

from app.db.models import Character, GlossaryEntry, Project
from app.translation.candidates import Candidate, Sample
from app.translation.prepare import (
    BATCH,
    CATEGORIES,
    ENTRY_NOTE_CUT,
    KNOWN_ENTRIES,
    NOTE_CUT,
    SYSTEM_PREFIX,
    SYSTEM,
    GlossaryReply,
    glossary_request,
    parse_glossary_reply,
)
from app.translation.runners import Reply
from app.translation.speakers import NAME_CUT


def test_request_carries_style_guide_names_entries_and_numbered_samples(db):
    project = Project(id="p", title="t", game_path="g", style_guide="Keep honorifics.", source_lang="ja", target_lang="en")
    chars = [Character(name_jp="愛乃亜", name_en="Menoa")]
    entries = [GlossaryEntry(source_term="魔法", target_term="magic")]
    batch = [Candidate("秤事", ("kanji",), (1, 2)), Candidate("水鏡湖", ("kanji",), (3,))]
    samples = {"秤事": [Sample(1, "秤事だ", "A Hyouji")], "水鏡湖": [Sample(3, "水鏡湖へ", None)]}
    req = glossary_request(project, chars, entries, batch, samples)
    assert req.system.startswith(SYSTEM_PREFIX) and req.line_ids == (1, 2)
    for part in ("Keep honorifics.", "愛乃亜 = Menoa", "魔法 → magic", "1. 秤事 (in 2 lines)", "秤事だ | A Hyouji", "2. 水鏡湖"):
        assert part in req.user
    assert "水鏡湖へ |" not in req.user                      # no translation, no separator


def test_a_batch_of_ten_with_eight_samples_fits_the_agy_limit():
    batch = [Candidate(f"語{i}", ("kanji",), (i,)) for i in range(BATCH)]
    samples = {c.term: [Sample(c.line_ids[0], "あ" * 70, "x" * 100)] * 8 for c in batch}
    assert glossary_request(Project(id="p", title="t", game_path="g"), [], [], batch, samples).prompt_chars < 30_000


def test_glossary_honorific_instructions_defer_to_the_supplied_guide():
    guide = ('Keep Yuuto-kun and Senpai. Translate 下僕ちゃん as "little servant" and 下僕 as "servant". '
             'Translated address nouns drop Japanese suffixes; keep affection or condescension in English.')
    project = Project(id="p", title="t", game_path="g", style_guide=guide)
    req = glossary_request(project, [], [], [Candidate("下僕ちゃん", ("address",), (1,))],
                           {"下僕ちゃん": [Sample(1, "「下僕ちゃん、こっちへ」", '"Little servant, come here."')]})
    assert f"Style guide:\n{guide}" in req.user
    assert "下僕ちゃん、こっちへ" in req.user
    assert "Follow the style guide for honorifics" in req.system
    assert "Keep Japanese honorifics as romaji suffixes." not in req.system


def test_parse_a_proposed_reply():
    r = parse_glossary_reply(Reply("Hakarigoto", "Recurring.", {"category": "concept", "marker": "drift", "entry_note": " Keep. "}))
    assert r == GlossaryReply("Hakarigoto", "Recurring.", "concept", "drift", "Keep.", "fixed")


def test_the_glossary_system_prompt_asks_for_a_kind():
    assert all(word in SYSTEM for word in ("kind", "fixed", "flexible"))


def test_parse_reads_the_kind_and_defaults_to_fixed():
    assert parse_glossary_reply(Reply("term", "", {"kind": "flexible"})).kind == "flexible"
    assert parse_glossary_reply(Reply("term", "", {})).kind == "fixed"
    assert parse_glossary_reply(Reply("term", "", {"kind": "other"})).kind == "fixed"


def test_a_dash_is_declined_and_a_missing_reply_is_unusable():
    assert parse_glossary_reply(Reply("-", "ordinary word", {})).english is None
    assert parse_glossary_reply(None) is None


def test_malformed_fields_fall_back_and_unusable_text_is_dropped():
    r = parse_glossary_reply(Reply("A [b]\nc", None, {"category": "weapon", "marker": "huge", "entry_note": 7}))
    assert (r.english, r.category, r.marker, r.entry_note, r.note) == ("A bc", "other", "", "", "")
    assert parse_glossary_reply(Reply("[]", "x", {})) is None   # cleans to nothing


def test_entry_note_cut_and_marker_options():
    long_note = "n" * (ENTRY_NOTE_CUT + 50)
    r = parse_glossary_reply(Reply("term", "note", {"category": "location", "marker": "stiff", "entry_note": long_note}))
    assert r is not None
    assert len(r.entry_note) == ENTRY_NOTE_CUT
    assert r.marker == "stiff"
    assert r.category == "location"


def test_a_reply_longer_than_the_name_cut_is_unusable_not_truncated():
    assert parse_glossary_reply(Reply("A" * 52, "x", {})) is None
    assert parse_glossary_reply(Reply("A" * (NAME_CUT + 1), "x", {})) is None
    assert parse_glossary_reply(Reply("A" * NAME_CUT, "x", {})).english == "A" * NAME_CUT


def test_a_reply_of_29_characters_is_kept_as_is():
    text = "the ever-blooming cherry tree"
    assert len(text) == 29 and parse_glossary_reply(Reply(text, "x", {})).english == text


@pytest.mark.parametrize("text", ["—", "...", "[]", "N/A", "n/a", "None", "NULL", "TBD", " tbd "])
def test_a_reply_without_a_letter_or_a_placeholder_is_unusable(text):
    assert parse_glossary_reply(Reply(text, "x", {})) is None


def test_the_agents_note_is_flattened_and_capped():
    assert len(parse_glossary_reply(Reply("term", "n" * 100_000, {})).note) <= NOTE_CUT
    assert parse_glossary_reply(Reply("term", " a\n b\r\n  c ", {})).note == "a b c"


def test_the_glossary_system_prompt_explains_a_flexible_kind():
    assert '"stiff" marker on a way of speaking is a strong hint for "flexible"' in SYSTEM
    assert 'when "kind" is "flexible", say why in "note"' in SYSTEM
