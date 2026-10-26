# M2d2 Prepare and Setup, Characters and Style guide: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (owner rule 2026-10-23).

**Goal:** The same Run prepare click also proposes a speaking style for speakers (and an English name for speaker labels no character holds) and a style guide revision; the owner reviews them in two more Setup tabs, and the Run screen says when proposals are waiting.

**Architecture:** M2d1's prepare job runs typed batches (`glossary`, `character`, `style_guide`) through the ladder it already has; each kind has its own request builder and reply collector, and its own Accept rule in `proposals.py`. The Setup page's list, detail pane, header, chips and keys stay shared; the detail pane gets one fields component per kind. `GET /proposals` also reports pending counts per kind, and the project output gains `pending_proposals` for the Run note.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy and SQLite, pytest; React, TypeScript, Vite, Tailwind, Vitest.

**Spec:** `docs/superpowers/specs/2026-10-26-prepare-and-setup-design.md` (sections 2.1 to 2.6, 3; M2d1 is built, see 1.5). M2d1 plan: `docs/superpowers/plans/2026-10-26-m2d1-prepare-glossary.md`.

## Global Constraints

- Character candidates: an existing character with an empty `personality_prompt` and 20 or more non-orphaned lines (`MIN_SPEAKER_LINES`), or a speaker tag no character holds at any line count. The key is the character's `name_jp`, or the trimmed tag. At most `MAX_SPEAKERS` (40) per run, ordered by line count then key. 5 per batch (`CHARACTER_BATCH`, my call: 10 samples each keeps a batch near 10k characters, well under agy's 30,000). 10 samples per speaker (3 on the blocked retry), each side cut at 70 characters, spread across files, with translations when present.
- A speaking style is at most `NOTES_CUT` (300, from `names.py`) characters, because the draft prompt cuts it there. A reply over 300 is unusable (dropped, never truncated). A new label also needs an English name that survives `clean_speaker_name` and `_ascii_marks`, is not empty, and is not the tag itself; otherwise the reply is unusable (dropped, not remembered).
- Style guide: one request carrying the current guide, the languages and about 20 samples (10 dialogue lines, 10 narration lines, 3 each on the blocked retry), with translations when present. The proposed text is at most 8,000 characters (`STYLE_GUIDE_CUT`, my call; over is unusable). No row is stored when the agent answers `-`, when its text equals the current guide, or when it equals a rejected proposal's text (the rejected row stays). A style guide is never remembered as declined. A pending style guide proposal is not asked again. A new style guide proposal replaces the old accepted or rejected row (one row per `(kind, key)`, key `style_guide`).
- Declined characters are remembered (`declined` row, empty payload) and skipped on later runs; "Ask declined terms again" deletes every declined row, of both kinds, and asks again. Pending, accepted and rejected character keys are always skipped.
- Accept writes (spec 2.4): a character Accept sets `personality_prompt` (and for a label creates the character with `apply_english_name`, `auto_named` false, then runs `resolve_speakers`); everything it wrote is listed in `user_edited_fields` (`name_en`, `family_en`, `given_en` and `personality_prompt` for a new character, `personality_prompt` for an existing one), so a VNDB import keeps it. A style guide Accept replaces `Project.style_guide` only while it still equals the payload's `based_on`. Refusals are 409 and leave the row pending: the character now has a speaking style, the character no longer exists, a character now holds the label, the guide changed. An owner edit that is empty, or a character name holding `[`, `]`, `【`, `】` or a line break (the Characters editor's rule), is 422.
- Accept all takes pending Glossary and Characters proposals and leaves the Style guide alone. Reject remaining rejects every pending proposal in every tab.
- Prompts live in code. Reply form is the numbered-id form; `"text": "-"` means no entry. The runner, the failure ladder (a failed batch is retried once as two halves, a blocked one once with 3 samples, three failed batches in a row end the job `failed`), concurrency and Stop are M2d1's, unchanged. A batch of one item retries as itself.
- The access token and API keys are never stored. No new subprocess. Match the surrounding code: immutable updates, small files, errors handled explicitly, commit messages `<type>: <description>`.
- Paper Soft UI rules: flat cards, no shadow, no gradients, no emoji, no all-caps labels, IBM Plex Sans, monospace only for tag chips and revision ids.

## Review Focus

- A speaker the owner styled, or a label a character took, between prepare and Accept must be refused with 409 and nothing written. A guide the owner edited in Settings after the proposal must be refused, and the text the owner typed in the pane (not the agent's) is what is written. Pinned in Task 4.
- A re-run after a style guide proposal was accepted or rejected must not hit the `(kind, key)` unique constraint, must drop a text equal to the rejected one, and must not ask while one is pending; a project with no lines must ask nothing about the guide. Pinned in Task 3.
- Malformed replies must be dropped, never stored, never crash the job: a label with no name or a name holding `[`, a name that echoes the Japanese tag, a style over 300 characters, a guide over 8,000, a reply object missing its `extra` keys. Pinned in Tasks 1 and 2.
- Narration lines, choice lines and orphaned lines must never become a speaker's lines, and a tag with surrounding U+3000 must match its character. Pinned in Task 1.
- Accepting in the Characters tab must lower that tab's badge only, and switching tabs must never show the previous tab's rows under the new tab. Pinned in Task 7.

## Files

- Create: `backend/app/translation/prepare_characters.py`, `backend/app/translation/prepare_style.py`, `frontend/src/components/setup/proposalEdit.ts`, `frontend/src/components/setup/fields/GlossaryFields.tsx`, `CharacterFields.tsx`, `StyleGuideFields.tsx`, `frontend/src/components/run/SetupNote.tsx`, and a test beside each, plus `backend/tests/translation/test_prepare_characters.py`, `test_prepare_style.py`, `test_prepare_kinds.py`, `backend/tests/test_proposals_setup.py`.
- Modify: `backend/app/translation/prepare.py`, `backend/app/proposals.py`, `backend/app/characters.py`, `backend/app/api/characters.py`, `backend/app/api/setup.py`, `backend/app/api/projects.py`, `backend/app/queries.py`, `backend/tests/prepare_helpers.py`, `backend/tests/test_proposals.py`, `backend/tests/api/test_setup_api.py`, `frontend/src/types.ts`, `frontend/src/services/api.ts`, `frontend/src/test/factories.ts`, `frontend/src/components/setup/ProposalList.tsx`, `ProposalDetail.tsx`, `SetupHeader.tsx`, `frontend/src/pages/SetupPage.tsx`, `frontend/src/pages/RunPage.tsx`, and their tests.

---

### Task 1: Character candidates, request and reply parsing

**Files:**
- Create: `backend/app/translation/prepare_characters.py`
- Modify: `backend/tests/prepare_helpers.py` (add `add_speaker_lines`, `add_character`)
- Test: `backend/tests/translation/test_prepare_characters.py` (create)

**Interfaces:**
- Consumes: `Candidate`, `Sample`, `pick_samples`, `SAMPLE_CUT` (`candidates.py`); `unnamed_tags`, `clean_speaker_name`, `_ascii_marks`, `MAX_SPEAKERS` (`speakers.py`); `NOTES_CUT`, `_flat` (`names.py`); `LANG_NAMES` (`prompt.py`); `ORPHANED` (`app/importer.py`); `ChunkRequest`, `Reply`.
- Produces, in `prepare_characters.py`:
  - `MIN_SPEAKER_LINES = 20`, `CHARACTER_BATCH = 5`, `SPEAKER_SAMPLES = 10`, `STYLE_CUT = NOTES_CUT`, `CHARACTERS_PREFIX = "You help set up the characters"`
  - `@dataclass(frozen=True) class SpeakerCandidate(Candidate)` with `character_id: int | None = None`, `name_en: str = ""`, `gender: str = ""`, `notes: str = ""` and property `is_new -> bool` (`character_id is None`); `term` is the key, `kinds == ("speaker",)`, so `pick_samples` and `.count` work unchanged
  - `find_speaker_candidates(lines: Sequence[Line], characters: Sequence[Character], skip: set[str], *, cap: int = MAX_SPEAKERS) -> list[SpeakerCandidate]`
  - `character_request(project: Project, batch: Sequence[SpeakerCandidate], samples: Mapping[str, Sequence[Sample]]) -> ChunkRequest` (candidate k is id k)
  - `@dataclass(frozen=True) class CharacterReply(style: str | None, note: str, name: str)` (`style is None` means declined)
  - `parse_character_reply(reply: Reply | None, *, key: str, is_new: bool) -> CharacterReply | None` (`None` means unusable)
- Produces, in `prepare_helpers.py`: `add_speaker_lines(db, tag: str | None, n: int, *, translated: bool = False) -> list[Line]` (n lines in `speakers.ks`, source `f"はい{i}。"` so no glossary term appears, `speaker_raw=tag`; a `None` tag makes `narration` lines, otherwise `dialogue`; `translated` gives each line a translation `f"Yes {i}."` and status `accepted`; characters are linked later by `resolve_speakers`); `add_character(db, name_jp: str, **fields) -> Character` (flushes).

- [ ] **Step 1: Write the failing tests** (`candidates(db, skip=(), **kw)` is a local helper: `db.expire_all()` first, because `resolve_speakers` updates lines in bulk, then `find_speaker_candidates(db.query(Line).all(), db.query(Character).all(), set(skip), **kw)`)

```python
def test_a_character_with_no_style_and_twenty_lines_is_a_candidate(db):
    add_character(db, "愛乃亜", name_en="Menoa", gender="female", notes="Club leader.")
    add_character(db, "蒼"); add_character(db, "杉並", personality_prompt="Gruff.")
    for tag, n in (("愛乃亜", 20), ("蒼", 19), ("杉並", 25)): add_speaker_lines(db, tag, n)
    resolve_speakers(db)
    [c] = candidates(db)
    assert (c.term, c.is_new, c.count, c.name_en, c.gender, c.notes) == ("愛乃亜", False, 20, "Menoa", "female", "Club leader.")

def test_a_tag_with_no_character_is_a_candidate_at_any_line_count(db):
    add_speaker_lines(db, "少女", 3); resolve_speakers(db)
    [c] = candidates(db)
    assert (c.term, c.is_new, c.count, c.character_id) == ("少女", True, 3, None)

def test_narration_choice_and_orphaned_lines_are_not_speaker_lines(db):
    lines = add_speaker_lines(db, "少女", 4)
    lines[0].speaker_raw = None; lines[1].line_type = "choice"; lines[2].status = ORPHANED
    resolve_speakers(db)
    [c] = candidates(db)
    assert c.count == 1

def test_a_tag_is_trimmed_before_it_is_matched(db):
    add_speaker_lines(db, "少女", 2); add_speaker_lines(db, "　少女 ", 2); resolve_speakers(db)
    [c] = candidates(db)
    assert (c.term, c.count) == ("少女", 4)

def test_skipped_keys_are_left_out_and_the_rest_ordered_by_lines_then_key_and_capped(db):
    for tag, n in (("乙", 5), ("甲", 9), ("丙", 5), ("丁", 7)): add_speaker_lines(db, tag, n)
    resolve_speakers(db)
    assert [c.term for c in candidates(db, skip={"丁"})] == ["甲", "丙", "乙"]
    assert [c.term for c in candidates(db, skip={"丁"}, cap=2)] == ["甲", "丙"]

def test_request_carries_style_guide_held_facts_new_label_and_numbered_samples():
    project = Project(id="p", title="t", game_path="g", style_guide="Keep honorifics.", source_lang="ja", target_lang="en")
    batch = [SpeakerCandidate("愛乃亜", ("speaker",), (1, 2), character_id=7, name_en="Menoa", gender="female", notes="Club leader."),
             SpeakerCandidate("少女", ("speaker",), (3,))]
    samples = {"愛乃亜": [Sample(1, "行くわよ", "Let's go")], "少女": [Sample(3, "こんにちは", None)]}
    req = character_request(project, batch, samples)
    assert req.system.startswith(CHARACTERS_PREFIX) and req.line_ids == (1, 2)
    for part in ("Keep honorifics.", "1. 愛乃亜 (in 2 lines)", "Holds: English name Menoa; gender female; notes Club leader.",
                 "行くわよ | Let's go", "2. 少女 (in 1 line)", "No character yet: also give its English name"):
        assert part in req.user
    assert "こんにちは |" not in req.user

def test_a_full_batch_fits_the_agy_limit():
    project = Project(id="p", title="t", game_path="g", style_guide="あ" * 8000)
    batch = [SpeakerCandidate(f"人{i}", ("speaker",), (i,), character_id=i, name_en="N", notes="x" * 400) for i in range(CHARACTER_BATCH)]
    samples = {c.term: [Sample(1, "あ" * 70, "x" * 70)] * SPEAKER_SAMPLES for c in batch}
    assert character_request(project, batch, samples).prompt_chars < 30_000

def test_parse_a_proposed_style_and_a_name_for_a_new_label():
    r = parse_character_reply(Reply("Brisk,\n teasing.", "Plays pranks.", {"name": " Girl "}), key="少女", is_new=True)
    assert r == CharacterReply("Brisk, teasing.", "Plays pranks.", "Girl")
    assert parse_character_reply(Reply("Calm.", "why", {"name": "Girl"}), key="愛乃亜", is_new=False).name == ""
    assert parse_character_reply(Reply("Calm.", "x", {"name": "？？？"}), key="少女", is_new=True).name == "???"

def test_a_dash_is_declined_and_a_missing_reply_is_unusable():
    assert parse_character_reply(Reply("-", "no distinct voice", {}), key="蒼", is_new=False).style is None
    assert parse_character_reply(None, key="蒼", is_new=False) is None

def test_unusable_replies_are_dropped():
    cases = [(Reply("a" * 301, "x", {}), False), (Reply("Calm.", "x", {}), True),            # too long; a label with no name
             (Reply("Calm.", "x", {"name": "[]"}), True), (Reply("Calm.", "x", {"name": "少女"}), True),  # cleans to nothing; echoes the tag
             (Reply("Calm.", "x", {"name": 7}), True)]                                          # wrong type
    for reply, is_new in cases:
        assert parse_character_reply(reply, key="少女", is_new=is_new) is None
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_characters.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `prepare_characters.py` and the two helpers**

Candidates: drop `ORPHANED` and `choice` lines first; group the rest by `character_id` for existing characters (candidate when `personality_prompt.strip()` is empty, the count is at least `MIN_SPEAKER_LINES` and `name_jp` is not in `skip`), and take `unnamed_tags(...)` for labels (not in `skip`); sort by `(-count, key)` and cut at `cap`. The system text: write how the speaker talks in one or two plain English sentences (register, rhythm, verbal habits, how they address others), at most 300 characters; describe the voice, never translate lines; do not contradict the style guide; for a label with no character also give a short English name in `"name"` (one to three words, romanise a name, translate a description, `???` for question marks); reply `"text": "-"` when the samples show no distinct voice; one JSON object from each number to `{"text", "note", "name"}`. The user text follows `glossary_request`'s layout: languages, the style guide when non-empty, then per speaker `k. {key} (in N lines)`, a `   Holds: English name {name_en or 'none yet'}; gender {g}; notes {notes cut to NOTES_CUT}` line (empty parts left out) for an existing character or `   No character yet: also give its English name in "name".` for a label, then `   - source | translation` rows. The style is `_flat` and unusable when empty or over `STYLE_CUT`; the name goes through `_ascii_marks(clean_speaker_name(...))` and is unusable when empty or equal to `key`; a non-string `name` or `note` counts as empty.

- [ ] **Step 4: Run to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_characters.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare_characters.py backend/tests/prepare_helpers.py backend/tests/translation/test_prepare_characters.py
git commit -m "feat: find speaker candidates and build the character request"
```

---

### Task 2: Style guide request and reply parsing

**Files:**
- Create: `backend/app/translation/prepare_style.py`
- Test: `backend/tests/translation/test_prepare_style.py` (create)

**Interfaces:**
- Consumes: `Candidate`, `Sample`, `pick_samples`, `SAMPLES_BLOCKED` (`candidates.py`); `LANG_NAMES`; `_flat`; `NOTES_CUT`; `ORPHANED`; `ChunkRequest`, `Reply`; `add_lines` (tests).
- Produces, in `prepare_style.py`:
  - `STYLE_SAMPLES = 10`, `STYLE_GUIDE_CUT = 8000`, `STYLE_PREFIX = "You review the style guide"`
  - `@dataclass(frozen=True) class StyleAsk(dialogue: Candidate, narration: Candidate, rejected_text: str | None = None)` (the two pseudo-candidates hold the line ids of each kind)
  - `style_ask(lines: Sequence[Line], rejected_text: str | None = None) -> StyleAsk | None` (`None` when no non-orphaned `dialogue` or `narration` line exists)
  - `style_samples(ask: StyleAsk, by_id: Mapping[int, Line], config: ParserConfig, *, blocked: bool = False) -> dict[str, list[Sample]]` with keys `dialogue` and `narration`
  - `style_guide_request(project: Project, samples: Mapping[str, Sequence[Sample]]) -> ChunkRequest` (`line_ids == (1,)`)
  - `@dataclass(frozen=True) class StyleReply(text: str | None, note: str)` (`text is None` means no proposal)
  - `parse_style_reply(reply: Reply | None, *, current: str, rejected_text: str | None) -> StyleReply | None` (`None` means unusable)

- [ ] **Step 1: Write the failing tests**

```python
def test_request_carries_the_guide_the_languages_and_both_kinds_of_samples():
    project = Project(id="p", title="t", game_path="g", style_guide="Keep honorifics.", source_lang="ja", target_lang="en")
    samples = {"dialogue": [Sample(1, "はい", "Yes")], "narration": [Sample(2, "夜だった", None)]}
    req = style_guide_request(project, samples)
    assert req.system.startswith(STYLE_PREFIX) and req.line_ids == (1,)
    for part in ("Japanese", "English", "Current style guide:\nKeep honorifics.", "Dialogue samples:\n- はい | Yes", "Narration samples:\n- 夜だった"):
        assert part in req.user
    assert "夜だった |" not in req.user

def test_an_empty_guide_asks_for_a_full_draft_and_a_missing_kind_has_no_heading():
    req = style_guide_request(Project(id="p", title="t", game_path="g", style_guide=""), {"dialogue": [Sample(1, "はい", None)], "narration": []})
    assert "The style guide is empty: write a full draft." in req.user and "Narration samples:" not in req.user

def test_the_largest_request_fits_the_agy_limit():
    project = Project(id="p", title="t", game_path="g", style_guide="あ" * STYLE_GUIDE_CUT)
    samples = {k: [Sample(1, "あ" * 70, "x" * 70)] * STYLE_SAMPLES for k in ("dialogue", "narration")}
    assert style_guide_request(project, samples).prompt_chars < 30_000

def test_the_ask_splits_lines_by_type_and_skips_orphaned_and_choice_lines(db):
    lines = add_speaker_lines(db, "少女", 3) + add_speaker_lines(db, None, 2)
    lines[0].status = ORPHANED; lines[1].line_type = "choice"
    ask = style_ask(lines, "old")
    assert (ask.dialogue.count, ask.narration.count, ask.rejected_text) == (1, 2, "old")
    assert style_ask([]) is None

def test_samples_take_ten_of_each_kind_and_three_when_blocked(db):
    lines = add_speaker_lines(db, "少女", 12) + add_speaker_lines(db, None, 12)
    ask = style_ask(lines)
    by_id = {l.id: l for l in lines}
    assert [len(v) for v in style_samples(ask, by_id, SAMPLE_CONFIG).values()] == [10, 10]
    assert [len(v) for v in style_samples(ask, by_id, SAMPLE_CONFIG, blocked=True).values()] == [3, 3]

def test_parse_a_proposed_guide_keeps_its_line_breaks():
    r = parse_style_reply(Reply("Rule one.\nRule two.\n", "Added tense.", {}), current="Rule one.", rejected_text=None)
    assert r == StyleReply("Rule one.\nRule two.", "Added tense.")

def test_nothing_to_add_is_a_reply_without_text():
    for text in ("-", "Same guide.\n"):
        assert parse_style_reply(Reply(text, "covered", {}), current="Same guide.", rejected_text=None).text is None
    assert parse_style_reply(Reply("Guide A", "x", {}), current="Other", rejected_text="Guide A").text is None

def test_a_missing_reply_and_a_guide_over_the_cut_are_unusable():
    assert parse_style_reply(None, current="", rejected_text=None) is None
    assert parse_style_reply(Reply("x" * (STYLE_GUIDE_CUT + 1), "n", {}), current="", rejected_text=None) is None
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_style.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `prepare_style.py`**

Samples come from `pick_samples` on each pseudo-candidate (`Candidate("dialogue", ("style",), ids)`), with `STYLE_SAMPLES` or `SAMPLES_BLOCKED` as the limit. Sample rows are `- source` or `- source | translation` under a `Dialogue samples:` or `Narration samples:` heading, a heading left out when that kind has no samples. System text: propose a revised guide only when something important for consistent translation is missing (the default narration tense, how to render sound effects, how to write inner thoughts, and the like); keep the owner's wording and every existing rule, add and do not rewrite; for an empty guide write a complete draft; reply with only one JSON object `{"1": {"text": "<the complete revised guide>", "note": "<what you added, one sentence>"}}`, or `"text": "-"` when nothing is missing. The note is `_flat` and cut at `NOTES_CUT`. The text is `strip()`ped only (inner line breaks stay), and a reply over `STYLE_GUIDE_CUT` is unusable.

- [ ] **Step 4: Run to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_style.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare_style.py backend/tests/translation/test_prepare_style.py
git commit -m "feat: build the style guide request and parse its reply"
```

---

### Task 3: The prepare job over three kinds

**Files:**
- Modify: `backend/app/translation/prepare.py`
- Modify: `backend/app/proposals.py` (add `KINDS`, `STYLE_GUIDE_KEY`)
- Modify: `backend/tests/prepare_helpers.py`
- Test: `backend/tests/translation/test_prepare_kinds.py` (create)

**Interfaces:**
- Consumes: Tasks 1 and 2; everything `prepare.py` already uses.
- Produces, in `proposals.py`: `KINDS = ("glossary", "character", "style_guide")`, `STYLE_GUIDE_KEY = "style_guide"`.
- Produces, in `prepare.py` (private): `@dataclass(frozen=True) _Batch(kind: str, items: tuple[Candidate | SpeakerCandidate | StyleAsk, ...])`; `_halves(batch: _Batch) -> list[_Batch]` (two halves, or the batch itself when it holds one item); `_request_for(env: _Env, batch: _Batch, *, blocked: bool) -> tuple[ChunkRequest, Mapping[str, Sequence[Sample]]]` and `_collect(env: _Env, batch: _Batch, res: RunnerResult, samples: Mapping[str, Sequence[Sample]]) -> _Harvest`, each dispatching on `batch.kind` to a `glossary`, `character` or `style_guide` function (the glossary ones are today's `glossary_request` call in `_execute_subbatch` and `_parse_and_collect`, moved, not changed); `_decided_keys(db: Session, kind: str, *, include_declined: bool) -> set[str]` (the keys of that kind's `pending`, `accepted`, `rejected` rows, plus `declined` unless asked again; `_skipped_terms` becomes the glossary entries' terms plus `_decided_keys(db, "glossary", ...)`). `_plan` returns `tuple[_Env, list[_Batch]]` in the order glossary batches, character batches (`CHARACTER_BATCH`), the style guide batch; `chunks_total` counts them all; the summary keys stay `candidates`, `asked` (glossary terms) and `proposed`, `declined` (rows of every kind).
- Proposal contract (character): `kind="character"`, `key` is the character's `name_jp` or the label, `note` the agent's why; pending `payload == {"name": str, "is_new": bool, "style": str, "held": {"name_en", "gender", "notes"}, "line_count": int, "sample_line_ids": [int]}` (`name` is `""` for an existing character; `held` is all `""` for a label); a declined row has `payload == {}`.
- Proposal contract (style guide): `kind="style_guide"`, `key="style_guide"`, pending `payload == {"text": str, "based_on": str, "sample_line_ids": []}` where `based_on` is the project's guide when the job was planned; `note` is what the agent added.
- Test helpers produced in `prepare_helpers.py`: `proposals(ctx, kind="glossary")` (the existing helper gains the `kind` filter, so the M2d1 tests keep their meaning); `run_prepare_job(ctx, rows, runner, options=None, *, ask_style=False, setup=None)` (when `ask_style` is false and the project has no `style_guide` proposal it first inserts a pending one, so the M2d1 tests, which count requests, never see a style guide request; `setup(db)` is called with the open session on the call that adds the lines, after `add_lines`); `propose_characters(req)` (`{k: Reply(f"Style {k}.", f"why {k}", {"name": f"Name{k}"})}`); `propose_style(req)` (`{1: Reply("Revised guide.", "added a tense rule", {})}`); `by_kind(*, glossary=propose_all, character=propose_characters, style=propose_style)` (a runner answer that picks by the request's system prefix); `request_kinds(runner) -> list[str]` (`glossary`, `character` or `style_guide` for each request, by system prefix); `set_style_guide(ctx, text)`.

- [ ] **Step 1: Write the failing tests** (`ctx` is `project_ctx`; `seed_speakers(db)` adds the character `愛乃亜` with 20 lines and no style plus a label `少女` with 3 lines, then `resolve_speakers`; each test passes `setup=seed_speakers` where it needs speakers)

```python
def test_a_run_asks_glossary_then_characters_then_style_guide(project_ctx):
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert request_kinds(runner) == ["glossary", "character", "style_guide"]
    assert (job.status, job.chunks_total, job.chunks_done, job.summary["proposed"]) == ("done", 3, 3, 4)
    chars = proposals(project_ctx, "character")
    assert chars["愛乃亜"].payload == {"name": "", "is_new": False, "style": "Style 1.", "line_count": 20,
        "held": {"name_en": "Menoa", "gender": "", "notes": ""}, "sample_line_ids": chars["愛乃亜"].payload["sample_line_ids"]}
    assert len(chars["愛乃亜"].payload["sample_line_ids"]) == 10 and chars["愛乃亜"].note == "why 1"
    assert (chars["少女"].payload["name"], chars["少女"].payload["is_new"], chars["少女"].payload["held"]["name_en"]) == ("Name2", True, "")
    guide = proposals(project_ctx, "style_guide")["style_guide"]
    assert (guide.status, guide.payload, guide.note) == ("pending", {"text": "Revised guide.", "based_on": "", "sample_line_ids": []}, "added a tense rule")

def test_character_batches_hold_five(project_ctx):
    def seven(db):
        for i in range(7): add_character(db, f"人{i}"); add_speaker_lines(db, f"人{i}", 20)
        resolve_speakers(db)
    runner = PrepareRunner(by_kind())
    job = run_prepare_job(project_ctx, [], runner, setup=seven)
    assert [len(r.line_ids) for r in runner.requests] == [5, 2] and job.chunks_total == 2

def test_a_declined_speaker_is_remembered_until_declined_terms_are_asked_again(project_ctx):
    answer = by_kind(character=lambda req: {1: Reply("-", "no distinct voice"), 2: Reply("Calm.", "ok", {"name": "Girl"})})
    run_prepare_job(project_ctx, [], PrepareRunner(answer), setup=seed_speakers)
    stored = proposals(project_ctx, "character")
    assert (stored["愛乃亜"].status, stored["愛乃亜"].payload, stored["少女"].status) == ("declined", {}, "pending")
    second = PrepareRunner(by_kind()); run_prepare_job(project_ctx, [], second)
    assert request_kinds(second) == []
    third = PrepareRunner(by_kind()); run_prepare_job(project_ctx, [], third, {"prepare": True, "include_declined": True})
    assert request_kinds(third) == ["character"] and "愛乃亜" in third.requests[0].user and "少女" not in third.requests[0].user

def test_a_label_reply_without_a_name_is_dropped_and_the_run_goes_on(project_ctx):
    answer = by_kind(character=lambda req: {2: Reply("Calm.", "x", {})})
    job = run_prepare_job(project_ctx, [], PrepareRunner(answer), setup=seed_speakers)
    assert proposals(project_ctx, "character") == {} and job.status == "done"

def test_no_style_guide_is_asked_without_lines_or_while_one_is_pending(project_ctx):
    runner = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, [], runner, ask_style=True)
    assert runner.requests == []                                      # no lines at all
    pending = PrepareRunner(by_kind())
    run_prepare_job(project_ctx, rows_for(1), pending)                # the helper seeded a pending style guide proposal
    assert request_kinds(pending) == ["glossary"]

def test_nothing_to_add_stores_no_row_and_is_asked_again(project_ctx):
    set_style_guide(project_ctx, "Keep honorifics.")
    for reply in (Reply("-", "all covered"), Reply("Keep honorifics.\n", "same")):
        runner = PrepareRunner(by_kind(style=lambda req, r=reply: {1: r}))
        run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True)
        assert request_kinds(runner)[-1] == "style_guide" and proposals(project_ctx, "style_guide") == {}

def test_a_rejected_text_is_dropped_and_a_new_text_replaces_an_old_accepted_or_rejected_row(project_ctx):
    def guide(text): return PrepareRunner(by_kind(style=lambda req: {1: Reply(text, "n", {})}))
    run_prepare_job(project_ctx, rows_for(1), guide("Guide A"), ask_style=True)
    set_status(project_ctx, "style_guide", "rejected")
    run_prepare_job(project_ctx, rows_for(1), guide("Guide A"), ask_style=True)
    assert proposals(project_ctx, "style_guide")["style_guide"].status == "rejected"          # identical text dropped
    run_prepare_job(project_ctx, rows_for(1), guide("Guide B"), ask_style=True)
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (row.status, row.payload["text"]) == ("pending", "Guide B")                          # replaced, one row
    set_status(project_ctx, "style_guide", "accepted"); set_style_guide(project_ctx, "Guide B")
    run_prepare_job(project_ctx, rows_for(1), guide("Guide C"), ask_style=True)
    row = proposals(project_ctx, "style_guide")["style_guide"]
    assert (row.status, row.payload["text"], row.payload["based_on"]) == ("pending", "Guide C", "Guide B")

def test_a_failed_style_guide_batch_is_retried_once_logged_and_the_rest_kept(project_ctx):
    calls = []
    def style(req): calls.append(1); return RunnerError("boom", reason="failed")
    job = run_prepare_job(project_ctx, rows_for(1), PrepareRunner(by_kind(style=style)), ask_style=True)
    assert len(calls) == 2 and job.status == "done_with_errors" and "boom" in job.log[0]["error"]
    assert term(0) in proposals(project_ctx)

def test_a_blocked_style_guide_batch_is_retried_with_three_samples_of_each_kind(project_ctx):
    seen = []
    def style(req):
        seen.append(req.user.count("\n- "))
        return RunnerError("blocked", reason="blocked") if len(seen) == 1 else propose_style(req)
    setup = lambda db: (add_speaker_lines(db, "少女", 12), add_speaker_lines(db, None, 12), resolve_speakers(db))
    run_prepare_job(project_ctx, [], PrepareRunner(by_kind(style=style)), ask_style=True, setup=setup)
    assert seen == [20, 6]

def test_stop_during_a_character_batch_cancels_the_job_and_keeps_earlier_batches(project_ctx):
    def characters(req): stop_running(project_ctx); return propose_characters(req)
    runner = PrepareRunner(by_kind(character=characters))
    job = run_prepare_job(project_ctx, rows_for(1), runner, ask_style=True, setup=seed_speakers)
    assert job.status == "cancelled" and term(0) in proposals(project_ctx) and proposals(project_ctx, "character") == {}
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_kinds.py -v`
Expected: FAIL (`by_kind` and the new options do not exist yet, or the job asks nothing for characters).

- [ ] **Step 3: Implement the typed batches in `prepare.py`**

Replace `Sequence[Candidate]` batches by `_Batch` in `_execute_subbatch`, `_ask`, `_retry`, `_run_batch`, `_work_batch` and `_run_batches` (the ladder's logic is untouched; `_run_batch` splits with `_halves`). Character collect: for speaker k, `parse_character_reply(res.replies.get(k), key=term, is_new=...)`; `None` adds no row; `style is None` adds a `declined` row with the note; otherwise a pending row with the payload above (`held` from the candidate's `name_en`, `gender`, `notes`; `line_count` is `count`; `sample_line_ids` from the samples sent). Style collect: `parse_style_reply(res.replies.get(1), current=env.project.style_guide, rejected_text=ask.rejected_text)`; `None` adds no row; `text is None` is a usable answer with no row; otherwise one pending row. `_store_batch` deletes every existing `style_guide` row before adding a style guide proposal (a pending one cannot exist, the ask is skipped then). `_plan`: when `include_declined`, delete every `declined` proposal (all kinds, not only glossary); build character candidates from all non-orphaned lines and the characters with `skip=_decided_keys(db, "character", ...)`; build `style_ask(lines, rejected_text)` unless a `pending` style guide row exists, where `rejected_text` is the payload text of a `rejected` style guide row. A project with no dialogue or narration line gets no style batch.

- [ ] **Step 4: Run to verify they pass, then the whole prepare suite and the backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_kinds.py tests/translation/test_prepare_job.py tests/translation/test_prepare_requests.py -v && .venv/bin/python -m pytest -q`
Expected: PASS, with `test_prepare_job.py` and `test_prepare_requests.py` unchanged. If an M2d1 test counts `Proposal` rows directly, filter that query to glossary rows; do not weaken the new helpers.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare.py backend/app/proposals.py backend/tests/prepare_helpers.py backend/tests/translation/test_prepare_kinds.py
git commit -m "feat: prepare also asks about speakers and the style guide"
```

---

### Task 4: Accept rules for characters and the style guide

**Files:**
- Modify: `backend/app/proposals.py`
- Modify: `backend/app/characters.py` (add `mark_edited`), `backend/app/api/characters.py` (use it)
- Modify: `backend/tests/prepare_helpers.py` (move `glossary_proposal` here from `test_proposals.py`, which then imports it)
- Test: `backend/tests/test_proposals_setup.py` (create)

**Interfaces:**
- Consumes: `apply_english_name`, `check_keys`, `KeyConflict`, `resolve_speakers`, `FORBIDDEN_IN_NAME`, `EDITABLE_FIELDS` (`characters.py`); `Project`, `Character`; Task 3's payload contracts.
- Produces, in `characters.py`: `mark_edited(character: Character, fields: Iterable[str]) -> None` (adds the fields to `user_edited_fields`, sorted in `EDITABLE_FIELDS` order, unknown names last, as `edit_character` does today).
- Produces, in `proposals.py`: `accept(db, proposal, edits)` dispatches on `proposal.kind` (glossary as today); edit keys per kind: glossary `english`, `category`, `entry_note`; character `name` (a label only) and `style`; style guide `text`. `accept_all(db, kinds=("glossary", "character"))`. Messages: 409 `"<key>" already has a speaking style`, `"<key>" is no longer a character`, `"<key>" is already held by <owner>`, `the style guide changed since this was proposed`; 422 `speaking style must not be empty`, `name must not be empty`, `name may not contain [, ], 【, 】 or a line break`, `style guide text must not be empty`.
- Test helpers (local to `test_proposals_setup.py`): `character_proposal(db, key, *, is_new=False, name="", style="Brisk and teasing.") -> Proposal` and `style_proposal(db, text="Guide B", based_on="Guide A") -> Proposal` (pending rows with the Task 3 payloads).

- [ ] **Step 1: Write the failing tests**

```python
def test_accept_writes_the_style_to_an_existing_character_and_marks_it_edited(db):
    c = add_character(db, "愛乃亜", name_en="Menoa", user_edited_fields=["gender"])
    p = character_proposal(db, "愛乃亜")
    accept(db, p, {"style": " Brisk, teasing. "})
    assert (c.personality_prompt, c.name_en, c.user_edited_fields) == ("Brisk, teasing.", "Menoa", ["gender", "personality_prompt"])
    assert (p.status, p.payload["style"]) == ("accepted", "Brisk, teasing.")

def test_accept_creates_the_character_for_a_label_and_links_its_lines(db):
    lines = add_speaker_lines(db, "少女", 3)
    p = character_proposal(db, "少女", is_new=True, name="Girl")
    accept(db, p, {"name": " The Girl ", "style": "Shy."})
    db.expire_all()                                                              # resolve_speakers updates the lines in bulk
    c = db.query(Character).one()
    assert (c.name_jp, c.name_en, c.given_en, c.family_en, c.personality_prompt, c.auto_named) == ("少女", "The Girl", "The Girl", "", "Shy.", False)
    assert c.user_edited_fields == ["name_en", "family_en", "given_en", "personality_prompt"]
    assert {l.character_id for l in lines} == {c.id} and p.payload["name"] == "The Girl"

def test_an_accepted_name_survives_a_vndb_import(db):
    add_speaker_lines(db, "少女", 3)
    accept(db, character_proposal(db, "少女", is_new=True, name="Girl"))
    import_characters(db, [VndbCharacter(id="c1", name="Shoujo", original="少女", aliases=(), description="", gender="")])
    assert db.query(Character).one().name_en == "Girl"

def test_character_accept_refuses_when_the_data_changed_and_writes_nothing(db):
    styled = add_character(db, "蒼"); p1 = character_proposal(db, "蒼"); styled.personality_prompt = "Gruff."
    with pytest.raises(ProposalConflict, match='"蒼" already has a speaking style'): accept(db, p1)
    p2 = character_proposal(db, "杉並")                                           # no such character
    with pytest.raises(ProposalConflict, match='"杉並" is no longer a character'): accept(db, p2)
    p3 = character_proposal(db, "少女", is_new=True, name="Girl"); add_character(db, "少女")
    with pytest.raises(ProposalConflict, match="already held by 少女"): accept(db, p3)
    assert [p.status for p in (p1, p2, p3)] == ["pending"] * 3 and styled.personality_prompt == "Gruff."

def test_character_accept_refuses_unusable_edits(db):
    add_character(db, "蒼"); p = character_proposal(db, "蒼")
    with pytest.raises(ProposalInvalid, match="speaking style must not be empty"): accept(db, p, {"style": "  "})
    q = character_proposal(db, "少女", is_new=True, name="Girl")
    for bad in ("  ", "[Girl]", "Gi\nrl"):
        with pytest.raises(ProposalInvalid): accept(db, q, {"name": bad})
    assert (p.status, q.status, db.query(Character).count()) == ("pending", "pending", 1)

def test_style_guide_accept_writes_the_owners_text_while_the_guide_is_unchanged(db):
    project = db.query(Project).one(); project.style_guide = "Guide A"
    p = style_proposal(db, text="Guide B", based_on="Guide A")
    accept(db, p, {"text": "Guide B2\nSecond line."})
    assert (project.style_guide, p.status, p.payload["text"]) == ("Guide B2\nSecond line.", "accepted", "Guide B2\nSecond line.")

def test_style_guide_accept_refuses_a_changed_guide_and_an_empty_text(db):
    project = db.query(Project).one(); project.style_guide = "Guide A edited"
    p = style_proposal(db, based_on="Guide A")
    with pytest.raises(ProposalConflict, match="the style guide changed since this was proposed"): accept(db, p)
    project.style_guide = "Guide A"
    with pytest.raises(ProposalInvalid, match="style guide text must not be empty"): accept(db, p, {"text": " "})
    assert p.status == "pending" and project.style_guide == "Guide A"

def test_accept_all_takes_glossary_and_characters_and_leaves_the_style_guide(db):
    glossary_proposal(db, "甲"); add_character(db, "愛乃亜"); character_proposal(db, "愛乃亜"); style_proposal(db)
    assert accept_all(db) == (2, 0)
    assert {p.kind: p.status for p in db.query(Proposal)} == {"glossary": "accepted", "character": "accepted", "style_guide": "pending"}

def test_accept_all_counts_a_refused_character_as_skipped(db):
    add_character(db, "蒼", personality_prompt="Gruff."); character_proposal(db, "蒼"); glossary_proposal(db, "甲")
    assert accept_all(db) == (1, 1)

def test_reject_and_restore_work_for_every_kind(db):
    for p in (character_proposal(db, "蒼"), style_proposal(db)):
        reject(db, p); assert p.status == "rejected"
        restore(db, p); assert p.status == "pending"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposals_setup.py -v`
Expected: FAIL (`accept` knows only glossary rows).

- [ ] **Step 3: Implement the accept rules**

`accept` keeps the status check and the common tail (`status = "accepted"`, the merged fields written back into `payload`, flush) and dispatches to `_accept_glossary` (today's body), `_accept_character` and `_accept_style_guide`, each returning the payload fields to store; an unknown kind raises `ProposalConflict`. Character: merge `style` (strip, non-empty). An existing character (`not payload["is_new"]`) is found by `name_jp == key`; set `personality_prompt` and `mark_edited(c, ["personality_prompt"])`. A label: merge `name` (strip, non-empty, none of `FORBIDDEN_IN_NAME`), refuse with `check_keys` (`KeyConflict` becomes `ProposalConflict`), create the `Character` inside `db.begin_nested()` (an `IntegrityError` becomes the same conflict) with `aliases=[]`, `auto_named=False`, `apply_english_name(c, name_en=name)`, `personality_prompt`, `mark_edited(c, ["name_en", "family_en", "given_en", "personality_prompt"])`, then `resolve_speakers(db)`. Style guide: merge `text` (strip, non-empty), `project = db.query(Project).one()`, refuse unless `project.style_guide == payload["based_on"]`, then set it. Make `edit_character` call `mark_edited` instead of its inline sort (the existing characters API tests are the guard).

- [ ] **Step 4: Run to verify they pass, then the backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposals_setup.py tests/test_proposals.py tests/api/test_characters_api.py -v && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/proposals.py backend/app/characters.py backend/app/api/characters.py backend/tests/prepare_helpers.py backend/tests/test_proposals.py backend/tests/test_proposals_setup.py
git commit -m "feat: accept character and style guide proposals"
```

---

### Task 5: Setup API for three kinds, and the pending count

**Files:**
- Modify: `backend/app/api/setup.py`, `backend/app/api/projects.py` (`project_out`), `backend/app/queries.py`
- Modify: `backend/tests/prepare_helpers.py` (add `seed_character`, `seed_style_guide`)
- Test: `backend/tests/api/test_setup_api.py` (extend), `backend/tests/api/test_projects_api.py` (extend)

**Interfaces:**
- Consumes: Task 4's `accept`, `accept_all`, `KINDS`; Task 3's payload contracts.
- Produces, in `queries.py`: `pending_proposal_count(db: Session) -> int` (every pending proposal of every kind).
- Produces, in `api/setup.py`: `GET /proposals?kind=` takes `kind` in `KINDS` (any other value is 422) and returns, besides today's `job`, `counts` (for that kind) and `items`, `pending_by_kind: {glossary, character, style_guide: int}` and `total` (every non-declined proposal of every kind); items are ordered most lines first (`evidence.term_lines` for glossary, `line_count` for characters), then by id; `ProposalEditIn` gains `name`, `style`, `text` (all `str | None`). `project_out` gains `pending_proposals: int`.
- Produces, in `prepare_helpers.py`: `seed_character(db_for, slug, key, status="pending", *, is_new=False, name="", style="Brisk.", line_count=1) -> int` and `seed_style_guide(db_for, slug, status="pending", text="Guide B", based_on="") -> int`, both inserting a proposal with the Task 3 payload (one real line id in `sample_line_ids` for the character) and returning its id.

- [ ] **Step 1: Write the failing tests**

```python
def test_get_proposals_lists_one_kind_with_pending_counts_by_kind_and_a_total(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "accepted"), ("丙", "declined")])
    seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug, "rejected")
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=character").json()
    assert [(i["key"], i["kind"]) for i in body["items"]] == [("愛乃亜", "character")]
    assert body["counts"] == {"pending": 1, "accepted": 0, "rejected": 0}
    assert body["pending_by_kind"] == {"glossary": 1, "character": 1, "style_guide": 0} and body["total"] == 4

def test_characters_are_listed_most_lines_first(client, project_slug, db_for):
    seed_character(db_for, project_slug, "甲", line_count=5); seed_character(db_for, project_slug, "乙", line_count=20)
    keys = [i["key"] for i in client.get(f"/api/projects/{project_slug}/proposals?kind=character").json()["items"]]
    assert keys == ["乙", "甲"]

def test_an_unknown_kind_is_422(client, project_slug):
    assert client.get(f"/api/projects/{project_slug}/proposals?kind=nope").status_code == 422

def test_accepting_a_character_writes_the_owners_style(client, project_slug, db_for):
    client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜"})
    cid = seed_character(db_for, project_slug, "愛乃亜")
    res = client.post(f"/api/projects/{project_slug}/proposals/{cid}/accept", json={"style": "Calm."})
    assert (res.status_code, res.json()["status"], res.json()["payload"]["style"]) == (200, "accepted", "Calm.")
    assert client.get(f"/api/projects/{project_slug}/characters").json()[0]["personality_prompt"] == "Calm."

def test_a_character_accept_that_finds_a_style_is_409(client, project_slug, db_for):
    client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜", "personality_prompt": "Gruff."})
    cid = seed_character(db_for, project_slug, "愛乃亜")
    res = client.post(f"/api/projects/{project_slug}/proposals/{cid}/accept", json={})
    assert res.status_code == 409 and res.json()["detail"] == '"愛乃亜" already has a speaking style'

def test_a_style_guide_accept_is_409_while_the_guide_differs_and_works_once_it_matches(client, project_slug, db_for):
    sid = seed_style_guide(db_for, project_slug, based_on="something else")
    stale = client.post(f"/api/projects/{project_slug}/proposals/{sid}/accept", json={})
    assert stale.status_code == 409 and stale.json()["detail"] == "the style guide changed since this was proposed"
    current = client.get(f"/api/projects/{project_slug}").json()["style_guide"]
    with db_for(project_slug) as db:                                            # the row now matches the guide
        row = db.get(Proposal, sid); row.payload = {**row.payload, "based_on": current}; db.commit()
    ok = client.post(f"/api/projects/{project_slug}/proposals/{sid}/accept", json={"text": "New guide."})
    assert ok.status_code == 200 and client.get(f"/api/projects/{project_slug}").json()["style_guide"] == "New guide."

def test_accept_all_takes_characters_and_leaves_the_style_guide(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending")]); client.post(f"/api/projects/{project_slug}/characters", json={"name_jp": "愛乃亜"})
    seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug)
    assert client.post(f"/api/projects/{project_slug}/proposals/accept-all").json() == {"accepted": 2, "skipped": 0}
    assert client.get(f"/api/projects/{project_slug}/proposals?kind=style_guide").json()["counts"]["pending"] == 1

def test_reject_remaining_rejects_every_kind(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending")]); seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug)
    assert client.post(f"/api/projects/{project_slug}/proposals/reject-remaining").json() == {"rejected": 3}

def test_the_project_reports_its_pending_proposals(client, project_slug, db_for):   # test_projects_api.py
    assert client.get(f"/api/projects/{project_slug}").json()["pending_proposals"] == 0
    seed_character(db_for, project_slug, "愛乃亜"); seed_style_guide(db_for, project_slug, "accepted")
    assert client.get(f"/api/projects/{project_slug}").json()["pending_proposals"] == 1
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_setup_api.py tests/api/test_projects_api.py -v`
Expected: FAIL.

- [ ] **Step 3: Implement the API changes**

`kind: Literal["glossary", "character", "style_guide"] = "glossary"` on the GET route gives the 422. `_frequency_order` reads `evidence.term_lines`, else `line_count`, else 0. `pending_by_kind` and `total` come from one grouped query over non-declined rows. `accept_proposal` already passes the body's set fields through. `project_out` adds `"pending_proposals": pending_proposal_count(db)`.

- [ ] **Step 4: Run to verify they pass, then the backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/api -q && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/setup.py backend/app/api/projects.py backend/app/queries.py backend/tests/prepare_helpers.py backend/tests/api/test_setup_api.py backend/tests/api/test_projects_api.py
git commit -m "feat: list proposals of every kind and report the pending count"
```

---

### Task 6: Frontend types, calls and Setup components

**Files:**
- Modify: `frontend/src/types.ts` (the `// Proposals and prepare` block, and `ProjectOut`), `frontend/src/services/api.ts`, `frontend/src/test/factories.ts`
- Create: `frontend/src/components/setup/proposalEdit.ts`, `frontend/src/components/setup/fields/GlossaryFields.tsx`, `CharacterFields.tsx`, `StyleGuideFields.tsx`
- Modify: `frontend/src/components/setup/ProposalList.tsx`, `ProposalDetail.tsx`, `SetupHeader.tsx`, and `frontend/src/pages/SetupPage.tsx` (one line: pass `acceptAllCount={counts.pending}` to the header; Task 7 replaces it)
- Test: `frontend/src/services/api.test.ts` (extend), beside each component (`proposalEdit.test.ts`, `fields/*.test.tsx`, and the three existing component tests extended)

**Interfaces:**
- Consumes: `Card`, `Pill`, `FilterChips`, `ScrollRegion`, `primaryButton`, `secondaryButton`, `isTyping`; Task 5's response shape.
- Produces, in `types.ts`: `ProposalKind = 'glossary' | 'character' | 'style_guide'`; `CharacterPayload {name: string, is_new: boolean, style: string, held: {name_en: string, gender: string, notes: string}, line_count: number, sample_line_ids: number[]}`; `StyleGuidePayload {text: string, based_on: string, sample_line_ids: number[]}`; `GlossaryProposal` (today's `Proposal`, renamed), `CharacterProposal` (`kind: 'character'`) and `StyleGuideProposal` (`kind: 'style_guide'`), each with `id, key, status, note: string | null, samples: ProposalSample[]` and its payload; `Proposal = GlossaryProposal | CharacterProposal | StyleGuideProposal`; `ProposalsOut` gains `pending_by_kind: Record<ProposalKind, number>` and `total: number`; `ProposalEdit` becomes `{english?, category?, entry_note?, name?, style?, text?}`; `ProjectOut` gains `pending_proposals: number`.
- Produces, in `api.ts`: `getProposals(slug, kind: ProposalKind = 'glossary') -> ProposalsOut`; the other Setup calls are unchanged.
- Produces, in `factories.ts`: `proposal(id, overrides?) -> GlossaryProposal` (output unchanged), `characterProposal(id, overrides?) -> CharacterProposal` (key `愛乃亜${id}`, an existing character, style `Brisk and teasing.`, `held.name_en` `Menoa`, `line_count` 48, one sample), `styleGuideProposal(id, overrides?) -> StyleGuideProposal` (key `style_guide`, `text` `Guide B`, `based_on` `Guide A`, no samples); `proposalsOut(items, overrides?)` derives `counts` from the items and `pending_by_kind` and `total` from the items' kinds (every other kind 0); `project()` gets `pending_proposals: 0`.
- Produces, in the components:
  - `initialEdit(item: Proposal) -> ProposalEdit`: glossary `{english, category, entry_note}`; character `{style}` plus `name` when `payload.is_new`; style guide `{text}`.
  - The fields components share `FieldsProps<P> {item: P, edit: ProposalEdit, readOnly: boolean, onChange: (patch: ProposalEdit) => void}`. `GlossaryFields` renders what `ProposalDetail` renders today between the Why box and the samples (the evidence line `"{english} in {form_lines} of {term_lines} lines"` while not accepted, English, Category, Note), moved unchanged. `CharacterFields` renders, for an existing character, a "Held" block (English name or "No English name yet", gender, notes), and for a label an "English name" input (`edit.name`); then a "Speaking style" textarea (`edit.style`) with the hint "The draft prompt uses the first 300 characters." `StyleGuideFields` renders two columns: "Current guide" (read-only, `payload.based_on`) and "Proposed guide" (`edit.text`, editable while pending).
  - `ProposalDetail` props are unchanged (`item`, `busy`, `error`, `onAccept(id, edit)`, `onReject(id)`, `onRestore(id)`); it becomes the shell: header (key and `{n} lines`: `evidence.term_lines` for glossary, `line_count` for characters, none for the style guide, whose title is "Style guide"; the marker pill for glossary, a "New speaker" pill (ochre) for a label), the Why box, the kind's fields, the samples (the term in `<mark>` for glossary only), the error line, the pinned bar and the A, R keys. Its draft is `edit` state initialised by `initialEdit` and reset when `item.id` changes; Accept sends the draft.
  - `ProposalList` rows by kind: glossary as today; character: the speaker (`lang="ja"`), the proposed name (label) or the style start (first 60 characters, existing character), pill `New speaker` (ochre) for a label, nothing else while pending; style guide: "Style guide" and the agent's note start, no pill while pending. `Accepted` (moss) and `Rejected` (neutral) pills as today for every kind.
  - `SetupHeader` props change: `pendingCount` now counts pending proposals of every kind (it enables Reject remaining), and a new `acceptAllCount: number` is the pending Glossary and Characters count (it labels and enables the primary button, "Accept all {acceptAllCount}"); the rest is unchanged.

- [ ] **Step 1: Write the failing tests**

```tsx
// api.test.ts (it already mocks `fetch`; follow its pattern)
it('getProposals asks for the kind it is given and defaults to glossary', ...)           // ?kind=character, then ?kind=glossary
it('acceptProposal sends a character edit and a style guide edit as the body', ...)      // {style:'Calm.'}, {name:'Girl', style:'Shy.'}, {text:'Guide'}
it('proposalsOut derives pending_by_kind and total from the items', ...)                 // one item of each kind, mixed statuses
// components
it('initialEdit returns the fields the pane edits for each kind', ...)                  // label has name, existing character does not
it('CharacterFields shows what an existing character holds and edits only the style', ...)
it('CharacterFields asks for an English name when the speaker has no character', ...)   // onChange({name}) and onChange({style})
it('StyleGuideFields shows the current guide read-only beside the editable proposed text', ...)
it('ProposalList shows a New speaker row with its proposed name, a style row with its start, and a Style guide row', ...)
it('ProposalDetail for an existing character accepts with {style}', ...)                // type in Speaking style, click Accept
it('ProposalDetail for a label accepts with {name, style}', ...)
it('ProposalDetail for the style guide accepts with {text} and shows no highlight or line count', ...)
it('ProposalDetail does not highlight the speaker name in a character sample', ...)     // container.querySelector('mark') === null
it('ProposalDetail keeps the owner edits per item and resets when the item changes', ...)
it('SetupHeader labels Accept all with acceptAllCount and lets Reject remaining use pendingCount', ...)
```

The existing glossary tests in `ProposalDetail.test.tsx`, `ProposalList.test.tsx` and `SetupHeader.test.tsx` stay as they are, except the header ones that pass `acceptAllCount`; they are the guard that glossary behaves as in M2d1.

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/services/api.test.ts src/components/setup`
Expected: FAIL (types, factories and components missing).

- [ ] **Step 3: Add the types, the widened call, the factories and the components**

Keep every field `Proposal` had on `GlossaryProposal`, so code that only reads `id` and `status` (the page) compiles on the union. Style the components with the existing tokens as in M2d1's. The fields components are controlled and hold no state of their own; settled proposals (`accepted`, `rejected`) pass `readOnly` and show muted, read-only fields as the glossary ones do now.

- [ ] **Step 4: Run to verify they pass, then type-check and lint**

Run: `cd frontend && npx vitest run src/services src/components/setup && npx tsc -b --noEmit && npm run lint`
Expected: PASS and no type errors (the one-line `SetupPage` change keeps the page compiling).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/types.ts frontend/src/services/api.ts frontend/src/services/api.test.ts frontend/src/test/factories.ts frontend/src/components/setup frontend/src/pages/SetupPage.tsx
git commit -m "feat: show character and style guide proposals in the Setup components"
```

---

### Task 7: Setup page tabs and the Run note

**Files:**
- Modify: `frontend/src/pages/SetupPage.tsx`, `frontend/src/pages/RunPage.tsx`
- Create: `frontend/src/components/run/SetupNote.tsx`, `frontend/src/components/run/SetupNote.test.tsx`
- Test: `frontend/src/pages/SetupPage.test.tsx`, `frontend/src/pages/RunPage.test.tsx` (extend)

**Interfaces:**
- Consumes: Task 6; `ProjectOut.pending_proposals`.
- Produces:
  - `SetupNote({slug, pending}: {slug: string, pending: number}) -> JSX.Element | null`: nothing when `pending` is 0; otherwise a flat one-line note "Setup not reviewed yet: {n} proposal(s) waiting" ("1 proposal", "3 proposals") with a link "Review in Setup" to `/p/${slug}/setup`.
  - `RunPage` keeps the project's `pending_proposals` next to `progress` (read by the same `getProject` call) and renders `SetupNote` between the header and the pipeline strip.
  - `SetupPage`: `TABS` becomes Glossary (`glossary`), Characters (`character`), Style guide (`style_guide`), each with its pending count from `pending_by_kind`. The page loads `getProposals(slug, activeTab)`; clicking a tab clears the list and the selection at once, then loads, and keeps the filter. After an Accept, Reject or Restore the active tab's badge follows the page's own counts and the other badges are untouched. The page-level empty state ("No proposals yet." with Run prepare) shows when `total` is 0 and there is no job; a tab with no rows of its own shows the list's "No proposals". `SetupHeader` gets `hasProposals = total > 0`, `acceptAllCount = pending_by_kind.glossary + pending_by_kind.character` and `pendingCount` = all three. Polling, J and K, Stop and the refusal line work as in M2d1 for every kind.

- [ ] **Step 1: Write the failing tests**

```tsx
it('shows the three tabs with their pending counts from pending_by_kind', ...)
it('switching to Characters clears the old rows, loads that kind and lists its rows', ...)       // getProposals('s','character'); no glossary key in the list while loading
it('accepting a character lowers the Characters badge only', ...)
it('Accept all N counts glossary and characters, not the style guide', ...)
it('a refused character accept shows the message and keeps the row pending', ...)               // ApiError 409 '"愛乃亜" already has a speaking style'
it('shows the empty state only when no kind has proposals and there is no job', ...)
it('a style guide row opens the guide detail and Accept sends the text', ...)
// SetupNote.test.tsx
it('shows nothing for zero pending, singular and plural text, and a link to Setup', ...)
// RunPage.test.tsx
it('shows the Setup note while proposals are pending and not otherwise', ...)                    // getProject mock with pending_proposals 3 then 0
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/pages src/components/run/SetupNote.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement the page changes, the note and the RunPage wiring**

State shape and selection rules stay `SetupPage`'s (M2d1). Keep the tab in component state (not the URL): M2d1 did, and the page remounts on navigation anyway.

- [ ] **Step 4: Run the new tests, then the frontend gates**

Run: `cd frontend && npx vitest run src/pages src/components && npm test && npm run lint && npm run build`
Expected: PASS. (`NeedsYou.test.tsx` "a group that empties falls back to All, and stays there" is a known flake; rerun before blaming a change.)

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages frontend/src/components/run
git commit -m "feat: add the Characters and Style guide tabs and the Run screen note"
```

---

### Task 8: D.C.5 field check and records

**Files:**
- Modify: `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md` (set M2d2 done and field-checked, refresh the test counts, fix any known limit that changed), `docs/superpowers/specs/2026-10-26-prepare-and-setup-design.md` (status line)
- No product code. The owner restarts the server on Windows after pulling; the check runs through the browser with the owner's token URL (never stored).

- [ ] **Step 1: Full gates on the branch**

Run: `cd backend && .venv/bin/python -m pytest -q`, then `cd frontend && npm test && npm run lint && npm run build`
Expected: all PASS; record the new counts.

- [ ] **Step 2: Field check on D.C.5** (light and dark; the owner clicks Run prepare again, or the check calls `POST /api/projects/dc5/prepare` over the session)

Verify and write down, with proposal ids and line ids:
- the Characters and Style guide tabs show with counts; before the run the Characters tab is empty
- one run asks glossary, characters and the style guide (Run prepare again keeps the pending glossary rows and skips decided terms); the header counts include the new rows; a Stop mid-run ends the job `cancelled` and keeps the finished batches
- D.C.5's speakers with no style and 20 or more lines get a proposed style; accepting one (after editing a word) writes Speaking style, which Settings, Characters shows, and which stays when VNDB is updated
- a re-translation of a line by that speaker (from Needs you, or #1478 if it fits) sends `Speaks like: ...` in the chunk context (check the context event in the Verbose log)
- the style guide proposal shows the current guide beside the proposed text; accepting it replaces the guide in Settings, Style guide; after changing the guide in Settings first, Accept is refused with the changed-guide message and the row stays pending
- Accept all takes glossary and characters, leaves the style guide pending, and the status line reports skipped rows
- a second Run prepare does not re-ask the decided speakers or a pending style guide; "Ask declined terms again" asks the declined speakers
- the Run screen shows "Setup not reviewed yet: N proposals waiting" while any proposal is pending, links to Setup, and shows nothing at zero
- write down what could not be exercised (a speaker label with no character may not exist on D.C.5: all 19 tags have characters; the tests cover it)

- [ ] **Step 3: Record the result**

Update `AGENTS.md` (Done, Next becomes M2e, test counts, new known limits: the Run note reads the count when the Run screen loads, so a prepare job that finishes while it is open does not update it; a style guide is asked again on every run unless one is pending), the master plan's M2d entry with the field-check summary and what was not exercised, and the spec's status line ("M2d1 and M2d2 built, field-checked on D.C.5 YYYY-MM-DD").

- [ ] **Step 4: Commit**

```bash
git add AGENTS.md docs/superpowers/plans/2026-10-23-master-plan.md docs/superpowers/specs/2026-10-26-prepare-and-setup-design.md
git commit -m "docs: record the M2d2 field check on D.C.5"
```
