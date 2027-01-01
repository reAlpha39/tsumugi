# Read-through reads every script

Status: the three rules were agreed with the owner on 2027-01-01. Reviewed against the code the same day and changed after
it: what opens a joined session, what "as a whole" counts, the order of the plans, and the context size were added. Built the same day.

Changes two points of `2026-12-28-route-review-design.md`, "A session": **Length** and **Worth it or not**.

## Why

With Read-through on, the owner wants no script of a route to go without it. Until now a part of a route was skipped when it
had under 90 lines to check, or under 3 per 1,000 tokens that a session must read besides them. In a real run a route
of 11,921 lines filled seven sessions, and its last script (240 lines, about 98,000 tokens of story) was left to
Re-review. A leftover is always the end of the route, where the story matters most.

## The rules

1. **A small leftover joins the last session.** When all that is left of a route fits into one session of up to 2,100
   rows, and cut at 1,800 one of the parts would not be worth its start, the parts are planned as one session. In every
   other case a session stays at 1,800 rows or fewer. Joining decides only the cut: the joined session is opened when one
   of its parts would be worth its start alone, when it is worth one itself, or by rule 2. So six lines spread over 1,900
   rows still go to Re-review, and a good part is not lost because of a thin one behind it.
2. **A whole script is always read.** A session that is not worth its start is opened all the same when it holds a line
   of a script that this run checks as a whole. That also holds for what a Stop or a lost session leaves of such a
   script.
3. **A few lines redone in a later run still go to Re-review**, or to Escalate, when they are not worth a start and
   neither rule above takes them.

**As a whole** means: the run has at least half of the script's lines to check. Counted are the lines that have English
and are not kept out of the session; the run's lines among them are fixed when it starts to read the route: the ones to
check and the ones it has read before a Stop. A message that is refused later does not turn a script into a few lines.
At least half is a choice, not a measurement. It also means that one line redone in a script of two lines pays a start.
Copies of a repeated scene have no English until the run ends, so they do not count.

## What stays

- Kept out as before: explicit scripts while Include explicit scripts is off, lines the content guard keeps out, lines
  of a message that was refused or failed, scripts in no route.
- The order of the scripts, the messages of about 90 rows, the start of at most 100,000 tokens, the prompts, the closing
  message, and the words in the log and in the stage list. "Skipped" shows when nothing was read: by
  rule 3, or because the provider refused every start.

## Cost

- Rule 1 costs the messages of the leftover and no start.
- **Context size:** the largest sessions of the real run held about 114,000 tokens after the start and 181,000 at the
  end, 3,500 more with each message. 300 more rows make that about 195,000. The Review model of that run has a window of
  500,000 tokens, the smallest one of a Codex model is 272,000, so no session is cut short by its own length.
- Rule 2 costs a start, up to about 5 Sol credits, also for a route or a run with only one short script, and also when a
  Stop leaves the last few lines of a script.

## Not covered

- A small part in the middle of a route, between two scripts too long to take it, gets a session of its own by rule 2.
  It could join one side; that needs a script of over 1,500 rows right behind it.
- Answers in a session of more than 1,797 rows were never measured. The first real one is to be read: does its last part
  change as many lines as the parts before it?

## Build

- `route_prompt.py`: `plan_sessions(scripts, with_leftover=False)` cuts at `SESSION_ROWS`, or at that plus
  `LEFTOVER_ROWS = 300`: a start holds at most 100,000 tokens, so more lines than that are worth a start.
- `route_stage.py`: `_next_session` plans the rest at both lengths and picks; the spans, the start and its price move
  into a helper, because rule 1 asks for the price of each part. The helper plans from where the route stands and moves
  nothing; only the plan that is picked moves it. `_has_whole_script` is rule 2.
- Nothing in the database, the API or the screens changes. A run stopped before the update goes on by the new rules.

## Tests

Each rule with a case that meets it and one that just does not: a leftover that joins, one that is worth its own start,
one that is too long to join, a rest that is cut into three; a few lines spread over two parts; a good part with a thin
one behind it; a short script alone; the rest of a script after a lost session and after a Stop; a few lines of a long
script; just under and at half; copies of a repeated scene and kept-out lines not counted. The tests of a skipped route,
of "Skipped" and of the Files count keep what they check, on a long script with few lines to check.
