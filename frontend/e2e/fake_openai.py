"""A stand-in for an OpenAI-compatible endpoint: every line comes back as "EN <id>", without its [[Tn]] tokens."""

import json
import re

import uvicorn
from fastapi import FastAPI, Request

LINES_MARKER = "Translate these lines:\n"

app = FastAPI()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


def assistant_reply(messages: list) -> dict:
    """The assistant chat: one search_lines call for a user message, then an answer naming a line the search found."""
    last = messages[-1]
    if last["role"] == "tool":
        line_id = re.search(r'"id":\s*(\d+)', last["content"]).group(1)
        message = {"role": "assistant", "content": f"Found it: #{line_id}."}
        finish = "stop"
    else:
        call = {"id": "call_1", "type": "function", "function": {"name": "search_lines", "arguments": '{}'}}
        message = {"role": "assistant", "content": None, "tool_calls": [call]}
        finish = "tool_calls"
    return {
        "choices": [{"message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20},
    }


@app.post("/v1/chat/completions")
async def chat(request: Request) -> dict:
    body = await request.json()
    if "tools" in body:
        return assistant_reply(body["messages"])
    user = next(m["content"] for m in body["messages"] if m["role"] == "user")
    review_marker = "Lines to review:\n"
    if review_marker in user:
        start = user.index(review_marker) + len(review_marker)
        lines, _ = json.JSONDecoder().raw_decode(user, start)
        reply = {line["id"]: {"action": "keep", "note": f"fake review note {line['id']}"} for line in lines}
    elif LINES_MARKER in user:
        start = user.index(LINES_MARKER) + len(LINES_MARKER)
        lines, _ = json.JSONDecoder().raw_decode(user, start)
        reply = {line["id"]: {"text": f"EN {line['id']}", "note": f"fake note {line['id']}"} for line in lines}
    else:
        reply = {"1": "Speaker"}
    return {
        "choices": [{"message": {"role": "assistant", "content": json.dumps(reply)}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20},
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8799)
