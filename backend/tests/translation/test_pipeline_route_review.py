"""Route review inside a whole run, started and continued through the API."""

from dataclasses import replace

import pytest

from app.db.models import JobEvent, ScriptFile
from app.translation.runners import Reply
from tests.api.test_continue_run import Draft, Fluency, Review, run  # noqa: F401  `run` is a fixture
from tests.repeat_helpers import add_script

FLAG = {"action": "flag", "note": "Who speaks?"}


def polish(text):
    return {"action": "rewrite", "text": text, "note": "n"}


def listed(runners):
    """Every call of the run in order: the runner's slot and the lines it was asked about."""
    calls = []
    for slot, runner in runners.items():
        def translate(req, on_retry=None, *, slot=slot, answer=runner.translate):
            calls.append((slot, list(req.line_ids)))
            return answer(req, on_retry)
        runner.translate = translate
    return calls


# --- the switch off, or on without routes ---

# Written down from a run of the code before Route review came into it.
CALLS = [
    ("draft", [1, 2]),  # the names of the two speakers
    ("draft", [1, 2]), ("draft", [3, 4]), ("draft", [5, 6]), ("draft", [7]), ("draft", [8, 9]), ("draft", [10]),
    ("review", [1, 2]), ("review", [3, 4]), ("review", [5, 6]), ("review", [7]), ("review", [8, 9]), ("review", [10]),
    ("fluency", [1, 3]), ("fluency", [4, 5]), ("fluency", [6, 7]), ("fluency", [8, 9]), ("fluency", [10]),
    ("autofix", [1, 10]),
    ("review", [9, 10]),
    ("escalate", [1, 2]),
]
LOG = [
    ("draft", "Run started"),
    ("draft", "Naming 2 speakers"),
    ("draft", "Could not name 2 speakers (no usable reply). Drafting goes on."),
    ("draft", "Draft: 10 lines, 6 chunks of up to 2 lines"),
    *[("draft", f"Translated {count} lines") for count in (2, 2, 2, 1, 2, 1)],
    ("review", "Review: 10 lines, 6 chunks of up to 2 lines"),
    ("review", "Flagged #2"),
    ("review", "Review: 10 lines, 9 kept, 0 rewritten, 0 restored, 1 flagged"),
    ("fluency", "Fluency: 9 lines, 5 chunks of up to 2 lines"),
    ("fluency", "Rewrote #9"),
    ("fluency", "Fluency: 9 lines, 8 kept, 1 rewritten, 0 flagged"),
    ("autofix", "Auto-fix: 2 lines with QC issues, 1 chunk"),
    ("autofix", "Kept #1 as it was"),
    ("autofix", "Repaired #10: Japanese left"),
    ("autofix", "Auto-fix: 2 lines, 1 repaired (1 now clean), 1 kept as they were"),
    ("review", "Re-review: 2 lines, 1 chunk"),
    ("review", "Re-review: 2 lines, 2 kept, 0 rewritten, 0 restored, 0 flagged"),
    ("escalate", "Escalate: 2 lines, 1 chunk"),
    ("escalate", "Flagged #1"),
    ("escalate", "Flagged #2"),
    ("escalate", "Escalate: 2 lines, 0 kept, 0 rewritten, 2 flagged, 0 blocked"),
    ("draft", "Accepted 8 lines"),
]
STRIP = [("draft", 10, 10), ("review", 10, 10), ("fluency", 9, 9), ("qc", 10, None), ("autofix", 2, 2),
         ("rereview", 2, 2), ("escalate", 2, 2)]


class DraftLeavingJapanese(Draft):
    """Line 10 comes back untranslated, so Auto-fix has something to repair."""

    def translate(self, req, on_retry=None):
        result = super().translate(req, on_retry)
        return replace(result, replies={**result.replies, **({10: Reply("終わり", None)} if 10 in req.line_ids else {})})


@pytest.mark.parametrize("switch, has_routes", [(None, False), (False, True), (True, False)],
                         ids=["never set", "switch off", "no routes"])
def test_without_the_switch_or_without_routes_a_run_is_the_one_it_was(run, switch, has_routes):  # noqa: F811
    with run.ctx.Session() as db:
        add_script(db, "nana_a_01.ks", ["彼女は笑った。", "雨が降る。", "終わり。"])
        scripts = [file_id for (file_id,) in db.query(ScriptFile.id)]
    routes = [{"name": "Nana", "before": [], "scripts": scripts}] if has_routes else []
    if switch is not None:
        assert run.client.patch(f"/api/projects/{run.slug}", json={"route_review": switch, "routes": routes}).is_success
    fluency = Fluency({9: polish("It rains.")})
    calls = listed(run.use(draft=DraftLeavingJapanese(), review=Review({2: FLAG}), fluency=fluency))
    jid = run.start()
    assert calls == CALLS
    with run.ctx.Session() as db:
        events = db.query(JobEvent).filter(JobEvent.kind.not_in(("reply", "context", "chunk_sent", "qc")))
        assert [(event.stage, event.message) for event in events.order_by(JobEvent.id)] == LOG
    job = run.job(jid)
    assert job["status"] == "done"
    assert [(s["key"], s["done"], s["total"]) for s in job["stages"]] == STRIP
