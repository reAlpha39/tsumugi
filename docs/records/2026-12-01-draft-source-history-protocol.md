# Draft with Japanese-only history: pilot protocol (2026-12-01, draft for the owner; frozen before any model call)

**Question:** if Draft's earlier lines (its "history") are shown in Japanese only, without their English, is the English no worse to the owner and no worse in meaning?

**Why:**
- Draft's prompt shows the previous 10 lines of the file together with their current English. On DOINAKA that let one stray Draft slip (#76, "Not just a day off") be copied into #91, and Fluency then changed #84 and #87 to match (`docs/2026-11-30-draft-attrib-results.md`).
- With the correct #76 in view, #91 was right in 30 of 30 drafts.
- The outside research ranks Japanese-only history first: no extra calls, and it stops errors crossing chunk boundaries. The cost is possible drift in recurring wording and voice. Names and terms stay pinned by the glossary, and Fluency still sees 15 lines of English on each side.

**What this pilot can and cannot show:**
- Cascades like #76 → #91 are rare. A 120-line sample will seldom contain one.
- So the pilot tests **non-inferiority**: the owner's read and the meaning count must not get worse.
- The benefit itself, fewer cascades, rests on the mechanism measured on 2026-11-30.

## Base

- **Source:** a fresh backup of live `doinaka`: sqlite backup API on Windows, then scp, then the temp copy deleted. Its sha256 and the Windows HEAD are recorded before any call.
- **Live DOINAKA now carries the shipped defaults:** the stacked guide (9,144 characters), fact-level first Review, recompose Fluency at 5 lines per call with 15 lines before and after. Both arms use them unchanged.

## Arms

Both arms are new, each on its own copy of the base.

- **Control:** the shipped code as it is. Draft's history shows each earlier line's Japanese followed by its English.
- **Candidate:** the same code, with one change in the harness only. Draft's history is rendered with `with_translation=False`, so the earlier lines appear in Japanese only.
  - Every other stage is untouched: Review, Fluency, re-review, Escalate and Judge keep their own contexts.
  - Draft's preview (the lines after) is already Japanese only.
  - The patch replaces `app.translation.pipeline.format_context` for Draft's `history` value only. A self-check asserts that a rendered Draft prompt has no "→" line in the candidate and does have one in the control.
- **Runners, both arms:**
  - Draft, Review, Fluency, Escalate and Judge on `vertex-gemini-3.8-flash`;
  - Auto-fix on `gemini-4-hydrogen-medium`;
  - Fallback is live (`vertex-deepseek-4.1-flash`). This is as in the DOINAKA replication.
- **Procedure,** per arm:
  1. Draft with `include_drafted` over the scope, then first Review. Check that every line in scope was redrafted and reviewed.
  2. Run the normal pipeline over the scope.
- **Run order:** seeded (20261231), both arms in one scheduled task the same day.
- **Harness:**
  - adapted from `.superpowers/stack-doinaka/win/` into `.superpowers/source-history/win/`;
  - work folder `%TEMP%\tsumugi-sh`;
  - any folder under the server workspace is refused, and live doinaka is never written.

## Material (drawn by `draw.py`, seed 20261230, before any model call)

- **Eligible files:**
  - DOINAKA `steam_` scenes, all ages;
  - not one of the 12 files of the 2026-11-30 replication;
  - at least 60 lines, so there is at least one chunk after the first.
- **Windows:** 12 windows, one per file.
  - Each window is the first 10 lines of a Draft chunk after the first: lines 30k to 30k+9 on the file's 30-line grid, with k ≥ 1. That is where Draft's history differs most between the arms.
  - Every line has Japanese text, and at least 3 lines have a speaker.
  - No line is in the 30 benchmark chunks, which hold the guide's 8 DOINAKA example pairs.
  - If 12 cannot be drawn, stop and report; the rules are not relaxed.
- **Run scope:** the chosen files, whole.

## Gates before the read

The pilot stops without the owner's read if any of these fails:
- no candidate-only export omissions;
- Triage at most control + 3;
- at least 8 of the 12 read windows differ between the arms.

## Read

- **Packet:** short, as before. Up to 3 differing lines per window, in line order, sides seeded (20261232), the candidate on side A in 6 windows.
- **Answer format:** `<window>: A, B or same | slight or clear | <optional line>`.
- **Read bar (non-inferiority):** the candidate holds up if the control wins no more than the candidate's wins + 2. Ties are not wins. One read only.

## Meaning gate (runs after the read, whatever its result)

- **Procedure:** as in the DOINAKA replication, over every line of the 12 read windows.
  - **Assessors:** Codex `gpt-6-luna` at reasoning effort high, launched by Claude in empty folders with read-only, ephemeral sessions.
  - **A:** 2 assessors × 2 files of 6 windows.
  - **B:** single-version checks, then one re-ask with the whole window plus 20 lines before.
  - **C:** one arm-blind adjudication.
  - **X/Y seal:** seed 20261233.
- **Counting:** as before; the confirmed-error rule and the treatment of equal, worse and unresolved items are unchanged.
- **Pass:** the candidate's confirmed count is no higher than the control's.

## Decision (frozen)

**Japanese-only Draft history becomes a product change only if:**
1. the gates pass;
2. the read bar holds;
3. the meaning gate passes.

**Then:** a short design and plan, a test-first code change (a Draft history setting, or the new default), then the owner's go.

**Otherwise:** no product change. The narrow "X じゃなくて Y" check after Draft is the fallback lead.

## Recorded, descriptive

- Windows whose English differs, and how many lines differ.
- **Boundary consistency:** forms of address, 兄さま and other honorific renderings, and recurring non-glossary phrases in the 5 lines either side of each chunk boundary, counted per arm.
- Draft prompt size per arm; Review changes, Fluency rewrites, re-review restores, Escalate outcomes; tokens and wall time.
