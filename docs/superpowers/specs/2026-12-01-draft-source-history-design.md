# Draft history in Japanese only (design, 2026-12-01)

**Intent:** stop one Draft slip from being copied into later lines.

Draft's prompt showed the previous 10 lines of the file with their current English. On DOINAKA, a slip on #76 ("Not just a day off") was copied by Draft into #91, and Fluency then harmonised #84 and #87 to it (`docs/records/2026-11-30-draft-attrib-results.md`). With the right #76 in view, #91 was right in 30 of 30 drafts.

**Decision:** Draft's `{{history}}` shows each earlier line's Japanese (with its speaker) and never its English. It is the default for every project, with no setting: a switch nobody uses is code to keep. Draft's preview is already Japanese only.

**Evidence:**
- **Pilot result** (`docs/records/2026-12-01-draft-source-history-results.md`, 12 DOINAKA scenes, 1,582 lines): gates pass; the owner's blind read 7–5 for Japanese-only; the Codex meaning gate 5 against 5.
- **What it shows:** non-inferiority on one game. The benefit is argued from the cascade measurement.

**Approaches considered:**
1. Japanese-only for Draft alone: chosen.
2. Also for Review, re-review, Escalate and the Judge: rejected for now. Those stages need the neighbours' English to see consistency and match voice (the outside research, follow-up 3). Review is the one to revisit, if it is seen waving a bad line through to match earlier English.
3. A 2–3 line English overlap: rejected. It would reopen the cascade at every chunk boundary, with no measured upside.
4. A longer Japanese window: not now. The remaining hard errors look one line back.

**Change:** `app/translation/pipeline.py` `_request`: `"history": format_context(context.history, with_translation=False)`.

**Test:** `test_draft_history_shows_the_earlier_lines_japanese_but_not_their_english`. Draft's history holds the earlier Japanese and no "→" English line; Review's prompt still holds the neighbours' English.

**Not changed:**
- the Draft templates (the history heading already reads "Previous lines (context only, do not translate)");
- prompt budgets and the failure ladder;
- every other stage.

**Field check after deploy:** a pipeline run on one file with at least 2 Draft chunks. Its second chunk's Draft prompt (Prompt Studio's Draft tab, or the job's response log) shows earlier lines with no "→" line.
