# Tsumugi: agent instructions

Read this first when you resume work. It is the hand-off: what the project is, where the plan stands, how to run and test it, and the rules the owner has set. Update it when a part finishes (see "Keeping this file true").

## What this is

Tsumugi (named 2026-10-26; the GitHub repo is `reAlpha39/tsumugi`; the local folders are still `game-translator`, the config dir is still `GameTranslator` and the UI title still says "Game Translator") is a local tool that translates Japanese visual novels (Kirikiri engine) into English and ships the result as a drop-in game patch. It is agent-centric: agents draft, review, check and fix lines; the owner only handles the "Needs you" exceptions, approves setup once, spot-checks a sample, and play-tests. Clean lines auto-accept and ship without per-line approval.

- Backend: Python 3.12+ (FastAPI, SQLAlchemy, SQLite) in `backend/`. Frontend: React, Vite, Tailwind, Lucide in `frontend/`. Bundled Windows tools in `tools/` (Xp3Pack, KirikiriDescrambler, `version.dll`, VNTextPatch).
- Windows only. The server binds to the LAN behind an access token. The test game is D.C.5 (CIRCUS, protected Kirikiri Z with `.scn` scenes), imported as project `dc5`.
- The draft runner on the owner's machine is `agy-gemini` (an `agy` agent CLI runner, `gemini-3.8-flash-medium`).

## Where the plan stands

- **Done:** M0, M1 (vertical slice), PK (protected Kirikiri Z), M4a (agy runner for the draft stage), M2a (characters, glossary, VNDB import, speaker name, Family/Given parts, automatic speaker naming), gate G1 (the first full D.C.5 draft, 2026-10-24), H1 (agy hardening complete: H1a failure ladder, retries for blocked prompts, streak limits, prompt length in log; H1b stop kills in-flight call, process tracking for exit handler, 409 re-translate test), field-checked on D.C.5 2026-10-25 (a Stop ended a running 16-line chunk within seconds; the blocked-prompt path and agy's own text under a failed line were not exercised live). All earlier parts field-checked on D.C.5. M2b (History and diff) is done and field-checked on D.C.5 2026-10-25: any line, accepted or not, shows its history (stage, author, time, action, note, word diff) in a line inspector pane on All lines and in Needs you, plus the speaker's character card on All lines. U1 (UI redesign, U1a to U1e, field-checked on D.C.5 in both themes 2026-10-25): tokens, dark theme, nav rail with run card, Live log and separate scrolls on Run, State pills and 360px inspector on All lines, eight routed Settings sections and Characters editor, Needs you filter chips with counts and pinned Approve bar, git-style History with #id, and the Logs page with status chips, Failures view, retries, Refresh and Copy log. M2c (Spot-check, auditing a sample of auto-accepted lines, done and field-checked on D.C.5 in both themes 2026-10-26): sample and verdict persistence (`SpotCheckSample`, `SpotCheckItem`), `spot_check.py` rules and `/api/projects/{slug}/spot-check` API, `Sent back` reason group in Needs you, `SpotCheckPage` with filter chips (`To check`, `Looks good`, `Sent back`), keyboard shortcuts (`G`, `S`, `J`, `K`), `Next sample` button and finished banner, and NavRail navigation item. The field check drew a sample, judged three lines, saw the sent-back line in Needs you under its chip with its reason and History entry, reloaded, drew a second sample, and got 404 for a verdict on a line outside the sample. It did not exercise a verdict change in both directions, the finished banner, a line dropping out of its sample, a Send back with no reason or an empty pool (tests cover them). M2d1 (Prepare and Setup, glossary end to end; field-checked on D.C.5 in both themes 2026-10-26): a `prepare` job finds glossary candidates in code (katakana, kanji compounds, forms of address; 5 or more lines), asks the runner in concurrent batches of 10 up to its `max_concurrency` (200 candidates per run), and stores `Proposal` rows; the Setup screen (Glossary tab) lists them most frequent first with the agent's why, a drift marker, code evidence ("Hyouji in 11 of 37 lines") and samples, and Accept (with edits), Reject, Restore, Accept all and Reject remaining; an accepted proposal writes a `GlossaryEntry` that reaches the next draft prompt. The field check ran two full runs on D.C.5, a Stop, a re-run, Restore, Reject remaining, Accept all with a conflicting entry, a refused Accept, and a re-translation of line #1478 that used the accepted `Hakarigoto`; the concurrent batches were added after it and verified on D.C.5 separately (4 batches at once, 4 min 25 s against 9 min 27 s sequential; then 20 batches in 5 min 55 s, about 3.3 times faster than one at a time, no failures). A re-run keeps pending proposals and an explicit "Ask declined terms again" re-asks declined ones. Backend 1,088 and frontend 837 tests passed at the last code commit. M2d2 (Prepare and Setup, Characters and Style guide; field-checked on D.C.5 in both themes 2026-10-26): the same prepare job now also asks about speakers (an existing character with no speaking style and 20 or more lines, or a speaker label no character holds; 5 per batch, up to 40 per run) and, once per run unless one is pending, about the style guide; the Setup screen has Characters and Style guide tabs with a pending badge each, a Held block and an editable Speaking style (a label also gets an English name), and the style guide beside the text it was based on; Accept writes `personality_prompt` (creating the character for a label, and marking what it wrote as the owner's so a VNDB import keeps it) or replaces the style guide only while it still equals the text the proposal was based on; Accept all takes glossary and characters and leaves the style guide; the Run screen shows "Setup not reviewed yet: N proposals waiting" with a link. The field check ran one Run prepare again on D.C.5 (9 batches, 0 failures, 146k tokens in and 36k out: 2 new glossary proposals, 11 speaker styles, one speaker declined, no style guide change because the guide already covers tense and speaking styles), accepted one style with an edit (可子), re-translated #1478, saw the style guide tab through a throwaway draft made by blanking the guide for 2 s (restored exactly) with the 409 refusal, Reject and Restore, stopped a style batch (cancelled in 3 s) and checked the Run note. It did not exercise Accept all on real data (it would take 36 unreviewed glossary rows), a successful style guide Accept, "Ask declined terms again" for speakers, a speaker label with no character (D.C.5 has none), Stop keeping finished batches in a mixed run, the note at zero, or `Speaks like:` in a real prompt (events hold counts, not prompt text; unit tests cover it). Two sonnet reviewers found problems that were fixed: stale responses after a tab switch, a silent failed load, a bare `-` for an unnamed label re-asked every run, placeholder replies stored as styles or names, a style guide over 8,000 characters (now not asked, with an info event), and a guide the owner restored mid-run being replaced. Backend 1,192 (2 skipped) and frontend 872 tests passed at the last code commit. M2e (QC rules; field-checked on D.C.5 in both themes 2026-10-27): four warning rules (`RESIDUAL_JAPANESE`, `JP_PUNCTUATION`, `BOX_OVERFLOW`, `GLOSSARY_CONSISTENCY`) in `qc/rules.py`; `apply_qc` keeps "an `accepted` line is QC-clean" by sending an accepted line with an issue back to `drafted` (`reviewed` and `approved` lines keep their status); `qc/recheck.py` re-checks after a glossary save, a box-size or parser-settings save and a re-import, and from a Re-check QC button on Needs you that previews first (counts by reason, 10 samples) and applies on Send back; one record on the project (`Project.last_qc_recheck`) is shown as a note above Needs you; Fix punctuation (one click, an ASCII table) and Dismiss (per rule, per entry for the glossary rule, errors never) sit in the Needs you detail and the All lines inspector. The field check read the preview on D.C.5 (3,580 lines, 94 would go back: 60 Too long for box, 39 Glossary), sent them back through the UI, then ran a box-size change 46 to 50 and back and a throwaway glossary entry and its delete: both left every line as it was. It did not exercise Fix punctuation or Dismiss on real lines (D.C.5 has no full-width punctuation), a glossary save or Accept that sends a line back, a parser-settings save, a re-import, or the 409 during a run (tests cover them). Two sonnet reviewers found problems that were fixed (a bare `[` from `［`, a glossary save skipping ruby sources, Fix and Dismiss restoring an old status, an empty-key glossary Dismiss, a stale Re-check button and rail badge, shortcuts firing during a QC action, a wrong result text). Backend 1,279 (2 skipped) and frontend 940 tests passed at the last code commit.
- **Next: M2f** (Auto-fix; the master plan holds its done-when).
- **Then, in order:** M3a Review, M3b Fluency, M3c Escalate, M4b agy for the other stages, M2g Translation memory, M3d Prompt Studio. R1 (optional API key in the runner form, shown as read-only dots once saved) any time, before M3a. The "Name these speakers" button in Settings is deferred until all of those are done.
- G1 chose audit (M2b, M2c) over quality (M3a) and cost (M2g): 3,556 lines were accepted unseen, the draft reads well, and the defects found are glossary ones (M2d, M2e). M2b made those lines auditable; M2c lets the owner sample them.

Source of truth, in this order:

1. `docs/superpowers/plans/2026-10-23-master-plan.md`: order, dependencies, done-when of every remaining part.
2. `docs/superpowers/specs/2026-10-21-game-translator-design.md`: the v1 spec (section 10 has the re-cut table).
3. `docs/superpowers/specs/` and `docs/superpowers/plans/`: one short spec and plan per finished part (characters/glossary, agy runner, protected Kirikiri Z, speaker name, name parts, name speakers, agy hardening, history and diff, the UI redesign).

## How each part is run

1. Short spec in `docs/superpowers/specs/` that only states what the part decides or changes against the v1 spec.
2. Plan in `docs/superpowers/plans/`. A part over about 8 tasks is split first.
3. Run the plan subagent-driven (the `superpowers:subagent-driven-development` skill): implementer, task reviewer, fix rounds, then a final whole-branch review.
4. D.C.5 field check when the part changes what a run does or what a screen shows.
5. Merge to `main`, then set the part's status in the master plan and update this file.

**Every subagent runs on sonnet** (implementers, reviewers, fix rounds, the final review). No opus, no fable; the owner set this on 2026-10-23. Put extra care into the brief (name the risks, ask reviewers to run offline probes) instead of a bigger model.

## Run and test

Dev setup in a fresh checkout or worktree:

```
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements-dev.txt   # Windows: backend\.venv\Scripts\
cd frontend && npm ci
```

```
cd backend && .venv/bin/python -m pytest          # backend tests
cd frontend && npm test                           # vitest
cd frontend && npm run build                      # tsc -b + vite build
cd frontend && npm run lint                       # oxlint
cd frontend && npm run e2e                        # Playwright smoke (builds first)
python backend/main.py --no-browser               # start the server; prints local and LAN URLs with the token
```

The owner starts the real server on Windows with `start.bat` from the desktop session, because it launches the game. A server started over ssh cannot show the game. After a `git pull` on Windows the server needs a restart. Config lives in `GT_CONFIG_DIR` (default `%APPDATA%\GameTranslator`) and projects in `GT_WORKSPACE`.

## Owner's standing rules

- **Agent-centric.** When a choice is ambiguous, prefer the option that cuts per-line human work and keeps the agent's reasoning visible. Do not bring per-line approval back as the main path. Every AI action records a short "why" note. The Run screen centres on a live agent log with Decisions/Verbose and Pause/Stop.
- **UI must not look AI-generated.** No gradients or shadows; no emoji, robot or sparkle icons; no all-caps labels. IBM Plex Sans everywhere; monospace only in tag chips, the in-game message window and the revision ids in History. Since the owner's UI redesign (2026-10-25, "Paper Soft") rounded flat cards are allowed (10px radius, 1px rule, no shadow), controls are 6px, status chips are pills, and the app has a Light and Dark theme.
- **Fluency must stay natural but keep cultural terms** (honorifics and the like).
- **Own `.ks` parser in Python.** VNTextPatch handles `.scn` only.
- **Ask before pushing.** Merges to `main` have been local; the owner has pushed themselves.
- **Never store the access token or API keys** (not in memory, files, logs or commits). Ask for the token again each session.
- Repo is private on GitHub (`reAlpha39/tsumugi`, renamed from `game-translator`). Branch `main`; the stale `design/game-translator` branch is fully merged and safe to delete.

## Code conventions that matter here

- Tests first (RED, GREEN, refactor). Each new rule or branch gets a passing and a failing test.
- Immutable updates, small files, errors handled explicitly. Commit messages: `<type>: <description>` (feat, fix, refactor, docs, test, chore, perf, ci).
- A runner must never overwrite a line a human reviewed or approved. Re-extracting scripts must never lose translations. Export changes encoding and speaker names only for translated lines.
- Every subprocess gets an argument list, never a shell. Prompts to `agy` go inline (asking it to read a file stalled it and returned an empty response); an empty response is a failure.
- `tools/VNTextPatch/names.xml` is rewritten by every VNTextPatch run. Do not commit that change.

## Data model and behaviour worth knowing before you edit

- `Character`: `name_jp` key plus aliases, `family_en`, `given_en`, `name_en` (their join, used in the prompt), `speaker_en` (name box), gender, notes, speaking style, `vndb_char_id`, `user_edited_fields`, `auto_named`. Plus `GlossaryEntry`. Speakers resolve onto `Line.character_id` (tags trimmed before comparing).
- Export speaker is `speaker_en`, else `given_en`, else `name_en`, else the original tag. Only translated lines export.
- VNDB import writes the English name group as one and is blocked by any owner edit. It never writes `speaker_en`. VNDB has no family/given fields; the split comes from the space and is trusted only when both sides have exactly two parts.
- `run_pipeline` (`POST /pipeline`, the Run screen's draft; not `run_job` / `POST /jobs`) first names speaker tags that have no character with one extra runner call (`speakers.name_speakers`, marked `auto_named`).
- D.C.5 specifics: scenes are `*.ks.scn` (PSB) and are reached by a runtime dump (the bundled `version.dll` saves files the game opens to `unencrypted\`). Original line breaks are the two characters backslash and `n`, so export converts CR LF to that. The engine wraps by pixel width; project `chars_per_line` is 46 and `lines_per_box` 3. `unencrypted.xp3` loads in game.
- agy facts: `agy -p <prompt> --model <id> --output-format json` returns an envelope with `response`; about 24K input tokens of overhead on the first call of a run. A Stop writes the status, then kills the job's agy process tree at once, and the worker ends the chunk quietly. The command line is checked against 30,000 characters and the Windows 32,766 UTF-16 limit.
- History entries carry an `id` (the revision id, or `a` plus the AiResponse id), shown as `#id`.
- Pruning (at the start of a pipeline run) deletes only the `chunk_sent`, `context` and `reply` events of runs older than the 5 newest, after saving their figures to `Job.summary["figures"]` and marking `trimmed`; every other event is kept; chunk events carry a 1-based `chunk_index`.

## Known limits (ruled, not fixed)

- A family name stays with the first sibling when VNDB later adds a second; aliases are never removed.
- A glossary term with an inner line break can match across two lines.
- A character the owner deleted comes back on the next VNDB update. Import from VNDB before drafting, or a VNDB key equal to an auto-named tag is refused.
- A katakana Western name with a space is split family-first until edited.
- The "Let an agent extract" trial (PK Task 10 step 6) was never run: it needs the desktop-started server and a signed-in agy.
- The cause of the two chunks that stalled to the timeout in G1 was never found; the ladder rescues them.
- The textbox preview (`MessageWindow`) never re-wraps the game-wrapped rows. In the 340px inspector pane the 46-character box is wider than the pane, so the box scrolls sideways and the right end of a long row is cut off until scrolled.
- Approvals are not in the history (`approve` writes no row).
- `Current` in History comes from the history (the newest entry with text), not from the line's translation.
- A text equal to the last non-empty one shows "No change" even after a clear.
- A collapsed entry hides its note.
- The M2b field check could not exercise an orphaned line or the Needs you History section: D.C.5 has no orphans and Needs you is empty. Tests cover both.
- The U1d1 field check on D.C.5 verified the live endpoints (counts, filtering, parameter validation) and the clean empty state; active queue triage could not be exercised on real game data because D.C.5 has all lines accepted. Unit and e2e tests cover queue interactions.
- The U1d2 field check on D.C.5 verified the inspector pane in both Light and Dark themes (filled dot with Current tag, header with title, stat, #id, stage, author, exact-time tooltip, note, row diff block with + gutter indicator, accordion open and collapse); multiple revisions, clears, and Needs you History were not exercised on real game data because D.C.5 has single-entry draft revisions and an empty Needs you queue. Unit and e2e tests cover all three.
- The U1e1 field check on D.C.5 verified the live endpoints via Chrome DevTools MCP (listing 13 pipeline runs, Job 6 first full draft with 7 failed chunks and null figures fallback, Job 14 with runner metadata and live token figures, parameter validation and pagination).
- The Files list is placed on the running file once per run and does not follow it afterwards.
- The All lines grid scrolls sideways below a window of about 1372px.
- A typed but unset runner API key does not count as unsaved.
- Clicking Settings in the main nav while inside Settings goes back to `game`.
- The app runs on a data router (`createBrowserRouter`, one splat route) so `useBlocker` works.
- Text typed in the Needs you editor is kept per line in the page until that line is approved, discarded or re-translated, or the page is left; it is never saved to the server, and Approve and next is the only save; the reason groups are found from the labels in `needs_reasons.reason_group`, so a new reason label in `_reasons` needs a line there or it counts only under All.
- A run pruned before this part has no saved figures (retries 0, tokens and average reply null) and keeps only its saved-log failures; `GET /jobs` lists only pipeline runs (agent-extract and direct draft jobs are not listed).
- The Logs list loads every run at once (500 per request); a chunk that fails in two parts lists the chunk's retry steps under both entries; Copy log over LAN http relies on `document.execCommand`.
- A line the owner edits, approves or re-translates elsewhere drops out of its sample.
- Approvals outside Spot-check still write no history row (only spot-check verdicts do).
- `NeedsYou.test.tsx` "a group that empties falls back to All, and stays there" fails about 1 in 6 full-suite runs, also on `main` before M2c. Rerun before blaming a change.
- The Spot-check queue has no count on the nav item.
- The agent's glossary judgments vary between prepare runs. A re-run keeps pending proposals and skips them, so a term is judged once; "Ask declined terms again" deletes the declined memory and asks about those terms as well. Ten proposals (`同志`, `放送室`, `本家`, `ショタ`, `下僕`, `腕章`, `商店街`, `職員室`, `購買`, `生徒会長`) were lost as declined on D.C.5 by an earlier re-run that re-asked pending rows; the new option can bring them back.
- A prepare job is not listed on the Logs page (`GET /jobs` lists pipeline runs only), and its Pause route works if called directly although the screen offers only Stop.
- A usable half of a prepare batch can be dropped when the job halts or crashes while that batch is in flight. A Stop between the last runner call and the store keeps the finished batch.
- The `Sent back` pill is crimson on Spot-check and ochre in Needs you. A Spot-check `Sent back` entry in History shows the hollow green dot, which reads as positive.
- An Accept that resolves while the same Setup tab is mid-reload can be overwritten by the older load; the next load corrects it.
- A style guide is asked on every prepare run unless one is pending, and "nothing to add" is not remembered, so each run spends one agent call on it. A guide over 8,000 characters is not asked (an info event says so). A reply that is a placeholder counts as an unusable guide and ends the run `done_with_errors`.
- On the Style guide tab the Current guide column shows the guide as it was when the proposal was made, not today's; Accept's refusal catches a guide that changed since.
- The Run note reads its count when the Run screen loads, so a prepare job that finishes while it is open does not update it.
- The Setup header's "terms checked" counts glossary terms only and is left out when a run had no glossary candidates.
- Sample lines for glossary, speaker and style guide asks are the first line of each file in turn, so some are near-empty lines such as `「…………」`. A better pick changes every prompt and needs a re-check on D.C.5.
- A speaker label no character holds was never asked on D.C.5 (all 19 tags have characters), so that path is tested in code only.
- A character batch whose replies are all unusable counts as a success: the job ends `done` with no proposals and no warning (the glossary path does the same).
- A line that becomes clean again after QC sent it back (an entry fixed or deleted, a box size restored, Dismiss, Fix punctuation) stays `drafted`, clean and unflagged: out of Needs you, and accepted by the next Run pipeline's acceptance pass. `apply_qc` does not accept, because a stopped run leaves the same state and must accept nothing.
- The note above Needs you shows the latest re-check that sent a line back, with its time, even after those lines were cleared: it is a log line, not a count. A line QC sends back has no History row; its QC issue in Needs you is the reason. `by_reason` in the record counts reason groups.
- `GLOSSARY_CONSISTENCY` flags a translation that lacks the glossary form even when it reads fine (10 of the 39 D.C.5 hits say "my brother" for `兄さん → Nii-san`): Dismiss it per entry, or change the entry. Re-check QC and its preview are refused (409) while a pipeline run is queued, running or paused; the automatic re-checks are not. The Needs you page re-reads the project every 5 seconds while a run is active so the button enables when the run ends.
- `tests/translation/test_pipeline.py::test_a_crash_ends_a_worker_waiting_out_a_pause` failed once in one full backend run during M2e (a thread-timing flake, passes alone and in the next runs).

## Field-check access (owner's Windows box)

Server on the LAN at `192.168.1.2:8765`, game at `E:\tl_project\D.C.5`, repo at `D:\Code\oss\game-translator`. The owner gives a URL with `?token=...`; opening it sets the session cookie, after which same-origin `fetch` works (`POST /api/session` needs an `Origin` header matching the host). Install, Uninstall, Launch, dump and extract are host-only: the owner clicks those. Useful routes: `GET /api/projects/dc5/files`, `GET /api/projects/dc5/lines?file_id=N&limit=500`, `POST /api/projects/dc5/pipeline` with `{scope:{file_ids:[N]},options:{}}`, `POST /api/projects/dc5/jobs/{id}/stop`, `GET /api/projects/dc5/jobs/{id}` and `/log`, `PATCH /api/projects/dc5/lines/{id}` with `{translation:""}` to discard a translation. Settings screen: `/p/dc5/settings/game` (and `text-box`, `pipeline`, `style-guide`, `characters`, `glossary`, `speakers`, `access`).

D.C.5 state now: 3,580 lines, 19 speaker tags, VNDB `v36687` imported, a style guide set. All lines translated: the 24 hand-reviewed lines in `dc5_pro19601020a1` kept, and since the M2c field check (2026-10-26) 3,553 accepted, 2 approved from Spot-check (#30, #460) and 1 sent back (#1478, a `秤事` rendered Hyouji; it sits in Needs you and is a ready test for M2d: accept one form, then re-translate it). Google's prompt filter can block a prompt in context and agy reports it as `SUCCESS` with 0 tokens (see G1 in the master plan); the style guide now opens with a short fiction-context note to avoid it. The four speaker tags that had no character were named by the draft run. Runner `agy-gemini` is at 4 parallel workers and `timeout_s` 300; both are read when a job starts. Since the M2d1 field check (2026-10-26) the glossary holds 3 entries (`秤事 → Hakarigoto`, which is the owner's call to keep or change, `桐子 → Touko`, `兄さん → Nii-san`), 25 glossary proposals are pending (the rest were declined and are remembered), and line #1478 was re-translated with the glossary (it is `drafted` and still in Needs you). Since the M2d2 field check (2026-10-26) 可子 (character 7) has a speaking style the owner can keep or clear, 10 speaker proposals and 36 glossary proposals are pending, the speaker `？？？` and 43 more glossary terms were declined and are remembered, a style guide proposal made from a blanked guide was rejected (a throwaway draft; the real 1,898-character guide is unchanged), and line #1478 was re-translated again (history #4097; it is still in Needs you). Since the M2e field check (2026-10-27) 94 lines went back from `accepted` to `drafted` (60 Too long for box, 39 Glossary, 5 on both): 3,459 are accepted, 95 sit in Needs you with #1478, and the project holds one QC record (`Re-check QC`, 94 sent back). The glossary still holds its 3 entries and the box is 46 x 3. The 94 are for the owner to fix, Dismiss or approve (`桐子 → Touko` against "Kiriko-nee" in 4 lines and 10 "my brother" lines for `兄さん` are the owner's call).

## Keeping this file true

When a part merges: move it to Done, set the new Next and the order, refresh the test counts, and fix any limit or fact that changed. Keep the long detail in the master plan and the specs; this file stays a short map. Personal notes the owner or an agent keeps in Claude auto memory are not visible to other agents, so anything another agent needs must be here or in `docs/`.
