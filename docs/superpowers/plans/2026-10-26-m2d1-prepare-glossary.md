# M2d1 Prepare and Setup, glossary end to end: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Every subagent runs on sonnet (owner rule 2026-10-23).

**Goal:** One click on Setup starts a `prepare` job that proposes glossary entries; the owner accepts, edits, rejects or restores them, and accepted ones reach the draft prompt.

**Architecture:** A new job stage `prepare` (a `Job` row with `options={"prepare": True}`, run on a daemon thread like `extracting.run_extract`) finds term candidates in code, asks the runner in batches of 10, and stores the replies as `Proposal` rows. Accept writes a `GlossaryEntry`. The Setup screen is a list and detail pane built from shared components that M2d2 extends with two more tabs.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy and SQLite, pytest; React, TypeScript, Vite, Tailwind, Vitest.

**Spec:** `docs/superpowers/specs/2026-10-26-prepare-and-setup-design.md` (sections 1.4, 2.1 to 2.6, 3). The glossary prompt was spiked on D.C.5; the throwaway script is not kept, and spec 1.4 has its numbers.

## Global Constraints

- A candidate appears in 5 or more lines (counted in lines, not occurrences), after removing U+3000 and `《》` ruby readings from the plain source. Kinds: katakana run of 3 or more characters; kanji compound of 2 or more characters; a form of address (a run before honorific suffixes `様`, `ちゃん`, `さん`, `くん`, `君`, `先輩`, `先生`). A candidate that is, or contains, a character name or alias key of 2 or more characters is left out of all three kinds. The 5-line floor for katakana is the spike's rule (the spec's wording was ambiguous).
- At most 200 candidates per run, 10 per batch, ordered by line count then term. Samples per candidate: 5 spread across files; 8 when any of its lines has a translation; 3 on the blocked retry; each side cut to 70 characters.
- Categories are `location`, `item`, `concept`, `other`. Proposal statuses are `pending`, `accepted`, `rejected`, `declined`; `declined` is never listed or counted on the screen.
- A candidate the agent answers with `"text": "-"` is `declined`. Prepare never starts by itself, and refuses (409) while any job is queued, running or paused.
- Runner: `stage_runners["prepare"]` when set, else `stage_runners["draft"]`. Prompts live in code, not in `PromptTemplate`. The prompt carries the style guide, the known character names and the existing glossary entries.
- The access token and API keys are never stored. No new subprocess. Match the surrounding code's style: immutable updates, small files, errors handled explicitly, commit messages `<type>: <description>`.
- Paper Soft UI rules: flat cards, no shadow, no gradients, no emoji, no all-caps labels, IBM Plex Sans.

## Review Focus

- A reply whose fields are malformed (missing `extra` keys, an unknown category or marker, a number outside the batch, text that cleans to nothing) must not crash the job or store garbage. Pinned in Task 3.
- A Stop while a batch is in flight must end the job `cancelled`, write nothing from that batch and kill the agent call. Pinned in Task 4.
- A project with no translations yet, or with no term in 5 lines, must still work: samples without translations, and no runner call at all when there are no candidates. Pinned in Tasks 2 and 4.
- Accept with the owner's English emptied, or after the term was added to the glossary meanwhile, must refuse and leave the row pending. Pinned in Task 5.
- Starting prepare twice, or while a draft runs, must be refused with 409; the second click must not create a second job. Pinned in Task 5. The screen must show an Accept refusal and keep the row. Pinned in Task 8.

---

### Task 1: Proposal table and runner reply extras

**Files:**
- Modify: `backend/app/db/models.py` (add `Proposal` after `GlossaryEntry`)
- Modify: `backend/app/translation/runners.py:30-36` (`Reply`), `:85-93` (`_reply`)
- Test: `backend/tests/test_proposal_model.py` (create), `backend/tests/translation/test_runners.py` (extend)

**Interfaces:**
- Produces: `Proposal` with `id`, `kind: str`, `key: str`, `payload: dict` (`JsonObject`, default `{}`), `status: str` (default `"pending"`), `note: str` (default `""`), `job_id: int | None` (FK `job.id`), `created_at` (`UTCDateTime`); unique on `(kind, key)`.
- Produces: `Reply(text: str, note: str | None, extra: dict = field(default_factory=dict))`; `parse_reply` fills `extra` with every key of the reply object other than `text` and `note`; a plain-string reply has `extra == {}`.

- [ ] **Step 1: Write the failing tests**

```python
def test_proposal_defaults_and_unique_key(db):  # test_proposal_model.py
    db.add(Proposal(kind="glossary", key="秤事")); db.flush()
    row = db.query(Proposal).one()
    assert (row.status, row.note, row.payload, row.job_id) == ("pending", "", {}, None)
    db.add(Proposal(kind="glossary", key="秤事"))
    with pytest.raises(IntegrityError):
        db.flush()

def test_parse_reply_keeps_extra_keys():  # test_runners.py
    replies = parse_reply('{"1": {"text": "A", "note": "n", "category": "location"}, "2": "B"}', [1, 2])
    assert replies[1].extra == {"category": "location"} and replies[1].note == "n"
    assert replies[2].extra == {} and replies[2] == Reply("B", None)
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposal_model.py tests/translation/test_runners.py -v`
Expected: FAIL (`Proposal` not importable; `Reply` has no `extra`).

- [ ] **Step 3: Implement `Proposal` and `Reply.extra`**

`Proposal` follows the `SpotCheckItem` style in `models.py`; `create_all` adds the table to an older database, so no migration. `_reply` builds `extra` from the object's other keys and passes it to `Reply`; everything the draft path reads is unchanged.

- [ ] **Step 4: Run to verify they pass, and the whole translation suite still does**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposal_model.py tests/translation -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/models.py backend/app/translation/runners.py backend/tests/test_proposal_model.py backend/tests/translation/test_runners.py
git commit -m "feat: add the Proposal table and Reply.extra"
```

---

### Task 2: Candidate finder, samples and evidence

**Files:**
- Create: `backend/app/translation/candidates.py`
- Create: `backend/tests/prepare_helpers.py` (shared test helper `add_lines`)
- Test: `backend/tests/translation/test_candidates.py` (create)

**Interfaces:**
- Consumes: `plain_source` from `app/translation/names.py`; `mask` from `app/engines/kirikiri/tags.py` (`mask(line.source_raw, config).view`); `ParseError`, `ParserConfig` from `app/engines/kirikiri/ks_parser.py`; `character_keys` from `app/characters.py`; `MIN_MENTION_KEY` from `names.py`; `ORPHANED` from `app/importer.py`.
- Produces, in `candidates.py`:
  - constants `MIN_LINES = 5`, `CAP = 200`, `HONORIFICS`, `SAMPLES = 5`, `SAMPLES_TRANSLATED = 8`, `SAMPLES_BLOCKED = 3`, `SAMPLE_CUT = 70`
  - `@dataclass(frozen=True) Candidate(term: str, kinds: tuple[str, ...], line_ids: tuple[int, ...])` with property `count -> int`
  - `@dataclass(frozen=True) Sample(line_id: int, source: str, translation: str | None)`
  - `plain_text(line: Line, config: ParserConfig) -> str` (plain source without U+3000 and newlines)
  - `name_keys(characters: Iterable[Character]) -> set[str]`
  - `find_candidates(lines: Sequence[Line], config: ParserConfig, names: set[str], skip: set[str], *, cap: int = CAP) -> tuple[list[Candidate], int]` (the capped list and the count before the cap)
  - `sample_limit(candidate: Candidate, by_id: Mapping[int, Line], *, blocked: bool = False) -> int`
  - `pick_samples(candidate: Candidate, by_id: Mapping[int, Line], config: ParserConfig, limit: int) -> list[Sample]`
  - `form_evidence(candidate: Candidate, english: str, by_id: Mapping[int, Line]) -> dict[str, int]` returning `{"form_lines": n, "term_lines": candidate.count}`
- Produces, in `prepare_helpers.py`: `add_lines(db, rows: Sequence[tuple[str, str, str | None]]) -> list[Line]` where each row is `(file path, source, translation)`; it creates one `ScriptFile` per distinct path and `dialogue` lines in row order with `status="accepted"` when a translation is given.

- [ ] **Step 1: Write the failing tests** (all use `SAMPLE_CONFIG` from `tests/fixtures.py`)

```python
def test_a_term_in_five_lines_is_a_candidate_and_in_four_is_not(db):
    lines = add_lines(db, [("a.ks", "秤事の話", None)] * 5 + [("a.ks", "別件の話", None)] * 4)
    found, total = find_candidates(lines, SAMPLE_CONFIG, set(), set())
    assert [c.term for c in found] == ["秤事"] and found[0].count == 5 and total == 1

def test_u3000_and_ruby_are_removed_before_matching(db):
    lines = add_lines(db, [("a.ks", "秤事と　も言う", None)] * 3 + [("a.ks", "秤《はかり》事です", None)] * 2)
    found, _ = find_candidates(lines, SAMPLE_CONFIG, set(), set())
    assert found[0].term == "秤事" and found[0].count == 5

def test_katakana_runs_of_three_and_forms_of_address(db):
    lines = add_lines(db, [("a.ks", "カツカレーだ。あたしちゃん様！", None)] * 5)
    terms = {c.term: c.kinds for c in find_candidates(lines, SAMPLE_CONFIG, set(), set())[0]}
    assert "katakana" in terms["カツカレー"] and "address" in terms["あたしちゃん様"]

def test_names_skipped_terms_choices_and_orphans_are_left_out(db):
    lines = add_lines(db, [("a.ks", "愛乃亜ちゃんと秤事と学園", None)] * 5)
    lines[0].line_type = "choice"; lines[1].status = "orphaned"   # three lines remain: below the floor
    assert find_candidates(lines, SAMPLE_CONFIG, set(), set())[0] == []
    lines[0].line_type = "dialogue"; lines[1].status = "accepted"
    found, _ = find_candidates(lines, SAMPLE_CONFIG, {"愛乃亜"}, {"学園"})
    assert {c.term for c in found} == {"秤事"}                    # 愛乃亜ちゃん holds a name; 学園 is skipped

def test_cap_orders_by_count_then_term_and_reports_the_total(db):
    rows = [("a.ks", f"{t}の話", None) for t, n in (("春夏", 7), ("秋冬", 5), ("昼夜", 6)) for _ in range(n)]
    found, total = find_candidates(add_lines(db, rows), SAMPLE_CONFIG, set(), set(), cap=2)
    assert [c.term for c in found] == ["春夏", "昼夜"] and total == 3

def test_samples_spread_across_files_and_carry_the_translation(db):
    rows = [("a.ks", "秤事だ", None)] * 2 + [("b.ks", "秤事だ", "Hyouji")] * 3 + [("c.ks", "秤事だ", None)] * 4
    lines = add_lines(db, rows)
    cand = find_candidates(lines, SAMPLE_CONFIG, set(), set())[0][0]
    by_id = {l.id: l for l in lines}
    assert sample_limit(cand, by_id) == 8 and sample_limit(cand, by_id, blocked=True) == 3
    picked = pick_samples(cand, by_id, SAMPLE_CONFIG, 3)
    assert sorted(by_id[s.line_id].file_id for s in picked) == sorted({l.file_id for l in lines})  # one from each file
    assert all(len(s.source) <= 70 for s in picked)

def test_no_translations_means_five_samples_and_none_attached(db):
    lines = add_lines(db, [("a.ks", "秤事だ", None)] * 6)
    cand = find_candidates(lines, SAMPLE_CONFIG, set(), set())[0][0]
    by_id = {l.id: l for l in lines}
    assert sample_limit(cand, by_id) == 5
    assert all(s.translation is None for s in pick_samples(cand, by_id, SAMPLE_CONFIG, 5))

def test_form_evidence_counts_lines_holding_the_english(db):
    lines = add_lines(db, [("a.ks", "秤事", "A Hyouji"), ("a.ks", "秤事", "Hakarigoto")] * 3)
    cand = find_candidates(lines, SAMPLE_CONFIG, set(), set())[0][0]
    assert form_evidence(cand, "Hyouji", {l.id: l for l in lines}) == {"form_lines": 3, "term_lines": 6}
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_candidates.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `candidates.py` and `prepare_helpers.py`**

Three regexes over the normalised text: `[ァ-ヴー]{3,}`, `[一-鿿々]{2,}`, and `([ぁ-ゖー]{2,5}|[ァ-ヴー]{2,6}|[一-鿿々]{1,4})((?:ちゃん|さん|くん|君|様|先輩|先生)+)` (the whole match is the term). Count distinct lines per term, record which kinds matched, drop terms under `MIN_LINES`, all-`ー` runs, `skip`, and any term containing a name key. Lines: not `ORPHANED`, `line_type != "choice"`, and a line whose `mask` raises `ParseError` is skipped. `name_keys` splits each character key on whitespace and U+3000 and keeps parts of `MIN_MENTION_KEY` or more characters, plus the joined form. `pick_samples` takes lines round-robin across files in file-id order.

- [ ] **Step 4: Run to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_candidates.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/candidates.py backend/tests/prepare_helpers.py backend/tests/translation/test_candidates.py
git commit -m "feat: find glossary candidates, samples and evidence"
```

---

### Task 3: Glossary request and reply parsing

**Files:**
- Create: `backend/app/translation/prepare.py` (request and reply parts; Task 4 adds the job to it)
- Modify: `backend/tests/fakes.py` (add `PrepareRunner`)
- Test: `backend/tests/translation/test_prepare_requests.py` (create)

**Interfaces:**
- Consumes: `Candidate`, `Sample` (Task 2); `ChunkRequest`, `Reply` (`runners.py`); `clean_speaker_name`, `KNOWN_NAMES`, `NAME_CUT` (`speakers.py`); `LANG_NAMES` (`prompt.py`); `Project`, `Character`, `GlossaryEntry`.
- Produces, in `prepare.py`:
  - `SYSTEM_PREFIX = "You help set up a glossary"`, `BATCH = 10`, `CATEGORIES`, `ENTRY_NOTE_CUT = 300`, `KNOWN_ENTRIES = 40`
  - `glossary_request(project: Project, characters: Sequence[Character], entries: Sequence[GlossaryEntry], batch: Sequence[Candidate], samples: Mapping[str, Sequence[Sample]]) -> ChunkRequest` (candidate k is id k; `line_ids == tuple(range(1, len(batch) + 1))`)
  - `@dataclass(frozen=True) GlossaryReply(english: str | None, note: str, category: str, marker: str, entry_note: str)` (`english is None` means declined)
  - `parse_glossary_reply(reply: Reply | None) -> GlossaryReply | None` (`None` means unusable: not stored and not remembered)
- Produces, in `fakes.py`: `PrepareRunner(answer: Callable[[ChunkRequest], dict[int, Reply] | RunnerError])` with `requests: list[ChunkRequest]`, the runner attributes `author, name, model, max_concurrency = "api:fake", "fake", "fake-model", 1`, and `translate(req, on_retry=None) -> RunnerResult` that returns the answer's replies (tokens 100 and 20) or raises the `RunnerError`.

- [ ] **Step 1: Write the failing tests**

```python
def test_request_carries_style_guide_names_entries_and_numbered_samples(db):
    project = Project(id="p", title="t", game_path="g", style_guide="Keep honorifics.", source_lang="ja", target_lang="en")
    chars = [Character(name_jp="愛乃亜", name_en="Menoa")]
    entries = [GlossaryEntry(source_term="魔法", target_term="magic")]
    batch = [Candidate("秤事", ("kanji",), (1, 2)), Candidate("水鏡湖", ("kanji",), (3,))]
    samples = {"秤事": [Sample(1, "秤事だ", "A Hyouji")], "水鏡湖": [Sample(3, "水鏡湖へ", None)]}
    req = glossary_request(project, chars, entries, batch, samples)
    assert req.system.startswith(SYSTEM_PREFIX) and req.line_ids == (1, 2)
    for part in ("Keep honorifics.", "愛乃亜 = Menoa", "魔法 → magic", "1. 秤事 (in 2 lines)", "秤事だ | A Hyouji", "2. 水鏡湖"):
        assert part in req.user
    assert "水鏡湖へ |" not in req.user                      # no translation, no separator

def test_a_batch_of_ten_with_eight_samples_fits_the_agy_limit():
    batch = [Candidate(f"語{i}", ("kanji",), (i,)) for i in range(BATCH)]
    samples = {c.term: [Sample(c.line_ids[0], "あ" * 70, "x" * 100)] * 8 for c in batch}
    assert glossary_request(Project(id="p", title="t", game_path="g"), [], [], batch, samples).prompt_chars < 30_000

def test_parse_a_proposed_reply():
    r = parse_glossary_reply(Reply("Hakarigoto", "Recurring.", {"category": "concept", "marker": "drift", "entry_note": " Keep. "}))
    assert r == GlossaryReply("Hakarigoto", "Recurring.", "concept", "drift", "Keep.")

def test_a_dash_is_declined_and_a_missing_reply_is_unusable():
    assert parse_glossary_reply(Reply("-", "ordinary word", {})).english is None
    assert parse_glossary_reply(None) is None

def test_malformed_fields_fall_back_and_unusable_text_is_dropped():
    r = parse_glossary_reply(Reply("A [b]\nc", None, {"category": "weapon", "marker": "huge", "entry_note": 7}))
    assert (r.english, r.category, r.marker, r.entry_note, r.note) == ("A bc", "other", "", "", "")
    assert parse_glossary_reply(Reply("[]", "x", {})) is None   # cleans to nothing
```

(`Reply` here takes its third positional argument as `extra`.)

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_requests.py -v`
Expected: FAIL (module not found).

- [ ] **Step 3: Implement `glossary_request`, `GlossaryReply` and `parse_glossary_reply`; add `PrepareRunner`**

The system text is the spike's: propose an entry only when a fixed rendering matters (invented or setting-specific term, place, organisation, title or form of address, item, recurring phrase, or a term the samples render two or more ways); never ordinary words, ordinary loanwords or sound effects; keep Japanese honorifics as romaji suffixes; reply with one JSON object from each number to `{"text", "note", "category", "marker", "entry_note"}` with `"-"` for no entry. The user text lists languages, the style guide (when non-empty), `name_jp = name_en` for up to `KNOWN_NAMES` characters, up to `KNOWN_ENTRIES` existing entries as `source → target`, then the numbered candidates, each followed by `   - source | translation` rows (no ` | ` when there is no translation). The English is cleaned with `clean_speaker_name` and dropped when empty; `category` must be in `CATEGORIES` else `other`; `marker` must be `drift` or `stiff` else empty; non-string notes become `""`.

- [ ] **Step 4: Run to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_requests.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare.py backend/tests/fakes.py backend/tests/translation/test_prepare_requests.py
git commit -m "feat: build the glossary request and parse its replies"
```

---

### Task 4: The prepare job

**Files:**
- Modify: `backend/app/translation/prepare.py` (add the job)
- Modify: `backend/app/queries.py` (add `latest_prepare_job`)
- Modify: `backend/tests/prepare_helpers.py` (add the job-test helpers below)
- Test: `backend/tests/translation/test_prepare_job.py` (create)

**Interfaces:**
- Consumes: Tasks 1 to 3; `_fails_job_on_error`, `_finish_job`, `_locked_job`, `runner_for`, `_retry_hook` from `app/translation/pipeline.py` (`app/extracting.py` already imports the first three the same way); `record` from `events.py`; `procs.owned_by` from `app/core/proc.py`; `parser_config` from `app/projects.py`.
- Test helpers produced in `prepare_helpers.py`: `term(i: int) -> str` (two consecutive CJK characters from `U+4E00 + 2*i`, so terms sort in index order and never merge); `rows_for(n: int, translated: bool = False) -> list[tuple[str, str, str | None]]` (each of `n` terms in 5 lines of one file, source `f"{term(i)}の話"`, translation `f"T{i}"` when `translated`); `run_prepare_job(ctx, rows, runner) -> Job` (sets `parser_config` to `SAMPLE_CONFIG.to_dict()`, adds the lines through `add_lines` and commits only when the project has no lines yet, so a second call reuses them, creates a `queued` job with `options={"prepare": True}`, calls `run_prepare`, returns the reloaded job); `stop_running(ctx)` (sets every live job to `cancelled` in a new session, as the Stop route does); `proposals(ctx) -> dict[str, Proposal]` keyed by `key`; `propose_all(req) -> dict[int, Reply]` (answers every number with `Reply(f"E{k}", f"why {k}", {"category": "concept"})`).
- Produces, in `prepare.py`:
  - `PREPARE_STAGE = "prepare"`, `FAILED_LIMIT = 3`
  - `prepare_runner_for(settings: Settings, project: Project) -> Runner` (`"prepare"` when `project.stage_runners` has it, else `"draft"`; raises what `runner_for` raises)
  - `run_prepare(ctx: ProjectContext, job_id: int, runner: Runner) -> None`
- Produces, in `queries.py`: `latest_prepare_job(db: Session) -> Job | None` (newest job whose `options["prepare"]` is true).
- Job contract: stage `prepare`; `chunks_total` is the number of batches and `chunks_done` counts finished ones; `summary` gets `{"candidates": total before the cap, "asked": candidates sent, "proposed": n, "declined": n}` plus the `figures` that `_finish_job` adds; each failed request appends `{"line_ids": [], "error": str}` to `job.log`; events use stage `prepare`, kinds `info`, `retry`, `reply` (data `tokens_in`, `tokens_out`, `latency_ms`) and `failed`.
- Proposal contract (glossary): `key` is the source term; `payload == {"english", "category", "entry_note", "marker", "evidence": {"form_lines", "term_lines"}, "sample_line_ids": [int]}` for `pending`; a declined row has `payload == {}`; `note` is the agent's why.

- [ ] **Step 1: Write the failing tests** (`ctx` is the `project_ctx` fixture; `run(rows, runner)` is `run_prepare_job(ctx, rows, runner)`; `PrepareRunner` answers come from `propose_all` unless a test says otherwise)

```python
def test_proposals_declines_and_unusable_replies_are_stored_apart(project_ctx):
    def answer(req):   # number 1 proposed, 2 declined, 3 cleans to nothing, the rest not answered
        return {1: Reply("Hakarigoto", "why", {"category": "concept"}), 2: Reply("-", "ordinary"), 3: Reply("[]", "x")}
    job = run(rows_for(12), PrepareRunner(answer))
    assert job.status == "done" and job.summary["candidates"] == 12 and job.summary["asked"] == 12
    stored = proposals(project_ctx)
    assert stored[term(0)].status == "pending" and stored[term(1)].status == "declined" and term(2) not in stored
    p = stored[term(0)]
    assert p.payload["english"] == "Hakarigoto" and p.payload["evidence"]["term_lines"] == 5 and p.note == "why"
    assert len(p.payload["sample_line_ids"]) == 5 and stored[term(1)].payload == {}

def test_batches_hold_ten_and_run_in_order(project_ctx):
    runner = PrepareRunner(propose_all)
    job = run(rows_for(25), runner)
    assert [len(r.line_ids) for r in runner.requests] == [10, 10, 5] and job.chunks_total == 3 and job.chunks_done == 3

def test_a_run_with_no_candidates_makes_no_call(project_ctx):
    runner = PrepareRunner(propose_all)
    job = run([("a.ks", "短い話", None)] * 4, runner)         # four lines: below the floor
    assert runner.requests == [] and job.status == "done" and job.summary["candidates"] == 0

def test_running_again_replaces_pending_rows_and_skips_every_decided_key(project_ctx):
    run(rows_for(4), PrepareRunner(propose_all))
    set_status(project_ctx, term(0), "accepted"); set_status(project_ctx, term(1), "rejected")
    runner = PrepareRunner(propose_all)
    run(rows_for(4), runner)
    assert [term(2), term(3)] == [t for t in (term(i) for i in range(4)) if t in runner.requests[0].user]
    assert {k: p.status for k, p in proposals(project_ctx).items()} == {
        term(0): "accepted", term(1): "rejected", term(2): "pending", term(3): "pending"}

def test_a_term_already_in_the_glossary_is_not_asked(project_ctx):
    add_entry(project_ctx, term(0))
    runner = PrepareRunner(propose_all)
    run(rows_for(2), runner)
    assert term(0) not in runner.requests[0].user and term(1) in runner.requests[0].user

def test_a_failed_batch_is_retried_once_as_two_halves(project_ctx):
    calls = []
    def answer(req):
        calls.append(len(req.line_ids))
        return RunnerError("empty", reason="failed") if len(calls) == 1 else propose_all(req)
    job = run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5] and job.status == "done" and len(proposals(project_ctx)) == 10

def test_an_empty_result_is_retried_as_halves_too(project_ctx):
    calls = []
    answer = lambda req: (calls.append(len(req.line_ids)) or ({} if len(calls) == 1 else propose_all(req)))
    run(rows_for(10), PrepareRunner(answer))
    assert calls == [10, 5, 5]

def test_a_blocked_batch_is_retried_once_with_three_samples(project_ctx):
    seen = []
    def answer(req):
        seen.append(req.user.count("\n   - "))
        return RunnerError("blocked", reason="blocked") if len(seen) == 1 else propose_all(req)
    run(rows_for(2), PrepareRunner(answer))
    assert len(seen) == 2 and seen[0] == 10 and seen[1] == 6      # 2 candidates x 5 samples, then x 3

def test_a_batch_that_still_fails_is_logged_and_the_other_batches_are_kept(project_ctx):
    def answer(req):      # the second batch (its first term is term(10)) always fails
        return RunnerError("boom", reason="failed") if term(10) in req.user else propose_all(req)
    job = run(rows_for(30), PrepareRunner(answer))
    assert job.status == "done_with_errors" and job.log and "boom" in job.log[0]["error"]
    kept = set(proposals(project_ctx))
    assert term(0) in kept and term(25) in kept and term(12) not in kept

def test_three_failed_batches_in_a_row_stop_the_job_failed(project_ctx):
    runner = PrepareRunner(lambda req: RunnerError("boom", reason="failed"))
    job = run(rows_for(40), runner)
    assert job.status == "failed" and len(runner.requests) == 9   # three batches x (first try + two halves)

def test_stop_during_a_batch_cancels_and_writes_nothing_from_it(project_ctx):
    def answer(req):
        stop_running(project_ctx)
        return propose_all(req)
    runner = PrepareRunner(answer)
    job = run(rows_for(20), runner)
    assert job.status == "cancelled" and proposals(project_ctx) == {} and len(runner.requests) == 1

def test_translated_lines_show_their_translation_in_the_samples(project_ctx):
    runner = PrepareRunner(propose_all)
    run(rows_for(1, translated=True), runner)
    assert " | T0" in runner.requests[0].user
```

(`set_status(ctx, key, status)` and `add_entry(ctx, source_term)` are two more one-line helpers in `prepare_helpers.py`.)

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_job.py -v`
Expected: FAIL (`run_prepare` not defined).

- [ ] **Step 3: Implement `run_prepare` and `prepare_runner_for`; add `latest_prepare_job`**

Shape follows `extracting.run_extract`: inside `_fails_job_on_error`, a conditional `queued -> running` update (a Stop sent before the thread started is kept), the work, then `_locked_job` and `_finish_job(db, job, "cancelled" if job.status == "cancelled" else outcome)`. The work: read the project, `parser_config(project)`, non-orphaned lines, characters and glossary entries; delete the project's pending `glossary` proposals; build `skip` from the glossary terms and the keys of `glossary` proposals that are `accepted`, `rejected` or `declined`; `find_candidates`; set `chunks_total` and the summary. Per batch: refresh the job and stop quietly when `cancelled`; build samples with `sample_limit`; send under `procs.owned_by((ctx.slug, job_id))`. Ladder: a `RunnerError` with reason `blocked` is retried once as the same batch with `SAMPLES_BLOCKED` samples; any other error, or a result with no replies, is retried once as two halves of the batch; after an error, refresh the job and stop quietly when it is `cancelled`. A batch is failed when none of its requests (the first try, then the retry) produced a usable reply; each request that failed last adds a `{"line_ids": [], "error": ...}` entry to `job.log` and a `failed` event, and `FAILED_LIMIT` failed batches in a row end the run `failed` (a batch with a usable reply resets the count). For each candidate of a successful request: `parse_glossary_reply`; unusable adds no row; declined adds a `declined` row with the note; proposed adds a `pending` row with the payload above (evidence from `form_evidence`, `sample_line_ids` from the samples sent). Commit after every batch. Outcome is `done_with_errors` when `job.log` is non-empty, else `done`.

- [ ] **Step 4: Run to verify they pass, then the backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_prepare_job.py -v && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/prepare.py backend/app/queries.py backend/tests/translation/test_prepare_job.py
git commit -m "feat: run the prepare job in batches and store its proposals"
```

---

### Task 5: Proposal rules and routes

**Files:**
- Create: `backend/app/proposals.py`
- Create: `backend/app/api/setup.py`
- Modify: `backend/app/main_app.py` (import `setup` and include `setup.router` with `require_session`, after `spot_check`)
- Modify: `backend/tests/prepare_helpers.py` (add `seed` and `add_glossary_entry`; `glossary_proposal(db, key, **payload) -> Proposal` is a local helper of `test_proposals.py`)
- Test: `backend/tests/test_proposals.py` (create), `backend/tests/api/test_setup_api.py` (create)

**Interfaces:**
- Consumes: `Proposal`, `GlossaryEntry`, `Job`; `clean_speaker_name` is **not** applied to the owner's edits; `latest_prepare_job` (Task 4); `prepare_runner_for`, `run_prepare`; `_import_lock`, `_project`, `project_ctx`, `BUSY` from `api/projects.py`; `INTERRUPTED_STATUSES`; `AgyPathError`; `plain_text` (Task 2).
- Produces, in `proposals.py`:
  - `class ProposalConflict(Exception)` (the data changed; message is the 409 text) and `class ProposalInvalid(ValueError)` (the owner's edit is unusable; message is the 422 text)
  - `accept(db: Session, proposal: Proposal, edits: Mapping[str, str] | None = None) -> None`
  - `reject(db, proposal) -> None`, `restore(db, proposal) -> None` (each raises `ProposalConflict` from the wrong status)
  - `accept_all(db: Session, kinds: Sequence[str] = ("glossary",)) -> tuple[int, int]` (accepted, skipped)
  - `reject_remaining(db: Session) -> int`
- Produces, in `api/setup.py` (router prefix `/api/projects/{slug}`):
  - `POST /prepare` (201) returns `{"id": job_id}`; 409 with `BUSY`, `"a run is already active"`, `"no prepare runner"` or the agy path message
  - `GET /proposals?kind=glossary` returns `{"job": {...} | None, "counts": {"pending": n, "accepted": n, "rejected": n}, "items": [ProposalOut]}`; `job` is `{id, status, chunks_done, chunks_total, started_at, finished_at, summary, errors: len(log), error: last log error or None}`; `ProposalOut` is `{id, kind, key, status, note, payload, samples: [{line_id, file_path, ordinal, source, translation}]}` with samples resolved from `payload["sample_line_ids"]`; declined rows are never listed or counted
  - `POST /proposals/{id}/accept` (body `{"english"?, "category"?, "entry_note"?}`), `/reject`, `/restore` return `ProposalOut`; `POST /proposals/accept-all` returns `{"accepted": n, "skipped": n}`; `POST /proposals/reject-remaining` returns `{"rejected": n}`; unknown id 404, `ProposalConflict` 409, `ProposalInvalid` 422

- [ ] **Step 1: Write the failing tests**

```python
def test_accept_writes_the_entry_with_the_owners_edits(db):   # test_proposals.py
    p = glossary_proposal(db, "秤事", english="Hyouji", category="concept", entry_note="Keep.")
    accept(db, p, {"english": " Hakarigoto ", "category": "location"})
    entry = db.query(GlossaryEntry).one()
    assert (entry.source_term, entry.target_term, entry.category, entry.notes) == ("秤事", "Hakarigoto", "location", "Keep.")
    assert p.status == "accepted" and p.payload["english"] == "Hakarigoto"

def test_accept_refuses_an_empty_english_and_an_unknown_category(db):
    p = glossary_proposal(db, "秤事")
    for bad in ({"english": "  "}, {"category": "weapon"}):
        with pytest.raises(ProposalInvalid): accept(db, p, bad)
    assert p.status == "pending" and db.query(GlossaryEntry).count() == 0

def test_accept_refuses_a_term_added_meanwhile(db):
    p = glossary_proposal(db, "秤事"); db.add(GlossaryEntry(source_term="秤事", target_term="x")); db.flush()
    with pytest.raises(ProposalConflict, match="already in the glossary"): accept(db, p)
    assert p.status == "pending"

def test_reject_restore_and_wrong_status(db):
    p = glossary_proposal(db, "秤事")
    reject(db, p); assert p.status == "rejected"
    restore(db, p); assert p.status == "pending"
    with pytest.raises(ProposalConflict): restore(db, p)
    accept(db, p)
    with pytest.raises(ProposalConflict): reject(db, p)

def test_accept_all_skips_a_conflicting_row_and_reports_it(db):
    for t in ("甲", "乙", "丙"): glossary_proposal(db, t)
    db.add(GlossaryEntry(source_term="乙", target_term="x")); db.flush()
    assert accept_all(db) == (2, 1)
    assert {p.key: p.status for p in db.query(Proposal)} == {"甲": "accepted", "乙": "pending", "丙": "accepted"}

def test_reject_remaining_rejects_every_pending_row_and_leaves_decided_ones(db):
    a, b = glossary_proposal(db, "甲"), glossary_proposal(db, "乙"); accept(db, glossary_proposal(db, "丙"))
    assert reject_remaining(db) == 2 and (a.status, b.status) == ("rejected", "rejected")
    assert db.query(Proposal).filter_by(key="丙").one().status == "accepted"
```

```python
def test_prepare_starts_a_job_and_a_second_start_is_refused(client, project_slug, monkeypatch):  # test_setup_api.py
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    monkeypatch.setattr("app.api.setup.run_prepare", lambda *a, **k: None)   # the job stays queued
    first = client.post(f"/api/projects/{project_slug}/prepare")
    assert first.status_code == 201
    second = client.post(f"/api/projects/{project_slug}/prepare")
    assert second.status_code == 409 and second.json()["detail"] == "a run is already active"

def test_prepare_without_a_runner_is_409(client, project_slug):
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "no prepare runner"

def test_a_draft_run_blocks_prepare(client, project_slug, db_for, monkeypatch):
    monkeypatch.setattr("app.api.setup.prepare_runner_for", lambda settings, project: PrepareRunner(lambda r: {}))
    with db_for(project_slug) as db:
        db.add(Job(stage="draft", status="running", options={"pipeline": True}, runner={}, scope={}, log=[])); db.commit()
    res = client.post(f"/api/projects/{project_slug}/prepare")
    assert res.status_code == 409 and res.json()["detail"] == "a run is already active"

def test_get_proposals_lists_counts_samples_and_hides_declined(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "accepted"), ("丙", "declined")])   # helper: rows with a payload and a sample line id
    body = client.get(f"/api/projects/{project_slug}/proposals?kind=glossary").json()
    assert body["counts"] == {"pending": 1, "accepted": 1, "rejected": 0}
    assert [i["key"] for i in body["items"]] == ["甲", "乙"] and body["job"] is None
    assert body["items"][0]["samples"][0].keys() >= {"line_id", "file_path", "ordinal", "source", "translation"}

def test_accept_conflict_is_409_and_an_invalid_edit_is_422(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending"), ("乙", "pending")])
    add_glossary_entry(db_for, project_slug, "甲")
    taken = client.post(f"/api/projects/{project_slug}/proposals/{ids['甲']}/accept", json={})
    assert taken.status_code == 409 and taken.json()["detail"] == '"甲" is already in the glossary'
    bad = client.post(f"/api/projects/{project_slug}/proposals/{ids['乙']}/accept", json={"english": " "})
    assert bad.status_code == 422

def test_accept_reject_restore_return_the_updated_proposal(client, project_slug, db_for):
    ids = seed(db_for, project_slug, [("甲", "pending")])
    base = f"/api/projects/{project_slug}/proposals/{ids['甲']}"
    assert client.post(f"{base}/reject").json()["status"] == "rejected"
    assert client.post(f"{base}/restore").json()["status"] == "pending"
    assert client.post(f"{base}/accept", json={"english": "Kou"}).json()["payload"]["english"] == "Kou"

def test_accept_all_and_reject_remaining_report_counts(client, project_slug, db_for):
    seed(db_for, project_slug, [("甲", "pending"), ("乙", "pending"), ("丙", "pending")])
    add_glossary_entry(db_for, project_slug, "乙")
    assert client.post(f"/api/projects/{project_slug}/proposals/accept-all").json() == {"accepted": 2, "skipped": 1}
    assert client.post(f"/api/projects/{project_slug}/proposals/reject-remaining").json() == {"rejected": 1}

def test_unknown_proposal_is_404(client, project_slug):
    assert client.post(f"/api/projects/{project_slug}/proposals/999/accept", json={}).status_code == 404
```

(`seed(db_for, slug, rows) -> dict[str, int]` inserts one glossary `Proposal` per `(key, status)` with a payload holding `english`, `category`, `entry_note`, `marker`, `evidence` and one real line id in `sample_line_ids`, and returns the ids by key; `add_glossary_entry` inserts a `GlossaryEntry`. Both live in `tests/prepare_helpers.py`.)

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposals.py tests/api/test_setup_api.py -v`
Expected: FAIL (modules not found).

- [ ] **Step 3: Implement `proposals.py`, `api/setup.py` and the router include**

Accept order: status must be `pending` (`ProposalConflict`); merge the edits over the payload (`english` stripped and non-empty, `category` in the four, `entry_note` stripped; otherwise `ProposalInvalid`); refuse when a `GlossaryEntry` with that `source_term` exists (`ProposalConflict` with `"<term>" is already in the glossary`); add the entry; set `status="accepted"` and write the merged fields back to `payload`. `accept_all` accepts each pending row of the kinds in id order inside a savepoint and counts conflicts and invalid rows as skipped. `POST /prepare` copies `jobs._start`: the `_import_lock` try-acquire (409 `BUSY`), the active-job check (409), `prepare_runner_for` (`LookupError` to 409 `"no prepare runner"`, `AgyPathError` to 409 with its text), then `Job(stage="prepare", runner={"name", "model"}, scope={}, options={"prepare": True}, log=[])`, commit, and a daemon `threading.Thread(target=run_prepare, args=(ctx, job.id, runner))`.

- [ ] **Step 4: Run to verify they pass, then the backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposals.py tests/api/test_setup_api.py -v && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/proposals.py backend/app/api/setup.py backend/app/main_app.py backend/tests/test_proposals.py backend/tests/api/test_setup_api.py
git commit -m "feat: accept, reject and restore proposals, and start prepare from the API"
```

---

### Task 6: Frontend data layer

**Files:**
- Modify: `frontend/src/types.ts` (append the proposal types)
- Modify: `frontend/src/services/api.ts` (append the Setup calls)
- Modify: `frontend/src/test/factories.ts` (add `proposal`, `proposalsOut`, `prepareJob`)
- Test: `frontend/src/services/api.test.ts` (extend)

**Interfaces:**
- Produces, in `types.ts`: `ProposalStatus = 'pending' | 'accepted' | 'rejected'`; `GlossaryCategory = 'location' | 'item' | 'concept' | 'other'`; `ProposalSample {line_id, file_path, ordinal, source, translation: string | null}`; `GlossaryPayload {english, category, entry_note, marker: 'drift' | 'stiff' | '', evidence: {form_lines, term_lines}, sample_line_ids: number[]}`; `Proposal {id, kind: 'glossary', key, status, note, payload: GlossaryPayload, samples: ProposalSample[]}`; `PrepareJob {id, status: string, chunks_done, chunks_total, started_at: string | null, finished_at: string | null, summary: {candidates?, asked?, proposed?, declined?}, errors: number, error: string | null}`; `ProposalsOut {job: PrepareJob | null, counts: Record<ProposalStatus, number>, items: Proposal[]}`; `ProposalEdit {english?, category?, entry_note?}`.
- Produces, in `api.ts`: `startPrepare(slug) -> {id: number}`; `getProposals(slug, kind: 'glossary') -> ProposalsOut`; `acceptProposal(slug, id, edit?: ProposalEdit) -> Proposal`; `rejectProposal(slug, id)`, `restoreProposal(slug, id) -> Proposal`; `acceptAllProposals(slug) -> {accepted, skipped}`; `rejectRemaining(slug) -> {rejected}`. `ApiError.detail` carries a 409 or 422 message.
- Produces, in `factories.ts`: `proposal(id, overrides?) -> Proposal` (key `秤事${id}`, english `Hakarigoto`, category `concept`, one sample), `prepareJob(overrides?) -> PrepareJob`, `proposalsOut(items, overrides?) -> ProposalsOut` (counts derived from the items).

- [ ] **Step 1: Write the failing tests** (`api.test.ts` already mocks `fetch`; follow its pattern)

```ts
it('startPrepare posts to /prepare', async () => { /* expects POST /api/projects/s/prepare */ })
it('getProposals asks for the glossary kind', async () => { /* GET /api/projects/s/proposals?kind=glossary */ })
it('acceptProposal sends the edit as the body and throws ApiError with the 409 detail', async () => { /* detail === '"秤事" is already in the glossary' */ })
it('reject, restore, accept-all and reject-remaining use their routes', async () => { /* POST paths */ })
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/services/api.test.ts`
Expected: FAIL (functions not exported).

- [ ] **Step 3: Add the types, the calls and the factories**

Calls follow the one-line `request<T>(method, path, body)` style under a `// Setup` heading in `api.ts`.

- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npx vitest run src/services/api.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/types.ts frontend/src/services/api.ts frontend/src/test/factories.ts frontend/src/services/api.test.ts
git commit -m "feat: add the Setup types and API calls"
```

---

### Task 7: Setup components

**Files:**
- Create: `frontend/src/components/setup/ProposalList.tsx`, `ProposalDetail.tsx`, `SetupHeader.tsx`
- Test: `ProposalList.test.tsx`, `ProposalDetail.test.tsx`, `SetupHeader.test.tsx` beside them

**Interfaces:**
- Consumes: `Card`, `Pill` (`PillTone`), `FilterChips` (`Chip`), `ScrollRegion`, `primaryButton`, `secondaryButton`; the Task 6 types.
- Produces:
  - `ProposalList({items: Proposal[], selectedId: number | null, onSelect: (id: number) => void, chips: Chip[], filter: string, onFilter: (key: string) => void}) -> JSX.Element`: a `Card` with the chips (group label "Filter by status"), then a region named "Queue" of row buttons; each row shows the term (`lang="ja"`), the proposed English, and a `Pill`: `Drift` or `Stiff` (ochre) from the marker, else the category (neutral), `Accepted` (moss) or `Rejected` (neutral) by status; the selected row has `aria-current`.
  - `ProposalDetail({item: Proposal, busy: boolean, error: string | null, onAccept: (edit: ProposalEdit) => void, onReject: () => void, onRestore: () => void}) -> JSX.Element`: a region named "Proposal detail" with the term and `evidence.term_lines` lines, the marker pill, a "Why" box (the note), the evidence line `"{english} in {form_lines} of {term_lines} lines"` (the agent's `english` before the owner edits), labelled fields English (text input), Category (select of the four) and Note (textarea) holding the owner's edits for this proposal, the sample rows (source with the term in `<mark>`, the translation beneath when present), an error line with `role="alert"` when `error` is set, and a pinned bar: Accept and Reject for `pending`, Restore for `rejected`, nothing for `accepted`. Keys A and R work when focus is not in a field (`isTyping`).
  - `SetupHeader({job: PrepareJob | null, pendingCount: number, hasProposals: boolean, busy: boolean, onRun: () => void, onStop: () => void, onAcceptAll: () => void, onRejectRemaining: () => void}) -> JSX.Element`: the heading "Setup"; a run summary ("200 of 640 terms checked" from `summary.asked` and `summary.candidates`, and "The last run stopped: {error}" when `job.error`); buttons "Run prepare" (when `!hasProposals`) or "Run prepare again", "Reject remaining", and "Accept all {pendingCount}" (primary); while `job.status` is `queued` or `running` it shows "Batch {chunks_done} of {chunks_total}" and a "Stop" button instead, and disables the others.

- [ ] **Step 1: Write the failing tests**

```tsx
it('ProposalList shows the term, the English and the right pill', ...)       // Drift for marker drift; Accepted for accepted; category otherwise
it('ProposalList calls onSelect and onFilter', ...)
it('ProposalDetail shows the why, the evidence and the highlighted term', ...) // getByText('Hakarigoto in 11 of 37 lines'); container.querySelector('mark')?.textContent === '秤事'
it('ProposalDetail accepts with the owner edits', ...)                         // type in English, click Accept: onAccept({english:'Hyouji', category:'concept', entry_note:'...'})
it('ProposalDetail shows an error and keeps the edits', ...)                  // error prop -> role alert; typed text still there
it('ProposalDetail offers Restore for a rejected proposal and nothing for an accepted one', ...)
it('ProposalDetail keys: a accepts, r rejects, and typing in a field does not', ...)
it('SetupHeader shows Run prepare when empty, the counts line, and Accept all N', ...)
it('SetupHeader shows progress and Stop while the job runs, and the failure text', ...)
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/components/setup`
Expected: FAIL (components not found).

- [ ] **Step 3: Implement the three components**

Style with the existing Tailwind tokens (`rounded-card`, `border-rule`, `text-body`, `text-meta`, `text-muted`); no shadow or gradient. `ProposalDetail` keeps its edits in local state keyed to `item.id` and resets when the id changes (the `SpotCheckDetail` pattern).

- [ ] **Step 4: Run to verify they pass**

Run: `cd frontend && npx vitest run src/components/setup`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/setup
git commit -m "feat: add the Setup list, detail and header components"
```

---

### Task 8: Setup page, route and nav item

**Files:**
- Create: `frontend/src/pages/SetupPage.tsx`, `frontend/src/pages/SetupPage.test.tsx`
- Modify: `frontend/src/App.tsx:42` (add `<Route path="setup" element={<WithSlug page={SetupPage} />} />` after `spot-check`)
- Modify: `frontend/src/components/layout/NavRail.tsx` (item `Setup` with the `SlidersHorizontal` icon, `to: /p/${slug}/setup`, between Spot-check and All lines)
- Modify: `frontend/src/components/layout/NavRail.test.tsx` (extend)

**Interfaces:**
- Consumes: Tasks 6 and 7; `useShellRefresh` is not needed (no nav count); `ApiError`; `stopJob`.
- Produces: `SetupPage({slug}) -> JSX.Element | null`. A `TABS` constant holds `[{key: 'glossary', label: 'Glossary'}]` (M2d2 adds the other two); the tab strip shows each tab with its pending count. Loads `getProposals(slug, 'glossary')`; filter chips Pending, Accepted, Rejected with counts, default Pending; the selection falls to the first row of the filter when the selected row leaves it; J and K move through the visible rows; polls `getProposals` every 2 seconds while `job.status` is `queued` or `running` and stops when it is neither; Accept, Reject and Restore call the API, replace the row from the response and refresh the counts; an `ApiError` shows its `detail` in the detail pane and keeps the row; "Accept all" shows "{accepted} accepted, {skipped} skipped" in a `role="status"` line; with no proposals and no job the page shows "No proposals yet." and a "Run prepare" button.

- [ ] **Step 1: Write the failing tests**

```tsx
it('lists pending proposals by default and the chips show counts', ...)
it('Run prepare starts the job and the page polls until it finishes', ...)     // vi.useFakeTimers; getProposals called again after 2000 ms; stops once the job is done
it('accepting a row moves it out of Pending and selects the next row', ...)
it('an accept refused with 409 shows the message and keeps the row pending', ...)
it('Reject remaining and Accept all call the API and refresh; the skipped count is shown', ...)
it('shows an empty state with Run prepare when there are no proposals', ...)
it('J and K move the selection', ...)
// NavRail.test.tsx
it('has a Setup link to /p/s/setup', ...)
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npx vitest run src/pages/SetupPage.test.tsx src/components/layout/NavRail.test.tsx`
Expected: FAIL.

- [ ] **Step 3: Implement the page, the route and the nav item**

State shape and selection rules follow `SpotCheckPage.tsx`. Poll with a `setTimeout` chain in an effect that depends on the job's status, and clear it on unmount.

- [ ] **Step 4: Run the new tests, then the frontend gates**

Run: `cd frontend && npx vitest run src/pages/SetupPage.test.tsx src/components/layout/NavRail.test.tsx && npm test && npm run lint && npm run build`
Expected: PASS. (`NeedsYou.test.tsx` "a group that empties falls back to All, and stays there" is a known flake; rerun before blaming a change.)

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/SetupPage.tsx frontend/src/pages/SetupPage.test.tsx frontend/src/App.tsx frontend/src/components/layout
git commit -m "feat: add the Setup page with the Glossary tab"
```

---

### Task 9: D.C.5 field check and records

**Files:**
- Modify: `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md` (set M2d1 done and field-checked, refresh the test counts, fix any known limit that changed)
- No product code. The owner restarts the server on Windows after pulling; the check runs through the browser with the owner's token URL (never stored).

- [ ] **Step 1: Full gates on the branch**

Run: `cd backend && .venv/bin/python -m pytest -q`, then `cd frontend && npm test && npm run lint && npm run build`
Expected: all PASS; record the new counts.

- [ ] **Step 2: Field check on D.C.5** (light and dark; the owner clicks Run prepare, or the check calls `POST /api/projects/dc5/prepare` over the session)

Verify and write down, with line and proposal ids:
- the Setup nav item and the Glossary tab; an empty state before the first run
- a run completes (progress shows, Stop is offered); the header reads about 200 of 266 terms checked
- the proposals include `秤事` (marker Drift, evidence "{form} in n of 37 lines") and `あたしちゃん様`
- accept `秤事` with an English the owner chooses: it appears in Settings, Glossary
- edit one proposal's English before accepting, and reject one, then Restore it
- Accept all with a term added by hand in Settings meanwhile: the row is skipped and the count says so
- re-translate line #1478 from Needs you: its new translation uses the accepted form, and its History shows the draft
- a second Run prepare asks only about terms nobody decided (the request count drops)
- a Stop mid-run ends the job `cancelled` and keeps the finished batches

- [ ] **Step 3: Record the result**

Update `AGENTS.md` (Done, Next becomes M2d2, test counts, any new known limit) and the master plan's M2d1 entry with the field-check summary and what was not exercised. Update the spec's status line to "M2d1 built, field-checked on D.C.5 YYYY-MM-DD".

- [ ] **Step 4: Commit**

```bash
git add AGENTS.md docs/superpowers/plans/2026-10-23-master-plan.md docs/superpowers/specs/2026-10-26-prepare-and-setup-design.md
git commit -m "docs: record the M2d1 field check on D.C.5"
```
