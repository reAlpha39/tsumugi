"""Test doubles shared by the pipeline, jobs API and script tests."""

from collections.abc import Callable, Iterable

from app.translation.context_evidence import CONTEXT_SYSTEM
from app.translation.runners import ChunkRequest, Reply, RunnerError, RunnerResult
from app.translation.speakers import SYSTEM_PREFIX
from tests.helpers.psb import build_psb


class FakeRunner:
    """Answers a chunk with `EN{id}` per line id. The speaker-naming call (its system text starts with SYSTEM_PREFIX)
    is answered from `names` (number -> name; no replies when it is None) and kept in `naming_requests`, so `requests`
    holds only the chunk requests."""

    author, name, model, max_concurrency = "api:fake", "fake", "fake-model", 2
    chunk_size = 30

    def __init__(self, drop=(), retries=0, names: dict[int, str] | None = None, naming_cost: float | None = None):
        self.drop, self.retries, self.names, self.naming_cost = set(drop), retries, names, naming_cost
        self.requests, self.naming_requests = [], []

    def translate(self, req, on_retry=None):
        naming = req.system.startswith(SYSTEM_PREFIX)
        (self.naming_requests if naming else self.requests).append(req)
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        if naming:
            names = self.names or {}
            replies = {i: Reply(names[i], None) for i in req.line_ids if i in names and i not in self.drop}
            return RunnerResult(replies, 100, 20, 5, "fake-model", self.naming_cost)
        else:
            replies = {i: Reply(f"EN{i}", f"note {i}") for i in req.line_ids if i not in self.drop}
        return RunnerResult(replies, 100, 20, 5, "fake-model")


class FlakyRunner(FakeRunner):
    """Fails call-by-call via a callback; answers like FakeRunner when the callback returns None."""

    def __init__(self, fail: Callable[[ChunkRequest, int], str | None], **kw):
        super().__init__(**kw)
        self.fail = fail

    def translate(self, req, on_retry=None):
        naming = req.system.startswith(SYSTEM_PREFIX)
        if naming:
            return super().translate(req, on_retry)
        self.requests.append(req)
        call_number = len(self.requests)
        reason = self.fail(req, call_number)
        if reason is not None:
            raise RunnerError(f"boom {call_number}", reason=reason, detail="raw text")
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        replies = {i: Reply(f"EN{i}", f"note {i}") for i in req.line_ids if i not in self.drop}
        return RunnerResult(replies, 100, 20, 5, "fake-model")


class PrepareRunner:
    """Test double for prepare jobs; returns answer(req) or raises if it returns a RunnerError. The Scan's
    speaker-naming call (its system text starts with SYSTEM_PREFIX) never reaches `answer`: it is kept in
    `naming_requests` (so `requests` holds only the Scan's own batches) and answered from `names` (number -> name;
    no replies, which leaves every tag unnamed, when it is None) or raises `naming_error`. The Context request
    (CONTEXT_SYSTEM) is kept apart the same way, in `context_requests`, and answered by `context` (default: a usable
    premise)."""

    author, name, model = "api:fake", "fake", "fake-model"
    chunk_size = 30

    def __init__(
        self,
        answer: Callable[[ChunkRequest], dict[int, Reply] | RunnerError],
        max_concurrency: int = 1,
        cost: float | None = None,
        names: dict[int, str] | None = None,
        naming_error: RunnerError | None = None,
        context: Callable[[ChunkRequest], dict[int, Reply] | RunnerError] | None = None,
    ):
        self.answer = answer
        self.context = context or (lambda req: {1: Reply("A premise.", "from the samples")})
        self.context_requests: list[ChunkRequest] = []
        self.cost = cost
        self.max_concurrency = max_concurrency
        self.names, self.naming_error = names, naming_error
        self.requests: list[ChunkRequest] = []
        self.naming_requests: list[ChunkRequest] = []

    def translate(self, req: ChunkRequest, on_retry=None) -> RunnerResult:
        if req.system.startswith(SYSTEM_PREFIX):
            self.naming_requests.append(req)
            if self.naming_error is not None:
                raise self.naming_error
            names = self.names or {}
            return RunnerResult({i: Reply(names[i], None) for i in req.line_ids if i in names}, 100, 20, 5, "fake-model")
        if req.system == CONTEXT_SYSTEM:
            self.context_requests.append(req)
            result = self.context(req)
        else:
            self.requests.append(req)
            result = self.answer(req)
        if isinstance(result, RunnerError):
            raise result
        return RunnerResult(result, 100, 20, 5, "fake-model", self.cost)


class FakeReviewRunner:
    """Test double for review stage; answers {"action": "keep"} per id unless
    actions[id] gives {"action", "text", "note"}; records requests."""

    author, name, model, max_concurrency = "api:fake", "fake-review", "fake-review-model", 2
    chunk_size = 30

    def __init__(
        self,
        actions: dict[int, dict] | None = None,
        *,
        drop: Iterable[int] = (),
        retries: int = 0,
        fail: Callable[[ChunkRequest, int], str | None] | None = None,
    ):
        self.actions = actions or {}
        self.drop = set(drop)
        self.retries = retries
        self.fail = fail
        self.requests: list[ChunkRequest] = []

    def translate(self, req: ChunkRequest, on_retry=None) -> RunnerResult:
        self.requests.append(req)
        if self.fail is not None:
            reason = self.fail(req, len(self.requests))
            if reason is not None:
                raise RunnerError(f"boom {len(self.requests)}", reason=reason, detail="raw text")
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        replies: dict[int, Reply] = {}
        for i in req.line_ids:
            if i in self.drop:
                continue
            act = self.actions.get(i)
            if act is not None:
                action = act.get("action", "keep")
                text = act.get("text", "")
                note = act.get("note")
                extra = {k: v for k, v in act.items() if k not in ("text", "note")}  # "ask", "new_form" pass through
            else:
                action = "keep"
                text = ""
                note = None
                extra = {}
            replies[i] = Reply(text, note, extra={**extra, "action": action})
        return RunnerResult(replies, 100, 20, 5, self.model)


class FakeFluencyRunner(FakeReviewRunner):
    """Test double for fluency stage; inherits FakeReviewRunner with fluency runner name and model."""

    name, model = "fake-fluency", "fake-fluency-model"


class FakeEscalateRunner(FakeReviewRunner):
    """Test double for escalate stage; inherits FakeReviewRunner with escalate runner name and model. Its default
    answer is a keep with no note."""

    name, model = "fake-escalate", "fake-escalate-model"


def fake_scn(entries: list[dict]) -> bytes:
    """A real `.scn` holding the entries: one scene, each line laid out as the games' own."""
    texts = []
    for entry in entries:
        message = entry["message"].replace("\r\n", "\\n")
        texts.append([entry.get("name"), [[None, message, len(message), message, message]], None, 0, {}])
    return build_psb({"scenes": [{"texts": texts}]})
