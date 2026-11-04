# Fallback for lines a runner leaves out

**Design Specification**
**Date:** 2026-11-04
**Status:** Approved by the owner, 2026-11-04 ("ok go with one retry"), from the recommendation given in chat.
**Extends:** the Pipeline fallback (`app/translation/pipeline.py` `_hand_off`, `_solve`) and the missing-id resend (`_resend_missing`). Everything not mentioned here stays as it is.

---

## 1. Intent

When a runner answers but leaves a line out (or gives it an entry `parse_reply` rejects: empty text, a review action without its text or note), `_resend_missing` splits the left-out lines and sends each one alone once. A line still missing after that fails with `Invalid reply: no valid entry after one retry`. The project's Fallback runner is never asked: it only takes over a piece whose call raised a `RunnerError`.

The `dc5` data (2026-10-30, jobs 49 to 51) shows the alone retry already rescues most random drops (695 missing-id retries, 11 final failures), and that what is left is deterministic: the same four Auto-fix lines failed on `deepseek-4-1-1017` in two runs ten minutes apart, and another runner handled them later in the run. More retries to the same runner would repeat the failure; a different runner is the useful next step.

### 1.1 Goals

1. A line still missing after its alone retry is sent once to the project's Fallback runner.
2. The run's log says when and why; a line the fallback answered says so in its History note, as for a failed piece.

### 1.2 Non-goals

- More than one alone retry to the stage's runner.
- Telling the runner why its entry was rejected on the retry.
- A resend that raises (for example a prompt filter blocking the alone retry): the part fails with its `Runner error` as today and does not reach the fallback.
- A new tally key or UI change: the hand-off counts as `failed` in `summary["fallback"]`.
- Keeping a draft failure in Triage after a later run (the failed-line set is read from the latest pipeline job only); a separate change.

## 2. Behaviour

1. `_resend_missing` keeps its split and alone retry. The lines still missing at the end are collected instead of failed one by one.
2. When the piece may use the fallback (below) and there is one, the collected lines go to `_hand_off` together, in one request built for them alone, with kind `failed` and the error `Invalid reply: no valid entry after one retry`. The log reads "`<runner>` still failed on line #N (Invalid reply: no valid entry after one retry). Sending them to `<fallback>`", and an answered line carries "(Answered by `<fallback>`: `<runner>` failed.)".
3. When the fallback answers some of the collected lines, each one it left out fails with `Invalid reply: no valid entry after one retry` (as `_hand_off` does today). When the fallback call fails or answers none of them, every collected line fails with that error followed by "(fallback `<name>` also failed: `<error>`)", so Triage still groups it under Invalid reply.
4. Without a fallback, or when the piece may not use it, each collected line fails as today.

### 2.1 Once per piece

The fallback stays at most one call per piece `_solve` is first given:

- A piece answered by the stage runner's first call, or by its retry after a `failed` error, may use it.
- A piece answered by a blocked-ladder step may not: the fallback was already asked before the ladder.
- A split part (`_solve(..., use_fallback=False)`) may not.

`_finish` takes the permission from `_solve` and passes it to `_resend_missing`.

## 3. Tests

In `tests/translation/test_pipeline_fallback.py`:

- A line the stage runner leaves out twice is answered by the fallback, in one request holding only the left-out lines; its reply is tagged `failed` with the failed sentence, and the log has one `fallback` event.
- Two lines left out in one chunk go to the fallback together, once.
- The fallback leaves the line out too: one failure, `MISSING_ERROR` with the fallback's "answered none" note.
- The fallback fails: the failure text names both errors.
- A split part's missing line never reaches the fallback.
- A blocked piece the fallback could not answer, rescued by a ladder step that leaves a line out: the fallback is not asked a second time.
- No fallback: unchanged (`MISSING_ERROR`, no `fallback` event).

## 4. Field check

None needed beyond the test suite: no screen changes, and the path fires only on a missing line with a fallback set. The next `dc5` run with a fallback set shows it in the live log when it happens.
