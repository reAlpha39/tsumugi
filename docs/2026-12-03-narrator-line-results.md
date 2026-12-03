# Narrator line in the style guide: results (2026-12-03)

Protocol: `docs/2026-12-03-narrator-line-protocol.md`, frozen before any model call; the scoring script was frozen before any output was read. Records, seal and hashes are in `.superpowers/narrator/` (git-ignored). No product change.

## Runs

- **Draft calls:** 42 on `gemini-4-hydrogen-medium` (7 chunks × 2 arms × 3 runs). All answered on the first attempt with no missing line, in about 7 minutes.
- **Cleanup:** the Windows task and temp folder were removed.
- **Codex:** two assessors and one adjudication session (8 cases). No session ran a command.
- **Order:** these sessions ran after the meaning audit's tightened brief met its rule.

## Result: the frozen bars hold, but no effect is shown

| | Base | Narr |
|---|---|---|
| Hard lines right (#3103, #3749; of 6) | 6 | 5 |
| Control narration lines, confirmed wrong (56 lines × 3 runs) | 1 | 0 |
| of which in the two heroine-narrated chunks (34 lines) | 0 | 0 |
| Reported: #16632, past self as "she" (of 3) | 0 | 3 |

**By the frozen rule it holds:** narr 5 of 6, at least 5, and controls 0, at most base + 1. But the hold says little.

**The hard lines did not separate the arms.**
- Under Codex, base was already right in 6 of 6. The bar asked only that narr reach 5; it did not ask narr to beat base. That is a flaw in the design.
- **#3103:** both assessors accepted every version, "She hadn't mentioned anything…" as well as "We hadn't talked…". In context, the doctor springs an inspection nobody announced, so both readings give the same fact. Codex now treats a line an earlier Codex gate called wrong as acceptable.
- **#3749:** the assessors split on who says そう言ってる.
  - Assessor 2 said Souma, the previous speaker. Assessor 1 said Akari.
  - The adjudicator marked "Even as she says that…" not wrong, but its stated reason was "Souma is the one speaking in the preceding line". That reason contradicts the call.
  - **Taking its reason over its call,** neither arm is right on #3749 in any run, the hard count becomes base 3 and narr 2, and bar 1 fails.
- **So:** both hard lines turn out to be ambiguous to Codex. They don't measure what they were chosen for.

**No harm seen:**
- The sentence caused no referent error on 56 control narration lines, including 34 in heroine-narrated scenes, where a careless narrator rule would put "I" for the wrong person.
- Base's one control error was #3096, "our" checkup for Asumi's checkup.

**The only clear difference was a reported line:** on #16632, narr wrote "She'll make her way here" (the past self) in 3 of 3 runs, and base wrote "I'll end up here too" in 3 of 3.
- It is a dialogue line, which the sentence doesn't address. It may come from the heroine clause about あたし, or be chance.
- On 2026-12-01 hydrogen wrote it right 2 of 3 under the old request.

## What this says

- **Telling Draft who narrates costs nothing and broke nothing here, but its benefit is not shown.** The two target errors look ambiguous rather than wrong once judged fresh.
- **The frozen rule's use clause would propose a narrator sentence per project's guide.** Claude's view: this is optional, a free default with no measured gain, not a fix. It is the owner's call.
- **The research agent's omitted-subject markers are not worth testing on this evidence:** there is no stable narration-referent error left to fix.
