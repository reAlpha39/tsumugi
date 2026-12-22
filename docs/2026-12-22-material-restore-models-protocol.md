# Material-only restore rule on other Review models: protocol

Frozen before the first call. It repeats `docs/2026-12-22-material-restore-protocol.md` with the same frozen requests (`.superpowers/material-restore/requests.json`), both arms, two repeats and the same scoring, on three more models:

- `vertex-gemini-3.8-flash` (OpenRouter, saved runner)
- `vertex-deepseek-4.1-flash` (OpenRouter, saved runner)
- `gemini-helium-medium` through agy (not a saved runner; the saved agy timeout and settings)

At most 68 answered calls per model. A failed call is tried again up to two times; a call that still fails is reported as unanswered.

**Gates, per model, all required:** G0 every call answered; G1 the material rule catches at least as many planted errors as today's rule, less 2; G2 none is missed in both repeats by the material rule and caught at least once by today's; G3 today's rule undoes at least 6 answers on the "keep" lines; G4 the material rule undoes at most half as many.

A model that fails G1 or G2 keeps today's rule. A model that passes those and fails only G3 is safe but has little to gain.

**Limit.** The "keep" lines were chosen because Gemini's re-review undid them, so today's rule looks worse on Gemini models here than on average lines.
