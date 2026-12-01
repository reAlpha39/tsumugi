# Where the stack pilots' meaning errors came from (2026-11-30)

Read-only trace, with no model calls. For each confirmed meaning error in the two stacked-pilot meaning gates (dc5fl, `.superpowers/stack-pilot/gate-score.json`, and DOINAKA, `.superpowers/stack-doinaka/gate-score.json`), I read the line's `revision` and `ai_response` rows in that arm's snapshot database. That gives 13 error entries in all: 6 from DOINAKA, 7 from dc5fl, with #3749 counted in both arms.

## Which stage made each error

| Game, arm | Line | Error | Stage that made it | Stage notes |
|---|---|---|---|---|
| DOINAKA candidate | 91 | "Not just taking the day off" keeps the holiday reading | Draft | Review, Fluency and re-review kept it |
| DOINAKA candidate | 84 | "rest day" became "day off" | Fluency | Fluency's note: "Use 'day off' rather than 'rest day' for taking a break from daily chores and work"; re-review kept it, no note |
| DOINAKA candidate | 87 | "A day of rest" became "A day off" | Fluency | re-review kept it, no note |
| DOINAKA candidate | 3103 | "She never said…" for the narrator's "we hadn't talked" | Draft | Fluency rephrased it and kept "she" |
| DOINAKA control | 91 | "Not just in the sense of a day off" | Draft | kept by every later stage |
| DOINAKA control | 2745 | "startled" became "teased" | first Review | Review's note: "Replaced the em dash with a horizontal bar per the style guide" |
| dc5fl candidate | 16622 | drops "it's the only way" | Escalate | Auto-fix cut "being" to fit the box; re-review restored Draft's line; then Escalate shortened it again to fit, and dropped the phrase |
| dc5fl candidate | 18163 | meaning changed | Fluency, then Auto-fix | re-review (auto-fix rule) kept it |
| dc5fl both arms | 3749 | wrong referent | Draft | the earlier live translation has the same error |
| dc5fl control | 3756 | "push your desk over" for "let's put our desks together" | Draft | |
| dc5fl control | 16632 | wrong referent: "I'll end up here" for her past self arriving | Draft | |
| dc5fl control | 18689 | drops 預けて (the cat was left in someone's care) | Draft | |

## Findings

1. **Draft made most of them: 8 of 13 entries.**
   - **Correction:** this first said 6 of 8. Read by each error's own gate note, the earlier live Draft of the same lines got only **4 of these 8 right**: #91 in both arms, #3103 and #3756. It shares the other errors:
     - #3749 in both arms: "Even while saying that, she seemed…";
     - #16632: "I'll make it here eventually", the same "I" the gate faulted;
     - #18689: "the cat I left behind", the same omission of 預けて.
   - The gates never assessed the earlier live Draft.
   - Caveat: the earlier runs drafted on agy (`gemini-3.8-flash-medium` or `-low`), and the pilots drafted on `vertex-gemini-3.8-flash`. This trace cannot separate the effect of the Draft guide from the effect of the Draft runner. DOINAKA control's #91 came from the old guide on the vertex runner.
2. **Fluency made 3, and two of them follow a Draft error.**
   - On DOINAKA, Draft's wrong #91 already treated the day as a day off, and Fluency then changed #84 and #87 from "rest day" to "day off". So one Draft error became three wrong lines that are consistent with each other in English.
   - That consistency is also why the cross-line checks saw no contradiction.
3. **Re-review kept all 3 Fluency errors, with no note.** The changes read as synonyms in English, and its rule already says to restore on any change in meaning. A wording change to re-review is unlikely to help.
4. **A first-Review punctuation fix changed a word.** DOINAKA control #2745: a rewrite whose note claims only a dash fix also replaced "startled" with "teased". A rewrite done for a mechanical reason should not be able to change words.
5. **A box-length fix by Escalate dropped content.** dc5fl #16622: nothing checks Escalate after it (a known limit).

## Leads (not tested)

- **Aim prevention at Draft.** Ideas: a source-side meaning sketch (referents, the sense of a polysemous word such as お休み), or two independent drafts with disagreement as the signal. On DOINAKA, the earlier and the pilot Draft differ exactly on #91 and #3103.
- **Settle runner against guide first.** Run one paired Draft with the same guide on agy and on vertex, to see which one causes the errors.
- **Do mechanical fixes in code.** Converting a dash to ― needs no model rewrite.
