# OpenRouter batch fixtures (B1 probe, 2026-10-29)

Real replies recorded with the owner's OpenRouter key (scrubbed: no key, no Authorization,
no account ids). Runner: `deepseek-4-1-1017`, model `@preset/deepseek-4-1-1017-tl`.

## Incomplete: no `completed.json`

The probe batch `batch-1793260180-QMDg1Gf5Q3gQp19v6sX6` (3 requests, tiny prompts, provider
"Sail Research", `completion_window` "24h") was still `in_progress` with
`request_counts {total 3, completed 0, failed 0}` after 26 minutes of polling every 30 s
(created 14:49 local, last poll 15:15). So the result entry shape, the error entry shape,
per-result `usage.cost`, the batch-level usage key and the `completed` status string are
NOT recorded. `delete.json` is the 409 for a batch that is not finished. Re-poll
`GET /batches/{id}` later and add `completed.json`; do not guess those shapes.

## Answers that were recorded

- **Does the plain chat reply carry `usage.cost`?** Yes, with no `"usage": {"include": true}`
  (`chat_reply.json`: `usage.cost` 2.69e-05, plus `cost_details`). Sending `include: true`
  (`chat_reply_usage_include.json`) changes nothing in the shape. The costs differ only
  because of prompt-cache hits (512 vs 1024 cached tokens).
- **The preset cannot be batched.** `POST /batches` with `model: "@preset/..."` returns 400
  `Model '@preset/deepseek-4-1-1017-tl' does not have a :batch endpoint.`
  (`create_preset_error.json`). The underlying model that the chat call reported,
  `deepseek/deepseek-v4.1-flash-1017`, is refused the same way (`create_flash_error.json`).
- **A batch needs a model id ending in `:batch`.** `GET /api/v1/models` lists these ids,
  about 70 of them (e.g. `deepseek/deepseek-v4.1-flash:batch`, `google/gemini-3.8-flash:batch`).
  `deepseek/deepseek-v4.1-flash:batch` was accepted (`create.json`, HTTP 202), used as both
  the batch-level `model` and each request's `body.model`. The reply's `model` is the
  canonical slug `deepseek/deepseek-v4.1-flash-20260910` (no suffix). The `:batch` model's
  pricing is 5e-8 prompt and 1.5e-7 completion per token. The chat call on the preset showed about 1,040 prompt tokens for a 15-token prompt, so the
  preset adds prompt text; a batch on the plain model will not carry it (not tested).
- **Create request that worked:** `{"endpoint": "/v1/chat/completions", "model": M,
  "requests": [{"custom_id": "1", "body": {model, messages, max_tokens, response_format}}, ...]}`.
  Note the third request was deliberately invalid (`max_tokens` 10000000); create still
  accepted the whole batch (`request_counts.total` 3), so that request's error shows only in
  the results, which we did not get.
- **Create reply:** `id` `batch-<epoch>-<random>`, `object` "batch", `endpoint`, `model`,
  `completion_window`, `status` "validating", `created_at`, `finalized_at` null, `provider`,
  `expires_at` null, `request_counts {total, completed, failed}`, `usage` null,
  `results` null, `error` null.
- **Progress field:** `request_counts.total / completed / failed`. They stayed 3 / 0 / 0
  for 26 minutes (no partial progress while in_progress).
- **Status strings seen:** `validating` (create reply), `in_progress`. From the 409 text the
  terminal ones are `completed`, `failed`, `expired`, `cancelled` (only the 409 text, not seen).
- **DELETE** of a non-finished batch: 409 `Only completed, failed, expired, or cancelled
  batches can be deleted. Wait for the batch to finish and try again.` (`delete.json`).
  The shape of a successful DELETE is not recorded.
