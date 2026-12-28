# Route review, part A: backend

**Goal:** a project switch that has one Codex session read each route in story order as the last check, in place of Review, Re-review and Escalate. Off by default.

**In short**

- Part A, backend: tasks 1 to 8. Part B, screens: tasks 9 to 11. It ships when both are done.
- Nothing is visible until Part B. With the switch off, every run makes the same calls as today, and a test proves it.
- Task 8 is the one real run, on a copy of `dc5t4lm` on this Mac: about 11 Luna and 10 to 15 Sol credits.
- All work stays on the local branch `feat/route-review`. No merge, push or deploy without your word.
- The live projects and server are not touched before the Windows field check.

**Calls I made that go beyond the approved design. Please check these**

1. **English is checked later.** Which lines a route holds is decided from script name, Japanese and speaker only, so it stays the same after a Resume. A line whose English is explicit counts as unread when its message is built, and gets its Review in the Re-review step instead of before Fluency.
2. **Codex's own instructions are always replaced in these sessions**, even with "Custom agent" off in Settings. I only tested it that way.
3. **A script over 1,800 lines is cut between two messages.** `anemoi` has one of 2,200.
4. **The closing message holds at most 90 lines.** More lines means a second one.
5. **The h-scene file pattern gets wider** (`nana_a_h01`), so the Context line's samples skip those scripts too, also with the switch off.
6. **The switch without any route** changes nothing and needs no Codex runner.

**Built by** one Opus subagent per task, each checked by a second one (owner, 2026-12-28).

---

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development or superpowers:executing-plans, task by task.

**Architecture:** the new stage lives in its own files and reuses the pipeline's quota gate, pause, streaks and save functions, as `batch_stage.py` does. A `RouteSession` looks like a runner to the pipeline, but keeps one Codex conversation open with `exec resume`.

**Tech stack:** Python 3.12, FastAPI, SQLAlchemy, SQLite; React, Vite, Tailwind. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-28-route-review-design.md`

## Global constraints

- Tests first. Each rule gets a passing and a failing case. Commits `<type>: <description>`, one or more per task, nothing pushed.
- Never change a line a person reviewed or approved. Never lose a saved answer.
- An unread line is a log event of kind `info` with the count and the reason, never a `job.log` entry: that would end the run as "done with errors" although Re-review reads the line.
- Log events use stage `route_review`. Saved answers use `AiResponse.stage` `review`, or `escalate` for closing answers.
- Numbers: 90 rows a message, 1,800 rows a session, 100,000 tokens a start, 90 lines and 3 per 1,000 tokens to be worth a session, 15 lines around an explicit one, 25 minutes idle, similarity 0.5.
- UI: no gradients, shadows, emoji or all-caps; labels, data and actions only; Light and Dark.
- No test calls a real model. Only task 8 does.

## Review focus

- The owner edits a line while its message is out: their text stays (task 6).
- A re-import removed a script that a route still names: it is skipped, and the run goes on (task 5).
- The server is killed between two messages: Continue reads nothing twice (task 7).
- Codex answers in a code fence, with blank text, or with ids nobody asked for (task 4).
- Every line of a route is already accepted: no session, no cost (task 6).

---

# Part A: backend

### Task 1: Routes in the project

**Files:** create `backend/app/routes.py`, `backend/tests/test_routes.py`, `backend/tests/api/test_routes_api.py`; modify `app/db/models.py`, `app/api/projects.py`.

**Produces**

- `class StoryRoute(BaseModel)`: `name: str`, `before: list[str] = []`, `scripts: list[int] = []`
- `check_routes(routes: list[StoryRoute], script_ids: set[int]) -> None`, raises `ValueError`
- `suggest_routes(scripts: list[tuple[int, str, int]]) -> list[StoryRoute]`, from (id, relative path, live lines)
- `Project.routes` (`JsonList`, `server_default="[]"`), `Project.route_review` (bool, `server_default` false), both in `ProjectPatch`
- `GET /api/projects/{slug}/routes/suggest` answers `{"routes": [...]}` and saves nothing

**Tests**

- [ ] `check_routes` refuses with these texts, and the PATCH answers 422 with them: "Give every route a name.", `Two routes are named "X".`, "A script can be in one route only.", "A script in a route is not in this project.", `"A" reads "B" first, but there is no route "B".`, `"A" and "B" wait for each other.` (cycle found with `graphlib.TopologicalSorter`)
- [ ] `prologue_01, nana_a_01, nana_a_02, nana_a_h01, ran_a_1, ran_a_10, ran_a_2` gives Prologue, Nana A, Ran A; Ran A in the order 1, 2, 10; the h-scene in none; `before == ["Prologue"]` on the last two
- [ ] A group under 20 lines is left out; names starting with numbers give one group or none, never an error
- [ ] `open_db` on a database without the two columns adds them, with `[]` and false
- [ ] An empty list clears the routes; a PATCH without `routes` leaves them

**Rule for a group:** drop the extension and the start all names share, split at `_`, `-` and spaces, keep each part's letters before its first digit, drop empty parts and `h, sub, ev, ep, after`, and join the first two. A group is "Read first" for the rest when its name starts with pro, prologue, op, com, common, 共通, プロローグ or start.

### Task 2: What is kept from Codex

**Files:** modify `app/translation/explicit.py`; test `tests/translation/test_explicit.py`, `test_context_evidence.py`.

**Produces**

- `H_FILE` also matches `_h` followed by a digit
- `SEXUAL_EN`: the list from `.superpowers/t4lm-1228/vf.py`, without `nuipeni` (a word of one game)
- `is_sexual(text: str) -> bool`: `is_explicit` or `SEXUAL_EN`
- `class GuardRow(NamedTuple)`: `id, speaker, source, translation`
- `kept_out(script: str, rows: Sequence[GuardRow]) -> frozenset[int]`

**Tests**

- [ ] `nana_a_h01.ks` keeps out every row; `nana_a_01.ks` and `ch_hall.ks` keep out none
- [ ] An explicit row 20 keeps out rows 5 to 35 and not 4 or 36; the same when only its speaker or its English trips the list
- [ ] A row with only a sexual English word keeps out itself alone; with `translation=None` it stays in

### Task 3: One Codex conversation

**Files:** create `app/translation/route_session.py`, `tests/translation/test_route_session.py`; modify `app/translation/codex_runner.py`, `app/translation/runners.py`.

**Produces**

- `CodexRunner.command(reply_path, *, fork=None, resume=None, keep=False, instructions=None)`, and `_run` with the same three
- `CodexRunner.checked(stdout, stderr, code, reply, prompt, elapsed) -> str`: the quota, exit code, empty reply and refusal handling taken out of `translate`, used by both
- `ChunkRequest.parse: Callable[[str, tuple[int, ...]], dict[int, Reply]] | None = None`
- `class RouteBases`: `open(runner: CodexRunner, start: str) -> Base` and `close()`. Always opens a base (`BaseSessions.lease` waits for a second use, so it is not reused here), one per start text, a new one after 25 minutes. Owns one temporary folder with the instructions file at an absolute path. `close()` deletes every base, every session and the folder, and also runs at server exit.
- `class RouteSession(runner, start, bases)`: `name`, `author`, `model`, `max_concurrency`, `chunk_size`, `translate(req, on_retry=None) -> RunnerResult`, `close()`
- `class SessionStale(Exception)`, not a `RunnerError`, so it never counts as a failure

**Tests** (with the fake `Popen` of `test_codex_sessions.py`)

- [ ] First message forks from the base, the second and third use `exec resume` with the fork's own session id, never `--ephemeral`
- [ ] All three name the same absolute instructions file, and it exists at each call, also with Custom agent off
- [ ] Reported usage 100, 150, 230 on top of a base of 90 gives 10 (plus the base's own 90 on the first), 50 and 80
- [ ] Two routes with the same start open one base; two different starts open two
- [ ] 26 minutes after the last call `translate` raises `SessionStale` and starts no process
- [ ] A quota hit, a refusal, a timeout and an explicit message give the same `RunnerError.reason` as `CodexRunner.translate`; every existing Codex test still passes
- [ ] `close()` deletes the base and the forks, also after an error

### Task 4: What a session says and hears

**Files:** create `app/translation/route_prompt.py` (text only, no database), `app/translation/route_start.py` (reads the database for the start), `tests/translation/test_route_prompt.py`, `tests/translation/test_route_start.py`.

**Produces**

- `JOB`, `LIST`, `ASK`, `TERMS_NOTE`: copied as plain text from `review.py` and `fin2.py`, the narrator rule written out, so a later edit of Review's prompt does not change them. Box size put in from the project.
- `class Row(NamedTuple)`: `id, speaker, speaker_en, source, english, ask: bool, out: bool`
- `start_text(style_guide, characters, glossary, story) -> str`
- `story_text(scripts: list[tuple[str, list[Row]]], max_tokens: int) -> str`
- `tokens(text) -> int`: ASCII / 4 plus every other character. A start adds 4,400 for Codex itself; that is within 3% of the three starts I measured.
- `class Message(NamedTuple)`: `script, first_row, rows, lead`, where `lead` is English of scripts in between
- `plan_sessions(scripts) -> list[list[Message]]`
- `worth_it(ask: int, other_tokens: int) -> bool`
- `parse_answer`, `parse_closing`: `(reply: str, ids: tuple[int, ...]) -> dict[int, Reply]`
- `class SameText`: `clash(line_id, text, source) -> int | None`
- `closing_text(rows: list[tuple[Row, str]]) -> str`
- in `route_start.py`: `characters_text(db, line_ids: frozenset[int], *, guard: bool) -> str` and `glossary_text(db, *, guard: bool) -> str`, in the tested layout (`shared()` in `review.py`)

**Tests**

- [ ] The three texts equal the tested ones for a box of 44 x 3, except the four additions the design lists
- [ ] A script of 200 rows gives 2 messages of 100; one of 20 gives 1; no message spans two scripts
- [ ] Rows not asked about have no id; 12 rows kept out in a row show as "(12 lines left out)"; a stretch with nothing to ask joins the next message
- [ ] 1,000 + 700 + 300 rows give two sessions, 1,700 and 300; one script of 2,200 is cut between messages
- [ ] A story over the limit drops the furthest scripts first
- [ ] `worth_it(89, 0)` false, `worth_it(90, 30_000)` true, `worth_it(90, 30_001)` false
- [ ] `{}` gives a keep with "Read with the route" for every id. Wording gives a keep with "Wording change not used: ...". A meaning change with blank text gives a flag. Unknown ids are ignored. A code fence is read. Prose raises "no usable answer".
- [ ] Characters are those with a line among `line_ids` or at least 20 in the game, by name and sex, no notes. Glossary entries carry their note, listed forms and the flexible mark. With `guard`, an entry or character that `is_sexual` finds is left out; without it, none is.
- [ ] `SameText`: the same text for two lines clashes when their Japanese differs, and not when it is alike

### Task 5: Which stage takes which line

**Files:** create `app/translation/route_select.py`, `tests/translation/test_route_select.py`; modify `app/translation/review.py`, `app/translation/rereview_check.py`, `app/translation/pipeline.py`.

**Produces**

- `route_line_ids(db, job) -> frozenset[int]`: from `job.options["routes"]` and `job.options["route_guard"]`; empty without routes
- `select_route_lines(db, job) -> list[Line]`: Review's selection plus Escalate's, inside `route_line_ids`, without held copies of repeated scenes
- `unread_route_lines(db, job) -> list[Line]`: what Review would take among them, minus lines with a `review` answer in this job. `needs_review_filter` alone is not enough: "review again" skips it.
- `settled_in_run(db, job) -> frozenset[int]`: route lines with an `escalate` answer in this job
- `first_look`: a set of ids on `_Run` and in `build_review_request` and `check_cases`, and `first_look: bool = False` on `apply_review`. For these lines there is no earlier text, a rewrite is applied, and Verify is not asked. It is per line, because one Re-review chunk can hold both kinds.

**Tests**

- [ ] Review skips route lines and takes the others, h-scene scripts included
- [ ] Route review takes: clean and unreviewed; reviewed but failing QC; flagged; sent back from Spot-check; accepted only with that option on. It leaves out one Escalate already answered.
- [ ] Re-review takes unread route lines and ordinary repaired lines, and no route line that was read, also with "review again" on
- [ ] In one chunk, the unread line's rewrite is applied and the ordinary line's becomes a flag, as today
- [ ] Escalate passes a line the closing message answered, also with "escalate again" on
- [ ] A route naming a script whose lines are gone gives no line and no error
- [ ] The set is the same before and after Draft

### Task 6: The stage

**Files:** create `app/translation/route_stage.py`, `tests/translation/test_route_stage.py`; modify `app/translation/pipeline.py` (`_record_outcome` asks for the outcome's type, not the stage name).

**Consumes:** tasks 2 to 5, and from the pipeline `_with_quota`, `_call_once`, `_proceed`, `_save_review`, `_save_escalate`, `_record_reply`, `_stage_files`, `_record_stage_summary`.

**Produces:** `run_route_stage(ctx, job_id, runner, *, sleep, fallback, fallback_gate, quota) -> Outcome`

**How it runs**

- Routes go to a pool of the runner's size. A route is handed in only when the routes it reads first are done, so one worker can never wait for another. Each worker marks its processes as the job's (`procs.owned_by`).
- A message is built from the database just before it goes out, with each line's text remembered for the save check.
- The 25-minute check happens after a Pause or quota wait has ended.
- Each answer is saved in one transaction with its progress and log event.
- A changed line that fails the same-text check gets a flag at once.

**Tests** (fake Codex answering by script)

- [ ] A route reading another first starts after it, also with one worker; two others run side by side
- [ ] A changed line is saved as `review` with its reason, a kept one with "Read with the route"
- [ ] A line the owner edits while its message is out keeps the owner's text
- [ ] The closing message holds the lines with a flag or QC issue, with each flag's note. A new text or a "keep" is saved as `escalate` with a reason. A Spot-check flag stays. 100 such lines give two messages.
- [ ] Start refused, start failing twice, a message failing twice, a refused message, a failed closing message: each ends as the design's table says, with its log line and nothing in `job.log`
- [ ] Quota: wait goes on in the same session; "Use the fallback" ends it; a wait of 26 minutes opens a new one with what was read as story
- [ ] Pause holds after the current message. Stop keeps finished messages.
- [ ] A route with 40 lines to check, and one with all lines accepted, make no call
- [ ] No session is left in Codex's folder after done, Stop and a crash

### Task 7: Into the run

**Files:** modify `app/translation/pipeline.py`, `app/api/jobs.py`, `app/run_strip.py`; test `tests/translation/test_pipeline_route_review.py`, `tests/api/test_continue_run.py`, `tests/api/test_jobs_api.py`, `tests/test_run_strip.py`.

**Produces**

- `route_review` between `autofix` and `rereview` in both stage lists, with a test that the two are equal
- `job.options`: `routes` (the run's copy, set at start, never refreshed), `route_guard` (the content guard at start), `route_review` (on now, set again on Continue). Kept out of `job.summary`, which is sent to the browser twice a second.
- Start and Continue answer 409 "Route review needs a Codex runner for Review." when this run would use it

**Tests**

- [ ] Switch off: the list of calls, stage by stage, equals a literal list written in the test from the code before the change
- [ ] Switch on: Draft, Fluency, Auto-fix, Route review for route lines; today's order for the rest, in one run
- [ ] Re-review also runs when only unread lines are left and nothing was repaired
- [ ] Continue after a Stop in the middle of a script, before the closing message, and after a server restart: no line read twice, none missed
- [ ] Continue with the switch turned off: the rest gets Review. Turned on since: today's order, no 409.
- [ ] Routes changed during a run do not change that run
- [ ] The strip counts Review, Route review, Re-review and Escalate apart, also when Re-review never starts

### Task 8: The real run

- [ ] Whole backend suite with `-n auto`: no failure beyond the nine known Siglus ones
- [ ] Check what is left on this Mac's Codex account; stop and ask if it does not cover the run
- [ ] Copy `dc5t4lm` as in the last test, set the 7 scripts as one route, run through the app's own API, Stop in the middle, Continue
- [ ] Passes when no call fails, Sol costs at most 20.0 credits, at most 5 session lines stay unaccepted without #5876, and no line is lost or read twice
- [ ] Write `docs/records/2026-12-28-route-review-run.md`. If a bar is missed, stop and tell you before Part B.
