"""OpenRouter's batch endpoint (POST/GET/DELETE /batches): submit chat-completion bodies, poll, read raw results."""

import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass

import httpx

from app.core.config import RunnerConfig
from app.translation.runners import RunnerError, _valid_cost, redact, send_with_retry

BATCH_SUFFIX = ":batch"
CHAT_ENDPOINT = "/v1/chat/completions"


@dataclass(frozen=True)
class Submitted:
    id: str
    custom_ids: tuple[str, ...]


class BatchError(RunnerError):
    """fatal: the request itself was refused (4xx, such as 402 or 400): retrying will not help.
    submitted: batches a split submit had already created (and that are billed) before this error."""

    def __init__(
        self, message: str, *, fatal: bool = False, status: int | None = None, submitted: tuple[Submitted, ...] = ()
    ) -> None:
        super().__init__(message)
        self.fatal = fatal
        self.status = status
        self.submitted = submitted


@dataclass(frozen=True)
class BatchState:
    status: str
    done: int | None  # completed + failed requests
    total: int | None
    results: list[dict] | None  # the raw `results` entries; parsing them is the caller's job
    cost: float | None  # USD, batch-level usage.cost
    error: str | None


def _make_error(message: str, status: int | None) -> BatchError:
    return BatchError(message, fatal=status is not None and 400 <= status < 500, status=status)


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


class BatchClient:
    def __init__(
        self,
        config: RunnerConfig,
        api_key: str | None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._config = config
        self._api_key = api_key
        self._transport = transport
        self._sleep = sleep
        self._clock = clock
        # /batches refuses a model id without the suffix (a preset or a plain slug returns 400)
        model = config.model
        self.model = model if model.endswith(BATCH_SUFFIX) else model + BATCH_SUFFIX

    @contextmanager
    def _client(self):
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        with httpx.Client(
            base_url=self._config.base_url.rstrip("/"),
            headers=headers,
            timeout=self._config.timeout_s,
            transport=self._transport,
        ) as client:
            yield client

    def _send(self, client: httpx.Client, method: str, path: str, body: dict | None = None) -> httpx.Response:
        response, _, _ = send_with_retry(
            client,
            method,
            path,
            body,
            api_key=self._api_key,
            on_retry=None,
            sleep=self._sleep,
            clock=self._clock,
            make_error=_make_error,
        )
        return response

    def _json(self, response: httpx.Response) -> dict:
        try:
            data = response.json()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise BatchError(f"unreadable reply: {redact(response.text, self._api_key)}")
        return data

    def submit(self, bodies: list[tuple[str, dict]]) -> list[Submitted]:
        """One POST, or several when the server answers 413: the list is halved until each part fits."""
        if not bodies:
            return []
        with self._client() as client:
            return self._submit(client, bodies)

    def _submit(self, client: httpx.Client, bodies: list[tuple[str, dict]]) -> list[Submitted]:
        payload = {
            "endpoint": CHAT_ENDPOINT,
            "model": self.model,
            "requests": [{"custom_id": cid, "body": {**body, "model": self.model}} for cid, body in bodies],
        }
        try:
            response = self._send(client, "POST", "/batches", payload)
        except BatchError as e:
            if e.status != 413 or len(bodies) < 2:
                raise
            mid = len(bodies) // 2
            first = self._submit(client, bodies[:mid])
            try:
                return first + self._submit(client, bodies[mid:])
            except BatchError as failed:
                failed.submitted = (*first, *failed.submitted)
                raise
        batch_id = self._json(response).get("id")
        if not isinstance(batch_id, str) or not batch_id:
            raise BatchError("reply has no batch id")
        return [Submitted(batch_id, tuple(cid for cid, _ in bodies))]

    def get(self, batch_id: str) -> BatchState:
        with self._client() as client:
            data = self._json(self._send(client, "GET", f"/batches/{batch_id}"))
        counts = data.get("request_counts")
        counts = counts if isinstance(counts, dict) else {}
        completed, failed = _count(counts.get("completed")), _count(counts.get("failed"))
        done = None if completed is None and failed is None else (completed or 0) + (failed or 0)
        usage = data.get("usage")
        results = data.get("results")
        error = data.get("error")
        if isinstance(error, dict):
            error = error.get("message") or str(error)
        return BatchState(
            status=str(data.get("status") or ""),
            done=done,
            total=_count(counts.get("total")),
            results=results if isinstance(results, list) else None,
            cost=_valid_cost(usage.get("cost")) if isinstance(usage, dict) else None,
            error=redact(str(error), self._api_key, 1000) if error else None,
        )

    def delete(self, batch_id: str) -> None:
        try:
            with self._client() as client:
                self._send(client, "DELETE", f"/batches/{batch_id}")
        except BatchError as e:  # 409: the batch has not finished; ask again later
            if e.status == 409:
                raise BatchError(str(e), fatal=False, status=409) from e
            raise
