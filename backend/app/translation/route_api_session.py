"""Route review's conversation on an API runner. A chat API remembers nothing, so the conversation is held here and all
of it goes out again with each message; the provider's prompt cache is what makes that cheap."""

from dataclasses import replace
from uuid import uuid4

from app.translation.route_session import Conversation, joined
from app.translation.runners import ApiRunner, ChunkRequest, RetryHook, RunnerError, RunnerResult


class ApiRouteSession(Conversation):
    """One route's conversation. Used by one thread."""

    def __init__(self, runner: ApiRunner, start: str):
        super().__init__(runner)
        self._said = [{"role": "system", "content": start}]
        self._id = uuid4().hex

    def translate(self, req: ChunkRequest, on_retry: RetryHook | None = None) -> RunnerResult:
        """Sends the request as the next message. Without a usable answer the conversation stays as it was."""
        messages = [*self._said, {"role": "user", "content": joined(req)}]
        answer, result = self._runner.converse(messages, req, self._id, on_retry)
        try:
            replies = req.parse(answer, req.line_ids)
        except RunnerError as e:
            raise RunnerError(str(e), reason="failed", diagnostic_response=result.diagnostic_response,
                              diagnostic_reason=str(e)) from e
        self._said = [*messages, {"role": "assistant", "content": answer}]
        return replace(result, replies=replies, diagnostic_reason=None)
