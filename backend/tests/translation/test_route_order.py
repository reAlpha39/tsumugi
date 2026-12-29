"""What the Reference runner is shown to find the routes a route takes for granted, and what of its answer is kept."""

import json

import pytest

from app.translation.explicit import is_explicit
from app.translation.route_order import (
    AGAIN, ASKED, FIRST_ROWS, PART_CHARS, SYSTEM, Part, ask, order_requests, proven_links, read_order, second_request,
)
from app.translation.route_prompt import Row
from app.translation.runners import Reply, RunnerError, RunnerResult, parse_reply

MAIN, AIN, LAF, VIN = 1, 2, 3, 4  # the numbers the prompt gives them


def _rows(first_id, *texts, speaker=None):
    return [Row(first_id + n, speaker, None, text, None, ask=False, out=False) for n, text in enumerate(texts)]


def _parts(vin=("やっと戻ってきたか。", "二つの世界を、この目で見てきた。", "ラフィもアイニも、大切な人だ。")):
    return [
        Part("Main", [], [("main_00.ws2", _rows(100, "雪が降っていた。"))]),
        Part("Ain", ["Main"], [("ain_00.ws2", _rows(200, "アイニの手を取った。"))]),
        Part("Laf", ["Main"], [("laf_00.ws2", _rows(300, "ラフィの手を取った。"))]),
        Part("Vin", ["Main"], [("vin_01.ws2", _rows(400, *vin))]),
    ]


def _says(*reads, why="Looks back on both worlds."):
    return {VIN: Reply(why, None, {"reads": list(reads)})}


def test_a_part_reads_what_a_quoted_line_of_its_own_proves():
    links, _ = proven_links(_parts(), _says({"part": AIN, "quote": "ラフィもアイニも、大切な人だ。"},
                                         {"part": LAF, "quote": "二つの世界を、この目で見てきた。"}))
    assert [(link.route, link.reads, link.line_id) for link in links] == [("Vin", "Ain", 402), ("Vin", "Laf", 401)]
    assert links[0].quote == "ラフィもアイニも、大切な人だ。" and links[0].why == "Looks back on both worlds."


def test_a_quote_may_lose_its_spaces_and_tags_or_run_over_two_lines():
    parts = _parts(vin=("やっと[[T0]]戻って きたか。", "二つの世界を[[T0]]見てきた。"))
    links, _ = proven_links(parts, _says({"part": AIN, "quote": "戻ってきたか。二つの世界を"}))
    assert [link.line_id for link in links] == [400]


def test_the_codes_inside_a_line_are_not_shown_and_do_not_hide_a_quote():
    parts = _parts(vin=("[[T0]]向[[T1]]こ[[T2]]うで聞いていた、二人が戻る時。", "雪だ。"))
    assert "向こうで聞いていた、二人が戻る時。" in order_requests(parts, None)[0].user and "[[T" not in second_request(parts, VIN, None).user
    for quote in ("向こうで聞いていた、二人が戻る時。", "[[T0]]向[[T1]]こ[[T2]]うで聞いていた"):
        links, _ = proven_links(parts, _says({"part": AIN, "quote": quote}))
        assert [link.line_id for link in links] == [400] and "[[T" not in links[0].quote


def test_an_invented_quote_or_one_from_another_part_proves_nothing():
    assert proven_links(_parts(), _says({"part": AIN, "quote": "アイニと過ごした日々を思い出す。"},
                                        {"part": LAF, "quote": "ラフィの手を取った。"})).links == []


def test_a_reading_beside_a_word_does_not_hide_a_quote():
    parts = _parts(vin=("向《・》こ《・》う《・》で聞いていた、二人が戻る時。",))
    for quote in ("向こうで聞いていた、二人が戻る時。", "向《・》こ《・》う《・》で聞いていた、二人が戻る時。"):
        assert [link.line_id for link in proven_links(parts, _says({"part": AIN, "quote": quote})).links] == [400]


def test_a_part_of_a_spoken_line_put_in_brackets_of_its_own_is_found():
    parts = _parts(vin=("「それを聞いて安心した。二人の世界はもう大丈夫だ」",))
    assert [link.line_id for link in proven_links(parts, _says({"part": AIN, "quote": "ヴィン: 「二人の世界はもう大丈夫だ」"})).links] == [400]


def test_a_quote_with_a_small_slip_is_found_and_shown_as_the_script_has_it():
    parts = _parts()
    parts[3] = Part("Vin", ["Main"], [("vin_01.ws2", _rows(400, "彼女が光の中に消えてから、ずっと探し続けていた。")
                                       + _rows(500, "それに、おばあちゃんも恋はしたんだろ？", speaker="一登"))])
    links, unproven = proven_links(parts, _says({"part": AIN, "quote": "アイニが光の中に消えてから、ずっと探し続けていた。"},
                                                {"part": LAF, "quote": "創眞: それに、おばあちゃんも恋はしたんだろ？"}))
    assert [(link.line_id, link.quote) for link in links] == [(400, "彼女が光の中に消えてから、ずっと探し続けていた。"), (500, "それに、おばあちゃんも恋はしたんだろ？")]
    assert unproven == []


def test_a_line_that_is_only_alike_is_not_taken_for_the_quote():
    found = proven_links(_parts(vin=("ラフィもアイニも、大切な人だ。",)), _says({"part": AIN, "quote": "アイニだけが、大切な人だった。"}))
    assert found == ([], [("Vin", "Ain")])


def test_a_quote_too_short_to_prove_anything_is_dropped():
    assert proven_links(_parts(), _says({"part": AIN, "quote": "世界"})).links == []


def test_a_quote_from_a_line_the_guard_keeps_out_proves_nothing():
    parts = _parts()
    path, rows = parts[3].scripts[0]
    parts[3] = parts[3]._replace(scripts=[(path, [row._replace(out=True) for row in rows])])
    assert proven_links(parts, _says({"part": AIN, "quote": "ラフィもアイニも、大切な人だ。"})).links == []


def test_what_is_read_already_or_comes_along_is_not_named_again():
    parts = _parts()
    parts[3] = parts[3]._replace(before=["Ain"])
    links, _ = proven_links(parts, _says(*({"part": part, "quote": "二つの世界を、この目で見てきた。"} for part in (MAIN, AIN, LAF))))
    assert [link.reads for link in links] == ["Laf"]


def test_a_part_that_comes_along_with_another_new_one_is_not_named():
    replies = {**_says({"part": AIN, "quote": "二つの世界を、この目で見てきた。"}, {"part": LAF, "quote": "ラフィもアイニも、大切な人だ。"}),
               LAF: Reply("After Ain.", None, {"reads": [{"part": AIN, "quote": "ラフィの手を取った。"}]})}
    assert [(link.route, link.reads) for link in proven_links(_parts(), replies).links] == [("Laf", "Ain"), ("Vin", "Laf")]


def test_two_parts_that_would_wait_for_each_other_both_stay_as_they_are():
    replies = {**_says({"part": AIN, "quote": "二つの世界を、この目で見てきた。"}),
               AIN: Reply("After Vin.", None, {"reads": [{"part": VIN, "quote": "アイニの手を取った。"}]}),
               MAIN: Reply("After Laf.", None, {"reads": [{"part": LAF, "quote": "雪が降っていた。"}]})}
    assert proven_links(_parts(), replies).links == []


def test_an_answer_in_a_wrong_shape_is_passed_over():
    odd = {"reads": [None, 7, {"part": 99, "quote": "二つの世界を、この目で見てきた。"}, {"part": "x", "quote": "二つの世界を"},
                     {"part": AIN}, {"part": AIN, "quote": 3}, {"part": VIN, "quote": "二つの世界を、この目で見てきた。"},
                     {"part": str(LAF), "quote": "二つの世界を、この目で見てきた。"}]}
    assert [link.reads for link in proven_links(_parts(), {VIN: Reply("x", None, odd), AIN: Reply("x", None, {"reads": 5}), 99: Reply("x", None)}).links] == ["Laf"]


def test_the_request_shows_every_part_and_asks_for_each_but_the_first():
    [request] = order_requests(_parts(), None)
    assert request.line_ids == (AIN, LAF, VIN)
    for text in ("1. Main", "reads now: nothing", "4. Vin", "reads now: Main", "二つの世界を、この目で見てきた。", "雪が降っていた。"):
        assert text in request.user


def test_a_long_part_shows_its_opening_the_start_of_later_scenes_and_its_end():
    scenes = [("vin_01", _rows(1000, *(f"開幕{n}。" for n in range(FIRST_ROWS + 1_500)))),
              ("vin_02", _rows(2000, *(f"二場{n}。" for n in range(80)))), ("vin_03", _rows(3000, *(f"終幕{n}。" for n in range(80))))]
    parts = _parts()
    parts[3] = parts[3]._replace(scripts=scenes)
    [request] = order_requests(parts, None)
    for shown in ("開幕0。", f"開幕{FIRST_ROWS - 1}。", "二場0。", "終幕0。", "終幕79。"):
        assert shown in request.user
    assert f"開幕{FIRST_ROWS + 20}。" not in request.user


def test_a_part_of_many_scenes_stays_within_its_share():
    parts = _parts()
    parts[3] = parts[3]._replace(scripts=[(f"vin_{n:02}", _rows(1000 * n, *("長い台詞が続いていく。" * 4 for _ in range(60)))) for n in range(60)])
    [request] = order_requests(parts, None)
    assert len(request.user) < PART_CHARS * 1.3 and "vin_59" in request.user


def test_a_runner_with_a_short_prompt_gets_the_parts_in_several_requests():
    parts = _parts(vin=tuple("長い台詞が続いていく。" * 4 for _ in range(90)))
    parts += [Part(f"P{n}", ["Main"], [(f"p{n}", _rows(9000 + 100 * n, *("別の話が続いていく。" * 4 for _ in range(90))))]) for n in range(5)]
    requests = order_requests(parts, 15_000)
    assert len(requests) > 1 and all(request.prompt_chars <= 15_000 for request in requests)
    assert [number for request in requests for number in request.line_ids] == list(range(2, len(parts) + 1))
    assert all("1. Main" in request.user and "9. P4" in request.user for request in requests)


def test_a_line_the_guard_keeps_out_is_not_shown():
    parts = _parts()
    path, rows = parts[3].scripts[0]
    parts[3] = parts[3]._replace(scripts=[(path, [rows[0], rows[1]._replace(out=True), rows[2]])])
    [request] = order_requests(parts, None)
    assert "二つの世界を" not in request.user and "ラフィもアイニも" in request.user


def test_nothing_is_asked_about_a_single_part():
    assert order_requests(_parts()[:1], None) == []


def test_the_instructions_do_not_trip_the_content_guard():
    assert not is_explicit(SYSTEM) and not is_explicit(AGAIN)


def test_a_spoken_line_copied_with_its_speaker_as_shown_is_found_in_what_a_runner_really_answers():
    parts = _parts()
    parts[3] = Part("Vin", ["Main"], [("vin_01.ws2", _rows(400, "やっと戻ってきた。", "アイニとラフィを見送ってきた。", speaker="ヴィン"))])
    assert "ヴィン: アイニとラフィを見送ってきた。" in order_requests(parts, None)[0].user
    answer = json.dumps({"4": {"text": "Looks back.", "reads": [{"part": 2, "quote": "ヴィン: アイニとラフィを見送ってきた。"}]}}, ensure_ascii=False)
    links, unproven = proven_links(parts, parse_reply(answer, [2, 3, 4]))
    assert [(link.route, link.reads, link.line_id) for link in links] == [("Vin", "Ain", 401)] and unproven == []


def test_what_is_named_without_proof_is_told_and_not_kept():
    found = proven_links(_parts(), _says({"part": AIN, "quote": "アイニと過ごした日々を思い出す。"}, {"part": MAIN, "quote": "どこにもない一行です。"}))
    assert found == ([], [("Vin", "Ain")])  # Main is read already: nothing to tell


class _Answers:
    """Answers each request with the next of `replies`."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), 0

    def translate(self, request, on_retry=None):
        self.calls += 1
        return RunnerResult(self.replies.pop(0), 1, 1, 1, "fake")


NOTHING = Reply("Nothing missing.", None, {"reads": []})


def test_a_part_left_out_of_the_answer_is_asked_about_once_more_and_then_is_a_failure():
    whole, cut = {n: NOTHING for n in (AIN, LAF, VIN)}, {AIN: NOTHING, LAF: NOTHING}
    again = _Answers(cut, whole)
    assert ask(_parts(), again).keys() == {AIN, LAF, VIN} and again.calls == 2
    with pytest.raises(RunnerError, match='no answer for "Vin"'):
        ask(_parts(), _Answers(cut, cut))


def test_a_story_of_many_small_parts_takes_few_requests_on_a_short_prompt():
    first = [Part("Main", [], [("m.ws2", _rows(1, "雪。"))])]
    parts = first + [Part(f"End {n}", ["Main"], [("e.ws2", _rows(n * 100, *["その日も雪が降っていた。" * 4] * 40))]) for n in range(1, 31)]
    requests = order_requests(parts, 30_000)
    assert len(requests) <= 10 and max(request.prompt_chars for request in requests) <= 30_000


def test_a_part_of_few_scenes_shows_more_of_each():
    scenes = [(f"after_{n}.ks", _rows(n * 1000, *(f"場面{n}の{row}行目。" for row in range(150)))) for n in range(1, 4)]
    shown = order_requests([Part("Main", [], []), Part("After", ["Main"], scenes)], None)[0].user
    assert "場面2の50行目。" in shown and "場面3の50行目。" in shown


def test_a_part_not_asked_about_shows_how_it_begins_and_ends():
    parts = [Part(f"P{n}", [], [(f"p{n}", _rows(n * 1000, *(f"{n}番の話、{row}行目。" + "雪" * 40 for row in range(400))))]) for n in range(1, ASKED + 3)]
    first = order_requests(parts, None)[0]
    last = len(parts)
    assert last not in first.line_ids and f"{last}番の話、0行目。" in first.user and f"{last}番の話、399行目。" in first.user
    assert f"{last}番の話、370行目。" in first.user and f"{last}番の話、200行目。" not in first.user


def test_one_request_asks_about_a_few_parts_only():
    parts = [Part(f"P{n}", [], [(f"p{n}", _rows(n * 100, "静かな朝だ。"))]) for n in range(1, 2 * ASKED + 3)]
    asked = [request.line_ids for request in order_requests(parts, None)]
    assert [len(numbers) for numbers in asked] == [ASKED, ASKED, 1] and sum(asked, ()) == tuple(range(2, 2 * ASKED + 3))


# --- the second read ---


class _Reader:
    """Answers the first read with `first` and the second read of a part with `second[number]`; keeps the requests."""

    def __init__(self, first, second):
        self.first, self.second, self.requests = first, second, []

    def translate(self, request, on_retry=None):
        self.requests.append(request)
        known = self.second if request.system == AGAIN else self.first
        return RunnerResult({n: known.get(n, NOTHING) for n in request.line_ids}, 1, 1, 1, "fake")


BOTH = [{"part": AIN, "quote": "ラフィもアイニも、大切な人だ。"}, {"part": LAF, "quote": "二つの世界を、この目で見てきた。"}]


def test_only_a_part_that_the_first_read_names_is_read_again_and_its_second_answer_counts():
    half = _says(BOTH[0])
    reader = _Reader(half, _says(*BOTH))
    assert [(link.route, link.reads) for link in read_order(_parts(), reader).links] == [("Vin", "Ain"), ("Vin", "Laf")]
    assert [request.line_ids for request in reader.requests] == [(AIN, LAF, VIN), (VIN,), (VIN,)]


def test_what_the_second_read_does_not_confirm_is_not_kept():
    assert read_order(_parts(), _Reader(_says(*BOTH), {})) == ([], [])


def test_a_story_in_which_nothing_is_named_is_read_once():
    reader = _Reader({}, _says(*BOTH))
    assert read_order(_parts(), reader).links == [] and len(reader.requests) == 1


def test_the_second_read_shows_the_whole_part_and_how_the_others_begin_and_end():
    parts = _parts(vin=tuple(f"終章の{n}行目。" for n in range(400)))
    parts[1] = parts[1]._replace(scripts=[("ain_00.ws2", _rows(5000, *(f"アイニの話、その{n}。" + "雪" * 40 for n in range(400))))])
    request = second_request(parts, VIN, None)
    assert request.line_ids == (VIN,) and request.user.endswith("Which parts does part 4 miss?")
    for shown in ("終章の0行目。", "終章の200行目。", "終章の399行目。", "## vin_01.ws2", "アイニの話、その0。", "アイニの話、その399。", "ラフィの手を取った。"):
        assert shown in request.user
    assert "アイニの話、その200。" not in request.user


def test_the_second_read_keeps_to_a_short_prompt():
    long = [_rows(n * 1000, *("長い台詞が続いていく。" * 4 for _ in range(300))) for n in range(1, 31)]
    parts = [Part(f"P{n}", [], [(f"p{n}", rows)]) for n, rows in enumerate(long, start=1)]
    for number in (1, 15, 30):
        assert second_request(parts, number, 30_000).prompt_chars <= 30_000


def test_a_line_the_guard_keeps_out_is_in_neither_side_of_the_second_read():
    parts = _parts()
    for at in (1, 3):
        path, rows = parts[at].scripts[0]
        parts[at] = parts[at]._replace(scripts=[(path, [rows[0]._replace(out=True), *rows[1:]])])
    user = second_request(parts, VIN, None).user
    assert "アイニの手を取った。" not in user and "やっと戻ってきたか。" not in user and "二つの世界を" in user


class _Swings(_Reader):
    """Each of its second reads gives the next answer."""

    def translate(self, request, on_retry=None):
        if request.system == AGAIN:
            self.requests.append(request)
            if isinstance(answer := self.second.pop(0), RunnerError):
                raise answer
            return RunnerResult(answer, 1, 1, 1, "fake")
        return super().translate(request)


def _swinging(*second):
    reader = _Swings(_says(*BOTH), list(second))
    found = read_order(_parts(), reader)
    return [link.reads for link in found.links], found.unproven, sum(request.system == AGAIN for request in reader.requests)


def test_two_second_reads_that_agree_are_enough():
    assert _swinging(_says(*BOTH), _says(*BOTH)) == (["Ain", "Laf"], [], 2)


def test_where_two_second_reads_differ_a_third_decides():
    assert _swinging(_says(*BOTH), _says(BOTH[0]), _says(*BOTH)) == (["Ain", "Laf"], [], 3)
    assert _swinging(_says(*BOTH), _says(BOTH[0]), _says(BOTH[0])) == (["Ain"], [], 3)
    assert _swinging(_says(BOTH[0]), {VIN: NOTHING}, {VIN: NOTHING}) == ([], [], 3)


def test_one_read_with_a_line_of_the_part_proves_what_two_reads_name():
    from_the_other_part = {"part": LAF, "quote": "ラフィの手を取った。"}
    assert _swinging(_says(BOTH[0], from_the_other_part), _says(*BOTH)) == (["Ain", "Laf"], [], 2)
    assert _swinging(_says(BOTH[0], from_the_other_part), _says(BOTH[0], from_the_other_part)) == (["Ain"], [("Vin", "Laf")], 2)


def test_the_reason_shown_is_that_of_a_read_that_names_what_is_kept():
    one = {VIN: Reply("Looks back on Aini.", None, {"reads": [BOTH[0]]})}
    reader = _Swings(_says(*BOTH), [_says(*BOTH), one, one])
    assert [link.why for link in read_order(_parts(), reader).links] == ["Looks back on Aini."]


def test_a_second_read_without_an_answer_is_one_vote_less_and_does_not_lose_the_check():
    assert _swinging(_says(*BOTH), {}, {}, _says(*BOTH)) == (["Ain", "Laf"], [], 4)  # asked once more, then the third
    assert _swinging(_says(*BOTH), RunnerError("reply is not JSON"), _says(*BOTH)) == (["Ain", "Laf"], [], 3)


def test_a_part_with_fewer_than_two_second_answers_is_a_failure_and_not_nothing_missing():
    with pytest.raises(RunnerError, match='no answer for "Vin"'):
        _swinging(_says(*BOTH), {}, {}, {}, {})
    with pytest.raises(RunnerError, match="timed out"):
        _swinging(*[RunnerError("timed out", reason="timeout")] * 3)


@pytest.mark.parametrize("reason", ["quota", "blocked"])
def test_a_second_read_that_every_other_call_would_share_the_end_of_stops_the_check(reason):
    with pytest.raises(RunnerError, match="refused"):
        _swinging(_says(*BOTH), RunnerError("refused", reason=reason), _says(*BOTH))
