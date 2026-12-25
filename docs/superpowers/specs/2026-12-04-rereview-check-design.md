# Re-review check: design (2026-12-04)

This spec is for the owner to approve before any code. Evidence: `docs/records/2026-12-04-rereview-cascade-{,2-}{protocol,results}.md`. The owner accepted screen 2, with its fallback deviation, on 2026-12-04.

## What it changes

Today, re-review compares each Fluency rewrite with the earlier English and **restores on any lost nuance**. On the screens, that put back 52 of 63 Fluency lines the owner had preferred blind, and twice put back a wrong Draft line over a correct fix (#1068, #3888).

The re-review check adds one step, only where re-review wants to restore or flag a line Fluency changed:
- **A second model reads the whole scene and decides keep, restore or flag, under the owner's material-only rule (2026-12-04).** Keep means Fluency's line stays. Restore and flag let re-review's decision stand.
- **It never rewrites.**
- **Everything else in re-review is unchanged.**

## Behaviour

1. **When it runs:** in the pipeline's re-review pass (`repairs_only`), after the re-review reply for a chunk and before `_save_review`. It runs for each line whose reply is `restore` or `flag`, where the line's earlier text came from **Fluency** (`earlier.changed_by` names Fluency).
   - Lines that Auto-fix changed are not checked (untested; re-review already treats those leniently).
   - First Review, Fluency and Escalate are untouched.
2. **One call per line**, as tested.
   - **Request:**
     - the line's Japanese, the earlier English and the Fluency rewrite;
     - the 30-line scene around it (15 before, 14 after), in Japanese with current English. The line's own English is hidden, and so is the English of any other line in the chunk that is being checked;
     - the **recall block**: up to 4 earlier lines that share kanji/katakana bigrams with the line, from the same file before the scene and the previous file, ranked by inverse-document-frequency weight;
     - the characters and the glossary.
   - **Never sent:** re-review's own note.
   - **Reply:** `{"<id>": {"action": "keep"|"restore"|"flag", "note": "..."}}`, parsed by the review parser (`review=True, restore=True`).
3. **Outcomes:**
   - **keep:** the re-review reply is replaced by a keep. The line keeps Fluency's text, and History records an entry: "Re-review check kept Fluency's rewrite: <note>".
   - **restore or flag:** re-review's reply is applied as today. The check's note is recorded beside it.
   - **A failed, blocked, timed-out or unreadable call:** re-review's reply is applied as today (the fallback the owner accepted), and the log says so. The quota gate and Stop work as they do for the Judge call.
4. **Records:**
   - an `AiResponse` per check (stage `rereview_check`, so re-review's own counts stay unchanged; author `check:<runner>`; action `kept`, `confirmed` or `failed`);
   - a Live log line per decision, with a `#id` link;
   - counts under `job.summary["rereview_check"]`: `asked`, `kept_fluency`, `confirmed`, `failed`.
5. **Prompt:** a new `PromptTemplate` stage, `rereview_check`.
   - Its default system and user text are screen 2's `system.txt` and `user.txt`, with variables `{characters}`, `{glossary}`, `{recall}`, `{scene}`, `{id}`, `{speaker}`, `{japanese}`, `{earlier}` and `{rewrite}`.
   - It is visible and editable in Prompt Studio like other stages, and an untouched default is upgraded on open.

## Owner decisions (2026-12-04)

1. **Runner:** the project's **Escalate** runner. Every project's Escalate runner is `gemini-4-neon-medium`, the tested model. When Escalate is Off, the check is off.
2. **Default:** **on** for every project with an Escalate runner, with a project option in Settings > Pipeline, "Check re-review restores", to turn it off.

## Cost

- Calls go only to lines re-review restores or flags among Fluency rewrites: about 6–11% of Fluency rewrites, or 2–3% of all lines.
- Each call is one neon request of about 5–14k characters, taking about 20–60 s.
- The calls run one at a time within a chunk, with files in parallel. They are not batched, as tested.

## Known limits (to `docs/known-limits.md`)

- **Safety was tested on 40 blatant and 40 subtle planted errors,** all caught where neon answered. Real subtle errors outside those classes are untested.
- **Recall is lexical.** A callback with no shared kanji or katakana gets no help.
- **agy's prompt filter blocked 2 of 301 calls on a nudity scene.** Those lines fall back to re-review's decision.
- **The material-only rule lives in the check's prompt, not in re-review's.** Re-review still restores hedges, and the check decides whether that stands.

## Tests (TDD)

- **The gate:**
  - `restore`, `flag` and `rewrite` replies on Fluency-changed lines are checked (a re-review `rewrite` on a changed line is already a flag);
  - `keep` replies, Auto-fix lines and first Review are never checked.
- **Outcomes:**
  - a check `keep` turns into a kept line with a History note;
  - a `restore` or `flag` applies re-review's reply;
  - a failure, a block or a missing entry applies re-review's reply and logs the fallback.
- **The scene and recall builders:**
  - the window edges and file boundaries;
  - the line's own English hidden;
  - the bigram filter (kanji/katakana only, tags and 《》 stripped);
  - the IDF ranking;
  - the previous-file pool.
- **Records:** summary counts and records.
- **Template:** seeding and the untouched-default upgrade.
- **Stop:** Stop and quota behaviour match the Judge call.

## Field check

On the owner's Windows box:
1. Run the pipeline on one dracuriot or dc5fl file that has Fluency rewrites.
2. Confirm the log shows the checks and the summary counts add up.
3. Read every line the check kept against its Japanese: no material error.
4. Confirm a restore it confirmed carries both notes.
5. Check Prompt Studio's new tab in Light and Dark at 896 and 1440 px.
6. **Codex meaning check:** Codex `gpt-6-luna` checks every line the check kept on that run: two assessors plus adjudication, with the whole 30-line scene and the material-only rule. Any confirmed material error stops rollout until it is looked at.

## Out of scope

- Batching several lines into one call.
- A DeepSeek second opinion.
- Checking Auto-fix lines.
- Changing re-review's own prompt.
- Changing first Review or Fluency.
