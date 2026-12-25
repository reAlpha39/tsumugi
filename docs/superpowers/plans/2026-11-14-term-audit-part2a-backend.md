# Term Audit, Part 2a: Backend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Reference job, the term audit, reads the translated lines, finds Japanese terms with no glossary entry, asks the Reference runner how each line renders them, and turns them into `audit` proposals: clear ones become glossary entries without asking, the rest wait for the owner.

**Architecture:** A pure module `app/translation/audit.py` holds the candidates, the request, the reply parsing, the grouping and the decision. The job, `app/translation/audit_job.py`, reuses the Scan's batch machinery in `prepare.py` (`_Env`, `_Batch`, `_run_batches`, `_ask`/`_retry` with the fallback, `_store_batch`, `_claim`, `_finish`), which gains an `audit` batch kind. After the batches a decision phase accepts the consistent proposals, sends the majority ones to the Judge (or accepts them with the Judge Off), then runs `recheck_terms` once. `app/translation/audit_judge.py` holds the Judge's own request; its verdicts go through the existing `settle` gate. `proposals.py` and `api/setup.py` get an `audit` kind (accept with forms, rollback, recheck), excluded from Accept all, Reject remaining and the Rescan judge phase. Two routes, `POST /audit` and `GET /audit`, start and list it. Part 2b builds the Reference UI on those routes.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy/SQLite, pytest.

**Spec:** `docs/superpowers/specs/2026-11-14-term-audit-design.md`, "Part 2: the term audit". Part 1 (derived forms in `target_mentioned`) is merged; this plan relies on it.

## Global Constraints

- Proposal kind `audit`, key = the Japanese term. One live proposal per term: the audit skips a term with a `glossary` proposal that is pending, flagged, accepted or rejected (a declined one is asked again); the Scan skips every `audit` key, whatever its status.
- Candidates over translated (non-empty `translation`), non-orphaned lines. `AUDIT_MIN_LINES` = 2 for katakana runs and for kanji runs that end in a name suffix; every other term keeps `MIN_LINES` = 5. No count cap unless Task 3 sets `AUDIT_CAP` (more than about 300 calls).
- Name suffixes, exactly: 山 島 家 部 会 学園 学院 高校 神社 寺 町 村 駅 店 屋 湖 川 橋 院 堂 館 荘 亭 号 団 組 祭. The run must be longer than the suffix.
- Skip a term that is a glossary entry's source, contains one, sits inside one, or sits inside an entry's `source_exclusions`; character keys as today; keys of `audit` proposals accepted or rejected.
- `AUDIT_SAMPLES` = 12 lines per term (all when fewer), each with its masked Japanese and current English in full (no `SAMPLE_CUT`), plus the line before and after in the same file, marked as context. The Scan's `pick_samples` output is unchanged.
- Runner: `prepare_runner_for` (Reference runner, else Draft) with the project's Fallback, like the Scan. Each call is logged as the Scan's are (`reply` events, stage `prepare`).
- A rendering counts only when found case-insensitively in that line's English. The decision uses every translated line whose source holds the term, checked with `target_mentioned`.
- Not-found lines at most a third of the term's lines (`3 * not_found <= term_lines`) or the proposal waits for the owner. Consistent: one group covers every found line and at least 2 lines are found. Clear majority: `3 * top >= 2 * found` and `top >= 2 * second`. `is_term` false: declined. Anything else: pending.
- Majority with the Judge On: the Judge settles it (accept, edit, flag) with its own request; `settle`'s gates apply; an edit may pick any group's spelling or make the entry flexible (every group a listed form, up to `FORM_CAP` = 4 in all). With the Judge Off: accepted with the majority form.
- The audit never edits a line and never writes `qc_ignored`. Lines go back only through `recheck_terms`, which demotes `accepted` lines only.
- Second run: accepted and rejected audit proposals stay and their terms are skipped; pending, flagged and declined ones are asked again and replaced.
- End log line: `Term audit: {checked} terms checked, {accepted} accepted automatically, {judged} settled by the Judge, {declined} declined, {waiting} left for you, {sent_back} lines sent back`.
- Code rules from AGENTS.md: tests first, small files, every subprocess an argument list (none added here), never store keys or the token. Commit messages `<type>: <description>`; stage files by name; work in a worktree (other sessions share the checkout).

## Review Focus

- A rendering found only inside a longer English word ("Haneyasumi" inside "Haneyasumiyama"): the substring check keeps it, but group membership is whole-word `target_mentioned`, so that line is not in the group. Pinned in Task 4.
- The owner accepts or rejects an audit proposal while a second run is asking about the same term: the stored answer must not replace the owner's decision. Pinned in Task 6.
- A line whose translation is `""` or whitespace counts as untranslated (not a candidate line, not a term line, not context English). Pinned in Task 1.
- The model returns renderings for context lines or for ids it was never sent: dropped. Pinned in Task 2.
- An entry for the term appears in Settings during the run: the automatic accept settles it when the English is the same, and leaves the proposal pending with a warning when it differs. Pinned in Task 6.

---

### Task 1: audit candidates and terms

**Files:**
- Modify: `backend/app/translation/candidates.py` (`find_candidates` keywords; extract `pick_lines` from `pick_samples`)
- Create: `backend/app/translation/audit.py`
- Test: `backend/tests/translation/test_audit_candidates.py`

**Interfaces:**
- Consumes: `find_candidates`, `name_keys`, `plain_text`, `Candidate` (candidates.py); `glossary_source` (`app.qc.rules`); `_flat` (`app.translation.names`).
- Produces:
  - `find_candidates(lines, config, names, skip, *, cap: int | None = CAP, min_lines_for: Callable[[str, tuple[str, ...]], int] | None = None, skip_if: Callable[[str], bool] | None = None) -> tuple[list[Candidate], int]` (defaults keep today's behaviour; `cap=None` keeps every candidate).
  - `pick_lines(candidate: Candidate, by_id: Mapping[int, Line], limit: int) -> list[Line]` (today's round-robin; `pick_samples` calls it and applies the cut as now).
  - In `audit.py`: `AUDIT_MIN_LINES = 2`, `AUDIT_SAMPLES = 12`, `AUDIT_CAP: int | None = None`, `NAME_SUFFIXES: tuple[str, ...]`, `audit_min_lines(term: str, kinds: tuple[str, ...]) -> int`, `is_covered(term: str, entries: Sequence[GlossaryEntry]) -> bool`, `audit_candidates(lines: Sequence[Line], config: ParserConfig, names: set[str], entries: Sequence[GlossaryEntry], skip: set[str]) -> tuple[list[Candidate], int]`, frozen dataclasses `ContextLine(source: str, english: str)`, `AuditSample(line_id: int, source: str, english: str, before: ContextLine | None, after: ContextLine | None)`, `AuditTerm(term: str, line_ids: tuple[int, ...], samples: tuple[AuditSample, ...])`, and `audit_terms(candidates: Sequence[Candidate], lines: Sequence[Line], config: ParserConfig) -> list[AuditTerm]`.

- [ ] **Step 1: Write the failing tests**

Use `add_lines` from `tests/prepare_helpers.py` (translated rows are `accepted`), `SAMPLE_CONFIG`, and the `project_ctx` fixture. Helper `cands(ctx, entries=(), skip=frozenset())` loads lines and calls `audit_candidates(lines, SAMPLE_CONFIG, set(), entries, set(skip))`, returning `{c.term: c.count}`.

```python
def test_a_katakana_term_in_two_translated_lines_is_a_candidate(project_ctx): ...
    # rows: ("a.ks", "ハネヤスミだ", "Haneyasumi.") x2  ->  {"ハネヤスミ": 2}
def test_a_kanji_name_with_a_suffix_in_two_lines_is_a_candidate(project_ctx): ...
    # "羽休山へ行く" x2 -> "羽休山" in result
def test_a_kanji_run_without_a_suffix_needs_five_lines(project_ctx): ...
    # "秤事の話" x4 -> absent; x5 -> present
def test_a_suffix_alone_is_not_a_name(project_ctx): ...
    # "学園へ" x2 -> "学園" absent
@pytest.mark.parametrize("translation", [None, "", "   "])
def test_untranslated_lines_do_not_count(project_ctx, translation): ...
    # "ハネヤスミだ" once translated "Haneyasumi.", once with `translation` -> absent
def test_orphaned_lines_do_not_count(project_ctx): ...
@pytest.mark.parametrize("entry_source,exclusions", [("羽休山", []), ("羽休", []), ("羽休山の麓", []), ("当主", ["羽休山の当主"])])
def test_a_term_an_entry_covers_is_skipped(project_ctx, entry_source, exclusions): ...
    # "羽休山へ" x2 -> "羽休山" absent with each entry (source equal, inside the term, term inside it, term inside an exclusion)
def test_a_skipped_key_is_not_a_candidate(project_ctx): ...
def test_a_character_name_is_not_a_candidate(project_ctx): ...
    # names={"ハネヤスミ"} -> absent
def test_the_audit_has_no_cap_by_default(project_ctx): ...
    # 210 katakana terms in 2 lines each -> 210 candidates, total 210
def test_find_candidates_defaults_are_unchanged(project_ctx): ...
    # min_lines 5 and CAP 200 still apply without the new keywords
```

```python
def test_term_lines_are_every_translated_line_whose_source_holds_the_term(project_ctx):
    # ハネヤスミ in 2 lines of its own, plus a translated "ハネヤスミヤマへ" line and an untranslated one
    [t] = terms_for(project_ctx)
    assert t.term == "ハネヤスミ" and len(t.line_ids) == 3

def test_samples_are_at_most_twelve_spread_across_files(project_ctx):
    # 14 lines over files a.ks (10) and b.ks (4)
    assert len(t.samples) == 12 and {"a.ks", "b.ks"} <= files_of(t.samples)

def test_a_sample_carries_full_text_and_its_neighbours(project_ctx):
    long_en = "Haneyasumi " + "x" * 200
    # file a.ks: "前の行" / "Before.", "ハネヤスミだ" / long_en, "後の行" / None ; plus one more ハネヤスミ line
    s = sample_for(...)
    assert s.english == long_en and s.source == "ハネヤスミだ"
    assert s.before == ContextLine("前の行", "Before.") and s.after == ContextLine("後の行", "")

def test_the_first_and_last_lines_of_a_file_have_no_neighbour_on_that_side(project_ctx): ...

def test_pick_samples_output_is_unchanged(project_ctx): ...
    # existing behaviour: SAMPLE_CUT still applied; same ids as before the refactor
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_candidates.py tests/translation/test_candidates.py -v`
Expected: the new tests FAIL with `ModuleNotFoundError: app.translation.audit`; `test_candidates.py` PASSES.

- [ ] **Step 3: Implement**

`find_candidates`: apply `min_lines_for(term, kinds)` in place of `MIN_LINES` when given, and `skip_if(term)` beside `skip`. `audit_min_lines`: `AUDIT_MIN_LINES` when `"katakana" in kinds`, or when `"kanji" in kinds` and the term ends with a suffix in `NAME_SUFFIXES` and is longer than it; else `MIN_LINES`. `is_covered`: true when for some entry `term == e.source_term`, `e.source_term in term`, `term in e.source_term`, or `term in x` for some `x in e.source_exclusions`. `audit_candidates` passes only lines with `(translation or "").strip()` to `find_candidates` with `cap=AUDIT_CAP`. `audit_terms`: term lines are the translated, non-orphaned lines whose `glossary_source(...)` contains the term (what `recheck_terms` matches), in `(file_id, ordinal)` order; samples come from `pick_lines(replace(candidate, line_ids=term_line_ids), by_id, AUDIT_SAMPLES)`; neighbours are the lines at `ordinal - 1` and `ordinal + 1` in the same file among the non-orphaned lines; `source` is `plain_text(line, config)`, `english` is `_flat(translation)` or `""`.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_candidates.py tests/translation/test_candidates.py tests/translation/test_prepare_requests.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/candidates.py backend/app/translation/audit.py backend/tests/translation/test_audit_candidates.py
git commit -m "feat: find term audit candidates over translated lines"
```

### Task 2: the audit request and reply

**Files:**
- Modify: `backend/app/translation/audit.py`
- Test: `backend/tests/translation/test_audit_request.py`

**Interfaces:**
- Consumes: Task 1's `AuditTerm`; `split_to_fit` (`prepare_judge.py`); `over_budget` (`escalate.py`); `LANG_NAMES`; `KNOWN_NAMES`; `CATEGORIES` (`proposals.py`); `SAMPLES_BLOCKED` = 3, `KNOWN_ENTRIES` = 40 as the Scan uses them.
- Produces: `AUDIT_SYSTEM: str`, `AUDIT_BATCH = 4`, `audit_request(project: Project, characters: Sequence[Character], entries: Sequence[GlossaryEntry], terms: Sequence[AuditTerm], guide: str, *, blocked: bool = False) -> ChunkRequest`, `audit_batches(build: Callable[[Sequence[AuditTerm]], ChunkRequest], terms: Sequence[AuditTerm]) -> tuple[list[tuple[AuditTerm, ...]], list[AuditTerm]]` (batches that fit, and single terms over budget even alone), frozen dataclass `AuditReply(is_term: bool, english: str, note: str, category: str, renderings: Mapping[int, str])`, `parse_audit_reply(reply: Reply | None, sample_ids: Collection[int]) -> AuditReply | None`.

The reply field for the entry's English is `"text"`, not `"english"`: `parse_reply` drops an entry without a non-empty `"text"`, as the Scan's prompt already relies on.

`AUDIT_SYSTEM`, exactly:

```text
You audit how a visual novel translation renders its recurring terms.
Each numbered term below comes with lines that hold it: the Japanese, then the current English, each with the line before and after it as context. Context lines only show what the term means; never give a rendering for them.
For each term, decide whether it is a name or a setting term that needs one fixed English rendering (a title, place, organisation, item, event or invented concept), not a common word, and find how each line renders it.
Reply with only one JSON object from each term number to:
- "is_term": true or false.
- "text": the English you would make the glossary entry, or "-" when it is not such a term.
- "renderings": an object from each line id (the number after #) to the exact English words in that line that render the term, copied as they appear, or "" when the line leaves the term out.
- "category": one of "location", "item", "concept", "other".
- "note": one sentence: what the term is, and how the lines differ if they do.
Write no other text.
Example reply: {"1": {"is_term": true, "text": "Haneyasumi", "renderings": {"812": "Haneyasumi", "903": "Hayasume", "977": ""}, "category": "location", "note": "A mountain; one line spells it Hayasume."}, "2": {"is_term": false, "text": "-", "renderings": {}, "category": "other", "note": "An ordinary word."}}
```

The user part: language lines, style guide, known characters and existing entries as `glossary_request` writes them, then `Terms to audit, each with its lines:` and per term:

```text
1. 羽休山 (in 4 lines)
   #812: 羽休山へ行く | Go to Haneyasumi.
     context before: 朝だ | Morning.
     context after: 遠いな
```

(an untranslated context line shows its Japanese only; a missing neighbour is left out). `line_ids` are the term numbers `1..n`.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_request_lists_each_term_with_its_lines_in_full_and_context(): ...
    # user contains "1. 羽休山 (in 4 lines)", "   #812: 羽休山へ行く | " + long_en (200+ chars, uncut),
    # "     context before: 朝だ | Morning.", "     context after: 遠いな"; system == AUDIT_SYSTEM; line_ids == (1,)
def test_a_blocked_request_sends_three_lines_per_term(): ...
def test_the_request_names_existing_entries_and_characters(): ...
def test_batches_hold_at_most_four_terms_and_halve_to_fit(monkeypatch): ...
    # 9 terms -> sizes [4, 4, 1]; with over_budget true above 2 terms -> [2, 2, 2, 2, 1]
def test_a_term_over_budget_alone_comes_back_apart(monkeypatch): ...
def test_parse_reads_is_term_text_category_note_and_renderings(): ...
    # Reply("Haneyasumi", "A mountain.", {"is_term": True, "category": "location", "renderings": {"812": "Haneyasumi", "903": ""}})
    # -> AuditReply(True, "Haneyasumi", "A mountain.", "location", {812: "Haneyasumi", 903: ""})
def test_parse_drops_renderings_for_ids_it_was_not_sent(): ...
    # sample_ids {812}; renderings {"812": "A", "999": "B", "x": "C", "813": 5} -> {812: "A"}
def test_a_dash_or_false_is_term_is_not_a_term(): ...
    # text "-" -> is_term False, english ""; is_term False with text "Foo" -> is_term False
def test_an_unknown_category_is_other_and_the_note_is_cut_to_300(): ...
def test_no_reply_is_none(): ...
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_request.py -v`
Expected: FAIL with `ImportError` on `audit_request`.

- [ ] **Step 3: Implement** in `audit.py`. `audit_batches` chunks `terms` by `AUDIT_BATCH`, then runs `split_to_fit(build, chunk)` on each; a part that comes back with no request goes to the second list. `is_term` is the reply's boolean when it is a `bool`, else `text.strip() != "-"`; a `"-"` text gives `english = ""`. Renderings: keys parsed with `int()` (failures dropped), values that are not `str` dropped, ids not in `sample_ids` dropped, values stripped.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_request.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/audit.py backend/tests/translation/test_audit_request.py
git commit -m "feat: term audit request and reply"
```

### Task 3: measure the candidate count on a dc5fl copy (controller runs it, no model call)

This is the spec's Step 1 measurement. It runs now, before the job exists, because `AUDIT_CAP` must be settled before Task 6 builds batches from it.

**Files:**
- Create: `docs/records/2026-11-14-term-audit-check.md` (counts only; no game text)
- Possibly modify: `backend/app/translation/audit.py` (`AUDIT_CAP`)
- One-off script in the session scratchpad, behind `if __name__ == "__main__":`, never in the repository

**Interfaces:**
- Consumes: `audit_candidates`, `audit_terms`, `audit_request`, `audit_batches`, `name_keys`, `parser_config`, `app.projects.open_project`.

- [ ] **Step 1: Take a copy.** Over SSH (`realpha39@rec39`), back up live `dc5fl` `project.db` with SQLite's backup API into a temporary folder (no active job), record the live file's SHA-256 before and after, copy the backup to a scratchpad folder laid out as `GT_WORKSPACE/dc5fl/project.db`, delete the temporary folder, and confirm the live hash is unchanged.

- [ ] **Step 2: Count.** With `GT_WORKSPACE` and `GT_CONFIG_DIR` pointed at scratchpad folders, open the copy and record: translated lines; candidates by kind (katakana, kanji with a suffix, other kanji at 5+, address at 5+); term lines per candidate (median, max); requests from `audit_batches` with the project's guide, entries and characters; prompt characters per request (median, max); terms over budget alone.

- [ ] **Step 3: Decide `AUDIT_CAP`.** At most 300 requests: leave `AUDIT_CAP = None`. Over 300: set `AUDIT_CAP` to the largest multiple of 10 whose first candidates (most lines first, as `find_candidates` sorts) make at most 300 requests, and add a test row in `test_audit_candidates.py` that pins the cap. Write the counts and the decision in `docs/records/2026-11-14-term-audit-check.md` (section "Candidate count").

- [ ] **Step 4: Commit**

```bash
git add docs/records/2026-11-14-term-audit-check.md   # plus audit.py and the test when the cap changed
git commit -m "docs: measure term audit candidates on a dc5fl copy"
```

### Task 4: grouping and the decision

**Files:**
- Modify: `backend/app/translation/audit.py`
- Test: `backend/tests/translation/test_audit_decision.py`

**Interfaces:**
- Consumes: `target_mentioned` (`app.glossary_matching`); Task 1's `AuditTerm`; Task 2's `AuditReply`.
- Produces: `DECISIONS = ("consistent", "majority", "no_majority", "not_found", "not_term")`; frozen dataclass `Group(spelling: str, spellings: tuple[str, ...], line_ids: tuple[int, ...])`; `group_renderings(renderings: Mapping[int, str], english: Mapping[int, str]) -> list[Group]`; `decide(is_term: bool, sizes: Sequence[int], found: int, term_lines: int) -> str`; `audit_proposal(job_id: int, term: AuditTerm, parsed: AuditReply, english: Mapping[int, str]) -> Proposal`; `collect_audit(job_id: int, terms: Sequence[AuditTerm], replies: Mapping[int, Reply], by_id: Mapping[int, Line]) -> list[Proposal]`.

`english` maps every one of the term's line ids to its flattened English.

The audit payload, exactly (Part 2b reads these names):

```python
{
    "english": str,           # groups[0].spelling, "" when there is no group
    "category": str,          # from the reply, one of CATEGORIES
    "entry_note": "",
    "kind": "fixed",
    "suggested": str,         # the model's "text" ("" when not a term)
    "decision": str,          # one of DECISIONS
    "groups": [{"spelling": str, "spellings": [str, ...], "count": int, "line_ids": [int, ...]}],
    "not_found": [int, ...],  # term line ids no group covers
    "term_lines": int,
    "sample_line_ids": [int, ...],
}
```

Status: `declined` for `not_term`, `pending` otherwise. Note: the reply's note.

Grouping algorithm (the tests do not determine it):

```text
1. For each sample line id with a non-empty rendering r: find r case-insensitively in english[id];
   if absent, drop it; if present, the exact spelling is english[id][i:i+len(r)] (the line's own case).
   Count exact spellings over the sample lines.
2. Two spellings are related when they have the same number of letter runs (re [^\W\d_]+) and
   target_mentioned(a, b) or target_mentioned(b, a). Groups are the connected components.
   (Same word count keeps "Mt. Haneyasumi" and "Haneyasumi", or "Mountain", apart.)
3. A group's head (its `spelling`) is the spelling that the most of the term's lines pass with
   target_mentioned(english[id], s); ties: the higher sample count, then the shorter, then alphabetical.
   (In practice the most frequent exact spelling; when an inflected spelling outnumbers the base, the
   base is chosen so its lines are not sent back.)
4. A group's line_ids are the term's lines with target_mentioned(english[id], head), in id order.
   A line may be in two groups.
5. Groups are sorted by len(line_ids) descending, then spelling.
```

`decide`: `not_term` when not `is_term`; `not_found` when `sizes` is empty; shape `consistent` when `sizes[0] == found and found >= 2`, else `majority` when `3 * sizes[0] >= 2 * found and sizes[0] >= 2 * (sizes[1] if len(sizes) > 1 else 0)`, else `no_majority`; a `consistent` or `majority` shape with `3 * (term_lines - found) > term_lines` becomes `not_found`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("is_term,sizes,found,term_lines,expected", [
    (False, [3], 3, 3, "not_term"),
    (True, [], 0, 3, "not_found"),
    (True, [3], 3, 3, "consistent"),
    (True, [1], 1, 2, "not_found"),
    (True, [3], 3, 4, "consistent"),
    (True, [3], 3, 5, "not_found"),
    (True, [3, 1], 4, 4, "majority"),
    (True, [4, 2], 6, 6, "majority"),
    (True, [3, 2], 5, 5, "no_majority"),
    (True, [2, 2], 4, 4, "no_majority"),
    (True, [6, 4], 9, 9, "no_majority"),
    (True, [3, 1], 4, 6, "majority"),
    (True, [3, 1], 4, 7, "not_found"),
    (True, [2, 2], 4, 7, "no_majority"),
])
def test_decide(is_term, sizes, found, term_lines, expected):
    assert decide(is_term, sizes, found, term_lines) == expected


def test_three_lines_against_one_is_a_majority_for_the_three():
    english = {1: "Go to Haneyasumi.", 2: "Haneyasumi is far.", 3: "At Haneyasumi.", 4: "Hayasume again."}
    groups = group_renderings({1: "Haneyasumi", 2: "Haneyasumi", 3: "Haneyasumi", 4: "Hayasume"}, english)
    assert [(g.spelling, g.line_ids) for g in groups] == [("Haneyasumi", (1, 2, 3)), ("Hayasume", (4,))]

def test_case_differences_are_one_group_spelled_as_most_lines_spell_it():
    # renderings "haneyasumi" (line text "haneyasumi"), "Haneyasumi" x2 -> one group "Haneyasumi", 3 lines

def test_a_plural_joins_its_singular_and_the_singular_is_the_head():
    # "magic tool" x1, "magic tools" x2 -> one group, spelling "magic tool", 3 lines

def test_a_longer_phrase_is_its_own_group_but_its_lines_pass_the_shorter_one():
    # "Mt. Haneyasumi" x2, "Haneyasumi" x1 -> groups [("Haneyasumi", 3 lines), ("Mt. Haneyasumi", 2 lines)]

def test_a_rendering_not_in_the_english_is_dropped():
    # rendering "Hayasume" for a line whose English is "Go to Haneyasumi." -> that line lands in the Haneyasumi group

def test_a_rendering_found_only_inside_a_longer_word_does_not_cover_its_line():
    # english {1: "Haneyasumi.", 2: "Haneyasumi.", 3: "Haneyasumiyama."}; renderings 3: "Haneyasumi"
    # -> Haneyasumi group line_ids (1, 2); line 3 is not found

def test_lines_outside_the_sample_are_checked_too():
    # 14 term lines, renderings for 12; the two others say "Haneyasumi" -> group has 14 lines

def test_a_proposal_stores_its_evidence():
    p = audit_proposal(7, term, AuditReply(True, "Haneyasumi", "A mountain.", "location", renderings), english)
    assert (p.kind, p.key, p.status, p.job_id, p.note) == ("audit", "羽休山", "pending", 7, "A mountain.")
    assert p.payload == {"english": "Haneyasumi", "category": "location", "entry_note": "", "kind": "fixed",
                         "suggested": "Haneyasumi", "decision": "majority",
                         "groups": [{"spelling": "Haneyasumi", "spellings": ["Haneyasumi"], "count": 3, "line_ids": [1, 2, 3]},
                                    {"spelling": "Hayasume", "spellings": ["Hayasume"], "count": 1, "line_ids": [4]}],
                         "not_found": [], "term_lines": 4, "sample_line_ids": [1, 2, 3, 4]}

def test_not_a_term_is_declined_with_its_groups_kept(): ...
def test_the_model_english_is_only_a_suggestion():
    # suggested "Haneyasumi Mountain", lines say "Haneyasumi" -> english "Haneyasumi"
def test_collect_skips_a_term_with_no_usable_reply(): ...
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_decision.py -v`
Expected: FAIL with `ImportError` on `decide`.

- [ ] **Step 3: Implement** the five functions in `audit.py` as specified above; `collect_audit` numbers terms `1..n` as the request does and builds `english` from `by_id` for each term's `line_ids`.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_decision.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/audit.py backend/tests/translation/test_audit_decision.py
git commit -m "feat: group term renderings and decide the audit outcome"
```

### Task 5: the `audit` proposal kind

**Files:**
- Modify: `backend/app/proposals.py` (`AUDIT_KIND`, `_accept_audit`, `accept`, `rollback`, `reject_remaining`)
- Modify: `backend/app/api/setup.py` (`ProposalEditIn.forms`, recheck on accept and rollback, `_LiveReader`)
- Modify: `backend/app/translation/prepare.py` (`_skipped_terms`, the include-declined delete in `_plan`)
- Test: `backend/tests/test_proposals_audit.py`, additions to `backend/tests/api/test_setup_api.py` and `backend/tests/translation/test_prepare_judge.py`

**Interfaces:**
- Consumes: Task 4's payload shape; `FORM_CAP`, `KIND_FLEXIBLE` (`glossary_forms.py`); `_accept_glossary`, `_rollback_glossary`.
- Produces: `AUDIT_KIND = "audit"`; `accept(db, proposal, edits: Mapping[str, object] | None = None)` accepts `kind == "audit"`, whose edits may carry `"forms": list[str]`; accepted audit payloads gain `"forms": [...]`; `ProposalEditIn.forms: list[str] | None = None`; `rollback` drops both `"settled"` and `"accepted_by"` from the payload.

`_accept_audit(db, proposal, edits) -> dict[str, Any]`: write the entry through `_accept_glossary` with `edits` minus `"forms"`; then, when the entry was created (not `settled`) and the kind is flexible, add one `GlossaryForm(status="listed", origin="audit")` per form. Forms: the owner's `"forms"` when given, else every other group's `spelling` in group order, truncated to `FORM_CAP - 1`; empty strings refused, duplicates and the main English dropped case-insensitively. Refusals (`ProposalInvalid`, 422): `"forms must not be empty"`, `f"at most {FORM_CAP} forms"` (owner's forms plus the main English over `FORM_CAP`), `"a fixed entry has no other forms"` (owner's non-empty forms with kind fixed).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_proposals_audit.py  (seed an audit proposal with the Task 4 payload: groups Haneyasumi 3, Hayasume 1, Hayasumi 1)
def test_accepting_an_audit_proposal_writes_a_fixed_entry(): ...
    # entry (羽休山, "Haneyasumi", "location", kind "fixed"), no forms; proposal accepted
def test_picking_another_rendering_writes_that_one(): ...
    # edits {"english": "Hayasume", "kind": "fixed"} -> target "Hayasume"
def test_keep_several_writes_a_flexible_entry_with_listed_forms(): ...
    # edits {"english": "Haneyasumi", "kind": "flexible", "forms": ["Hayasume"]}
    # -> kind flexible, forms [("Hayasume", "listed", "audit")], payload["forms"] == ["Hayasume"]
def test_flexible_without_forms_lists_every_other_group_up_to_the_cap(): ...
    # 5 groups -> 3 listed forms, the three next groups in order
def test_more_forms_than_the_cap_is_refused():
    with pytest.raises(ProposalInvalid, match="at most 4 forms"): ...
def test_forms_on_a_fixed_entry_are_refused():
    with pytest.raises(ProposalInvalid, match="a fixed entry has no other forms"): ...
def test_an_empty_form_is_refused(): ...
def test_a_form_equal_to_the_main_english_is_dropped(): ...
def test_rolling_back_a_fixed_audit_entry_deletes_it(): ...
def test_a_flexible_audit_entry_cannot_be_rolled_back():
    with pytest.raises(ProposalConflict, match="changed since it was accepted"): ...
def test_rollback_drops_accepted_by(): ...
def test_accept_all_leaves_audit_proposals_alone(): ...
def test_reject_remaining_leaves_audit_proposals_alone(): ...
def test_an_audit_proposal_can_be_rejected_and_restored(): ...
```

```python
# tests/api/test_setup_api.py
def test_accepting_an_audit_proposal_sends_back_lines_without_its_form(client, project_slug, db_for): ...
    # accepted lines "Go to Haneyasumi." and "Go to Hayasume."; POST accept -> the Hayasume line is "drafted",
    # the Haneyasumi line stays "accepted"
def test_a_reviewed_or_approved_line_is_never_sent_back(client, project_slug, db_for): ...
    # same, the Hayasume line "approved" -> stays "approved" with a glossary QC issue
def test_accept_with_forms_over_the_api_writes_a_flexible_entry(client, project_slug, db_for): ...
def test_rolling_back_an_audit_proposal_rechecks(client, project_slug, db_for): ...
def test_an_accepted_audit_proposal_reads_its_live_entry(client, project_slug, db_for): ...
    # _LiveReader: payload["live"]["state"] == "same" (read through GET /audit in Task 8; here through _proposals_out)
```

```python
# tests/translation/test_prepare_judge.py and tests/translation/test_prepare_job.py
def test_the_scan_never_proposes_an_audit_key(project_ctx): ...
    # audit proposals with statuses pending, accepted, rejected, declined for four terms -> no glossary proposal for any
def test_asking_declined_terms_again_keeps_declined_audit_proposals(project_ctx): ...
    # include_declined Scan: the declined audit row still exists afterwards
def test_the_rescan_judge_does_not_judge_audit_proposals(project_ctx): ...
    # a pending audit proposal; Rescan with a judge -> no judge request names it, it stays pending
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposals_audit.py tests/api/test_setup_api.py tests/translation/test_prepare_judge.py tests/translation/test_prepare_job.py -v`
Expected: the new tests FAIL (`unknown proposal kind: audit`, Reject remaining rejects the audit row, the Scan proposes an audit key, the declined audit row is deleted); the Rescan-judge test may already PASS (the phase filters `kind == "glossary"`) and stays as a guard.

- [ ] **Step 3: Implement.** `accept` and `rollback` dispatch `AUDIT_KIND` (`rollback` reuses `_rollback_glossary`). `reject_remaining` filters `Proposal.kind != AUDIT_KIND`. `accept_proposal` and `rollback_proposal` recheck when `proposal.kind in ("glossary", AUDIT_KIND)`. `_LiveReader` treats `audit` as `glossary`. `_skipped_terms` adds every audit key; `_plan`'s include-declined delete becomes `delete(Proposal).where(Proposal.status == "declined", Proposal.kind != "audit")`.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_proposals_audit.py tests/test_proposals.py tests/test_proposals_rollback.py tests/api/test_setup_api.py tests/translation/test_prepare_judge.py tests/translation/test_prepare_job.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/proposals.py backend/app/api/setup.py backend/app/translation/prepare.py backend/tests/test_proposals_audit.py backend/tests/api/test_setup_api.py backend/tests/translation/test_prepare_judge.py backend/tests/translation/test_prepare_job.py
git commit -m "feat: audit proposal kind with flexible accept"
```

### Task 6: the audit job, Judge Off

**Files:**
- Create: `backend/app/translation/audit_job.py`
- Modify: `backend/app/translation/prepare.py` (`_Batch.items` type, `_request_for`, `_collect`, `_describe`, `_store_batch`, new `_without_replaced_audit`)
- Test: `backend/tests/translation/test_audit_job.py`

**Interfaces:**
- Consumes: Tasks 1, 2, 4, 5; from `prepare.py`: `_Env`, `_Batch`, `_Harvest`, `_harvest_of`, `_run_batches`, `_claim`, `_finish`, `_is_stopped`, `PREPARE_STAGE`, `_fallback_for`; `_fails_job_on_error`, `_locked_job` (`pipeline.py`); `recheck_terms`; `accept`, `ProposalConflict`, `ProposalInvalid`; `without_context_placeholder`, `BASE_STYLE_GUIDE`.
- Produces: `run_audit(ctx: ProjectContext, job_id: int, runner: Runner, fallback: Runner | None = None, base_style: str = BASE_STYLE_GUIDE, judge: Runner | None = None) -> None`; `AUDIT_SUMMARY_KEYS = ("checked", "accepted", "judged", "declined", "waiting", "sent_back")`, written as `job.summary["audit"]`; `audit_skip_keys(db: Session) -> set[str]`.

Flow of `run_audit` (inside `_fails_job_on_error`; `_claim` first):
1. `_plan_audit`: read the project, all non-orphaned lines, characters, entries; `skip = audit_skip_keys(db)` (glossary keys pending, flagged, accepted or rejected; audit keys accepted or rejected); `audit_candidates` then `audit_terms`; `audit_batches` with `audit_request(..., guide)` where `guide` is the project's style guide, else `without_context_placeholder(base_style)`; a term over budget alone gets a `warning` event `Term audit skipped "<term>": its prompt is over the length limit even alone`. Job: `started_at`, `chunks_total = len(batches)`, `chunks_done = 0`, `summary` gains `candidates` and `asked`; `info` event `Term audit started`. The env's fallback is set as `run_prepare` sets it.
2. `_run_batches(env, [_Batch("audit", batch) ...])`. In `prepare.py`: `_request_for` returns `(audit_request(env.project, env.characters, env.entries, items, env.guide, blocked=blocked), {})`; `_collect` returns `_harvest_of(collect_audit(env.job_id, items, res.replies, env.by_id))`; `_describe` says `f"{n} audit term{'' if n == 1 else 's'}"`; `_store_batch` passes the harvest through `_without_replaced_audit(db, harvest)` beside `_without_stale_guide`: for each audit proposal, an existing audit row with the same key that is pending, flagged or declined is deleted (and flushed) first; when the existing row is accepted or rejected (the owner decided during the run) the new one is dropped from the harvest and its counts.
3. Stopped or halted: `_finish` and return, with no decision phase (stored proposals stay pending).
4. Decision phase `_settle_audit(env, judge)` over this job's pending audit proposals: `consistent` ones, and `majority` ones when `judge is None`, are accepted (`accept(db, prop)` in `db.begin_nested()`), their payload gains `"accepted_by": "audit"`, their note gains `(Accepted automatically: {n} of {term_lines} lines say "{english}".)`, and an `info` event says `Accepted "{key}" as "{english}": {n} of {term_lines} lines.`; a `ProposalConflict` or `ProposalInvalid` leaves the proposal pending with a `warning` event `Could not accept "{key}": {exc}`. (Task 7 adds the Judge branch.)
5. `recheck_terms(db, accepted_keys, "term audit")` once, over the keys of this job's accepted audit proposals; its `sent_back` goes in the summary.
6. Summary: `checked` = audit proposals this job stored; `accepted` = this job's accepted with `accepted_by == "audit"`; `judged` = this job's accepted with `"judged"` in the payload; `declined`; `waiting` = this job's pending or flagged; `sent_back`. Write `job.summary["audit"]` and an `info` event with the end log line from Global Constraints and the dict as data. Then `_finish`.

- [ ] **Step 1: Write the failing tests**

Test runner: `PrepareRunner` answering audit requests by reading them: for each `N. term` section, each `#id: source | english` line gets as rendering the first of the term's spellings found in `english`, else `""`. Helper `audit_runner(spellings: dict[str, list[str]], is_term: dict[str, bool] = {}) -> PrepareRunner`. Job helper `run_audit_job(ctx, rows, runner, *, judge=None, fallback=None, setup=None) -> Job` mirrors `run_prepare_job` (sets `SAMPLE_CONFIG`, adds rows once, creates a queued job with options `{"audit": True}`, calls `run_audit`, returns the reloaded job).

```python
HANE = [("a.ks", "羽休山へ行く", "Go to Haneyasumi.")] * 3 + [("a.ks", "羽休山へ行く", "Go to Hayasume.")]

def test_a_clear_majority_without_a_judge_becomes_an_entry_and_the_minority_line_goes_back(project_ctx):
    job = run_audit_job(project_ctx, HANE, audit_runner({"羽休山": ["Haneyasumi", "Hayasume"]}))
    p = proposals(project_ctx, kind="audit")["羽休山"]
    assert p.status == "accepted" and p.payload["accepted_by"] == "audit"
    # entry (羽休山, "Haneyasumi", "fixed"); the Hayasume line is "drafted", the others "accepted"
    assert job.summary["audit"] == {"checked": 1, "accepted": 1, "judged": 0, "declined": 0, "waiting": 0, "sent_back": 1}
    assert last_info(project_ctx, job.id) == ("Term audit: 1 terms checked, 1 accepted automatically, 0 settled by "
                                             "the Judge, 0 declined, 0 left for you, 1 lines sent back")

def test_a_consistent_term_is_accepted_and_sends_nothing_back(project_ctx): ...
def test_not_a_term_is_declined_with_the_model_note(project_ctx): ...
def test_no_majority_waits_for_the_owner(project_ctx): ...
    # 2 Haneyasumi, 2 Hayasume -> pending, decision "no_majority", no entry, no line moved
def test_too_many_not_found_lines_wait_for_the_owner(project_ctx): ...
    # 3 Haneyasumi, 2 lines that leave it out -> pending, decision "not_found"
def test_one_not_found_line_in_four_is_accepted_and_sent_back(project_ctx): ...
def test_each_call_is_logged_as_a_reply(project_ctx): ...
    # one JobEvent kind "reply" stage "prepare" per request; chunks_done == chunks_total
def test_a_term_with_a_pending_flagged_accepted_or_rejected_glossary_proposal_is_skipped(project_ctx): ...
def test_a_term_with_a_declined_glossary_proposal_is_asked(project_ctx): ...
def test_a_second_run_keeps_accepted_and_rejected_and_replaces_the_rest(project_ctx): ...
    # first run: one accepted, one pending, one declined; owner rejects a fourth; second run asks only the
    # pending and declined terms; each key has one audit row; the replaced rows carry the second job's id
def test_an_owner_decision_during_the_run_is_not_replaced(project_ctx): ...
    # the runner's answer function rejects the pending row of the term it is asked about before answering
    # -> the row stays rejected, no new row
def test_an_entry_added_meanwhile_with_the_same_english_settles_and_a_different_one_waits(project_ctx): ...
def test_a_stop_during_a_batch_stores_nothing_of_it_and_skips_the_decision(project_ctx): ...
def test_three_failed_batches_fail_the_job_without_a_decision(project_ctx): ...
def test_a_failed_batch_goes_to_the_fallback_runner(project_ctx): ...
def test_a_term_over_budget_alone_is_logged_and_skipped(project_ctx, monkeypatch): ...
def test_the_audit_never_writes_qc_ignored_or_a_translation(project_ctx): ...
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_job.py -v`
Expected: FAIL with `ModuleNotFoundError: app.translation.audit_job`.

- [ ] **Step 3: Implement** `audit_job.py` and the `prepare.py` branches as in the flow above. `audit_job.py` imports from `prepare.py`; `prepare.py` imports only the pure `audit.py`, so there is no import cycle.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_job.py tests/translation/test_prepare_job.py tests/translation/test_prepare_fallback.py tests/translation/test_prepare_kinds.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/audit_job.py backend/app/translation/prepare.py backend/tests/translation/test_audit_job.py
git commit -m "feat: term audit job"
```

### Task 7: the Judge on audit proposals

**Files:**
- Create: `backend/app/translation/audit_judge.py`
- Modify: `backend/app/translation/prepare.py` (`_judge_batch` keywords, `_scan_judge_parts`)
- Modify: `backend/app/translation/audit_job.py` (`_settle_audit` Judge branch, `_audit_judge_parts`, `_settle_audit_batch`)
- Test: `backend/tests/translation/test_audit_judge.py`

**Interfaces:**
- Consumes: `settle`, `Settled`, `split_to_fit`, `JUDGE_BATCH` (`prepare_judge.py`); `_judge_batch`, `_add_judge_tally`, `_scan_verdict_line`, `_scan_flag_line`, `JUDGE_KEYS` (`prepare.py`); `accept`, `flag`.
- Produces:
  - `JUDGE_AUDIT_SYSTEM: str`, `AUDIT_JUDGE_LINES = 3`, `judge_audit_request(project: Project, characters: Sequence[Character], guide: str, proposals: Sequence[Proposal], texts: Mapping[int, tuple[str, str]]) -> ChunkRequest` (`texts`: line id to (plain Japanese, flattened English)).
  - `prepare._judge_batch(env, judge, ids, *, parts_for=_scan_judge_parts, settle_with=_settle_batch) -> bool`, where `parts_for(env, db, props) -> list[tuple[list[int], ChunkRequest | None]]` and `settle_with(db, env, runner, ids, res) -> Counter[str]`. `_scan_judge_parts` holds today's request building; Scan behaviour is unchanged.

`JUDGE_AUDIT_SYSTEM`, exactly:

```text
You judge term audit proposals for a visual novel translation.
Each term below is rendered more than one way in the English. Its lines are grouped by rendering, with how many of the term's lines use each and a few of them. The proposal makes the most common rendering the glossary entry; lines that use another one will be repaired to it.
- "accept": the proposed rendering is right for the term.
- "edit": another group's rendering is the right one (give it as "english", spelled as in that group), or the groups are different senses that each fit their lines (give "kind": "flexible": every group's rendering becomes a listed form). Never invent a rendering no group uses.
- "flag": you cannot settle it: the owner decides.
Reply with only one JSON object from each term number to:
- "text": one short reason for your verdict.
- "verdict": "accept", "edit" or "flag".
- "english", "kind": only with "edit", only the fields you change.
Write no other text.
Example reply: {"1": {"text": "One line misspells the mountain.", "verdict": "accept"}, "2": {"text": "Two senses: the subject and the festival.", "verdict": "edit", "kind": "flexible"}, "3": {"text": "Unclear which spelling the game means.", "verdict": "flag"}}
```

Per proposal the user part has:

```text
1. 羽休山 (in 4 lines; 0 leave it out or render it another way)
   Proposed: Haneyasumi [location]
   Reason: A mountain; one line spells it Hayasume.
   "Haneyasumi" in 3 lines:
   - #812 羽休山へ行く | Go to Haneyasumi.
   "Hayasume" in 1 line:
   - #903 羽休山へ行く | Go to Hayasume.
```

(up to `AUDIT_JUDGE_LINES` lines per group, in full; language lines, guide and known characters as `judge_scan_request` writes them).

`_settle_audit_batch` works as `_settle_batch` with two differences: `settle`'s `translations` are every spelling of every group (so an edit to a group's spelling is backed and an invented one is gated as `UNBACKED_EDIT`), and it does not call `recheck_terms` (the job rechecks once at the end). An accepted verdict stores `payload["judged"]` as the Scan does; an `edit` to `kind: "flexible"` goes through Task 5's `_accept_audit`, which lists every other group as a form.

In `_settle_audit`, with a judge: `summary["judge"]` starts at zero for each `JUDGE_KEYS` key; the job's pending `majority` proposals go to `_judge_batch(..., parts_for=_audit_judge_parts, settle_with=_settle_audit_batch)` in chunks of `JUDGE_BATCH`, under `procs.owned_by((slug, job_id))`, with the judge's own fallback chosen as `run_prepare` chooses it. `consistent` proposals never go to the judge. A failed judge call leaves its proposals pending (waiting for the owner).

- [ ] **Step 1: Write the failing tests**

```python
def test_the_judge_accepts_the_majority(project_ctx): ...
    # HANE rows, judge "accept" -> accepted, payload["judged"]["verdict"] == "accept", entry "Haneyasumi",
    # summary audit judged 1, accepted 0; judge.requests[0].system == JUDGE_AUDIT_SYSTEM
def test_the_judge_may_pick_the_minority_spelling(project_ctx): ...
    # edit english "Hayasume" -> entry "Hayasume"; the three Haneyasumi lines go back
def test_an_invented_spelling_is_flagged_by_the_gate(project_ctx): ...
    # edit english "Hanayasumi" -> flagged, payload["judged"]["gate"] == UNBACKED_EDIT
def test_flexible_lists_every_group_and_sends_back_nothing_but_not_found_lines(project_ctx): ...
    # edit kind "flexible" -> entry flexible, listed form "Hayasume" origin "audit"; no line moved
def test_a_flag_waits_for_the_owner(project_ctx): ...
def test_a_failed_judge_call_leaves_the_proposal_pending(project_ctx): ...
def test_consistent_terms_never_reach_the_judge(project_ctx): ...
def test_the_judge_request_shows_each_group_with_its_count_and_lines(): ...
    # judge_audit_request output contains '"Haneyasumi" in 3 lines:' and '   - #903 羽休山へ行く | Go to Hayasume.'
    # and at most 3 lines per group
def test_the_scan_judge_request_is_unchanged(project_ctx): ...
    # existing test_prepare_judge.py stays green; one assertion that a Scan judge request still uses JUDGE_SCAN_SYSTEM
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_judge.py -v`
Expected: FAIL with `ModuleNotFoundError: app.translation.audit_judge`.

- [ ] **Step 3: Implement** the refactor of `_judge_batch` first (run `tests/translation/test_prepare_judge.py`: all PASS), then `audit_judge.py` and the audit branch.

- [ ] **Step 4: Run the tests to see them pass**

Run: `cd backend && .venv/bin/python -m pytest tests/translation/test_audit_judge.py tests/translation/test_audit_job.py tests/translation/test_prepare_judge.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/translation/audit_judge.py backend/app/translation/audit_job.py backend/app/translation/prepare.py backend/tests/translation/test_audit_judge.py
git commit -m "feat: judge term audit majorities"
```

### Task 8: routes to start and list the audit

**Files:**
- Modify: `backend/app/api/setup.py` (`_prepare_runners`, `_job_out`, `start_audit`, `get_audit`)
- Modify: `backend/app/queries.py` (`AUDIT_RUN`, `latest_audit_job`)
- Test: `backend/tests/api/test_audit_api.py`

**Interfaces:**
- Consumes: `run_audit` (Task 6); `_proposals_out` and `_LiveReader` (Task 5's audit branch).
- Produces (Part 2b's contract):
  - `POST /api/projects/{slug}/audit`, no body, `201 {"id": int}`. Refusals as `POST /prepare`: `409 BUSY`, `409 "a run is already active"`, `409 "no prepare runner"`, `409 "no fallback runner"`, `409 "no judge runner"`, `409` with the agy path error. The job: `stage="audit"`, `options={"audit": True, "fallback": bool}`, `summary={"runners": {...}}` as the Scan records it, `runner={"name", "model"}`. Thread target `run_audit(ctx, job_id, runner, fallback, base_style, judge)`.
  - `GET /api/projects/{slug}/audit` → `{"job": AuditJob | null, "counts": {"waiting": int, "accepted": int, "declined": int, "rejected": int}, "items": [AuditProposalOut]}`. `AuditJob` has the same fields as `GET /proposals`' `job` (`id, status, chunks_done, chunks_total, started_at, finished_at, summary, runner, errors, error`) for the latest job with `options.audit`; its `summary` holds `candidates`, `asked`, `proposed`, `declined`, `runners`, after the run `audit` (`AUDIT_SUMMARY_KEYS`) and, with a judge, `judge`. `AuditProposalOut` is `_proposals_out`'s shape (`id, kind: "audit", key, status, note, payload, samples`) with Task 4's payload, plus `accepted_by` and `judged` when set and `live` when accepted. `status` is one of `pending, flagged, accepted, rejected, declined`. Items: waiting (pending, flagged) first, then by `payload.term_lines` descending, then id.
  - Acting on an audit proposal uses the existing routes: `POST /proposals/{id}/accept` (body `{"english"?, "kind"?, "forms"?}`), `/reject`, `/restore`, `/rollback`.
  - `GET /proposals` and `latest_prepare_job` are unchanged: an audit job has no `options.prepare`.

`start_prepare`'s runner lookup moves into `_prepare_runners(request, project) -> tuple[Runner, Runner | None, Runner | None]` (raising the same `HTTPException`s); the `job_out` dict moves into `_job_out(job: Job) -> dict`. No assistant tool is added.

- [ ] **Step 1: Write the failing tests**

```python
def test_audit_starts_a_job_and_a_second_start_is_refused(client, project_slug, monkeypatch): ...
    # 201 {"id"}; second -> 409 "a run is already active"
def test_the_audit_job_records_its_options_and_runners(client, project_slug, db_for, monkeypatch): ...
    # stage "audit", options {"audit": True, "fallback": False}, summary["runners"]["prepare"]["name"] == "fake"
def test_audit_without_a_runner_is_409(client, project_slug): ...                         # "no prepare runner"
def test_audit_with_a_missing_fallback_or_judge_is_409(client, project_slug, db_for, monkeypatch): ...
def test_audit_passes_the_fallback_judge_and_base_style_to_the_run(client, project_slug, db_for, monkeypatch): ...
def test_a_scan_blocks_the_audit_and_the_audit_blocks_a_scan(client, project_slug, db_for, monkeypatch): ...
def test_get_audit_with_no_run_has_no_job_and_no_items(client, project_slug): ...
    # {"job": None, "counts": {"waiting": 0, "accepted": 0, "declined": 0, "rejected": 0}, "items": []}
def test_get_audit_lists_every_status_waiting_first_then_most_lines(client, project_slug, db_for): ...
    # seeded: accepted (term_lines 9), pending (2), flagged (5), declined (7), rejected (3)
    # -> statuses ["flagged", "pending", "accepted", "declined", "rejected"]; counts waiting 2, accepted 1, declined 1, rejected 1
def test_get_audit_reports_the_latest_audit_job_not_the_scan(client, project_slug, db_for): ...
def test_get_proposals_still_reports_the_scan_job(client, project_slug, db_for): ...
def test_an_accepted_audit_item_carries_its_live_entry(client, project_slug, db_for): ...
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_audit_api.py -v`
Expected: FAIL with 404 on `/audit`.

- [ ] **Step 3: Implement** the routes and helpers.

- [ ] **Step 4: Run the tests to see them pass, then the backend suite**

Run: `cd backend && .venv/bin/python -m pytest tests/api/test_audit_api.py tests/api/test_setup_api.py tests/assistant/test_rights.py -v`, then `cd backend && .venv/bin/python -m pytest -n auto -q`
Expected: all PASS; the full suite shows only the known failures in AGENTS.md (the four `...differently_spelled_record` cases; the five Siglus extract-job tests on a machine without `siglus-ssu`).

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/setup.py backend/app/queries.py backend/tests/api/test_audit_api.py
git commit -m "feat: routes to start and list the term audit"
```

### Task 9: measured check on a dc5fl copy (controller runs it)

The spec's "Check before merge". The runner needs the Windows desktop session, so the run is a hidden one-off scheduled task on the owner's box (the method the earlier runner checks used: far-future trigger, started by hand, results saved per call). Assessors follow AGENTS.md's agent rule (fresh, isolated contexts, precise briefs).

**Files:**
- Modify: `docs/records/2026-11-14-term-audit-check.md` (section "Measured check")
- Modify: `AGENTS.md` (status line), `docs/superpowers/plans/2026-10-23-master-plan.md` (part status), `docs/known-limits.md` (term audit section)
- Scripts and assessor packets in the session scratchpad only, scripts behind `if __name__ == "__main__":`

**Inputs:** the branch at Task 8's commit; a fresh SQLite backup of live `dc5fl` `project.db`; dc5fl's configured Reference, Fallback and Judge runners (keys from the keyring on the box, never printed, logged or copied).

- [ ] **Step 1: Copy and stage.** Record the live `dc5fl` `project.db` SHA-256; back it up with SQLite's backup API (no active job) into a scratch workspace on the box outside `GT_WORKSPACE`; check the branch out into its own folder (not `D:\Code\oss\game-translator`) with its own venv.

- [ ] **Step 2: Run.** The scheduled task runs a script that opens the copy, creates a queued audit `Job` as `POST /audit` would, resolves the runners with `prepare_runner_for` and `runner_for(settings, project, "fallback" | "judge")`, and calls `run_audit`. It saves: the job summary, every event, wall time, calls, tokens in and out (from the reply events), and each line's status before and after.

- [ ] **Step 3: Pull and build packets.** Copy the result and the database copy to the scratchpad; delete the box's scratch folder; confirm the live hash is unchanged. Packet A: every proposal with two or more groups: term, each group's spelling, count and line ids, and each listed line with its whole scene (the script file) in Japanese and English (for a file over 400 lines, the 60 lines either side). Packet B: every line the run sent back (accepted before, drafted after), with the entry's English and the same scene context.

- [ ] **Step 4: Assess.** Two fresh assessors, each alone, label Packet A per proposal "real inconsistency" (the groups render the same thing and should be one form) or "not" (different senses, a mis-located rendering, not a term), and Packet B per line "correct as it stands" or "should use the entry's form", each with a one-line reason. They do not see each other's labels or the run's decisions.

- [ ] **Step 5: Apply the pass rule.** Pass only if all three hold: (1) at least 80% of the proposals with two or more groups are "real inconsistency" by both assessors; (2) at most 30 proposals are left for the owner (pending or flagged); (3) no line in Packet B is "correct as it stands" by both assessors. A failure is reported to the owner with the failing items; do not change the spec's thresholds to pass.

- [ ] **Step 6: Write the results and update the docs.** In `docs/records/2026-11-14-term-audit-check.md`: candidates, calls, time, tokens, the summary counts, per proposal (id, term, spellings and counts, both labels), per sent-back line (id, both labels), the verdict. Line ids, terms and spellings only, no line text, no key or token. Add the part's status to `AGENTS.md` and the master plan; add to `docs/known-limits.md`: the suffix list misses names and catches common words (`is_term` filters the second), a term with two senses waits for the owner, a mis-located rendering is dropped, audit replies are booked under the Scan's usage row.

- [ ] **Step 7: Commit**

Another session may hold uncommitted edits in `AGENTS.md` on `main`: commit only this part's lines (build the blob from `HEAD`'s file with `git hash-object -w` and `git update-index --cacheinfo`, and apply the same edit to the working copy).

```bash
git add docs/records/2026-11-14-term-audit-check.md AGENTS.md docs/superpowers/plans/2026-10-23-master-plan.md docs/known-limits.md
git commit -m "docs: measure the term audit on a dc5fl copy"
```
