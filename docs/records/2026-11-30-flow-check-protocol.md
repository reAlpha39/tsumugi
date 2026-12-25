# Flow check pilot: protocol (2026-11-30)

Experiment only. No product code, template or project changes.

## Question

Can a flag-only check on a non-Gemini runner, which reads finished English with its Japanese, catch meaning errors that show only across lines? The check must also raise few false flags.

The owner proposed checking one whole file per call on its own runner (arm A). Claude proposed checking one chunk per call with context (arm B). This pilot measures both arms. It does not settle file against chunk: on the 41-line file a chunk sees nearly the whole file, so only the 181-line file can show a difference, and one file is too few to decide it.

## Material

All text comes from the DOINAKA replication snapshots, `.superpowers/stack-doinaka/db/{candidate,control}.db`. They are read-only, and no live project is touched.

Two files are used, each in both versions:
- `steam_ev_001.txt.scn` (file 2, 41 lines, ids 53–93);
- `steam_main_005.txt.scn` (file 33, 181 lines, ids 3026–3206).

That makes 444 checked lines per arm per run.

The owner asked for one file. Two are used because file 2's errors are all one kind, and the wrong-person narration error (#3103) is in file 33.

**Known positives** are the errors confirmed by the replication's meaning gate (`gate-score.json`). There are 5, of two kinds.

| Version | Line | Kind | What's wrong |
|---|---|---|---|
| candidate | 84 | sense | お休み is a rest, not a holiday; line 91 rules the holiday reading out |
| candidate | 87 | sense | same as 84 |
| candidate | 91 | sense | "not just take the day off" keeps the holiday reading the Japanese rules out |
| control | 91 | sense | same as candidate 91 |
| candidate | 3103 | referent | the narrator is the one who thought nothing had been discussed; the English makes "she" the one who hadn't said anything |

Control's lines 84 and 87 ("rest day") were judged fine.

## Arms

Both arms use the same system prompt, user template and runner. Only the scope of a call differs.

- **A (whole file):** one call per file, with every line to be checked.
- **B (chunk):** 30 lines per call (`deepseek-4-1-1017`'s `chunk_size`), with up to 15 lines of context on each side, as Fluency now has. File 2 takes 2 calls and file 33 takes 7.

**Runner:** `deepseek-4-1-1017` (OpenRouter preset, reasoning high, JSON mode on, Structured output off, `timeout_s` 300). It is called as a review request (`review=True`, `note_optional=True`).

**Repeats:** 3 per request, giving 66 calls in total. They run on 4 threads, as a hidden scheduled task on the owner's Windows box, because the key is in Credential Manager.

**Prompt:** written by Claude in `build_requests.py`, frozen by hash. Claude knew the target errors when writing it. The categories are kept generic: speaker or referent, what happens, word sense, and contradiction with another line. It contains one product fact: narration is normally the protagonist's first-person thoughts, which is what the base style guide assumes.

## Reading the replies

- A `flag` is a flag. A `rewrite` also counts as a flag, and its text is ignored.
- `keep`, a line left out, or an unreadable entry counts as keep.
- A call that parses nothing is retried once. If it still fails, every line in it counts as keep, and the failure is reported.
- In arm B, a line is answered only by the chunk that checks it; context lines are not answered.

## Scoring

- **Hit:** a flag on a known positive whose note names the real problem: rest against holiday for the sense lines, or who did the thinking or not-saying for #3103. A flag on a known line that gives another reason counts as a miss and as a flag to be labelled.
- **Labelling the other flags:** Claude labels every other flag against the Japanese and the scene as either a real error not in the known list, or a false flag.
  - Flags are pooled, de-duplicated and shuffled with the arm and run hidden.
  - The version is visible, because the English differs between versions.
  - The owner sees the labelled list and may overrule any label.
- **Run pass (per arm, per run):** #3103 is caught, and at least 2 of the 4 sense positives are caught.
- **Arm pass:** the run passes in at least 2 of 3 runs, and the arm averages at most 9 false flags per run (2% of 444 lines).
- **Reported but outside the rule:** the real new errors found, and the time and cost per call.

## Decision

An arm that passes earns a larger test on fresh files with fresh known errors, which would be frozen in its own protocol. An arm that fails stops.

Nothing ships from this pilot in either case.

## Amendment 1 (2026-11-30, after the DeepSeek run, before any Gemini call)

The owner asked to run the same check on a Gemini runner with the same files. Everything else stays as frozen: files, prompt, known positives, arms, reading rules, scoring and pass rule. Three things change.

- **Runner:** `vertex-gemini-3.8-flash` (OpenRouter, reasoning medium, JSON mode on, `chunk_size` 30, so arm B's chunks are unchanged).
  - This is the family that wrote the English, so a miss may also mean the checker shares the writer's reading.
- **`timeout_s`:** overridden in memory to 600 (saved value 240), because every whole-file call on the 181-line file failed on DeepSeek. The saved settings are not changed.
- **Request tag:** a neutral line, `Request <first 8 hex of sha256 of the call key>`, is put before the user message. DeepSeek's repeats came back as cached copies; the tag makes each call distinct. It names no arm or version.

Records go to `records-gemini/`; labels and scores go to `*-gemini.json`.

## Amendment 2 (2026-11-30, the question test, frozen before any of its calls)

The owner asked to try a question test, after both runners failed the flag-only check. It runs on the same files, versions and known positives, under the same pass rule. The method is new.

**Method:** run in three steps.
1. **Questions.** One call per chunk sees the Japanese only: the line ids, speakers with their English names, and the Japanese. For each line it writes up to 2 multiple-choice questions on who, what happens, yes or no facts, and key-word sense, with the right answer as the Japanese means it in the scene.
2. **Answers.** One call per chunk and version sees that version's English only, plus the questions. The options are shuffled by a seeded random order, and "Not stated" is added last. The call answers from the English alone.
3. **Comparison.** Code compares each answer with the writer's key.

**Calls:**
- 30-line chunks with 15 lines of context on each side, giving the same 9 chunks as arm B.
- `vertex-gemini-3.8-flash`, with its saved settings (240 s timeout) and the neutral request tag.
- 3 runs. Each run writes new questions, and both versions answer the same questions.
- 81 calls in total: 27 for questions and 54 for answers.
- A call that fails or parses nothing is retried once. After that, its lines raise no flag, and the failure is reported.

**Flag:** a line is flagged in a run and version when any of its questions is answered differently from the key. Answering "Not stated" counts as different. An unanswered question raises no flag.

**Hit:** a flagged known positive where a mismatched question is about the real problem: rest against holiday, or who did the thinking or not-saying for #3103.

**Labelling:** every other flag is labelled by Claude, blind to the run, as a real error or a false flag. A flag caused by a wrong key is false. The owner may overrule any label.

**Pass rule:** unchanged.
- A run passes when it catches #3103 and at least 2 of the 4 sense positives.
- The method passes when at least 2 of 3 runs pass and it averages at most 9 false flags per run (444 lines across both versions).

**Bias note:** Claude wrote the prompts knowing the known errors. The question categories are the same generic ones as before, and the questions themselves come from the model reading the Japanese.

Files: `build_qa.py`, `win-qa/`, and `records-qa/`.

## Amendment 3 (2026-11-30, after Amendment 2's calls all failed, before any agy call)

Amendment 2's first attempt sent no question: every call got HTTP 403 "Spend cap breached" from the Vertex provider. Its records are kept as `records-qa-aborted/`. The owner chose `gemini-3.8-flash-medium`, the agy runner, so three things change.

- **Runner:** `gemini-3.8-flash-medium` (agy: 300 s timeout, 2 calls at a time, the runner's own concurrency). It is called through the runner's own command and process handling, and the full response is kept.
- **Prompt limit:** agy refuses prompts over 30,000 characters. An answer prompt over that is split mechanically: its questions are halved until each part fits, the same English goes with each part, and the answers are merged into one record.
- **Everything else is unchanged:** prompts, request tag, method, scoring and pass rule.
