# Narrator line in the style guide: protocol (2026-12-03)

This is an experiment only, on throwaway copies, with no product change. It is frozen before any model call. Scripts and records are in `.superpowers/narrator/` (git-ignored).

## Question

Does one style-guide sentence naming the narrator, and tying them to their speaker tag, fix Draft's narration-referent errors without causing new ones?
- **Why:** two hard Draft errors (#3103 DOINAKA, #3749 dc5fl) give a narration line's action to the wrong person, and every runner tried fails them (hydrogen 1 of 3 each). Both follow the narrator's own spoken line.
- **The gap:** Draft is never told who narrates. dc5fl's Characters block lists 玖星 創眞 with no narrator note. DOINAKA's narrator appears only as "お兄ちゃん → Brother", plus "a protagonist" in the guide's Context line.
- **The research agent ranked this first** (follow-up 10).

## Material

**Requests:** built by today's Draft builder (`_build_draft_request`, Japanese-only history) on throwaway copies of the pilot snapshots: `stack-doinaka/db/base.db` and `stack-pilot/db/control.db`. Both use the current (post-stack) guides from `draft-attrib/new-guides.json`. Script: `narrator/build.py`, output `win/requests.json`.

**Chunks (7):**
- **The five frozen hard-line chunks:** DOINAKA file 2 chunk 1 and file 33 chunk 2; dc5fl file 40 chunk 0, file 153 chunk 1 and file 170 chunk 2. Their line ids match the 2026-12-01 requests.
- **Two heroine-narrated dc5fl chunks, as controls.**
  - **Why:** dc5fl has 25 files whose narration says 私 or あたし more often than 俺.
  - **Rule:** take the 30-line grid chunks with the most narration lines holding 私 or あたし, two from different files, skipping any chunk with an H-keyword hit.
  - **Picked:** file 223 chunk 2, 瑞花 narrating, 21 narration lines; and file 142 chunk 0, 愛乃亜 narrating, 13. Read by Claude: neither is an H scene.
- **DOINAKA has no point-of-view switch:** its narration has 255 lines with 俺 against 2 with 私 or あたし.

## Arms

- **Base:** the request as built.
- **Narr:** the same build, with one bullet added as the first line under the guide's "Narration" heading. Nothing else differs.
  - **dc5fl:** "Narration (a line with no speaker) is the first-person voice of the protagonist, Kujou Souma, whose spoken lines carry the speaker tag 創眞. When narration says "I", or leaves out who acts, speaks or feels, read it as him unless the context shows someone else. Some scenes are narrated by a heroine instead: when the narration refers to itself as 私 or あたし, the narrator is the heroine who uses that word in her own spoken lines in the scene."
  - **DOINAKA:** the same first two sentences, naming "the protagonist, Asumi's older brother" and the tag お兄ちゃん (Brother), without the heroine sentence.

## Runs

- **Runner:** `gemini-4-hydrogen-medium` (the live Draft runner, agy).
- **Calls:** each request 3 times per arm, 42 calls in all, 2 at a time.
- **Where:** a hidden one-off task on the owner's Windows box, through the 2026-11-30 draft-attribution harness. One retry when a call fails or nothing parses.
- **Cleanup:** the temp folder is deleted afterwards.

## Scoring (Codex, arm-blind)

**Items:**
- Every narration line (no speaker) among the 7 chunks' targets: 58 lines.
  - Hard lines: #3103 and #3749.
  - Controls: the other 56. 34 of them are in the heroine chunks.
- **Reported, not scored:** #16632, a dialogue line where a past self must be "she".
- **What each item shows:** the chunk's Japanese (with history and speaker tags) and every distinct English version of the line from the 6 outputs, in a seeded order (seed 20261211). Identical versions are judged once.

**The question:** "Who does each action, speech, thought or feeling in this line, by the Japanese and its context? Does the English give each one to the right person, including who 'I', 'we', 'he' or 'she' is?" Answer **right** or **wrong**; a wrong answer says who it should be. Referents only, not style or other meaning.

**Assessors:**
- Two Codex `gpt-6-luna` (reasoning high), in separate sessions with the chunks in opposite orders.
- **Confirmed wrong:** both assessors say wrong. When only one does, a third session decides, shown both reasons.
- **Sessions:** fresh empty folder, `-s read-only`, `--ephemeral`, `--ignore-user-config`. A session that runs a command is void and runs again. An unparseable reply gets one retry.

**Missing:** a line missing from a reply after the retry counts as not right, and is reported.

## Bars (both must hold)

1. **Hard lines:** narr is right on #3103 and #3749 in at least 5 of 6 (line × run). Base is reported (2 of 6 on 2026-12-01 under the old builder).
2. **No new errors:** on the 56 control lines, narr's confirmed-wrong count (line × run) is at most base's count plus 1.

## Result use

- **Both hold:** propose a narrator sentence for each project's style guide, for the owner to approve once per project (on Reference), with the heroine sentence where a game switches narrator. No code change.
- **Either fails:** no product change. The next candidate is the research agent's omitted-subject markers, and only if the hard lines improved.
