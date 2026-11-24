# Structured output on API runners

Date: 2026-11-24. Size: small part, backend plus one runner-editor checkbox. Owner's request: "add structured output support to the api runner", "go, also make it optional".

## Intent

An API runner can send each request's reply shape as a JSON schema (`response_format: {"type": "json_schema", ...}`), so a provider that supports it constrains the reply to that shape instead of only being asked for JSON. Today `ApiRunner._payload` sends `{"type": "json_object"}` when JSON mode is on, and the shape lives only in the prompt text.

## Goals, non-goals, anti-goals

- Goal: a per-runner **Structured output** setting, off by default, that sends a schema for every request a pipeline run makes: Draft, Auto-fix (with its overflow retry), Review and re-review, Fluency, Escalate, the pipeline Judge, and speaker naming.
- Non-goals (this part): Reference requests (glossary, character and style proposals), the Scan judges (glossary, older-flag suggestion, character style), the term audit and its judge, Assistant chat and agent extraction. They keep sending `json_object` with the setting on, and are part 2 (the AI Studio plan's tasks B3a and B3b). agy ignores the schema.
- Anti-goals: no change to any prompt text, template or budget, on or off; the setting off sends exactly today's body (byte parity, batch included); a schema never asks for a field the parser does not read, never forces content: a field some action needs (`text`, `note`, the verdict's `when_note` and `suggestion`) is required but may be empty, because a constrained decoder may leave an optional property out, and `term_notes`, `ask` and `new_form` stay optional, and never names a line the request does not hold.

## Approaches

- **A. Schema on the request, built by each builder (picked).** `ChunkRequest` gains `response_schema: str | None` (JSON text, so the frozen request stays hashable), set by each request builder from what it already knows (line ids, judge on or off, restore allowed, matched glossary entries). This is the AI Studio plan's Part B interface (`2026-11-24-ai-studio-web-runner-b-consumers.md`, B1 schema core, B2a, B2b), built now and reused by the Web runner later.
- B. Schema from the stage name inside `ApiRunner`. Dropped: the runner would need line ids, judge state and glossary entries it does not have, and the Web runner would need the same thing again.
- C. One generic "map of id to object" schema for every request. Dropped: it constrains nothing the tolerant parser does not already handle, and Gemini only emits declared properties, so `term_notes`, `ask` and `new_form` would disappear.

## Design

1. **Setting.** `RunnerConfig.structured_output: bool = False`. Saving runners refuses it on an agy runner or with JSON mode off (422, "structured output needs an API runner with JSON mode on"). The runner editor shows a "Structured output" checkbox under JSON mode for API runners, disabled while JSON mode is off, with a one-line hint: "Sends each reply's shape as a schema. Turn it off if the provider refuses it."
2. **Wire.** With JSON mode on, the setting on and a request carrying a schema, the body's `response_format` is `{"type": "json_schema", "json_schema": {"name": "reply", "schema": <schema>}}` (no `strict`: OpenAI-style strict mode makes every property required, which the optional fields cannot be). On an OpenRouter runner the direct call also sends `"provider": {"require_parameters": true}`, so OpenRouter routes only to providers that honour every parameter in the body; an OpenRouter batch body leaves `provider` out (unverified on `/batches`). Any other case sends today's body. A 400 or 404 (OpenRouter's answer when no provider honours every parameter) while a schema was sent appends "(structured output is on for this runner; turn it off if the provider refuses the schema)" to the error.
3. **Guard.** Before sending a schema, `ApiRunner` checks its top-level keys equal `str(id)` for `req.line_ids`, in order; a mismatch is a builder bug and raises `RunnerError` with no HTTP call. Pipeline pieces (ladder splits, the missing-id resend, the overflow retry) are rebuilt through the builders, and a fallback call sends the same request, so they carry the right schema; Escalate's context trimming keeps its one id.
4. **Schemas** (`app/translation/response_schemas.py`, the Part B helper names): `numbered_schema(ids, item)` (an object whose properties are the ids, all required, no `additionalProperties`), `map_schema(keys, value)` (refuses an empty key set), `schema_text(schema)`. Items mirror the parsers:
   - Draft: `text` (required), `note` (required, may be empty), optional `term_notes` mapping the chunk's matched glossary entry ids to strings, left out when no entry matches.
   - Auto-fix: `text`, `note`.
   - Review: `action` enum keep, rewrite, flag (plus restore, since every Review request allows it), `text` and `note` required (either may be empty), optional `ask` when the Judge is on.
   - Fluency and Escalate: `action` enum keep, rewrite, flag, `text` and `note` required (either may be empty), and with the Judge on optional `ask`, with it off optional `new_form` (`entry`, `form`, `reason`).
   - `ask`: `entry` integer, `options` an array of `text`, `form`, `reason` (required) and optional `make_flexible` boolean.
   - Pipeline Judge: `text` (the reason) and `verdict` with `entry`, `pick`, `action` enum add, make_flexible, suggest, none, `when_note` and `suggestion` (required, may be empty), optional `entry`.
   - A request with no lines gets no schema (an empty object schema has been refused by Gemini).
   - Speaker naming: a string per numbered label.
5. **Amendments.** AI Studio spec section 8.1 "API and agy ignore this metadata" becomes "agy ignores it; an API runner sends it when its Structured output setting is on". Part B's B1 schema core, B2a and B2b note that this part built the schema helpers and builder schemas; the Web runner work in B1 remains.

## Left to the builder

Which module computes Draft's matched entry ids (reuse the `glossary_block` match, not a second rule); test layout.

## Field check (Windows box, owner's runners)

With Structured output on: one file through Draft, Review and Fluency on `deepseek-4-1-1017` (OpenRouter) and on `vertex-gemini-3.8-flash`, at each runner's real `chunk_size`; replies parse, nothing new fails, and the logs show no 400. A runner with `reasoning` set: no "no endpoints" error from `require_parameters`. One OpenRouter batch Draft with a schema completes. Turn it off again and the next request's body is today's.
