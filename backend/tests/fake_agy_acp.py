"""Stands in for `agy acp`: JSON-RPC lines on stdin and stdout. Takes a folder as its argument: `steps.json` holds what
each prompt does, in order over all processes; what came in is added to `seen.jsonl`."""

import json
import sys
import time
from pathlib import Path

folder = Path(sys.argv[1])
steps_file, seen_file = folder / "steps.json", folder / "seen.jsonl"


def send(message):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
    sys.stdout.flush()


def update(**what):
    send({"method": "session/update", "params": {"sessionId": "s1", "update": what}})


def say(text):
    update(sessionUpdate="agent_message_chunk", content={"type": "text", "text": text})


def next_step():
    steps = json.loads(steps_file.read_text(encoding="utf-8")) if steps_file.exists() else []
    if steps:
        steps_file.write_text(json.dumps(steps[1:]), encoding="utf-8")
    return steps[0] if steps else {}


opening = json.loads((folder / "opening.json").read_text(encoding="utf-8")) if (folder / "opening.json").exists() else {}
print("agy is starting", flush=True)  # not JSON
for line in sys.stdin:
    message = json.loads(line)
    with seen_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**message, "argv": sys.argv[2:], "cwd_files": sorted(
            str(p.relative_to(Path.cwd())) for p in Path.cwd().rglob("*") if p.is_file())}) + "\n")
    method, number = message.get("method"), message.get("id")
    if method is None:  # an answer to a request of ours
        continue
    if method in opening.get("errors", {}):
        send({"id": number, "error": {"code": -32000, "message": opening["errors"][method]}})
    elif method == "session/new":
        send({"id": number, "result": {"sessionId": "s1", "modes": {"currentModeId": opening.get("mode", "default")}}})
    elif method == "session/prompt":
        step = next_step()
        if step.get("exit"):
            print("agy crashed", file=sys.stderr, flush=True)
            sys.exit(3)
        if step.get("hang"):
            time.sleep(600)
        if step.get("flood"):
            for _ in range(5000):
                update(sessionUpdate="agent_thought_chunk", content={"type": "text", "text": "x" * 200})
                print("noise " * 20, file=sys.stderr)
        if step.get("ask"):
            send({"id": 900, "method": "session/request_permission", "params": {}})
            send({"id": 901, "method": "fs/read_text_file", "params": {}})
        if step.get("tool"):
            update(sessionUpdate="tool_call", title="run_command")
            time.sleep(600)
        if step.get("echo"):  # the prompt as it is, and as two kinds of JSON hold it
            text = message["params"]["prompt"][0]["text"]
            step["error"] = f"bad request: {text} {json.dumps(text)} {json.dumps(text, ensure_ascii=False)}"
        if step.get("error"):
            send({"id": number, "error": {"code": -32603, "message": step["error"], "data": step.get("data")}})
            continue
        text = step.get("reply", "{}")
        for start in range(0, len(text), 7):
            say(text[start:start + 7])
        usage = {"inputTokens": 40, "outputTokens": 5, "cachedReadTokens": 60, "thoughtTokens": 2}
        send({"id": number, "result": {"stopReason": step.get("stop", "end_turn"), "usage": usage}})
    else:
        send({"id": number, "result": {}})
