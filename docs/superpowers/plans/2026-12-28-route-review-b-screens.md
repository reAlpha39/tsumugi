# Route review, part B: screens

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

# Part B: screens

### Task 9: Settings row and strip

**Files:** modify `frontend/src/types.ts`, `services/api.ts`, `test/factories.ts`, `components/settings/PipelineStages.tsx`, `pages/settings/PipelinePage.tsx`, `components/run/stages.ts`, and their tests.

- [ ] Row "Route review" between Auto-fix and Re-review: "Reads each route once in story order, in place of Review, Re-review and Escalate.", the switch, "Uses the Review runner", and a link "Routes (3)"
- [ ] The switch can be turned on only with a Codex Review runner, and always off
- [ ] The strip and the log show "Route review" with its count

### Task 10: Routes page

**Files:** create `frontend/src/pages/settings/RoutesPage.tsx`, `components/routes/RouteList.tsx`, `RouteEditor.tsx`, `routesDraft.ts`, and tests; modify `components/settings/sections.ts`, `pages/settings/settingsRoute.tsx`.

- [ ] Settings, Translation, Routes, laid out as in the design's sketch; on a phone the list stands above the editor
- [ ] Add, rename and delete a route, move a route up and down (the list is the story's order), tick "Read first", move scripts up, down and to another route: all pure functions in `routesDraft.ts`, each with a test
- [ ] Nothing is saved before Save. Discard brings back the saved routes. Leaving with unsaved edits asks first.
- [ ] Suggest fills in unsaved edits, and asks first when there are routes
- [ ] A new script shows under "Not in a route". A server refusal shows its text.

### Task 11: Finish

- [ ] The new page passes `e2e/layout.spec.ts`; frontend tests, build and lint pass; screenshots in Light and Dark at 896 and 1440 px
- [ ] Update `docs/architecture.md`, `docs/known-limits.md`, `docs/status-log.md`, `AGENTS.md` (field check and test counts) and the master plan
- [ ] Opus reviews the whole branch; fix what it finds
- [ ] Then your word on merge, push and deploy, and the Windows field check: `exec resume` there, the page, and a project of your choice with a "Read first" route and two routes in one run

**Still open, not part of this build:** your blind read, before this could ever become the default.
