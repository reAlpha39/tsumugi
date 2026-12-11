from app.db.models import Proposal
from app.translation.identity_detect import (
    IDENTITY_KIND,
    collect_identity,
    find_identity_pairs,
    identity_request,
    pair_key,
)
from app.translation.runners import Reply
from tests.fixtures import SAMPLE_CONFIG
from tests.prepare_helpers import add_character, add_lines


def _mizuha(db):
    mizuha = add_character(db, "桜来 瑞花", name_en="Sakuragi Mizuha", aliases=["瑞花"])
    yukiko = add_character(db, "由岐子", name_en="Yukiko")
    return mizuha, yukiko


def _find(db, lines):
    return find_identity_pairs(db, lines, SAMPLE_CONFIG)


def test_a_real_name_line_with_both_names_gives_a_pair(db):
    mizuha, yukiko = _mizuha(db)
    lines = add_lines(db, [("a.ks", "おはよう", None), ("a.ks", "由岐子って瑞花の本名なんですか？", None), ("a.ks", "そうよ", None)])
    (pair,) = _find(db, lines)
    assert (pair.a_id, pair.b_id) == (mizuha.id, yukiko.id)
    assert pair.marker_ids == (lines[1].id,)
    assert [lid for lid, _ in pair.window_lines] == [l.id for l in lines]


def test_the_names_in_nearby_lines_count(db):
    _mizuha(db)
    lines = add_lines(db, [("a.ks", "由岐子様、お帰りなさい", None), ("a.ks", "こっちは仮の名前じゃない、本名よ", None), ("a.ks", "瑞花はそう言った", None)])
    assert len(_find(db, lines)) == 1


def test_no_marker_gives_no_pair(db):
    _mizuha(db)
    lines = add_lines(db, [("a.ks", "由岐子と瑞花が来た", None)] * 3)
    assert _find(db, lines) == []


def test_lines_of_another_file_are_not_in_the_window(db):
    _mizuha(db)
    lines = add_lines(db, [("a.ks", "由岐子の本名は", None), ("b.ks", "瑞花が来た", None)])
    assert _find(db, lines) == []


def test_a_one_character_key_does_not_count(db):
    add_character(db, "凛", name_en="Rin")
    add_character(db, "由岐子", name_en="Yukiko")
    lines = add_lines(db, [("a.ks", "由岐子の本名は凛", None)])
    assert _find(db, lines) == []


def test_a_pair_already_proposed_is_skipped(db):
    mizuha, yukiko = _mizuha(db)
    db.add(Proposal(kind=IDENTITY_KIND, key=pair_key(mizuha.id, yukiko.id), payload={}, status="rejected"))
    lines = add_lines(db, [("a.ks", "由岐子って瑞花の本名なんですか？", None)])
    assert _find(db, lines) == []


def test_a_pair_already_linked_in_the_notes_is_skipped(db):
    mizuha, _ = _mizuha(db)
    mizuha.notes = "Her real name is 由岐子."
    lines = add_lines(db, [("a.ks", "由岐子って瑞花の本名なんですか？", None)])
    assert _find(db, lines) == []


def test_request_numbers_pairs_and_shows_the_evidence(db):
    _mizuha(db)
    lines = add_lines(db, [("a.ks", "由岐子って瑞花の本名なんですか？", None)])
    (pair,) = _find(db, lines)
    req = identity_request([pair])
    assert req.line_ids == (1,)
    assert "1. 桜来 瑞花 (Sakuragi Mizuha) and 由岐子 (Yukiko)" in req.user
    assert f"#{lines[0].id}" in req.user and "由岐子って瑞花の本名なんですか？" in req.user
    assert '"same"' in req.system


def _pair(db):
    _mizuha(db)
    lines = add_lines(db, [("a.ks", "由岐子って瑞花の本名なんですか？", None)])
    (pair,) = _find(db, lines)
    return pair, lines


def test_same_gives_a_pending_proposal_with_both_notes(db):
    pair, lines = _pair(db)
    reply = Reply("same", "Souma asks if Yukiko is her real name.", {"note_a": "Real name is 由岐子.", "note_b": "x" * 300})
    (prop,) = collect_identity(7, [pair], {1: reply})
    assert prop.kind == IDENTITY_KIND and prop.status == "pending" and prop.key == pair_key(pair.a_id, pair.b_id)
    assert prop.payload["note_a"] == "Real name is 由岐子." and len(prop.payload["note_b"]) == 200
    assert prop.payload["character_ids"] == [pair.a_id, pair.b_id]
    assert prop.payload["sample_line_ids"] == [lines[0].id]
    assert prop.job_id == 7


def test_different_is_declined(db):
    pair, _ = _pair(db)
    (prop,) = collect_identity(7, [pair], {1: Reply("different", "Two sisters.", {})})
    assert prop.status == "declined"


def test_same_without_notes_or_an_unknown_answer_is_unusable(db):
    pair, _ = _pair(db)
    assert collect_identity(7, [pair], {1: Reply("same", "", {"note_a": "", "note_b": "x"})}) == []
    assert collect_identity(7, [pair], {1: Reply("maybe", "", {})}) == []
    assert collect_identity(7, [pair], {}) == []


def test_a_correction_counts_only_with_both_names_in_its_line(db):
    _mizuha(db)
    one_line = add_lines(db, [("a.ks", "瑞花ではない、由岐子様だ", None)])
    assert len(_find(db, one_line)) == 1


def test_a_correction_with_the_names_in_other_lines_gives_no_pair(db):
    _mizuha(db)
    lines = add_lines(db, [("b.ks", "由岐子様", None), ("b.ks", "そうじゃない", None), ("b.ks", "瑞花が来た", None)])
    assert _find(db, lines) == []
