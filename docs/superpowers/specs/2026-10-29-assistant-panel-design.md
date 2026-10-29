# A1: the Assistant, a chat panel that drives the app

Date: 2026-10-29. Status: draft for the owner's approval (builder check done, answers folded in).

## Why

Tsumugi is agent-centric, but the owner still drives it screen by screen: find the speakers with no character, go to
Settings, start a run on one file with the right options, read a log, find why a line sits in Needs you. The owner
wants a general assistant living in the app: open it from the nav rail, type what you want in plain words ("name the
speakers without a character", "run file 29 with review on", "why is #3366 stuck?"), and an agent does it through the
app's own features and reports back. This also covers the parked "Name these speakers" button.

## Goals

1. An **Assistant** item on the nav rail that opens a floating chat panel, kept per project.
2. An agent that reads the project and acts on it through a fixed set of tools, every one of them going through the
   same checks the screens go through.
3. An **Approval / Yolo** switch. Approval: every action waits for a click on a card. Yolo: actions run at once.
   Editing or approving a line **always** waits for a click, in both modes, with the assistant's reason shown.
4. It knows what the owner is looking at (page, selected line, open run), so "this line" and "this run" work.
5. Works with an `api` runner (tool calling) and an `agy` runner.
6. App-wide settings: runner, starting mode, tool-call limit, and an on/off switch per tool group.

## Non-goals

- A new runner list. The assistant picks a runner from the existing list.
- Host-only actions (Launch, Dump by playing start and finish), install and uninstall, the access token, API keys,
  the LAN switch, prompt template saves, text box and parser settings, and the other host actions (create a project,
  change the game paths, Let an agent extract, Extract with Cxdec_Tools). Not offered as tools at all.
- Judging Spot-check lines (the point of Spot-check is that a person reads them).
- A runner check or test call in Settings (the owner dropped it).
- Monospace "terminal" styling (the UI rule keeps monospace to tag chips, the message window and revision ids).
- Streaming tokens as they are generated; a turn may show its steps as they finish, but token-by-token text is not
  required.

## Anti-goals (what would make it a failure even if it works)

- The assistant can do anything the person's session could not: get past a 409, overwrite a line a person reviewed or
  approved, reach a host-only route from a LAN device.
- An agy run that uses agy's **own** tools (shell, files). That would bypass every rule here, Approval mode included.
- A line edited or approved without the owner's click.
- Silent actions: anything it changes must show in the chat and leave a trace in the app.

## Decisions

### The panel (owner chose "A: floating panel, bottom right")

- Nav rail: an **Assistant** item at the bottom of the project nav (`NavRail.tsx`), Lucide icon, shown only when an
  assistant runner is set. While a turn is running the item carries a small dot.
- Click opens a floating panel at the bottom right, about 380 × 520, over the page (the page keeps its width). It stays
  open across pages within the project and remembers open or closed (per viewer, `localStorage`). Esc closes it.
- Header: title, the **Approval / Yolo** switch, **Clear**, close. Under it a chip: "Looking at All lines · #3366",
  "Logs · run #34", "Needs you", and so on.
- Body: the conversation. User messages, assistant text, and one short line per tool call ("Read speakers without a
  character · 2 found"). Answers can contain links into the app (`/p/<slug>/lines?line=<id>`, the run, Needs you,
  Setup) using the existing `?line=` deep link; `#id` in assistant text links like `LineLink` does.
- A **Stop** button while a turn runs ends the turn (and kills an agy process, as a job Stop does).
- Paper Soft rules: IBM Plex Sans, 10px card radius, 6px controls, pill chips, no shadow except the one popovers
  already have, no gradients, no emoji or sparkle or robot icons, sentence case. Light and dark themes.

### Cards (approval)

- In Approval mode every action tool call pauses the turn and shows a card: what it will do in plain words (with
  counts: "Run pipeline on file 29 · review on · about 86 lines"), the assistant's **reason**, and **Run** / **Cancel**.
  Cancel tells the model "the owner declined" and the turn continues.
- Line edit and line approve (the "always asks" group) show a card in both modes: `#id`, the Japanese, the current
  text and the proposed text as a word diff (reuse the History diff), the reason, and **Save edit** / **Approve** and
  **Cancel**, with "Line edits always ask, even in Yolo".
- The pause and the mode check live **on the server**. The model cannot skip a card by how it phrases a call, and a
  card's Run is an API call that executes the stored pending action, not something the model re-sends.
- A pending card survives a reload (it is part of the stored chat). Only one pending card at a time per project; a
  new message while a card is pending declines it. No timeout: a card waits until it is answered. (My call.)
- A turn resumes from the stored chat, not from a waiting thread: answering a card runs the stored action (all
  guards re-checked at that moment), stores its result, then starts the next model step from the stored history. So
  a server restart while a card waits does not strand it. (My call.)
- Rights: a tool runs with the rights of the session that triggered it: the session that sent the message for a
  tool that runs at once, the session that clicked Run for a card. Any session may flip the switch; the guards
  still check the session on every call. (My call.)

### Who writes what

- An action the owner approved or that ran in Yolo writes a trace: an Activity-log event (new kind `assistant`) with
  the tool, its arguments in short, and the assistant's note. Runs it starts are ordinary jobs and show on Run and
  Logs as usual.
- An assistant line edit the owner approved is stored as the owner's edit (it is the owner's decision, so the line
  becomes `reviewed` as with any person's edit and no runner overwrites it), with the assistant's reason as the
  revision's note and an author or note mark that says it came from the assistant. Builder picks the exact mark;
  History must show both "you approved it" and the reason.
- An assistant approve the owner clicked approves the line like the Approve button does, and the reason goes into
  the `assistant` event (today `approve` writes no History row; that does not change here).

### Tools

Every tool goes through the same checks as the screen that does the same thing: the route handlers' 409s and 422s,
`require_host_action`, the project lock, "a runner never overwrites a line a person reviewed or approved". The
assistant must not be able to do anything the person's session cannot. **Risk to name:** if tools call the app's own
routes in-process, the call must carry the real session and client address. A loopback-looking call from a LAN
session would pass `require_host`. Builder picks in-process HTTP or shared service functions, but must keep the
guards identical and test the LAN case.

Groups (each switchable in Settings; Read cannot be switched off, the assistant is useless without it):

| Group | Tools | Approval | Yolo |
|---|---|---|---|
| Read | project status and counts, Needs you by reason, search lines (text, `#id`, file, status, reason), explain a line (history, flags, QC issues, notes), runs list and one run (stages, failures, retries, tokens, cost), characters, speakers without a character, glossary, Setup proposals, style guide | runs | runs |
| Run control | start a pipeline run (scope and the API options), pause, resume, stop; start prepare; Re-check QC (preview, then send back) | asks | runs |
| Setup and names | name speakers without a character, accept or reject proposals (one, Accept all, Reject remaining), glossary add, edit, delete, character edit, VNDB import | asks | runs |
| Line repair | re-translate a line, auto-fix a line, Dismiss a QC issue, Fix punctuation | asks | runs (see below) |
| Line edit and approve | change a translation, approve a line | always asks | always asks |
| Try a prompt | Prompt Studio Try it on a few lines (writes nothing) | runs | runs |
| Spot-check | draw a sample, report what is left to check | asks | runs |

- **Re-translate and auto-fix on a person's line (owner's choice "b"):** the routes `POST /lines/{id}/retranslate`
  and `/autofix` deliberately replace a `reviewed` or `approved` translation. From the assistant, on a line whose
  status is `reviewed` or `approved`, both tools always show a card, in both modes, like edit and approve (with the
  current text, the reason, and "This replaces a line you reviewed" or "approved"). On any other line they follow the
  switch. The status is checked on the server when the call is made and again when the card's Run executes.
- **Name speakers** has no route today (`name_speakers` runs only inside `run_pipeline`). It becomes a small job of
  its own on the project's draft runner, with log events, like prepare. (My call.)
- **Long jobs:** a tool that starts a run, prepare or the speaker job returns at once with the job id; the assistant
  says it started and links it. It does not wait or poll; the owner asks again for progress and a Read tool answers.
  (My call.)
- **Spot-check lines:** edit and approve may reach a line in a Spot-check sample (the owner clicks the card anyway);
  the card says "In a Spot-check sample, editing drops it from the sample". (My call.)

Exact tool names, argument schemas and which route each wraps are the builder's. A tool result returned to the
model is trimmed (a search returns at most a page of lines; a log returns its tail).

### A turn

- The server runs the loop: send the conversation, the page context and the tool list to the runner; run the tool
  calls it asks for (pausing on cards as above); send the results back; repeat until it answers in text.
- At most **10 tool calls per message** by default (Settings). At the limit it stops and says so; the owner can type
  "continue".
- One turn at a time per project. A second message while a turn runs is refused with a clear message in the panel.
- The page context (page, selected line id, open run id, file filter) is sent with every message and shown in the
  chip.
- A system prompt tells the model what Tsumugi is, the owner's rules that matter to it (never touch reviewed lines,
  keep honorifics, every action has a short why), what each tool does, and to answer briefly. Its wording is the
  builder's; it is not editable in Prompt Studio in this part.
- Each assistant answer shows its token count (and cost when the runner reports one, as B1 does for runs).
- Errors (runner failure, timeout, a refused tool) show in the chat as text; nothing is retried silently.

### Runners

- **One runner list.** Settings gets an Assistant runner slot that names any runner from the existing list.
  `json_mode`, `max_concurrency` and `batch` are translation fields the assistant ignores; a `batch` runner cannot be
  picked. `reasoning` and `timeout_s` apply. Keys, the User-Agent and `send_with_retry` are reused.
- **`api` runner:** OpenAI-style chat completions with `tools` and `tool_calls`. The current `Runner` protocol is
  `translate(ChunkRequest)`, so the assistant needs its own chat call next to it.
- **`agy` runner:** agy has no function calling, so each step asks agy for one JSON object ("call this tool with these
  arguments" or "answer with this text"); `--json-schema` exists and may enforce it. Hard requirement: **agy's own
  tools stay off.** The app's translation calls already run agy without `--dangerously-skip-permissions`; agy also has
  `--sandbox` and `--mode plan`. Before agy is allowed in the slot, the builder proves on the real agy (Windows, the
  owner's install) that an assistant call cannot run a shell command or touch a file, and keeps a test or a fixed
  argument list that pins it. If that cannot be proven, the slot refuses agy runners and says why. As a second line of defence, each assistant
  call watches agy's output for a tool step of agy's own (for example with `--output-format stream-json` and
  `app/agy_stream.py`, which already recognises tool events) and fails the call, killing the process, when one
  appears; this is what the Settings notice calls "the check". Known agy limits
  apply: the prompt goes inline, the command line is capped at 30,000 characters (and the Windows 32,766 UTF-16
  limit), about 24K tokens of overhead per call, several seconds per step. So agy needs the conversation trimmed to
  fit, and a 4-step turn may take 30 s or more. `--input-format stream-json` (stdin) and `--conversation` exist and
  may lift the length limit; the builder may try them, but "asking agy to read a file stalled it" is a known trap.

### Storage

- Chat history per project on the server (new table or tables in the project database: messages with role, text,
  tool calls and results, pending card, page context, tokens, time). **Clear** deletes that project's chat after an
  inline confirm. Actions already done are untouched (they live in the Activity log and History).
- The panel's mode (Approval or Yolo) is stored per project; a new project starts in the app-wide default.
- What is sent to the model is trimmed (oldest turns first) to fit the runner; the stored chat is not trimmed.

### Settings

- A new **Assistant** section. The bottom Settings group is renamed from "Access" to **App** and holds **Assistant**
  and **Host and access** (both apply to every project). "Assistance" (Characters, Glossary, Speaker names) is
  unchanged. `SECTION_GROUPS` in `components/settings/sections.ts`.
- Saved app-wide in `settings.json` (an `assistant` block), not per project.
- Fields:
  - **Assistant runner**: a runner from the list, or Off (Off hides the nav item). Batch runners shown disabled. No
    help text under the field (the owner removed it). When the chosen runner is an `agy` runner, and only then, a
    notice shows under it: "With an agy runner: agy runs with its own tools off (no shell, no files). The check fails
    if agy tries to use one." Here "the check" is the assistant call itself: if agy tries one of its own tools, that
    call fails with a clear error in the chat instead of running it (no separate test call, see Non-goals).
  - **New chats start in**: Approval (default) or Yolo.
  - **Tool calls per message**: 10 by default (a small bounded number, builder picks the range).
  - **What it can do**: the group table above, each group with an on/off switch (Read fixed on), showing what it does
    in Approval and in Yolo, and the "Never" row listing what it cannot touch.
  - **Chats**: messages stored per project and "Clear every project's chat".
- Who may change these: the same sessions that may change runners today (builder confirms what that is and keeps it
  the same).

## Left to the builder

- In-process HTTP versus shared service functions for tools (with the guard and LAN rule above).
- Tool names, schemas, result trimming, the system prompt, the agy JSON protocol.
- How the panel learns a turn's progress (poll or the existing stream pattern).
- Table shapes, the exact `assistant` event fields, the History mark for an assistant edit.
- Splitting the work: this is well over 8 tasks, so the plan is split (for example A1a backend loop, tools and
  storage on `api` runners; A1b panel and Settings; A1c agy).

## Done when

- On D.C.5 from the owner's Windows server, in both themes: open the panel on All lines with #1478 selected, ask
  "why is this line in Needs you", get an answer that uses its History; ask to name speakers without a character and
  run one file with review, see the cards in Approval, Run them, see the job on Run and Logs; switch to Yolo and
  repeat a small action with no card; ask for a line edit in Yolo and get a card with the reason; Clear the chat.
- From a LAN device, a host-only action is never offered and a host action follows the LAN switch exactly as the
  screens do.
- With an agy runner (if allowed), one turn with two tool calls finishes, and the proof that agy's own tools stay
  off is recorded.
