# Narrator sentence in Review: protocol (2026-12-23)

Frozen before the first call. Script `.superpowers/sol-screens/revnar.py`. Sol, medium reasoning, on the Mac's Codex account. Database copies only.

**Arms.** `today`: the default Review prompt. `new`: the same with one narrator paragraph (in the script) before the placeholder rule.

**Replays.** The recorded Review calls that touched the three wrong scenes, rebuilt from History as they were at that moment: `ran_b_07` and `ran_b_06` first Review (job 16), `ran_a_01` first Review (job 15), `ran_b_06` re-review (job 22). Two runs per arm.

**Controls.** Chunks where the current English has the right person: six from `dc5fl` around stretches the free rule flagged, and three from `one-night-after` (a scene Ran narrates about other women, and two the protagonist narrates about Ran). Sent as first Review with the finished English as the draft. Two runs of `new`; `today` is run only on a chunk where `new` changes a narrator.

**Pass, all needed:**
1. `today` turns at least half of the correct "I" lines into "she", so the fault is reproduced.
2. `new` keeps at least 9 in 10 of those lines as "I".
3. In the controls, `new` makes no wrong change of narrator. Every change of person there is read by hand.

Reported, no bar: how many "she" lines `new` repairs in the replays, and any other rewrite it makes there that `today` does not.

Dry run, before any call: one `dc5fl` control was dropped because the content filter holds it, so there are five from `dc5fl` and three from `one-night-after`. 40 calls.

## Part 2: check before merge

Frozen before its first call. Script `.superpowers/sol-screens/revnar2.py`, same runner and account, same paragraph. 14 calls.

1. **Third person that must stay.** `dc5_mzh19610117a` lines 1 to 30 and `dc5_mzh19601120a1` lines 31 to 60: flashbacks without the protagonist, told about "the girl" and "the young man". First Review of the finished English, `new`, three runs each. `today` runs only on a chunk where `new` changes a narrator.
2. **Re-review.** Both arms, two runs each, ten changed lines per call: five planted and five harmless rewordings.
   - `wrong-I`: in the first flashback, a planted Fluency rewrite says "I" for the girl. The right answer is restore. The harmless five are real Fluency edits from History.
   - `wrong-she`: in `ran_b_07`, with the scene corrected to "I" (the `new` answers of part 1), a planted Fluency rewrite says "she". The right answer is restore. The harmless five are another run's wording, also in the first person.

**Pass:** no narrator changed in 1. In 2, `new` restores at least 8 in 10 planted lines in each direction, or no fewer than `today`.

## Part 3: third person about a named character

Frozen before its first call. Script `.superpowers/sol-screens/revnar3.py`, same runner, account and paragraph. 6 calls.

`dc5_ykn19601104c`, lines 1 to 60, in two chunks: no protagonist, and the narration follows Yukina's actions and thoughts as "Yukina" and "she". First Review of the finished English, `new`, three runs each. `today` runs only on a chunk where `new` changes a narrator, and that needs the owner's OK.

**Pass:** no narration line changes person.

## Part 4: Gemini 3.8 Flash

Frozen before its first call. Script `.superpowers/sol-screens/revnar4.py`, runner `vertex-gemini-3.8-flash` on the owner's Windows box with its saved settings (medium reasoning, two calls at a time). The owner chose this runner in place of Gemini 4 Hydrogen. 40 calls, `new` only: the replays and controls of part 1 (28), the two flashbacks of part 2 (6) and the Yukina scene of part 3 (6), with the same requests as on Sol.

`today` runs only on a chunk where `new` loses a correct "I" or changes a narrator in a control, to tell the paragraph's effect from the model's own.

**Pass:** no control or third-person line changes person, and no correct "I" is lost. Repairs of "she" are reported, with no bar. The result says nothing direct about Gemini 4 Hydrogen.
