# Narrator sentence in the Draft prompt (2026-12-21)

**Found:** owner play-test of `one-night-after`, Ran route a. `ran_a_01` 164-179 and `ran_b_06` 249-269 are Ran's narration, but live renders them "she". In both, a Draft chunk opens in the protagonist's narration and switches to Ran's partway through. The Japanese at the switch has no pronoun (164 部屋に入ってすぐ――).

**A check after Draft was not built.** A read-only sweep of every Windows project (`.superpowers/callback-set/counts/pov_all.py`) found heroine-narrated blocks by narration pronouns, then flagged blocks whose English mixes she-only and I narration. It flagged 7 blocks on `one-night-after` (2 real), 19 on `dc5` and 31 on `dc5fl`, mostly correct "she" for other women in a heroine's scene. That is too noisy to send scenes to Escalate.

**Test** (`.superpowers/callback-set/narrator-test/`, `gpt-6-luna` medium, Mac Codex login, content guard on, 56 calls):
- Arms: one sentence (`DRAFT_NARRATOR_RULE`) appended to the Draft system prompt, against the live Draft request. The rendered product request is byte-identical to the tested one.
- `ran_a_01` chunk 150-179: Ran's lines read she/her in 9 of 13 runs without the sentence and in 0 of 13 with it.
- `ran_b_06` chunk 240-269: right in 3 of 3 in both arms; the live error did not reproduce.
- Controls, 3 runs per arm: `nana_a_03` (Nana narrates, then the protagonist), `tukiko_b_08`, `ran_a_12` and `ran_a_11`. No narrator error and no change of meaning. One line in `tukiko_b_08` drops "I" ("it feels like she..." against "I can tell she...").

**Harm check** (24 more calls, same runner): four chunks from read-only backups of `dc5` and `dc5fl`:
- Two third-person flashbacks: the girl and the young man.
- Two where the protagonist narrates a heroine's actions.
- No she or he line turned into I in any run.
- Two lines of the protagonist's own narration went from "we" to "I" (com19601031b1 53 and 56, where he is hiding with Yuyu).

**Change:** the default Draft system prompt ends with the sentence. `open_db` upgrades an untouched previous default (`_upgrade_narrator_template`), and an edited template stays. Cost: about 70 input tokens per Draft call.

**Limits:**
- One game, one failing chunk.
- Only `gpt-6-luna` was measured; `gemini-4-hydrogen-medium`, the Draft runner on most projects, is untested.
- The sentence speaks of "the protagonist"; a game with no single protagonist is untested.
- Review, Fluency and Escalate have no such sentence.

**Field check after deploy:** Prompt Studio's Draft tab on a project with the default template shows the sentence last in the system prompt. Then redraft `ran_a_01` 150-179 on a copy of `one-night-after`, or read the next new project's first heroine-narrated scene.
