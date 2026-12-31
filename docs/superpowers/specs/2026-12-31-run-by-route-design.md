# Run pipeline by route: design

Status: popup layout A picked by the owner on 2026-12-31. Reviewed against the code by an Opus reviewer the same day and
changed after it. Approved by the owner on 2026-12-31. Built the same day; the texts on Whole game and on the known limits of
rule 1 were changed to match what was built.

All route names and figures here are made up.

## Why

**Run pipeline** always runs the whole project. A whole-game run finishes Draft everywhere before Fluency and Read-through
start, so when the weekly limit ends first, the game has only unpolished drafts. Running route by route gives finished text
early, and glossary faults found in one route are fixed before the next. The server can already do it (`scope.file_ids`),
but only the API and the assistant can ask for it.

## Goals

- Pick one or more routes on the Pipeline page and run only those.
- See what can run next, and how many lines it is, before it starts.
- A whole-game run stays easy.

**Not included:** finishing one route before the next starts by itself (ticked routes go through each stage together), a
cost estimate, a choice of single scripts, any change to the assistant's run card, any change to what a run accepts.

**A finished route can still have h-scenes in Japanese.** Group scripts leaves h-scene scripts out of every route, so they
all stand under "Scripts not in a route", those of routes not run yet included. To run them with their route, the owner adds
them to it on Reference, Routes. The content guard of a CLI runner then keeps them out of the Read-through session and the
other stages take them; an API runner has no guard, and for agy `known-limits.md` says to keep them out of the routes.

**Must never happen:** a run starts on a route that was not ticked; a line a person reviewed or approved is changed; the
popup shows a route as finished while a run would still send lines of it.

## The popup

**Run pipeline** opens it. It replaces the ⋯ menu, which held only the two accepted-line options. **Resume**, Pause and
Stop stay as they are; Resume continues the run with the scope it had.

```
Run pipeline                                  x
-----------------------------------------------
[ ] Whole game                     14,900 lines
-----------------------------------------------
Ready to run
[x] Aki                                   6,100
[ ] Haru                                  5,900
[ ] Scripts not in a route                  400
Needs another route first
[ ] Epilogue                              2,500
    Needs Aki, Haru
Finished
 v  Common
-----------------------------------------------
[ ] Review accepted lines  [ ] Polish accepted lines
-----------------------------------------------
6,100 lines                [Cancel] [Run 1 route]
```

- **Nothing is ticked at first**, and Whole game has the focus. The button is off until something is ticked. It says
  "Run 2 routes", "Run whole game", or "Run" when only the scripts outside the routes are ticked.
- **Whole game** ticks every box, and it is ticked when every box is. Unticking one row afterwards takes Whole game off and
  leaves the rest. It can be ticked also when nothing is left. Only a press on Whole game itself keeps the whole game when an
  option brings in more rows; rows ticked one by one stay as they are and the new ones come unticked. So with one route left
  it does not matter whether the route or "Review accepted lines" is ticked first.
- **Finished** routes have a check mark, no box and no number. An empty group is not shown.
- **The list scrolls by itself**, so the two options and the buttons stay in view.
- **The two options:** each shows only when its runner is set, as today, and is greyed out when no accepted line of the game
  would be taken. With one on, the numbers grow by the lines it adds, and a finished route gets a box only when it has such
  lines. Turning it off clears the tick of a route that has no lines left without it.
- **A project without routes** gets the popup with Whole game, ticked, and the options.
- **Closing** it drops the ticks without a question.
- **Errors:** a refused start keeps the popup and its ticks, with the message as a toast. It closes once the run started.
  When the numbers cannot be read, the popup says so and offers only Whole game, without a number.
- On a phone it fills the screen, as other form popups do.

**This run** on the Pipeline page gets a first row **Routes** (rule 5). It is left out for a project without routes and for
a run from before this change.

## Rules

1. **Lines left** are the lines a run started now has work for, counted on the server per script:
   - untranslated lines, without those whose source no longer parses;
   - drafted lines that are clean and hold no flag: they wait for a stage or only to be accepted;
   - drafted lines with a flag or a QC issue, when a stage would still take them: Auto-fix (which is never off, because it
     uses the Draft runner when its slot is empty), Escalate when its runner is set, or Read-through for a script of a route.
     Review and Fluency take such a line too while it holds no flag and still needs them.

   So a line in Triage that these stages already gave up on does not keep a route unfinished. The number can be higher than
   what is sent, never lower: a copy of a repeated scene counts although it gets its English without a call. A finished
   route whose line was cleared later (a glossary entry fixed, say) shows up again with that line, and the next run that has
   it ticked accepts it. Such a line is in the patch either way.

   Known limits: these keep a route at a number until its lines in Triage are worked: a line that fails in every run, a line
   the content guard refuses with no fallback, and with Escalate off the flagged lines Read-through does not read, because
   they are too few for a session or its content guard keeps them out (h-scenes the owner added to the route). With the Judge
   on, a run can also accept a few Triage lines of its routes that the number did not hold; nothing more is sent.
2. **Accepted lines** count by the rules of Review and Fluency: those never reviewed since their last draft, Auto-fix or
   Fluency text, and those never polished since their last draft. A route that went through all stages has none, except
   copies of repeated scenes. With both options on, a line counts once.
3. **Needs another route first:** a route is here while a route it reads first, directly or further back, has a script with
   untranslated lines that Draft would take and not one line in English. Orphaned lines count for neither. The row names
   those routes. Ticking it ticks them. Unticking one of them unticks it; unticking it leaves them ticked. A route that
   stopped after Draft does not hold others back, although Read-through then tells its unread draft as the story; Resume is
   the way to finish it first. With Read-through off nothing uses the reading order, so there is no such group and no box
   ticks another.
4. **What is sent.** Whole game sends no `file_ids`, as today. Else: all scripts of the ticked routes, and with "Scripts not
   in a route" the scripts in none. The server answers with routes and numbers together, and the popup uses only that
   answer, so routes edited in another tab cannot mix with old numbers.
5. **The Routes row** says "Whole game" for a run without `file_ids`. Else it names each route with all its scripts in the
   scope, "Scripts not in a route" when all of those are, and "3 other scripts" for what is left over (the API and the
   assistant can send any scripts). It is worked out at Start and kept in the run's `summary`, so a later rename does not
   change it.

## Approaches

**Where the choice is made**
1. **One button that opens the popup (picked).** One more click for a whole-game run, which is rare, and its size is seen
   before it starts.
2. A second button, Run routes. Keeps the one-click whole-game run, but two buttons start the same thing.

**The popup**
- **A, a list grouped by what can run (picked).** Shows what is next, and holds with many routes.
- B, cards in story order as in Reference. Shows the whole story; crowded from about 20 routes and on a phone.
- C, Whole game or Choose routes first. Smallest for a whole-game run; its list does not say what is next.

**Later, if wanted:** a queue that finishes each route before the next. It needs Stop, Resume and quota waits across several
runs, and short routes leave workers idle. The popup would take it as one more option.

## Parts

- **Server:** a read-only route with the project's routes and, per script, the lines left, what Review, Polish and both
  together add, and whether it holds others back (rule 3); the Routes row at Start. No change to what a run selects, sends or
  accepts.
- **How it counts:** SQL picks the candidates with only the columns needed, and Python drops blank sources and those that no
  longer parse. Flagged and failing lines come from the stages' own functions, because they are few. The reviewer timed this
  on 90,000 made-up lines on a Mac: under 0.4 s for lines left, about 0.7 s for the three accepted-line numbers.
- **Page:** the popup on the shared `FormDialog`, which needs a narrower width and a list that scrolls by itself; the grouping
  and ticking as pure functions, with `above()` from `routesDraft.ts` for what a route reads first; `useRunStream.start`
  passes the scope. The numbers are read when the popup opens, with the usual wait bars. The ⋯ menu leaves the header.

## Tests

- Lines left: each kind in rule 1 with a line that counts and one that does not. On the same data never lower than what the
  stages select, and equal when the project has no repeated scene.
- Accepted lines: each option, both together, a blank source, a copy of a repeated scene.
- Rule 3: a script with only orphaned lines, one that no longer parses, one failed line in a long script.
- Rule 5: whole routes, one script of a route, a run without `file_ids`, a project without routes.
- Ticking: a chain of three routes, a finished route in the middle, Read-through off.
- Changed: `RunHeader.test.tsx`, `RunPage.test.tsx`, `useRunStream.test.ts`, `e2e/smoke.spec.ts` (the click opens a popup
  now) and `e2e/layout.spec.ts` (the ⋯ menu goes, the popup comes, 896 and 1440 px and phone, Light and Dark).
- On the server afterwards: open the popup on a project with routes, compare its numbers, run one short route.
