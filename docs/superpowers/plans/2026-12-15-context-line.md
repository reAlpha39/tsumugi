# Context line from spread samples Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Reference run writes the style guide's `Context:` line from samples spread through the game and code facts. It writes the line directly into an empty guide, and offers it to a saved guide as a replacement for the owner to accept.

**Architecture:**
- A new pure module builds the request and checks the reply. Pure text helpers find and replace the Context span.
- A new batch kind `context` runs first in phase 1 of `run_prepare`, on its own `context` runner slot (the Reference runner when the slot is empty), through the existing retry ladder and Fallback runner.
- A new proposal kind `context` is accepted through `proposals.accept`.
- The Style guide tab shows a waiting one above the guide.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React, Vite, Tailwind, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-15-context-line-design.md`. Evidence: `docs/records/2026-12-15-context-sentence-protocol.md` and `-results.md`. The measured harness is kept in `.superpowers/context-sentence/harness.mac.py`, which is git-ignored and on the Mac checkout only. Its `spread`, `facts` and `request_e` are the reference. The values a worktree needs are copied below.

## Global Constraints

- **Fixed opening:** the written Context is always `Context: This is the English localization of a fictional Japanese visual novel. <generated text>`. The opening sentence is a code constant (`CONTEXT_OPENING`), never generated.
- **Samples:** 16 windows (`WINDOWS`) of 6 lines (`WIN_LEN`), from files with at least 20 non-choice lines (`MIN_FILE`). Each line is `[<speaker_raw stripped, or "narration">] <plain_text, first 160 characters>`.
- **Facts:**
  - the 12 speakers with the most lines;
  - narration lines containing each of `俺 僕 私 わたし あたし うち`;
  - the 30 most frequent `find_candidates` terms;
  - 40 file names.
- **Screen, always applied before the call:**
  - no line from a file whose base name matches `(?i)(_h[._]|\dh\.|^h_|_h$)`;
  - no sample line holding `[♥♡❤]` or a word from `EXPLICIT`;
  - no explicit word in the term list.
- **Blocked retry:** the facts only.
- **Reply check:** the reply is unusable when its text is empty or a placeholder, over 600 characters (`CONTEXT_MAX`), or contains kana, kanji or `<`. Character names are allowed.
- **Proposal:**
  - kind `context`, key `context`;
  - payload `{"text", "replaces", "sample_line_ids"}`;
  - its History event is `context`, labelled `Replaced the Context`.
- **Runner:** stage slot `context`, falling back to the Reference runner when empty.
- **Once per project:** a saved guide asks only while no `context` proposal exists in any status. An empty guide always asks.
- **`CONTEXT_SYSTEM` (verbatim, the measured `SYS_E`):**

```
You write the Context line of a visual novel translation style guide. Translators of every line read it, so it must be right.
From the evidence, write at most three plain English sentences, 450 characters at most:
1. The premise: the protagonist (gender, role), where and when the story is set, and the situation that drives it. State dark, sexual or adult premises plainly; do not soften them.
2. The cast: one heroine or several, and how they relate to the protagonist.
3. The tone.
Name no character and romanize no Japanese word: say "the protagonist", "his younger sister", "the heroines". Write no Japanese characters. Do not mention file names or the evidence itself.
Use only what the evidence shows. The samples are scattered through the game, so do not build the premise on one scene; leave out what you cannot tell.
Reply with only one JSON object:
{"1": {"text": "<the sentences>", "note": "<what you based it on, one sentence>"}}
Write no other text.
```

- **`EXPLICIT` (verbatim):** `ペニス|チンポ|チンチン|ちんぽ|おちんちん|マンコ|まんこ|オマンコ|クリトリス|精液|ザーメン|射精|挿入|膣|子宮|乳首|フェラ|セックス|アナル|ケツマンコ|イク|イッちゃ|イっちゃ|陰毛|勃起|愛液|潮吹|中出し|精子|おっぱい|パイズリ|処女膜|絶頂|犯さ|犯し|レイプ|輪姦|性器|肉棒|おしっこ|オシッコ|イッ|ァー|ンッ|ぁっ|ぁん`. It is a crude list: `イッ` also matches `ユイット`. That is accepted, because a dropped line only costs a sample.
- **Commits:** `<type>: <description>`. Never commit `tools/VNTextPatch/names.xml`. Never push.

## Review Focus

- **A saved guide whose Context line was hand-edited** into a different layout (no `Translate every line`, text on several lines). Accept must replace only that first `Context:` line's span and leave the next paragraph alone. Pinned in Task 1 (`test_span_without_translate_sentence_runs_to_line_end`, `test_span_stops_at_line_end_not_next_paragraph`).
- **The owner edits the guide between the proposal and Accept.** Accept must re-find the span in the current guide, not trust `replaces`. Pinned in Task 2 (`test_accept_refinds_span_in_current_guide`).
- **A game with fewer than 16 eligible files, or none.** It must still get windows (several per file), or no samples and the facts only, never a crash. Pinned in Task 1 (`test_few_files_get_several_windows`, `test_no_eligible_file_sends_facts_only`).
- **The Context runner fails or is blocked on an empty guide.** The guide must still be written, the old way, with a warning, and the `context` proposal must not wait on Reference with no guide. Pinned in Task 3 (`test_empty_guide_context_failure_falls_back_with_warning`).
- **Stop during the Context batch.** Nothing is written, and no style batch runs. Pinned in Task 3 (`test_stop_after_context_batch_writes_nothing`).

---

### Task 1: Context request, reply check and span helpers (pure)

**Files:**
- Create: `backend/app/translation/context_evidence.py`
- Modify: `backend/app/style_guide_text.py` (add the span helpers)
- Test: `backend/tests/translation/test_context_evidence.py`, `backend/tests/test_style_guide_text.py` (add cases)

**Interfaces:**
- Produces, in `context_evidence.py`:
  - `CONTEXT_SYSTEM: str`: as given in Global Constraints.
  - `CONTEXT_MAX = 600`
  - `WINDOWS, WIN_LEN, MIN_FILE = 16, 6, 20`
  - `H_FILE`, `HEARTS`, `EXPLICIT`: compiled from the patterns in Global Constraints.
  - `context_request(lines: Sequence[Line], paths: Mapping[int, str], characters: Sequence[Character], config: ParserConfig, *, blocked: bool) -> tuple[ChunkRequest, list[int]]`: the request (`line_ids=(1,)`) and the sample line ids. With `blocked`, the user text is the facts only and the id list is empty.
  - `parse_context_reply(reply: Reply | None) -> str | None`: the stripped text, or None when unusable.
- Produces, in `style_guide_text.py`:
  - `CONTEXT_OPENING = "This is the English localization of a fictional Japanese visual novel."`
  - `context_span(guide: str) -> tuple[int, int] | None`: the character offsets of the text after `Context:` (leading spaces skipped) on the first line that starts with `Context:`. The span ends before `Translate every line` when that sentence is on the same line, else at the line end (any trailing space before the sentence is not part of the span). None when no such line exists.
  - `with_context(guide: str, text: str) -> str`: `text` is the generated sentences. The span is replaced with `f"{CONTEXT_OPENING} {text}"`, keeping one space before a following `Translate every line`. With no Context line, `f"Context: {CONTEXT_OPENING} {text}\n\n"` goes before the guide.

- [ ] **Step 1: Write the failing tests**

`test_style_guide_text.py`:
- `test_span_base_layout`: on `"Context: A story. Translate every line the way ...\n\nRules"`, `guide[s:e] == "A story."`.
- `test_span_ends_before_translate_sentence_in_older_layout`: on `"Context: this is a work of fiction. Translate every line faithfully."`, the span is `"this is a work of fiction."`.
- `test_span_without_translate_sentence_runs_to_line_end`: on `"Context: A story.\nNext para"`, the span is `"A story."`.
- `test_span_stops_at_line_end_not_next_paragraph`: on `"Context: Old.\n\nTranslate every line ..."`, the span is `"Old."` and the next paragraph is unchanged after `with_context`.
- `test_span_none_without_context_line`: `context_span("Rules\n- a") is None`.
- `test_with_context_replaces_span_and_keeps_rest`: on the base layout, `with_context(g, "New premise.")` starts with `"Context: This is the English localization of a fictional Japanese visual novel. New premise. Translate every line"`.
- `test_with_context_prepends_when_missing`: `with_context("Rules", "X.") == "Context: This is the English localization of a fictional Japanese visual novel. X.\n\nRules"`.
- `test_with_context_replaces_old_opening`: on `"Context: This is the English localization of a Japanese romance. Translate every line ..."`, the result holds `CONTEXT_OPENING` exactly once.

`test_context_evidence.py`: build `Line`, `Character` and path fixtures in memory, as the existing `tests/translation` candidate tests do. Tests:
- `test_sixteen_windows_of_six_spread_over_files`: 32 files of 30 dialogue lines give 16 windows of 6 `[speaker] text` lines. The windows come from 16 different files in file-id order, each starting in the middle of its file.
- `test_short_files_skipped`: a file with 19 non-choice lines is never sampled.
- `test_few_files_get_several_windows`: 4 eligible files of 60 lines still give 16 windows, 4 per file, not overlapping.
- `test_no_eligible_file_sends_facts_only`: the request text holds the facts and no `Samples` heading. The ids are empty.
- `test_screen_drops_h_files_hearts_explicit_lines_and_terms`: a file named `ev_h_01.ks`, a line with `♥`, a line with `精液`, and a frequent term `ザーメン`. None of them appears anywhere in `request.user`.
- `test_blocked_sends_facts_only`: `blocked=True` gives the facts with no sample line, and an empty id list.
- `test_facts_list_speakers_with_english_names_pronouns_terms_files`: the facts hold `"あいか (Aika): <n>"` for a character with `name_en` `Aika`, the pronoun counts line, the terms line and the file-name line.
- `test_system_prompt_is_measured_text`: `CONTEXT_SYSTEM` contains `"450 characters at most"` and `"Name no character and romanize no Japanese word"`.
- `test_reply_rejects_japanese_lt_long_and_empty`: `parse_context_reply` returns None for text holding `あ`, `漢`, `<One`, 601 characters, `""` and `"n/a"`, and for `None`.
- `test_reply_accepts_names_and_strips`: `"  Aika's brother returns home.  "` gives `"Aika's brother returns home."`.

- [ ] **Step 2: Run the tests and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_context_evidence.py tests/test_style_guide_text.py -q`
Expected: FAIL, with ImportError for `context_evidence`, `context_span` and `with_context`.

- [ ] **Step 3: Implement**

- `context_evidence.py`: port `spread` and `facts` from the harness, with the screen applied to lines, files and terms. Use `plain_text` and `find_candidates(lines, config, lambda t: False, set())` from `app.translation.candidates`, and `is_placeholder` from `app.translation.speakers`. File names are cut to their base name, with the engine suffixes stripped (`.ks.scn .ks .scn .bgi .ws2 .ss .txt.scn .ast .lua .ybn`).
- Add a `# ponytail:` comment on `EXPLICIT` naming its ceiling (a fixed word list) and the upgrade path (a per-game list, or the runner's block signal).

- [ ] **Step 4: Run the tests and see them pass**

Run: the same command. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/context_evidence.py backend/app/style_guide_text.py backend/tests/translation/test_context_evidence.py backend/tests/test_style_guide_text.py
git commit -m "feat: Context line request, reply check and span helpers"
```

### Task 2: The `context` proposal kind (accept, reject, counts, guards)

**Files:**
- Modify: `backend/app/proposals.py`, `backend/app/style_guide_history.py`, `backend/app/reference_counts.py`, `backend/app/api/setup.py` (`Kind`, `pending_by_kind`, `flagged_by_kind`), `backend/app/assistant/tools/setup_names.py`
- Test: `backend/tests/test_proposals_context.py` (new), `backend/tests/test_reference_counts.py` (add), `backend/tests/assistant/test_setup_tools.py` or wherever `_not_family_name` is tested (add)

**Interfaces:**
- Consumes: `with_context`, `context_span`, `CONTEXT_OPENING` (Task 1); `STYLE_GUIDE_CUT` from `prepare_style`.
- Produces:
  - `proposals.CONTEXT_KIND = "context"`.
  - `accept(db, proposal, edits)` handles `kind == "context"`. `edits` may hold `text`, which replaces `payload["text"]`. It writes `project.style_guide = with_context(current, text)`, calls `seed_versions` and then `record_version(db, new, event="context", source="owner" if edited else "reference")`, and stores `{"text": text}` merged into the payload.
  - `_FIXED_LABELS["context"] = "Replaced the Context"`.
  - `rollback` raises `ProposalConflict("the Context is undone from the guide's History")` for this kind.

- [ ] **Step 1: Write the failing tests**

`test_proposals_context.py`, on a project DB fixture as the other proposal tests use:
- `test_accept_replaces_span_and_records_history`: the guide `"Context: Old. Translate every line X\n\nRules"` and a pending context proposal with text `"New."`. After Accept, the guide starts with `"Context: This is the English localization of a fictional Japanese visual novel. New. Translate every line X"`, the last version has event `context` and its label is `Replaced the Context`, and the proposal is `accepted`.
- `test_accept_refinds_span_in_current_guide`: after the proposal is made, the guide changes to `"Context: Edited by owner.\n\nRules\n- r"`. Accept replaces `Edited by owner.` and keeps `- r`.
- `test_edit_then_accept_saves_edited_text_as_owner`: with edits `{"text": "Mine."}`, the guide holds `Mine.` and the version source is `owner`.
- `test_accept_refused_past_limit`: with a guide 10,490 characters long, Accept raises `ProposalConflict` and the guide is unchanged.
- `test_accept_rejects_empty_text`: with edits `{"text": "  "}`, Accept raises `ProposalInvalid`.
- `test_reject_and_rollback_refused`: Reject sets `rejected`. A second proposal, accepted, then refuses `rollback` with `ProposalConflict`.

`test_reference_counts.py`:
- `test_context_proposal_counts_in_style_tab_and_reject_all`: one pending `context` and one pending `style_guide` proposal give a `style_guide` count of 2, and `reject_all` includes both.
- `accept_all` does not count it.

Assistant:
- `test_assistant_refuses_context_proposals`: the accept, reject, restore and rollback tools raise `ToolError` with `'Context proposals are settled on the Style guide tab'`.

API:
- `test_proposals_route_lists_context_kind`: `GET /proposals?kind=context` answers 200 with the item. `pending_by_kind["context"] == 1`.

- [ ] **Step 2: Run the tests and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposals_context.py tests/test_reference_counts.py -q`, plus the assistant and API tests.
Expected: FAIL with `unknown proposal kind: context`, or a 422 on the route.

- [ ] **Step 3: Implement**

- `proposals.py`: add `_accept_context`. Use the same length check and message as additions (`f"the style guide would pass {STYLE_GUIDE_CUT:,} characters"`), and `ProposalInvalid("the Context must not be empty")`.
- `reference_counts.py`: add `"context"` to `_PROPOSAL_KINDS`, to the `style_guide` count and to the `reject_all` sum.
- `reject_remaining` already rejects every open kind except audit, so it needs no change.
- `setup.py`: add `"context"` to `Kind`, `pending_by_kind` and `flagged_by_kind`.
- `setup_names.py`: generalise `_not_family_name` into a refusal for `family_name` (existing message) and `context` (the message above).

- [ ] **Step 4: Run the tests and see them pass**

Run: the same commands, plus `tests/assistant/test_rights.py`. Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: context proposal kind with accept, counts and guards"
```

### Task 3: The Context batch in the Reference run

**Files:**
- Modify: `backend/app/translation/prepare.py`, `backend/app/translation/prepare_style.py` (system prompt sentence), `backend/app/api/setup.py` (`start_prepare`)
- Test: `backend/tests/translation/test_prepare_context.py` (new); the existing `tests/translation/test_prepare*.py` must stay green

**Interfaces:**
- Consumes: `context_request`, `parse_context_reply` (Task 1); `with_context`, `context_span` (Task 1); `CONTEXT_KIND`, `accept` (Task 2).
- Produces:
  - `run_prepare(ctx, job_id, runner, fallback=None, base_style=..., judge=None, context=None)`. `context` is the `context` slot's runner, and None means use `runner`.
  - The batch kind `CONTEXT_KIND`, with `_Batch(CONTEXT_KIND, ())`. Its items are empty: the request reads `env.by_id` and the paths.
  - `_Env` gains `paths: Mapping[int, str]`, the `ScriptFile.relative_path` of each file id, loaded in `_plan`.
  - `_plan` returns `(env, context_batches, style_batches, batches)`.

Behaviour:
- **`_plan` asks for Context** (one batch) when the project has non-orphaned dialogue or narration lines and either:
  - the guide is empty, or
  - no `Proposal` of kind `context` exists in any status.
  It counts in `job.chunks_total`.
- **`_request_for`:** `context_request(lines, env.paths, env.characters, env.config, blocked=blocked)`, with the lines `env.by_id.values()` minus orphans and choices.
- **`_collect`:** `parse_context_reply(res.replies.get(1))`. None gives `_Harvest(usable=False)`, which goes down the ladder. Otherwise one pending `Proposal(kind="context", key="context", payload={"text": t, "replaces": guide[s:e] or "", "sample_line_ids": ids}, note=reply note)`.
- **`run_prepare` order:**
  1. naming;
  2. the Context batches, on `replace(env, runner=context or runner, fallback=_fallback_for(context or runner, fallback))`;
  3. on an empty guide, if a `context` proposal from this job is pending: `env = replace(env, base_style=with_context(base_style, text))`;
  4. the style batches;
  5. then `_accept_written_guide`.
- **After an empty guide is written:**
  - the reply's guide gets its Context put back: `_accept_written_guide(env, context_text)` sets `proposal.payload = {**payload, "text": with_context(payload["text"], context_text)}` before `accept`. This is a no-op when the model kept the line;
  - the job's `context` proposal is set to `accepted` with `decided_at`.
- **If the guide was not written:** the proposal is set to `declined` with the note `"Guide not written; asked again next run."`.
- **Context batch failed on an empty guide** (no proposal): record a `warning`, `"Context line not written (<reason>); the style step wrote it from its samples."`, then run the style batches unchanged.
- **Stop:** checked after the Context batches. A stopped job finishes with nothing written.
- **`STYLE` `SYSTEM` prompt:** in the empty-guide sentence, `replace its Context placeholder (the text in < >) with one or two sentences about this game from the samples` becomes:
  - when the base guide's Context is already filled: `keep its Context line exactly as given`;
  - when it is not: today's wording.
  Do this by building `SYSTEM` from a flag in `style_guide_request(..., context_given: bool)`, not by editing the constant in place.
- **`start_prepare`:** `context = _optional_runner(request, project, "context")`. Pass it to `run_prepare`, and add `{"context": runner_record(context)}` to the job's `summary["runners"]` when set.

- [ ] **Step 1: Write the failing tests**

`test_prepare_context.py`, with fake runners as the existing prepare tests use (scripted replies keyed by the request's system prompt prefix):
- `test_empty_guide_writes_context_into_guide`: an empty guide, the context reply `"A premise."` and a style reply holding a full guide. The stored guide's Context span equals `f"{CONTEXT_OPENING} A premise."`, and the context proposal is `accepted`.
- `test_empty_guide_restores_context_when_model_changes_it`: the style reply rewrites the Context line to `"Context: Something else."`. The stored guide still holds `A premise.` and not `Something else.`.
- `test_empty_guide_context_failure_falls_back_with_warning`: the context runner raises on every attempt and the fallback is None. The guide is still written from the style reply, the log has the `Context line not written` warning, and no pending `context` proposal exists.
- `test_saved_guide_gets_pending_proposal_with_replaces`: on the guide `"Context: Old. Translate every line X"`, one pending `context` proposal has `payload["replaces"] == "Old."` and its sample ids are set. The guide is unchanged.
- `test_saved_guide_asks_once`: with a `context` proposal already present in each of `pending`, `accepted`, `rejected` and `declined` (parametrised), the context runner is never called.
- `test_context_uses_context_slot_runner_else_reference`: with `context=` given, that runner gets the context request and the Reference runner does not. Without it, the Reference runner gets it.
- `test_blocked_context_retries_with_facts_only`: the first reply is blocked, so the second request holds no sample line.
- `test_stop_after_context_batch_writes_nothing`: the job is cancelled by the time the context batch finishes. No style batch runs and the guide stays empty.
- `test_style_prompt_keeps_given_context`: with the Context given, the style request's system prompt contains `keep its Context line exactly as given`, and its base guide holds no `<One or two sentences`.

`tests/api/test_setup_api.py` (or the existing prepare route test):
- `test_start_prepare_records_context_runner`: with `stage_runners["context"]` set, the job summary runners include `context`.

- [ ] **Step 2: Run the tests and see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_context.py -q`
Expected: FAIL (no context batch).

- [ ] **Step 3: Implement as described above**

- [ ] **Step 4: Run the tests and see them pass, then run every backend test**

Run: `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: PASS, apart from the known failures named in AGENTS.md (the nine Siglus failures, `test_xp3_brute_is_bundled_with_its_license_and_provenance`, and flakes that pass alone).

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: Reference run writes the Context line from spread samples"
```

### Task 4: Frontend: the `context` slot and the waiting Context box

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/components/settings/PipelineStages.tsx`, `frontend/src/components/settings/runners/runnerForm.ts`, `frontend/src/components/reference/StyleGuideTab.tsx`
- Create: `frontend/src/components/reference/GuideContext.tsx`
- Test: `frontend/src/components/reference/GuideContext.test.tsx` (new), `StyleGuideTab.test.tsx` and the `PipelineStages` test (add); `frontend/e2e/seed.py` (a pending context proposal on the layout project)

**Interfaces:**
- Consumes: `GET /proposals?kind=context`; `acceptProposal(slug, id, edit?)` with `edit.text`; `rejectProposal`.
- Produces:
  - `ProposalKind` gains `'context'`.
  - `ContextProposal { id; kind: 'context'; key: string; status; note: string | null; payload: { text: string; replaces: string; sample_line_ids: number[] }; created_at; decided_at }`.
  - `GuideContext({ proposal, busy, locked, leaving, onAccept(edit?: ProposalEdit), onReject, onDirtyChange })`.

UI:
- **Settings > Pipeline, Reference card:** a second `StageRow` named `Context`, with no description line (owner rule: no explainers). It holds a `StageRunnerSelect` labelled `Context runner`, value `current.context ?? ''`, default option `{ value: '', label: 'Same as Reference' }`, saving through `choose('context', name)`.
- **`STAGE_LABELS`:** gains `['context', 'Context']` after `['prepare', 'Reference']`.
- **Style guide tab:** `loadSources` also loads `getProposals(slug, 'context')`. The oldest open one shows above `GuideAddition`.
- **`GuideContext`:**
  - the old span (`payload.replaces`) in crimson with a line-through, and the new text, prefixed by the fixed opening sentence, in green, using the classes `GuideAddition` uses for removed and added lines;
  - the buttons **Accept**, **Edit then accept** and **Reject**;
  - Edit then accept opens one textarea with `payload.text`;
  - every button is disabled while `locked` (the whole guide in Edit) or `busy`;
  - an error from a call shows inside the box, as in `GuideAddition`.
- **After Accept:** the tab reloads.

- [ ] **Step 1: Write the failing tests**

- `GuideContext.test.tsx`:
  - `shows old span struck and new text with opening`;
  - `accept sends no edit`;
  - `edit then accept sends the edited text`;
  - `buttons disabled while locked`;
  - `reject calls onReject`.
- `StyleGuideTab.test.tsx`:
  - `a waiting context proposal shows above the guide`;
  - `accepting it reloads the guide`.
- `PipelineStages` test: `Context slot saves stage_runners.context and offers Same as Reference`.

- [ ] **Step 2: Run them and see them fail**

Run: `cd frontend && npx vitest run src/components/reference/GuideContext.test.tsx src/components/reference/StyleGuideTab.test.tsx src/components/settings`
Expected: FAIL.

- [ ] **Step 3: Implement as described above**

Copy the structure of `GuideAddition`. Make no shared abstraction unless the two become identical.

- [ ] **Step 4: Run the checks and see them pass**

Run: `cd frontend && npm test && npm run build && npm run lint`, then `npm run build && npx playwright test e2e/layout.spec.ts`.
Expected:
- vitest passes;
- the build is clean;
- lint shows only the three existing warnings;
- the layout sweep passes, with the Style guide tab now showing the seeded Context box in both themes at every width it covers, apart from the known narrow-log failure.

- [ ] **Step 5: Commit**

```bash
git commit -am "feat: Context runner slot and waiting Context box on the Style guide tab"
```

### Task 5: Docs and limits

**Files:**
- Modify: `docs/known-limits.md` (a new "Context line" section), `AGENTS.md` ("Where the plan stands" entry)

- [ ] **Step 1: `known-limits.md`:** copy the spec's four limits: once per project, the word-list screen, file-id sampling, and the known misses with the 3.33 holdout score.
- [ ] **Step 2: `AGENTS.md`:** add a dated entry. Name what was built, the branch, the test counts from Tasks 3 and 4, the spec and this plan, and the outstanding field check below. Note that the owner sets each project's `context` slot to `vertex-gemini-3.8-flash`.
- [ ] **Step 3: Commit**

```bash
git commit -am "docs: Context line limits and hand-off"
```

## Field check (owner's Windows box, after deploy)

0. **Block check, which decides rollout** (spec field check 0):
   - Run a script in `.superpowers/context-line/`, as a hidden one-off scheduled task (the OpenRouter key is in Windows Credential Manager).
   - Render 5 real Draft prompts each for toriko, s-tran-c-xe, torikoifshirabe and kamimachisana-2, once with each project's current Context and once with a new Context written by `context_request` on `vertex-gemini-3.8-flash`.
   - Send all 40 on `vertex-gemini-3.8-flash` and count the refusals.
   - Read the projects through the HTTP API or read-only sqlite, never `open_db`.
   - Stop rollout if the new Context is refused more often than the old.
1. **Windows agy** answers a harmless prompt before any step that uses agy.
2. **Empty guide:** Reference run on a copy with an empty guide (`hpywkd` or `ousama`), `context` slot set to `vertex-gemini-3.8-flash`. The guide's Context reads as a premise, with the fixed opening and no Japanese.
3. **Saved guide:** a Reference run on `dc5t4lm-2b` or `dc5fl-test`.
   - A Context box waits on the Style guide tab.
   - Accept replaces only the span, and History reads `Replaced the Context`.
   - A second run proposes none.
4. **Layout:** Settings > Pipeline and the Style guide tab in Light and Dark at 896 and 1440 px, and on a phone.
