import threading

from app.db.models import Line
from app.translation import ladder
from app.translation.ladder import (
    BLOCKED_LIMIT,
    BLOCKED_STEPS,
    FAILED_LIMIT,
    Step,
    Streaks,
    describe_lines,
    split,
)


def test_describe_lines():
    assert describe_lines([5]) == "line #5"
    assert describe_lines([5, 9]) == "lines #5, #9"
    assert describe_lines([5, 9, 12]) == "lines #5, #9, #12"
    assert describe_lines(list(range(101, 131))) == "30 lines, #101 to #130"


def test_split_halves_in_order():
    items = [Line(id=i, ordinal=i) for i in range(1, 7)]
    left, right = split(items)
    assert [line.id for line in left] == [1, 2, 3]
    assert [line.id for line in right] == [4, 5, 6]


def test_split_of_two_gives_two_singles():
    items = [Line(id=1, ordinal=1), Line(id=2, ordinal=2)]
    left, right = split(items)
    assert [line.id for line in left] == [1]
    assert [line.id for line in right] == [2]


def test_blocked_steps():
    assert BLOCKED_STEPS == (
        Step("4 lines of history", 4, True),
        Step("no history", 0, True),
        Step("no history and no characters block", 0, False),
    )


def test_a_reply_resets_both_streaks(monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    monkeypatch.setattr(ladder, "BLOCKED_LIMIT", 2)
    s = Streaks()
    s.failed("boom")
    s.blocked("filter")
    s.reply()
    s.failed("boom")
    s.blocked("filter")
    assert not s.halted.is_set()


def test_failed_calls_halt_at_the_limit_with_the_last_error(monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 3)
    s = Streaks()
    s.failed("err 1")
    s.failed("err 2")
    assert not s.halted.is_set()
    s.failed("err 3")
    assert s.halted.is_set()
    assert s.message == "agy keeps failing: err 3"


def test_a_blocked_call_resets_the_failed_streak(monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    s = Streaks()
    s.failed("err 1")
    s.blocked("prompt blocked")
    s.failed("err 2")
    assert not s.halted.is_set()


def test_blocked_calls_halt_at_their_own_limit(monkeypatch):
    monkeypatch.setattr(ladder, "BLOCKED_LIMIT", 3)
    s = Streaks()
    s.blocked("one")
    s.blocked("two")
    assert not s.halted.is_set()
    s.blocked("three")
    assert s.halted.is_set()
    assert s.message.startswith("agy blocks every prompt:")
    assert s.message == "agy blocks every prompt: three"


def test_the_first_halt_message_is_kept(monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    s = Streaks()
    s.failed("first")
    s.failed("second")
    assert s.halted.is_set()
    assert s.message == "agy keeps failing: second"
    s.failed("third")
    assert s.message == "agy keeps failing: second"
    s.blocked("fourth")
    assert s.message == "agy keeps failing: second"


def test_threads_failing_together_halt_once(monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 15)
    s = Streaks()
    barrier = threading.Barrier(4)

    def worker():
        barrier.wait()
        for _ in range(10):
            s.failed("x")

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert s.halted.is_set()
    assert s.message == "agy keeps failing: x"





def test_streaks_rescued_resets_only_blocked(monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 3)
    monkeypatch.setattr(ladder, "BLOCKED_LIMIT", 2)
    s = Streaks()
    s.failed("err 1")
    s.failed("err 2")
    s.rescued()
    assert not s.halted.is_set()
    s.failed("err 3")  # the failed count survived the rescue
    assert s.halted.is_set()

    s = Streaks()
    s.blocked("filter")
    s.rescued()
    s.blocked("filter")  # the blocked count went back to 0
    assert not s.halted.is_set()


def test_a_halt_keeps_the_tripping_call_as_its_diagnostics(monkeypatch):
    monkeypatch.setattr(ladder, "FAILED_LIMIT", 2)
    s = Streaks()
    s.failed("first", {"attempts": [{"reason": "first"}]})
    assert s.diagnostics is None
    s.failed("second", {"attempts": [{"reason": "second"}]})
    s.failed("third", {"attempts": [{"reason": "third"}]})
    assert s.diagnostics == {"attempts": [{"reason": "second"}]}


def test_a_blocked_halt_keeps_its_diagnostics(monkeypatch):
    monkeypatch.setattr(ladder, "BLOCKED_LIMIT", 1)
    s = Streaks()
    s.blocked("one", {"attempts": [{"reason": "one"}]})
    assert s.diagnostics == {"attempts": [{"reason": "one"}]}
