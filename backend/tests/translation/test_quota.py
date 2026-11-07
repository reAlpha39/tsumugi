from datetime import UTC, datetime, timedelta

from app.translation.quota import QuotaGate

START = datetime(2026, 11, 7, 14, 11, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def gate(action="ask", max_wait_s=3600):
    clock = Clock()
    return QuotaGate(action, max_wait_s, clock), clock


def test_a_reset_inside_the_limit_waits_under_every_choice_but_use_the_fallback():
    for action in ("ask", "wait"):
        g, _ = gate(action)
        hit = g.hit("agy", 1260, "fb")
        assert (hit.decision, hit.opened, hit.resets_at) == ("wait", True, START + timedelta(seconds=1260))
        assert g.route("agy") == "wait"


def test_use_the_fallback_sends_lines_there_at_once():
    g, _ = gate("fallback")
    assert g.hit("agy", 1260, "fb").decision == "fallback"
    assert g.route("agy") == "fallback"


def test_use_the_fallback_with_no_fallback_runner_waits():
    g, _ = gate("fallback")
    assert g.hit("agy", 1260, None).decision == "wait"


def test_a_reset_past_the_limit_goes_to_the_fallback_under_every_choice():
    for action in ("ask", "wait", "fallback"):
        g, _ = gate(action, max_wait_s=3600)
        hit = g.hit("agy", 3 * 3600, "fb")
        assert hit.decision == "fallback" and hit.resets_at == START + timedelta(hours=3)
        assert g.route("agy") == "fallback"


def test_no_reset_time_goes_to_the_fallback_and_is_tried_again_after_the_limit():
    g, clock = gate()
    hit = g.hit("agy", None, "fb")
    assert (hit.decision, hit.resets_at) == ("fallback", None)
    assert g.route("agy") == "fallback"
    clock.advance(3601)
    assert g.route("agy") == "go"


def test_a_reset_past_the_limit_with_no_fallback_fails_and_opens_nothing():
    g, _ = gate()
    assert g.hit("agy", 3 * 3600, None).decision == "fail"
    assert g.hit("agy", None, None).decision == "fail"
    assert g.route("agy") == "go"


def test_a_second_hit_joins_the_open_one():
    g, clock = gate()
    first = g.hit("agy", 600, "fb")
    clock.advance(30)
    second = g.hit("agy", 570, "fb")
    assert first.opened and not second.opened
    assert (second.resets_at, second.decision) == (first.resets_at, "wait")


def test_hits_on_different_runners_are_separate():
    g, _ = gate()
    assert g.hit("agy", 600, "fb").opened and g.hit("judge", 600, None).opened


def test_answering_fallback_turns_a_waiting_hit_into_a_rerouting_one_once():
    g, _ = gate()
    g.hit("agy", 600, "fb")
    assert g.route("agy") == "wait"
    assert g.decide("agy", "fallback") is True
    assert g.route("agy") == "fallback"
    assert g.decide("agy", "fallback") is False


def test_keep_waiting_changes_nothing_and_a_fallback_answer_needs_a_fallback_runner():
    g, _ = gate()
    g.hit("agy", 600, None)
    assert g.decide("agy", "wait") is False
    assert g.decide("agy", "fallback") is False
    assert g.route("agy") == "wait"


def test_an_answer_with_no_open_hit_changes_nothing():
    g, _ = gate()
    assert g.decide("agy", "fallback") is False


def test_route_goes_after_the_reset_and_a_new_hit_opens_a_new_one():
    g, clock = gate()
    g.hit("agy", 60, "fb")
    clock.advance(59)
    assert g.route("agy") == "wait"
    clock.advance(1)
    assert g.route("agy") == "go"
    assert g.decide("agy", "fallback") is False
    assert g.hit("agy", 60, "fb").opened


def test_close_ends_the_hit_for_one_caller():
    g, _ = gate()
    g.hit("agy", 60, "fb")
    assert g.close("agy") is True and g.close("agy") is False
    assert g.route("agy") == "go"


def test_a_reset_of_zero_still_waits_a_second():
    g, clock = gate()
    assert g.hit("agy", 0, "fb").decision == "wait"
    assert g.route("agy") == "wait"
    clock.advance(1)
    assert g.route("agy") == "go"
