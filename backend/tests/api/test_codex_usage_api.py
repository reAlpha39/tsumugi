from datetime import datetime, timezone

from app.agy_usage import AgyUsageService
from app.codex_usage import parse_rate_limits

URL = "/api/settings/codex-usage"
NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
REPLY = {"rateLimitsByLimitId": {"codex": {"primary": {"usedPercent": 60, "windowDurationMins": 300, "resetsAt": 1798594430}}}}


def test_codex_usage_route_returns_snapshot(app, lan_client):
    calls = []
    app.state.settings = app.state.settings.model_copy(update={"codex_path": "codex"})
    app.state.codex_usage = AgyUsageService(lambda path: calls.append(path) or parse_rate_limits(REPLY), now=lambda: NOW)
    body = lan_client.get(URL).json()
    assert body["groups"][0]["name"] == "Codex" and body["groups"][0]["limits"][0]["remaining_percent"] == 40.0
    assert body["unset"] is False and calls == ["codex"]


def test_codex_usage_without_path(app, client):
    app.state.settings = app.state.settings.model_copy(update={"codex_path": None})
    body = client.get(URL).json()
    assert body["unset"] is True and body["groups"] == [] and body["error"] is None
