# Whole-scene read against the official English: results (2026-12-03)

Protocol: `docs/2026-12-03-scene-read-protocol.md`, frozen before the packet was built. Packet, seal, answers (hash logged before unsealing) and score are in `.superpowers/length-budget/scene/` (git-ignored). No model call, no product change.

## Result: official 5, Tsumugi 0 (3 clear)

**Verdict under the frozen rule: the gap lives in scene flow.**

| Scene (window) | Official on | Pick | Strength | Owner's reason |
|---|---|---|---|---|
| 1 (3) | A | A | clear | "the choice of words is better and more varied" |
| 2 (11) | A | A | clear | "it knows when to use I or we", e.g. "Sorry, we're not here to drink. We have business." |
| 3 (4) | A | A | slight | "the choice of words is better and more varied" |
| 4 (22) | B | B | slight | prefers the idiom "set Dr. Ougi back onto the right track" |
| 5 (7) | B | B | clear | likes "Saying that, Miu leaves the room." and "Anyway, shall we get going?" |

- **Every reason the owner quoted is from the official side.** The owner picked A 3 times and B 2 times, following the official text each time.
- **Against chance:** 5 of 5 at an even split happens about 3% of the time.

## How it fits the earlier reads

| Read | Format | Official | Tsumugi |
|---|---|---|---|
| 2026-11-25 (older pipeline) | whole 30-line chunks | 4 | 1 |
| 2026-11-26 (hydrogen Draft) | whole chunks | 4 | 1 |
| 2026-12-03 official-gap (today's pipeline) | 3 lines per window | 4 | 8 |
| **2026-12-03 scene read (today's pipeline)** | **whole 30-line windows** | **5** | **0** |

**Whole scenes:** official 13 of 15 across three reads and three pipelines. **Snippets:** Tsumugi led 8 to 4. The format decides the result.
- **Line by line,** Tsumugi's English holds up.
- **Read as a scene,** the official text wins on word choice, idiom, and pronouns chosen from the scene (I or we), and on small connective touches ("Saying that, …").

## Not explained by simple text measures (all 28 windows, no model)

| | Official | Tsumugi |
|---|---|---|
| Words per line | 10.97 | 11.46 |
| Lexical diversity (MTLD) | 113.7 | 114.4 |
| Content-word type/token | 0.745 | 0.734 |
| Adjacent lines sharing a content word | 6.2 | 6.6 |
| "I" / "we, us, our" | 254 / 88 | 252 / 72 |
| Lines opening with so, well, anyway, then, but or and (per window) | 2.8 | 2.2 |

- **Surface diversity is equal.** "More varied words" is about which words and idioms, not how many different ones.
- **Two small leads point the owner's way:** the official text uses "we" more often (88 against 72), and opens a line with a connective a little more often.

## Caveats

- **Tells were not normalised:**
  - setting names ("Aqua Eden" and "City of Pleasures" against "Offshore City" and "Pleasure City");
  - parody brands ("Spright" against "Suprite");
  - honorifics ("Mr. Masukata" and "Dr. Ougi" against "Masukata-sensei" and "Ougi-sensei").
  The owner may also know the official release. The earlier whole-chunk reads had the same tells.
- **Familiarity:** the owner had seen up to 3 Tsumugi lines from each of these windows in the length-budget reads.

## What this says

- **The readability gap is real at scene level and has not closed:** 13 of 15 whole-scene reads go to the official text, across three pipelines.
- **Our A/B readability pilots all used snippet packets** (up to 3 differing lines per window). That format may not see what the owner sees in a whole scene. This may explain why every Tsumugi-against-Tsumugi read was "slight" and near even.
- **Future readability tests should use whole-scene packets** (5 scenes, 30 lines each).
- **Per the frozen rule, the next step is a research-agent round on scene-level flow.**
