# Meaning sketch, lock audit: results (2026-11-30)

Protocol: `docs/2026-11-30-meaning-sketch-protocol.md`, frozen before any call. Raw replies, labels and hashes are in `.superpowers/meaning-sketch/` (git-ignored). No product change.

## Result: both runners fail the frozen rule

The bar was at least 6 of 10 targets hit, with at most 3 wrong locks, in 2 of 3 runs.

| Runner | Run | Targets hit (of 10) | Wrong locks | Locks written |
|---|---|---|---|---|
| agy `gemini-3.8-flash-medium` | r1 | 4 | 4 | 26 |
| | r2 | 3 | 2 | 24 |
| | r3 | 2 | 2 | 21 |
| `deepseek-4-1-1017` | r1 | 4 | 2 | 46 |
| | r2 | 5 | 2 | 40 |
| | r3 | 5 | 2 | 40 |

41 of the 42 calls answered. One DeepSeek call (dc5fl file 170, r3) failed twice and counts as no locks. No lock named a line outside "Lines to note".

**Runs in which each target was hit (out of 3, per runner):**

| Target | Type | Gemini | DeepSeek |
|---|---|---|---|
| 84 お休み | sense | 1 | 2 |
| 87 おやすみ | sense | 3 | 0 |
| 91 休日という意味じゃなくて | negation | 3 | 3 |
| 3103 narrator's "we" | subject | 0 | 0 |
| 2745 脅かされた | sense | 0 | 3 |
| 18163 別れたはずの彼女 | sense | 0 | 3 |
| 3749 そう言ってる間も | subject | 0 | 0 |
| 3756 机くっつけよう | sense | 0 | 0 |
| 16632 her past self | subject | 0 | 3 |
| 18689 預けてきた猫 | sense | 2 | 0 |

- **What works:** the negation lock is reliable. Every run on both runners locked #91 correctly, as "not a holiday, a day to rest the body", which is the Draft error that set off the #84 and #87 chain.
- **What doesn't:** the narration subject errors (#3103, #3749) were never caught. #3756 was never locked, and both runners miss different targets.
- **Wrong locks** run at 2 to 4 per 7 chunks. Several of them offer the gated error as an allowed reading: "teased" for #2745, "day off" for #84.

## Labels

- **Target lines:** labelled by Claude before reading the runner map. Notes: `labels-target-notes.md`.
- **The other 158 locks:** labelled by a Claude subagent; 7 came back wrong. Claude reviewed them and changed 4 skirt-flip locks (#3745 and #3747) to ok, because whose skirt it is cannot be settled from the scene, and the rule calls an ambiguous lock that picks a defensible reading ok.
- **Sensitivity:** neither of these changes moves any run past 5 of 10:
  - #18163 treated as a gate false positive (below);
  - the "good night" reading of #87 counted as a hit.

## The gate's #18163 looks like a false positive

At #18160 Mizuka says she meant to see Souma off to this world and go back, and at #18146 they are dating. So 別れたはずの彼女 is "the girlfriend you'd (supposedly) said goodbye to", not an ex. The shipped "the girlfriend you just said goodbye to" reads correctly.

The stacked pilot's meaning gate counted this as a candidate-only error. Without it, the dc5fl candidate has 1 candidate-only error, not 2. The owner may overrule.

## Decision

By the frozen rule, the meaning-sketch idea stops here. A narrower lead remains for the owner to decide on, untested as a product change: a lock only for explicit corrections (「XじゃなくてY」, 「〜わけじゃない」), which was right in 6 of 6 runs here.
