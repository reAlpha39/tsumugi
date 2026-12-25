# hy-mt3-7b Draft pilot: protocol (2026-11-28, frozen before any candidate model call)

**Question:** with the same base, guide, templates and later stages, does Draft on `hy-mt3-7b` give final English the owner clearly prefers over Draft on `vertex-gemini-3.8-flash`? And does it do so with no new material meaning error detected?

**Why:**
- Four guide or prompt changes did not move Gemini's style (`docs/2026-11-28-draft-liberties-results.md`). The remaining lever is the model that writes the Draft.
- The owner asked for this runner: "try using hy-mt3-7b runner for draft".

## Arms

- **Control:** reused, the control arm of the Draft liberties pilot.
  - `db/control.db`, sha256 `b4df1034…`.
  - Run 2026-11-28 11:47–12:08Z: live guide and templates, every model stage on `vertex-gemini-3.8-flash`, Auto-fix on `gemini-4-hydrogen-medium`.
  - Its text has never been shown to the owner or any reader. The liberties seals stay closed.
- **Candidate:** the same base (`1cd1728a…`), the same live guide, Draft and Review templates, and the same runners, except Draft and speaker naming run on `hy-mt3-7b`.
  - Naming makes no call: there are no unnamed tags in scope.
  - `hy-mt3-7b` is the owner's LM Studio runner at `192.168.1.2:1234`, as configured: chunk 10, JSON mode on, Structured output off, timeout 180 s.
  - **Two in-memory overrides** (the owner's settings are not changed):
    - **model `hy-mt3-7b`:** the saved config names `hy-mt3-30b-a3b`. That model is not loaded, and LM Studio could load it in place of the 7B.
    - **concurrency 1:** at 2 parallel requests, an 8,192-token context may be split per request, and queued calls may hit the timeout.
  - LM Studio reports `hy-mt3-7b` loaded at Q8_0 with an 8,192-token context.
- **Procedure:** as in `docs/2026-11-28-draft-liberties-protocol.md`. On a fresh copy of the base:
  1. Draft with `include_drafted`, then first Review.
  2. Check that all 922 lines were redrafted and reviewed.
  3. Run the normal pipeline.
  4. Record every call, with the prompt and reply tokens each API call reports.
  - Harness: `.superpowers/hymt-draft/win/`, work folder `%TEMP%\tsumugi-fx6`.

## Preflight (frozen rule, before the run)

- **The call:** one Draft request through the overridden runner: the first 10 lines of the control's largest Draft call, with its system prompt and context unchanged.
- **Pass:** the reply parses, all 10 ids come back with non-empty text, and the reported prompt tokens are under 6,000.
- **If it fails:** stop and report. Only the mechanics are checked, not the English.

## Gates before the read

**Mechanical,** as before:
- no candidate-only export omissions;
- Triage at most control + 3;
- at least 10 of 12 windows differ.

**Runner:**
- At least 95% of the 922 lines' Draft revisions are authored by `hy-mt3-7b` (`Revision.author` `api:hy-mt3-7b`), not by the fallback runner.
- At least 90% are drafted at full context, with no "(Answered with …)" step in the note.

**Tokens:** no Draft call reports 6,000 or more prompt tokens.

If any gate fails, the pilot stops without the owner's read.

## Read and decision

- **Read:** as in the earlier pilots: 12 windows, A and B; `A, B or same | slight or clear | <optional line>`.
- **Seals:**
  - read order and sides with seed 20261212 (6 windows with the candidate on side A, 6 on side B);
  - X/Y with seed 20261213.

**Meaning gate** (only after a read that passes):
- **Procedure:** as in `docs/2026-11-27-fluency-recompose-protocol.md`.
- **Material:** the DOINAKA definition used there, so a changed hedge counts. The exception the owner approved applied to the liberties candidate only. A 7B Draft's main risk is meaning.

**Decision (frozen).** The candidate advances only if all of these hold:
1. all gates pass;
2. the owner's read: it wins at least 10 of 12 windows, ties are not wins, and at least 6 of those wins are clear;
3. it passes the meaning gate.

**If it advances:** replicate on a second game before any runner change.

## Recorded, descriptive

- the share of final lines unchanged from hy-mt3's Draft (how much of its text survives the Gemini stages);
- Review rewrites and flags; Fluency rewrites; re-review restores; Auto-fix and Escalate outcomes;
- words per line after each stage; Triage; Draft calls, tokens and wall time.

## Limits

- One game, 12 windows, one run per arm.
- The control ran about an hour earlier, and its Draft used 30-line calls against hy-mt3's 10.
- The owner has read these windows once (unit pilot).
- Later Gemini stages rework the Draft, so the read measures the pipeline with hy-mt3 Draft, not hy-mt3 alone.

## Amendment 1 (2026-11-28, after the preflight, before any line was drafted)

**What happened:** the preflight failed before any model output. LM Studio refused the request: `HTTP 400: 'response_format.type' must be 'json_schema' or 'text'`.
- The saved runner has JSON mode on and Structured output off, so it sends `json_object`, which LM Studio does not accept.
- In a real run, every Draft call would have failed over to the fallback runner.

**Change:** a third in-memory override, Structured output on. The runner then sends each Draft request's reply schema as `json_schema`.
- This is how the owner's `hy-mt3-30b-a3b` runner is set.
- With this setting, hy-mt3 answered 20 of 20 Draft lines when measured on 2026-11-24 (`docs/superpowers/specs/2026-11-24-draft-quote-escaping-design.md`).
- The preflight request now carries the Draft reply schema (text and note), as every pipeline Draft request does.

**Unchanged:** the preflight rule, the gates, the seals and the decision rule. The preflight is run again under the same rule.

## Amendment 2 (2026-11-28, owner's choice after the second preflight, before any line was drafted)

**What happened:** the preflight under Amendment 1 returned 8 of the 10 line ids. The prompt was 3,084 tokens, the reply 496, and no text was empty. That fails the frozen rule, so the run stopped. The English was not looked at.

**Owner's choice:** "go with 3": 5 lines per call instead of 10.
- **The change:** a fourth in-memory override, `chunk_size` 5.
- **The preflight request:** the first 5 lines of the same request (`win/preflight-request.json`; the 10-line request is kept as `win/preflight-request-10.json`).

**Unchanged:** the preflight rule, the gates, the seals and the decision rule. "Full context" in the runner gate now means a 5-line call with no "(Answered with …)" step.

**Limit added:** the control's Draft used 30-line calls, and the candidate's uses 5.

## Amendment 3 (2026-11-28/29, owner's choice, before the seal was opened)

**What happened:** the full packet (819 lines) was too long for the owner to read. At the owner's request, one Claude Opus subagent first read the full packet blind; its verdicts were hashed before any unsealing and do not count for style.

**Owner's choice:** "Short A/B for my read".
- **The change:** a short packet, `packets/owner-read-short.md`, built from the full packet's CSV alone. Per window it holds the first 3 lines in line order whose A and B differ, with the same sides and window order. The rule was logged in `FROZEN.txt` before the packet was built.
- **Unchanged:** the seals, the answer format and the decision rule.

**Limit added:** the owner judged 3 lines per window (36 pairs), not whole windows.
