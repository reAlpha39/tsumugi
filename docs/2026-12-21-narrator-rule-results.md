# Narrator sentence in the Draft prompt (2026-12-21)

**Found:** owner play-test of `one-night-after`, Ran route a. `ran_a_01` 164-179 and `ran_b_06` 249-269 are Ran's narration, but live renders them "she". In both, a Draft chunk opens in the protagonist's narration and switches to Ran's partway through. The Japanese at the switch has no pronoun (164 部屋に入ってすぐ――).

**A check after Draft was not built.** A read-only sweep of every Windows project (`.superpowers/callback-set/counts/pov_all.py`) found heroine-narrated blocks by narration pronouns, then flagged blocks whose English mixes she-only and I narration. It flagged 7 blocks on `one-night-after` (2 real), 19 on `dc5` and 31 on `dc5fl`, mostly correct "she" for other women in a heroine's scene. That is too noisy to send scenes to Escalate.

**Test** (`.superpowers/callback-set/narrator-test/`, read-only copies; content guard on for Codex; Vertex through OpenRouter as a hidden scheduled task on Windows):
- Arms: one sentence appended to the Draft system prompt, against the live Draft request. The rendered product request is byte-identical to the tested one.
- Chunks:
  - `ran_a_01` 150-179, where Ran narrates from 164;
  - `ran_b_06` 240-269;
  - four `one-night-after` controls;
  - four harm controls from `dc5` and `dc5fl`: two third-person flashbacks ("the girl", "the young man") and two where the protagonist narrates a heroine.
- First wording ("...while the protagonist is not there, that character is narrating..."):
  - `gpt-6-luna`: `ran_a_01` wrong in 9 of 13 runs without it, 0 of 13 with it; no harm in the controls.
  - `vertex-gemini-3.8-flash`: `ran_a_01` wrong in 6 of 6 without it, 0 of 5 with it. But in 1 of 3 runs it turned third-person control lines into "I", one of them a clear error: dc5fl Kako scene line 23 read "I say, putting my back into the finishing touches".
- Shipped wording (narrowed: "usually at a scene change", "if the protagonist is not in the scene", "While the protagonist is in the scene, or when the narration describes characters from outside (the girl, the young man), keep the person the earlier narration uses"):
  - Vertex: `ran_a_01` right in 5 of 5 complete runs; no harm flips.
  - Luna: right in 5 of 6. The sixth run kept one line as "herself" (179).
  - Harm: one "we" became "I" for the protagonist's own narration (dc5 com19601031b1 56).
- `ran_b_06`: its live error did not reproduce in either arm.
- 212 calls in all: 113 Luna, 99 Vertex.

**Change:** the default Draft system prompt ends with the sentence (`DRAFT_NARRATOR_RULE`). `open_db` upgrades an untouched previous default (`_upgrade_narrator_template`), and an edited template stays. Cost: about 90 input tokens per Draft call.

**Limits:**
- One game, one failing chunk.
- Measured on `gpt-6-luna` and `vertex-gemini-3.8-flash`; `gemini-4-hydrogen-medium` (agy) is untested.
- On Vertex, the `ran_a_01` chunk returned a cut reply (5 of 30 lines) in 2 of 12 runs with a sentence, against 0 of 6 without; the pipeline resends missing lines.
- The sentence speaks of "the protagonist"; a game with no single protagonist is untested.
- Review, Fluency and Escalate have no such sentence.

**Field check after deploy:** Prompt Studio's Draft tab on a project with the default template shows the sentence last in the system prompt. Then redraft `ran_a_01` 150-179 on a copy of `one-night-after`, or read the next new project's first heroine-narrated scene.
