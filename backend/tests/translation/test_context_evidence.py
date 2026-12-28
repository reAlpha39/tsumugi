import json

from app.db.models import Character, Line
from app.translation.context_evidence import (
    CONTEXT_SYSTEM,
    WINDOWS,
    WIN_LEN,
    context_request,
    parse_context_reply,
)
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG


def make_lines(per_file, *, start_id=1, file_id=1, speaker="あいか", text=None, kind="dialogue"):
    return [
        Line(
            id=start_id + i,
            file_id=file_id,
            ordinal=i,
            line_type=kind,
            speaker_raw=speaker,
            source_raw=text or f"行{file_id}-{i}",
            status="untranslated",
        )
        for i in range(per_file)
    ]


def corpus(files=32, per_file=30, **kw):
    lines, paths = [], {}
    for f in range(1, files + 1):
        lines += make_lines(per_file, start_id=f * 1000, file_id=f, **kw)
        paths[f] = f"scene{f:02d}.ks.scn"
    return lines, paths


def request(lines, paths, characters=(), *, blocked=False):
    return context_request(lines, paths, list(characters), SAMPLE_CONFIG, blocked=blocked)


def test_sixteen_windows_of_six_spread_over_files():
    lines, paths = corpus()
    req, ids = request(lines, paths)
    assert len(ids) == WINDOWS * WIN_LEN
    windows = [ids[i : i + WIN_LEN] for i in range(0, len(ids), WIN_LEN)]
    files = [w[0] // 1000 for w in windows]
    assert len(set(files)) == 16 and files == sorted(files)
    for w in windows:
        assert [i // 1000 for i in w] == [w[0] // 1000] * WIN_LEN
        assert w == list(range(w[0], w[0] + WIN_LEN))
        assert 5 <= w[0] % 1000 <= 20  # the middle of a 30-line file
    assert "[あいか] 行" in req.user and req.line_ids == (1,)


def test_short_files_skipped():
    lines, paths = corpus(files=3, per_file=30)
    lines += make_lines(19, start_id=90000, file_id=9)
    paths[9] = "short.ks.scn"
    _, ids = request(lines, paths)
    assert ids and all(i // 1000 != 90 for i in ids) and all(i < 90000 for i in ids)


def test_few_files_get_several_windows():
    lines, paths = corpus(files=4, per_file=60)
    _, ids = request(lines, paths)
    assert len(ids) == 16 * WIN_LEN
    for f in range(1, 5):
        mine = [i for i in ids if i // 1000 == f]
        assert len(mine) == 4 * WIN_LEN and len(set(mine)) == len(mine)


def test_no_eligible_file_sends_facts_only():
    lines, paths = corpus(files=3, per_file=10)
    req, ids = request(lines, paths)
    assert ids == [] and "Samples" not in req.user
    assert "Top speakers by line count" in req.user


def replaced(lines, index, text):
    old = lines[index]
    return Line(id=old.id, file_id=old.file_id, ordinal=old.ordinal, line_type="dialogue",
                speaker_raw="あいか", source_raw=text, status="untranslated")


def test_screen_drops_h_files_hearts_explicit_lines_and_terms():
    lines, paths = corpus(files=20, per_file=30)
    lines += make_lines(30, start_id=70000, file_id=70, text="夜の話だ")
    paths[70] = "ev_h_01.ks.scn"
    # ordinals 12..17 are the sampled middle window of a 30-line file (file 1 has exactly 30 lines)
    heart, explicit = 0 * 30 + 15, 3 * 30 + 14
    lines[heart] = replaced(lines, heart, "好き♥だよ")
    lines[explicit] = replaced(lines, explicit, "精液が出る")
    # a short file is never sampled, so these lines only reach the term list
    late = make_lines(8, start_id=80000, file_id=71, text="ザーメンだ")
    paths[71] = "short.ks.scn"
    bad_ids = {lines[heart].id, lines[explicit].id}
    req, ids = request(lines + late, paths)
    assert ids and not bad_ids & set(ids) and all(i < 70000 for i in ids)
    for bad in ("ev_h_01", "♥", "精液", "ザーメン", "夜の話"):
        assert bad not in req.user
    assert {i // 1000 for i in ids} - {lines[heart].file_id, lines[explicit].file_id}  # clean windows remain


def test_a_numbered_h_scene_is_no_sample_and_other_names_with_an_h_are():
    lines, paths = corpus(files=3, per_file=30)
    paths = {1: "nana_a_h01.ks", 2: "nana_a_01.ks", 3: "ch_hall.ks"}
    req, ids = request(lines, paths)
    assert {i // 1000 for i in ids} == {2, 3}
    assert "nana_a_h01" not in req.user and "nana_a_01, ch_hall" in req.user


def test_blocked_sends_facts_only():
    lines, paths = corpus()
    req, ids = request(lines, paths, blocked=True)
    assert ids == [] and "Samples" not in req.user and "[あいか]" not in req.user
    assert "Top speakers by line count" in req.user


def test_facts_list_speakers_with_english_names_pronouns_terms_files():
    lines, paths = corpus(files=2, per_file=30)
    lines += make_lines(6, start_id=50000, file_id=1, speaker=None, text="俺は歩く。僕もだ。")
    lines += make_lines(5, start_id=60000, file_id=2, speaker=None, text="学園都市の話")
    aika = Character(name_jp="あいか", name_en="Aika")
    req, _ = request(lines, paths, [aika], blocked=True)
    assert "あいか (Aika): 60" in req.user
    assert "俺 6, 僕 6, 私 0, わたし 0, あたし 0, うち 0" in req.user
    assert "学園都市 (5)" in req.user
    assert "scene01, scene02" in req.user


def test_system_prompt_is_measured_text():
    assert "450 characters at most" in CONTEXT_SYSTEM
    assert "Name no character and romanize no Japanese word" in CONTEXT_SYSTEM


def test_reply_rejects_japanese_lt_long_and_empty():
    for bad in ("あ is here", "漢 here", "<One premise>", "x" * 601, "", "  ", "n/a"):
        assert parse_context_reply(Reply(text=bad, note=None)) is None
    assert parse_context_reply(None) is None


def test_reply_accepts_names_and_strips():
    reply = Reply(text="  Aika's brother returns home.  ", note=None)
    assert parse_context_reply(reply) == "Aika's brother returns home."
    assert parse_context_reply(Reply(text="x" * 600, note=None)) == "x" * 600


def test_a_joined_katakana_term_reaches_the_facts_as_the_whole_term():
    lines, paths = corpus(files=2, per_file=30)
    lines += make_lines(6, start_id=50000, file_id=1, speaker=None, text="クリーニング・フェアリーだ")
    req, _ = request(lines, paths, blocked=True)
    assert "クリーニング・フェアリー (6)" in req.user
