# Material-only restore rule in Review, on Sol: protocol

Frozen before the first call.

**Question.** Review restores a Fluency rewrite for any lost nuance, although the owner's rule (2026-12-04) is to restore only for a material error. Does stating that rule in Review's own prompt keep the real catches and stop the needless restores on `codex-gpt-6.2-sol`, the Review runner of the Codex projects?

**Arms.** `today`: the shipped Review templates. `material`: the same request with the "When changed_by does not name auto-fix" paragraph and the "keep" reply bullet replaced (`NEW_RULE` and `NEW_KEEP` in `.superpowers/material-restore/run.py`). Same lines, context and runner settings (medium reasoning, no custom agent).

**Material.** The re-review requests of `.superpowers/restore-edit/inputs/rp/requests.json` that hold labelled lines, with the 2026-12-04 blatant (P) and subtle (Q) planted errors put in as the current English. A request the content guard would hold is left out. Two repeats of each request per arm; at most 76 calls.

**Catch.** `restore`, `flag` or `rewrite`.

**Gates, all required.**

- G0: every call answered in both arms.
- G1: the material arm catches at least as many planted errors as today's, less 2.
- G2: no planted error is missed in both repeats by the material arm and caught at least once by today's.
- G3: today's arm undoes at least 6 answers on the "keep" lines, or there is nothing to gain.
- G4: the material arm undoes at most half as many "keep" answers as today's.

**What a pass allows.** The rule for projects whose Review runs on Sol. The default template serves every runner, so it changes only if the same screen also passes on the Gemini Review runner. An earlier rule judged against the Japanese lost real catches on Gemini (2026-11-24 and 2026-11-27).

**Limits.** Planted errors come from two games and were written by a model; the "keep" lines were chosen because Gemini's re-review undid them.
