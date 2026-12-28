# Route review on API and agy runners

Owner, 2026-12-28: "build agy and api, for api use vertex deepseek". Extends `2026-12-28-route-review-design.md`, which
allowed only Codex. Everything it does not name stays as built.

## What changes

- **Runner:** the project's Review runner, of any type. With Review off, a start or Continue that would read a route
  answers 409 with "Route review needs a Review runner."
- **One interface.** The stage talks to a session with `check_idle`, `translate` and `close`. `_open_session` in
  `route_stage.py` picks the class by the runner's type.
- **API** (`route_api_session.py`): we hold the conversation and send all of it again with each message. A message and
  its answer join it only when the answer could be read. On OpenRouter the call carries a `session_id`, one per
  conversation, which keeps it with one provider and so with that provider's prompt cache.
- **agy** (`route_agy_session.py`): one `agy acp` process and one ACP session per route, open until the route ends, so
  the 30,000-character limit of the command line does not apply. This is the session part of
  `2026-12-21-agy-acp-runner-design.md`; its app-wide switch is not built.
  - A prompt over 150,000 bytes goes out in parts, each but the last asking for "OK" only. Measured on 2026-12-28: agy
    cuts off what stands past about 191,500 bytes of one prompt and says nothing, also when the text is split into
    several blocks of one prompt; two prompts in one session arrive whole. A part agy refuses, or answers with nothing,
    fails the message, so a route is never read without its rules or its story.
  - Always the bare agent, whatever the Custom agent switch says: ACP takes no `--settings`, so agy's own agent could use
    tools. Also mode `default`, every permission request refused, and the process killed at the first tool call.
  - A timeout, a crash or a block ends the conversation. When it had answered a message, the stage plans a new session
    with the story so far; when it had not, the next try opens it again, and the rule "once more, then the route is left
    to the other stages" ends it.
- **Content guard:** the guard of the Review runner's CLI decides which lines the stage takes. An API runner has none.
- **Codex's own 4,400 tokens** count only for a Codex session.

## Not built

- A check of the model's context size. A start can hold 100,000 tokens and a session about 80,000 more; DeepSeek V4.1
  Flash takes 1,000,000. A model that takes less refuses the call, and the route goes to Review as before.
- Other size rules for cheap runners: a session still needs about 90 lines to check.

## Done when

- The stage runs a whole route on each of the three types in tests, with a failure, a Stop and a lost process.
- agy: a probe on the Windows box sends several messages in one session, one of them longer than 32,766 characters.
- DeepSeek: read on copies against the lines with known errors, and the numbers told to the owner.
