"""A stand-in for an OpenAI-compatible endpoint: every line comes back as "EN <id>", without its [[Tn]] tokens."""

import json

import uvicorn
from fastapi import FastAPI, Request

LINES_MARKER = "Translate these lines:\n"

app = FastAPI()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/v1/chat/completions")
async def chat(request: Request) -> dict:
    body = await request.json()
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
