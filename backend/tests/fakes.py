"""Test doubles shared by the pipeline and jobs API tests."""

from app.translation.runners import Reply, RunnerResult


class FakeRunner:
    author, name, model, max_concurrency = "api:fake", "fake", "fake-model", 2

    def __init__(self, drop=(), retries=0):
        self.drop, self.retries, self.requests = set(drop), retries, []

    def translate(self, req, on_retry=None):
        self.requests.append(req)
        for a in range(1, self.retries + 1):
            if on_retry:
                on_retry(a, 1, "429")
        replies = {i: Reply(f"EN{i}", f"note {i}") for i in req.line_ids if i not in self.drop}
        return RunnerResult(replies, 100, 20, 5, "fake-model")
