# Official-gap read: results (2026-12-03)

Protocol: `docs/2026-12-03-official-gap-protocol.md`, frozen before the packet was built. Script, packet, seal, answers and score are in `.superpowers/length-budget/` (`gap.py`, `gap/`, git-ignored; hashes in `FROZEN.txt`, the answers' hash logged before the seal was opened). No model call, no product change.

## Result

| | Windows |
|---|---|
| Official English | 4 |
| Tsumugi (today's live pipeline) | 8 |
| Same | 0 |

**Verdict under the frozen rule: no clear gap** (official 6 or fewer). The next effort goes to meaning.

- **Clear picks:** 2, one each (window 1 official, window 6 Tsumugi). The other 10 were slight.
- **Sides:** the owner picked side A 6 times of 12.
- **Quoted lines:** every line the owner quoted is from the side they picked.

## How sure

- If the official text still read better 8 times in 10, as in the 2026-11-25/26 reads, 4 or fewer official wins in 12 would happen about 0.06% of the time. At 65% it would be about 2.6%.
- It does not show Tsumugi reads better: 8 of 12 happens about 19% of the time at an even split.
- So the large gap from the earlier reads is not seen with today's pipeline. A small gap either way is not ruled out.

## What differs from the earlier 8-of-10 read

The two reads differ in more than the pipeline, so the change cannot be put on one cause:
- **Pipeline:** the earlier read used the pre-stack pipeline on Gemini 3.8 Flash. This one used the live runner map (hydrogen) with the stacked defaults and Japanese-only Draft history.
- **Format:** the earlier reads were whole 30-line chunks. This one was 3 lines per window, so the earlier read could weigh flow across a scene and this one mostly weighs single lines.
- **Windows:** different scenes of the same game.

## Notes, not scored

- **Name forms were not normalised** (the protocol's known tell), but no line in the packet holds one of those names.
- **Window 12:** Tsumugi's third line ends at a comma ("Every time a young man with black hair shows up,"), because the Japanese line ends there; the official text folds the next beat into it. Out of context it reads cut off. The owner picked the official side there.
- **Lines the owner quoted from the official side** (windows 1, 2, 4, 12) are not consistently the freer localisation: window 4's official line ("One of the educational institutions on this island city…") is the more literal one.
