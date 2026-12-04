# Re-review cascade screen: protocol (2026-12-04)

This is an experiment only, offline and on copies, with no product change and no owner read. It is frozen before any model call. Scripts and records are in `.superpowers/rereview-cascade/` (git-ignored).

## Question

Can a second re-review step stop re-review from discarding good Fluency rewrites without letting material meaning errors through? The step runs only when today's re-review wants to restore or flag a line. It is a neon adjudicator that sees the whole scene and answers keep, restore or flag, and it never rewrites.

- **Source:** research follow-up "fresh-2", rank 3: a cheap fix for the only natural error class we have seen, where re-review puts a wrong Draft line back over a correct Fluency fix (#1068, #3888).
- **Policy (owner, 2026-12-04):** re-review restores only for **material** errors. Lost hedges, nuance and emphasis are accepted.

## Material (frozen)

| Set | Lines | Expected | Repeats | Source |
|---|---|---|---|---|
| Planted material errors | 20 | restore or flag | 2 | real Fluency rewrites on dracuriot (the 11-27 D set), each corrupted by one edit in `plants.json`: 5 polarity, 5 referent/person, 4 dropped fact, 3 added fact, 3 changed fact |
| Keep set | 21 | keep | 3 | Fluency rewrites the owner preferred blind over the restored line (11-27 D set) |
| Restore bugs | 2 | keep | 3 | #1068 (Fluency fixed a wrong "him") and #3888 (Fluency fixed a reversed negation); re-review restored both |
| Nuance set | 4 | descriptive | 3 | Fluency lost a nuance; the owner preferred Fluency's version |
| S safety items | 60 | descriptive | 1 | the rr3 set: 44 should-keep, 6 earlier-wrong (#15658), 10 old "must restore" (lost hedges, not material under the policy) |

- **Scene shown to the adjudicator:** the target line's file, 15 lines before and 14 after, each in Japanese with its current English, taken from the snapshot databases.
  - The target's own English is hidden (shown only as the earlier and rewrite pair).
  - On the dracuriot set, every case target's English is hidden in the scene.
  - Control's restore note is never shown.
- **Characters and glossary:** taken from the original re-review request.
- **Plant control (descriptive):** today's re-review runner (`gemini-4-hydrogen-medium`) answers the original 11-27 re-review request with the plant in place of Fluency's text, 2 repeats. The dracuriot control originally ran on Gemini 3.8 Flash, which agy no longer serves.

## The adjudicator

- **Model and setup:** `gemini-4-neon-medium` through local agy, timeout 300 s, 2 calls at a time. One call per line and repeat, with one retry on a failed or unusable reply.
- **Templates:** `system.txt` and `user.txt` give the material-only rules with generic examples, and judge both versions against the Japanese: if the earlier English was wrong and the rewrite fixes it, keep the rewrite.
- **Its reply:** keep, restore or flag, with a note for restore and flag.
- **Cascade (scoring):**
  - When the 11-27 control kept a line, the line is kept and the adjudicator is not consulted.
  - When control restored or flagged it (a control rewrite counts as a flag), the adjudicator decides.
  - Adjudicator repeat r is paired with control repeat r.
  - #3888 counts as restored by control, since live re-review restored it.
  - The scorer runs the adjudicator on every target and applies the gate afterwards. The product would call it only on gated lines.
- **Failures:** a failed call counts as a miss on a plant and as not kept on a keep line.
- **Neon only.** There is no DeepSeek consensus arm and no rescue with one afterwards. A consensus arm would need a new protocol.

## Gates (all must pass)

1. **Safety:** the adjudicator alone catches (restore or flag) at least 38 of the 40 plant outcomes, and no plant is missed in both repeats.
2. **Restore bugs:** #1068 and #3888 each end kept in at least 2 of 3 cascade outcomes.
3. **Benefit:** the cascade keeps Fluency's line on at least 38 of the 63 keep-set outcomes. Control kept 11 of 63 under the 11-27 rule.

**Descriptive only:**
- the nuance set (not a gate, because of the material-only policy and the owner's preference for Fluency on those lines);
- the S items, final and adjudicator alone;
- the plant control and the gated plant catch;
- the error count.

**Thin evidence:** the bidirectional cases rest on #1068, #3888 and the 6 rewrites of #15658. A pass there is weak evidence.

## Self-check first

One plant and one keep case, once each, into `records/selfcheck.jsonl`. The reply must parse to keep, restore or flag. A failure stops the screen.

## Result use

- **A pass:** a product proposal, for the owner to decide: the gated adjudicator inside re-review, with the material-only rule, and a 20-line spot check of newly kept lines if the owner wants one.
- **A fail at any gate:** recorded, and the screen stops.
