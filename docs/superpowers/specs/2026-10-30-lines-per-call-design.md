# Lines per call and the runner card (R2)

**Design Specification**
**Date:** 2026-10-30
**Status:** Approved by the owner, 2026-10-30 ("lgtm"). Direction approved by the owner, 2026-10-30: a chunk size per runner for small models such as bilibili's Index-Translate ("bilibili api cannot support many chunk"); the mockup was approved step by step ("lgtm"): Lines per call next to Parallel, a stacked card for a compact window, the remove button in a card header, JSON mode on its own row with the hint "Asks for a JSON reply. Turn it off if replies fail or come back short.", and the Kind label `AGY` (the stored value and every other text stay `agy`).
**Extends:** the runner key spec (`2026-10-28-runner-key-in-form-design.md`), the compact layout spec (`2026-10-29-compact-layout-design.md`), the agy hardening spec (`2026-10-24-agy-hardening-design.md`) and the fallback runner spec (`2026-10-30-fallback-runner-design.md`). Everything not mentioned here stays as those say.

---

## 1. Intent

Every stage of Run pipeline sends 30 lines per request (`CHUNK_SIZE` in `translation/chunker.py`), whatever the runner. That suits agy, whose first call carries about 24K tokens of overhead, and large models. It does not suit a small translation model: Index-Translate mirrors the request list and, with JSON mode on, its server stops after the first object, so a 30-line request comes back with one or a few lines. Today the pipeline then retries every left-out line in one request, which comes back short again, and the rest fail as `MISSING_ERROR`.

This part lets each runner set how many lines go in one request, splits left-out lines the way a failed chunk is split, and tidies the runner card so the new field fits a compact window.

### 1.1 Goals

1. A runner sets its **Lines per call** (1 to 100, default 30); every chunked stage uses its own runner's value.
2. Lines a runner leaves out of its reply are split in halves and sent again until each part is answered or is one line.
3. The runner card reads in one row when there is room and stacks when there is not, at every width the layout sweep covers.
4. A project whose runners keep the default behaves as today, except for the left-out-lines path (goal 2) and the wording of the stage line.

### 1.2 Non-goals

- Changing Escalate: it stays one line per call (`ESCALATE_CHUNK_SIZE`).
- Changing the history and preview sizes (10 before, 3 after) or the blocked ladder.
- Shrinking the chunk on its own when lines go missing. The owner knows which runner is weak; an explicit number is easier to predict.
- Renaming agy anywhere but the Kind select and the card header.

## 2. Setting

- `RunnerConfig.chunk_size: int = Field(default=30, ge=1, le=100)`. A `settings.json` without the field loads with 30. `PUT /runners` refuses a value outside 1 to 100 (422).
- A row sent without `chunk_size` keeps the saved value (30 for a new runner). The field name and range come from main's earlier "runner chunk size" change (`8655924`), which R2 replaced in the UI; reconciled 2026-10-30.
- Renaming a runner, or changing its model, parallel, timeout or JSON mode, keeps the value (it is a plain field on the row, like `max_concurrency`).
- `ApiRunner` and `AgyRunner` expose it as `chunk_size`, beside `max_concurrency`, and the `Runner` protocol gains the attribute.

## 3. Pipeline

- Each chunked stage (draft, review, fluency, auto-fix, the re-review) makes its chunks with its own runner's `chunk_size`. The `chunk_size` argument of `run_pipeline` and `run_job` stays only as an override for tests (default `None`, meaning the runner's value).
- The stage line names the size: `Review: 120 lines, 15 chunks of up to 8 lines`. With one chunk: `Review: 5 lines, 1 chunk`. Draft had no such line; it gains one as an info event (`Draft: 120 lines, 15 chunks of up to 8 lines`). Escalate's line stays as it is (one line per chunk, no suffix).
- **Left-out lines.** When a reply leaves out some lines of a piece (`_finish`):
  - one line left out: retried alone once, as today; still missing, it fails with `MISSING_ERROR`;
  - two or more: split in halves (`ladder.split`), each half sent as its own request with a log note `<runner> left <lines> out of its reply. Splitting: sending <lines>`, and each half's reply handled by the same rule; a line already sent alone that is still missing fails with `MISSING_ERROR`, so no line is sent alone twice.
  - Every split request counts against Stop, Pause and the streak halts like the chunk split does. The fallback runner is not asked for left-out lines (as today).
- **Fallback.** A piece handed to the fallback runner is sent as it is, even when it holds more lines than the fallback's `chunk_size`.
- **OpenRouter batch draft.** Each batch request holds one chunk of the draft stage, so it follows the draft runner's `chunk_size` too (checked while planning: `batch_draft.py` takes the draft stage's chunks).

## 4. Runner card

Settings › Pipeline › Runners, `RunnerEditor.tsx`.

- **Header row:** the runner's name in semibold (or `New runner` while Name is empty), then `· API` or `· AGY` in muted text, cut with an ellipsis when long; the remove button (trash icon, `aria-label` "Remove runner N", tooltip "Remove runner") moves here, top right.
- **First grid:** Name, Kind, Model, Parallel, **Lines per call**, Timeout (s).
  - Lines per call is a 96px number input with the tooltip "How many lines go in one request. Lower it for a small model that drops lines; raise Parallel to keep the speed."
  - An invalid value fails Save runners with `Runner N: lines per call must be 1 to 100.`, like Parallel and Timeout today.
- **Second grid (API only):** Endpoint and Reasoning (128px).
- **JSON mode row (API only):** the checkbox with "JSON mode" in body text, and under it in meta text "Asks for a JSON reply. Turn it off if replies fail or come back short."
- Key field, batch checkbox and the `Used by Draft` pill stay as they are, below.
- **Kind select:** options `API` and `AGY`; the stored value stays `agy`.
- **Compact:** the card is a container (`@container`). Its one-row grid needs about 850px of content; at or below that it stacks into three columns: Name (two columns) and Kind; Model; Parallel, Lines per call, Timeout. The second grid keeps Endpoint and Reasoning side by side. Measured on the mockup: one row at a 1440 and 1024 window, stacked at 1280 (the Settings menu column) and 896.

## 5. Host and access

The `agy path` field keeps its label and gains a meta hint: "Full path to agy.exe, or agy if it is on PATH. AGY runners and Let an agent extract use it." (An empty field means not set; `resolve_agy` does not search PATH for it.)

## 6. Tests

- Backend: `chunk_size` default, bounds (0 and 101 refused), kept across a rename; a stage chunks by its runner's value (two stages with different values in one run); the stage line wording; left-out lines: one line retried once, several split in halves down to one, a Stop between split requests, nothing sent to the fallback.
- Frontend: the field renders, edits and saves; the validation message; the header shows the name, `New runner` and the kind; the remove button still removes; JSON mode row and hint (API only); `AGY` label with value `agy`; the agy path hint.
- e2e: the layout sweep (`e2e/layout.spec.ts`) already visits Settings › Pipeline at 896, 1024, 1280 and 1440; it must stay green.

## 7. Field check

On D.C.5, with the owner's `index-translate-35b-a3b` runner as Draft at Lines per call 8 and JSON mode off: draft one file, read the stage line and any `Splitting` notes in the Activity log, and count failed lines. Then check the runner card at 896 and 1440 in both themes.

## 8. Known limits

- A good value per model has to be found by trying; nothing measures it. Index-Translate has been tried at 3 lines only.
- A small value with a slow runner makes more calls; raise Parallel to keep the speed.
