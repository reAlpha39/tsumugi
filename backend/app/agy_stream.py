"""agy's `--output-format stream-json` lines, as short log messages. Each line is one JSON event; the ones this module
knows (tool calls, their output, agent turns) become one readable line plus an optional `detail` the log shows under
it. agy sends no text of the agent's own, only its steps, so a tool call is the closest thing to a decision: it gets
kind `tool`, a decision kind, and the rest `output`. Anything else is kept as it came."""

import json

DETAIL_MAX = 4000
QUIET_STEPS = {"user_input", "system_message"}  # no content worth a row
ARG_KEYS = ("CommandLine", "Path", "query")  # the one parameter that says what a tool call does


def describe(line: str) -> tuple[str, str, dict | None] | None:
    """(kind, message, data) for a line, None for a line with nothing to read. Parse it whole: a cut line is not JSON."""
    try:
        event = json.loads(line)
    except ValueError:
        return "output", line, None
    if not isinstance(event, dict):
        return "output", line, None
    if event.get("event") == "init":
        return None
    if event.get("event") == "result" and isinstance(event.get("result"), dict):
        return _result(event["result"])
    step = event.get("step_update")
    if event.get("event") != "step_update" or not isinstance(step, dict):
        return "output", line, None
    kind = step.get("step_type")
    if kind in QUIET_STEPS:
        return None
    if kind == "agent_response":
        return "output", _turn(step), None
    if kind == "tool":
        return _tool(step)
    return "output", line, None


def _result(result: dict) -> tuple[str, str, dict | None]:
    """agy's last line: how the run ended, with the agent's closing reply folded under it."""
    reply = str(result.get("response") or "").strip()
    return "output", f"Agent finished: {result.get('status', 'unknown')}", {"detail": reply[:DETAIL_MAX]} if reply else None


def _turn(step: dict) -> str:
    usage = step.get("usage") or {}
    parts = [f"{usage.get('input_tokens', 0)} tokens in", f"{usage.get('output_tokens', 0)} out"]
    if usage.get("thinking_tokens"):
        parts.append(f"{usage['thinking_tokens']} thinking")
    return f"Agent turn, {step.get('duration_seconds', 0):.1f} s: {', '.join(parts)}"


def _tool(step: dict) -> tuple[str, str, dict | None]:
    info = step.get("tool_info") or {}
    name = step.get("tool_name") or info.get("name") or "tool"
    state = step.get("state")
    if state == "ACTIVE":
        return "tool", *_call(name, info.get("parameters") or {})
    head = name
    if state == "DONE" and "duration_seconds" in step:
        head = f"{name} done in {step['duration_seconds']:.1f} s"
    elif state != "DONE":
        head = f"{name} {str(state).lower()}"
    return "output", *_first_line(head, str(info.get("output", "")))


def _call(name: str, parameters: dict) -> tuple[str, dict | None]:
    arg = next((str(parameters[key]) for key in ARG_KEYS if key in parameters), None)
    if arg is None:
        arg = ", ".join(f"{key}={value}" for key, value in parameters.items())
    first, *rest = arg.strip().splitlines() or [""]
    if not rest:
        return f"{name}: {first}", None
    return f"{name}: {first} …", {"detail": arg.strip()[:DETAIL_MAX]}


def _first_line(head: str, text: str) -> tuple[str, dict | None]:
    text = text.strip()
    first = next((row.strip() for row in text.splitlines() if row.strip()), "")
    message = f"{head}: {first}" if first else head
    return message, ({"detail": text[:DETAIL_MAX]} if text != first else None)
