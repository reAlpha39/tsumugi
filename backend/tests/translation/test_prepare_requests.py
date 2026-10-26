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
    GlossaryReply,
    glossary_request,
    parse_glossary_reply,
)
from app.translation.runners import Reply, RunnerError
from app.translation.speakers import NAME_CUT
from tests.fakes import PrepareRunner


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


def test_parse_a_proposed_reply():
    r = parse_glossary_reply(Reply("Hakarigoto", "Recurring.", {"category": "concept", "marker": "drift", "entry_note": " Keep. "}))
    assert r == GlossaryReply("Hakarigoto", "Recurring.", "concept", "drift", "Keep.")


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


def test_prepare_runner_fake():
    runner = PrepareRunner(lambda req: {1: Reply("EN1", "note")})
    assert runner.author == "api:fake" and runner.name == "fake" and runner.model == "fake-model" and runner.max_concurrency == 1
    res = runner.translate(glossary_request(Project(id="p", title="t", game_path="g"), [], [], [Candidate("t", ("k",), (1,))], {}))
    assert res.tokens_in == 100 and res.tokens_out == 20 and len(runner.requests) == 1
    assert res.replies[1].text == "EN1"

    err_runner = PrepareRunner(lambda req: RunnerError("fail", reason="failed"))
    try:
        err_runner.translate(glossary_request(Project(id="p", title="t", game_path="g"), [], [], [Candidate("t", ("k",), (1,))], {}))
        assert False, "should have raised RunnerError"
    except RunnerError as e:
        assert e.reason == "failed"
