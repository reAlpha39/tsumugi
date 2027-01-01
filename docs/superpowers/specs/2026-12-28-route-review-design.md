# Route review: one strong reader per route, as the last stage

Owner, 2026-12-28: "ok build it", then approach 1 below. The blind read (`.superpowers/error-prevention-1227/`) is still
open. This document says how the order works, not how its English differs.

## Why

Today a strong runner reads the game in pieces of about 30 lines, several times. In Route review it reads each route once,
in story order, in one long Codex session, after every other stage has written. Three tests on copies found it as good as
today, not proven better, for 26 to 53% of the Sol credits. The records are `docs/records/2026-12-28-` with
`error-prevention-results.md`, `other-game-results.md` and `t4lm-results.md` (in the main checkout, not committed). It
missed the bar for unaccepted lines in 3 of 4 runs on the two games it was not made on, each time mainly through the
glossary check. So it is an option, off by default.

## Goals

- A project switch **Route review**. Off: every run is exactly as today.
- Routes are set up once per project: proposed from script names, corrected by the owner.
- A run over the whole game works in one click, Stop and Resume included.

**Not included:** on by default, runners other than Codex, routes proposed by a model (a later part), the two prompts in
Prompt Studio, any change to the glossary check, assistant tools for routes.

**Must never happen:** a line a person reviewed or approved is changed; a line the word lists find goes to Codex while its
content guard is on; an answer already paid for is lost; a line ends a run unread without the log saying so.

## Approaches

1. **Route list per project (chosen by the owner).** One setup, whole-game runs. Needs a page, and some games need sorting
   by hand.
2. **One route per run.** Smallest build and closest to the tests, but the owner marks scripts at every run.
3. **Cuts by length.** No setup, but it mixes routes and follows the file list, which is not the story's order. Untested.

## The order of a run

Draft, Review, Fluency, Auto-fix, **Route review**, Re-review, Escalate.

Each line of the run belongs to one of two groups, fixed when the run starts by where the line stands:

| | Route lines | All other lines |
|---|---|---|
| Which | in a script of a route, and not kept from Codex (below) | scripts in no route, and lines kept from Codex |
| Review | skipped | as today |
| Fluency, Auto-fix | as today | as today |
| Route review | read here | skipped |
| Re-review | only lines Route review could not read | as today |
| Escalate | as today | as today |

- **What Route review reads:** the route lines Review would take now, the run's options included, and the ones Escalate
  would take now. So a line that is already reviewed but fails QC, or holds a flag, is still looked at, and one Escalate
  already answered is not asked again.
- **Escalate:** a closing answer (below) is saved as an Escalate answer, so Escalate passes that line by, also with
  "escalate again" on. What the closing message did not reach, Escalate takes as today.
- **Unread route lines** that Review would take get a first Review in the Re-review step: without an earlier text to
  restore, with rewrites applied, and without Verify, which could undo them. The other unread lines, which hold a flag or
  fail QC, go to Escalate.
- A route line whose fresh English turns out to be one to keep from Codex counts as unread too.
- The run keeps its own copy of the routes, so an edit during a run applies from the next one.
- Copies of repeated scenes get their English at the end of the run, as today, and are not read. Route review never asks
  the Judge.

### A session

- **Runner:** the project's Review runner. It must be a Codex runner; else a run started or resumed with the switch on
  answers 409 with "Route review needs a Codex runner for Review." The switch can always be turned off.
- **Start:** instructions, style guide, characters, glossary, then the story so far in English: the routes named under
  "Read first", then this route's scripts before the first one to check. Characters are those with a line in the route or
  at least 20 in the game, by name and sex, as tested. The start holds at most 100,000 tokens (tested: 99,519); scripts
  furthest back are left out first. A "Read first" route without English is left out, and the log says so.
- **Shared start:** routes with the same start fork from one base session, so it is paid once.
- **Messages:** about 90 rows each, never across two scripts: id, speaker, Japanese, English. A script with a line to
  check is sent whole, and its other lines go along without an id. A script in between with nothing to check goes along
  in English only.
- **Answer:** only the lines it changes, each marked meaning, term or wording, with a short reason. Wording is not used.
- **Length:** at most 1,800 rows (tested: 1,797). A longer route is split between scripts, and the next session gets the
  part before it as story so far. **Splitting was never tested.** Each split pays a start again, up to 5 Sol credits.
- *Changed on 2027-01-01, for Length and for the next point: see `2027-01-01-read-through-leftovers-design.md`.*
- **Worth it or not:** a session is opened only for at least 90 lines to check and at least 3 of them per 1,000 tokens it
  has to read besides them. Under that a start costs more than it saves (D.C.5: 4.8 credits, about what today's order
  spends on 170 lines), and the lines count as unread. The log says so.
- **Order:** a route waits for the routes it reads first when they are in the same run. Others run side by side, up to the
  runner's limit.
- **Guard in code:** a change is not used when its text is already the text of another changed line whose Japanese is
  different (similarity under 0.5). The line gets a flag at once, so it cannot be accepted by accident.
- **Closing message:** in the same session, with the lines that hold a flag or a QC issue. It answers a new text or "keep"
  for each. The answers go through Escalate's own save path: a new text has to clear the issue, a keep settles the flags
  of earlier stages, and the owner's Spot-check flag stays. That path turns an answer without a reason into a flag, and
  the tested closing message asks for none, so the app adds one: what stopped the line. A line that still fails QC goes
  to Triage.

The prompts are the tested ones, word for word (`review.py` and `fin2.py` in `.superpowers/t4lm-1228/`), with the box size
taken from the project. Four additions: rows without an id; "(12 lines left out)" where lines are missing; the note of
each flag in the closing message, which in the tests only said that an earlier step was not sure; and Review's sentence
about placeholders, because the English is sent masked. The tested scripts held no placeholders; `niizumalc` has them on
8,521 lines.

**New for the Codex runner:** going on in one session (`exec resume`), where today it only forks. The instructions file
stays at one path while the session lives, usage is counted against the call before, and `{}` is a valid answer.

### Saving

- Every answer is saved when its message comes back, through Review's own save path: a `Revision`, an `AiResponse` with
  stage `review`, QC, and the check that nobody edited the line meanwhile. Whatever asks "was this line reviewed" then
  needs no change.
- One difference: Review turns a rewrite of a line that Fluency or Auto-fix changed into a flag. Route review's rewrite is
  applied.
- **The reason is always kept:** the session's own for a change; "Read-through: style suggestion, not used." with
  the session's reason and text for a dropped one; "Read-through: nothing to change." for the rest.
- Accepting stays where it is, at the end of the run.
- The run's summary key and strip entry are `route_review`, told apart from Review by `stage_starts`, as Re-review is.
  Escalate's own count starts at its own start, so closing answers are not counted there. Scripts, Triage and Spot-check
  name the stage the same way (`app/answer_stages.py`).

### Lines kept from Codex

Today the guard blocks a whole call of about 30 lines when one line is explicit. With Codex's content guard on, Route
review keeps out about as much:

- every script whose name says h-scene (`H_FILE`, and names like `nana_a_h01`, which today's pattern misses);
- elsewhere, each line the guard's word list finds in its Japanese, English or speaker, with 15 lines on either side;
- each line whose English holds a sexual word, alone. The guard's list is Japanese, so the tests used a second, English
  list, and it moves into the app.

The same goes for the story so far, and glossary entries, characters and notes that hold such a word are left out of the
start. The runner's own guard still checks every message. Lines kept out take today's order. There the Fallback answers
those the guard's own list finds; the English list only guards the session, so today's stages still send such a line to
Codex as they do now (25 lines in D.C.5, 888 in `one-night-after`).

**What this does not stop:** a suggestive line with none of the words, in a script with an ordinary name. The guard has
that gap today, and a session sends Codex more text than today's calls do. In the tests such scenes were also cut by hand.
To keep a scene out of the session, leave its script out of the route; it then takes today's order.

Measured on the live projects: 5 to 8% of lines in the D.C. games, 37% in `one-night-after`, over 60% in ten others, where
Route review is hardly worth turning on. **Sessions with this many gaps are untested.** With the guard off nothing is left
out.

### When something goes wrong

| Case | What happens |
|---|---|
| The start is refused or fails twice | No session. The route's lines count as unread. |
| A call fails, times out or gives no usable answer | One more try in the same session. Then the session ends, and the rest counts as unread. |
| Codex or its guard refuses a message | Its lines count as unread, the session goes on. |
| The closing message fails or is refused | Its lines keep their flag or QC issue, and Escalate takes them. |
| Quota runs out | The project's quota setting decides, as today. "Use the fallback" ends the session, and the rest counts as unread. |
| Pause | After the current message. |
| Pause or quota wait over 25 minutes | The old session is no longer in the cache, so a new one starts with everything read so far as story. |
| Stop, or the server ends | Finished messages are kept. Resume starts a new session with everything read so far as story. Lines already read that wait for a closing answer go only into the closing message. |
| Resume with the switch turned off | The lines left count as unread. |
| Resume with the switch turned on since | The run keeps today's order. |

A new session in the middle of a route also has to be worth it, or the rest counts as unread.

The log says each time how many lines went elsewhere and why. Sessions are deleted from Codex's folder when they end, and
at server exit like today's base sessions.

## Routes

**Stored** in the project: `routes`, a list of `{name, before: [names], scripts: [script ids]}` in story order, and
`route_review`, the switch. Script ids stay the same on a re-import, and a new script lands in "Not in a route".

**Rules on save:** names not empty and unique, a script in one route at most, "Read first" names an existing route and
never leads back to itself.

**Suggestion,** no model call. As built first it read script names only. Since the evening of 2026-12-28 it has three sources:

- **Names** say which scripts belong together: natural order (`0_2` before `0_10`), the start all names share is cut off,
  and scripts are grouped by the words before the scene number. Words such as prologue, common and extra put a group first
  or last. h-scenes, test scripts and groups under 20 lines stay out.
- **Links** say what follows what: a scene that leads to several groups is where the routes split, and what leads into a
  route is what it reads first. A script that names another leads to it. Yu-ris and Siglus have readers for the script that
  plays the others. Known links win over names and speakers for "Read first".
- **Speakers** name a route that is only a number after who speaks at least two fifths of it, not counting who leads most
  parts, and put a part all of them share before their routes.

What is played after the last way into a route is the ending without a route: a part of its own, named "<part> End", that no
route reads first. Less than half of the story placed gives no suggestion. Suggestions are never saved by themselves.

**Page:** Settings, Translation, Routes.

```
Routes                                                     Suggest routes   Add route
+---------------------------+  +----------------------------------------------------+
| Prologue                  |  | Name        [ Nana A            ]                  |
|   3 scripts, 2,692 lines  |  | Read first  [x] Prologue  [ ] Ran A  [ ] Tukiko A  |
| Nana A                    |  |                                                    |
|   13 scripts, 3,861 lines |  | [ ] nana_a_01   312 lines               Up   Down  |
| Ran A                     |  | [ ] nana_a_02   298 lines               Up   Down  |
|   13 scripts, 4,316 lines |  | [ ] nana_a_03   341 lines               Up   Down  |
| Not in a route            |  |                                                    |
|   41 scripts, 9,170 lines |  | Move 2 scripts to [ Nana B  v ]      Delete route  |
+---------------------------+  +----------------------------------------------------+
                                                                    Discard   Save
```

(The counts in the sketch are examples.) Suggest fills the page as unsaved edits; with routes already there it asks first.

**Pipeline settings:** a row "Route review" between Auto-fix and Re-review: "Reads each route once in story order, in
place of Review, Re-review and Escalate." with the switch, "Uses the Review runner", and a link to Routes that shows how
many there are. With the switch on and no route, everything takes today's order.

**Pipeline and Logs:** the strip shows Route review with its count of lines; the log names the route of each message.

## Checks

- Tests first for every rule above, with a fake Codex that answers by script: split, wait for a route read first, gaps,
  each failure, Stop and Resume in the middle of a script and before the closing message, a person's edit during a session,
  placeholders, a small run. With the switch off, the calls are the same as before.
- **One real run** on this Mac, on a copy of `dc5t4lm` with the 7 scripts of the last test, about 11 Luna and 10 to 15 Sol
  credits. Passes when no call fails, Sol costs at most 20.0 credits, at most 5 lines are left unaccepted without #5876
  (the worst tested run), and a Stop and Resume in the middle neither loses nor rereads a line. The 5 counts lines a
  session read: 104 of the 1,561 are kept from Codex here, against 25 cut by hand in the test. It checks that the app does
  what was tested, not the translation.
- **Field check** on the Windows server: `codex exec resume` works there, the page in Light and Dark at 896 and 1440 px,
  and a real project of the owner's choice with a "Read first" route and two routes in one run.

## Size

Two plans: the backend (routes, session, stage, API), then the screens. It ships when both are done.

## Left to the builder

Module names and split (`pipeline.py` should grow by the stage's call only), how the token limit is estimated, the exact
name pattern, log wording.
