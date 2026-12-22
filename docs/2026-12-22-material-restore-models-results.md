# Material-only restore rule on other Review models: results

Protocol: `docs/2026-12-22-material-restore-models-protocol.md`. Records and scoring in `.superpowers/material-restore-models/` (git-ignored). "Other lines undone" counts every line without a planted error.

| Model | Rule | Calls answered | Planted errors caught | Other lines undone | Output tokens |
|---|---|---|---|---|---|
| `vertex-gemini-3.8-flash` | today's | 34 of 34 | 58 of 58 | 11 of 110 | 43,059 |
| | material-only | 34 of 34 | 58 of 58 | 1 of 110 | 29,955 |
| `vertex-deepseek-4.1-flash` | today's | 33 of 34 | 57 of 57 | 15 of 108 | 63,159 |
| | material-only | 34 of 34 | 57 of 58 | 5 of 110 | 52,289 |
| `gemini-helium-medium` (agy) | today's | 22 of 34 | 35 of 35 | 28 of 66 | 40,988 |
| | material-only | 22 of 34 | 35 of 35 | 3 of 66 | 33,322 |

- **Gemini 3.8 Flash:** G1, G2 and G4 pass. G3 misses by one (today's rule undid 5 "keep" answers, the bar was 6), so by the protocol the rule is safe here with little to gain.
- **DeepSeek 4.1 Flash:** G1 to G4 pass. It missed #2482 once in two tries. One call under today's rule came back with no usable line, so G0 is not met in full.
- **Gemini Helium:** incomplete, so no verdict. The agy account ran out of quota after 44 of 68 calls.

One request set from two games, planted errors written by a model, no h-scenes. Gemini 4 Hydrogen, which most projects use for Review, was not tested. The earlier Gemini failures (2026-11-24 and 2026-11-27) used differently worded rules.
