# Assistant panel and Settings section (A1b) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The floating Assistant panel (nav rail item, chat, tool rows, cards, Stop, Clear, Approval/Yolo) and the Settings › App › Assistant section, on top of the A1a backend, plus the small backend changes the panel needs to poll by delta.

**Architecture:** One `AssistantProvider` mounted in `ProjectShell` owns the chat state of the current project: a full read on mount, then `GET /assistant?after=<last id>` deltas merged by id (upsert), polled every second while a turn or a card runs, and once on each navigation and panel open. The panel, the nav item and the pages read and feed it through one React context. Text rendering, chat merging and turn token sums are pure functions with their own tests. The Settings section is one page over `GET/PUT /api/settings/assistant`.

**Tech Stack:** React, Vite, Tailwind (Paper Soft tokens in `frontend/src/styles/tokens.css`), Lucide, vitest + Testing Library; FastAPI and pytest for Task 1.

**Spec:** `docs/superpowers/specs/2026-10-29-assistant-panel-design.md` (A1b is "The panel", "Cards" as seen on screen, and "Settings"). Backend: `backend/app/api/assistant.py`, `backend/app/assistant/`, `backend/app/api/settings.py` (`/assistant` routes). A1a plan: `docs/superpowers/plans/2026-10-29-a1a-assistant-backend.md` (card JSON shape, message kinds).

**Size:** 8 tasks, so no split (repo rule: split over about 8).

## Global Constraints

- Tests first (RED, GREEN). Frontend: `cd frontend && npm test`, `npm run build`, `npm run lint`, `npm run e2e`. Backend: `cd backend && .venv/bin/python -m pytest`. Every subagent runs on sonnet (AGENTS.md).
- Paper Soft: IBM Plex Sans; `rounded-card` (10px) for cards and the panel, `rounded-control` (6px) for controls, pill chips; no shadow, no gradient; no emoji, sparkle, wand, star or robot icon (no `Sparkles`, `Bot`, `Wand*`, `Stars`); sentence case everywhere, no all-caps; monospace only where it already is (tag chips, message window, revision ids). Colours only through tokens (the `styles/guards.test.ts` rules: no hex, `bg-indigo-solid` not `bg-indigo`, `text-ochre-ink` not `text-ochre`). Buttons from `components/common/buttons.ts`, fields from `components/settings/fieldStyles.ts`, cards from `components/common/Card.tsx`. Light and Dark both checked.
- Panel: fixed bottom right, `w-[380px] h-[520px]`, capped to `calc(100vh - 2rem)`, over the page (the page keeps its width). Open state per viewer in `localStorage` key `tsumugi.assistant.open`, every read and write in try/catch.
- Nav item label `Assistant`, Lucide `MessageSquare`, at the bottom of the project items in `NavRail.tsx`, shown only when `runner.ok`.
- Polling: `ASSISTANT_POLL_MS = 1000` while `turn.running` or a held card is `running`; no timer otherwise. Never `after=0` except the first read, a Clear, and a reset (below).
- Copy, verbatim: `Line edits always ask, even in Yolo` (comes from the server's `notice`, shown as given); `Sending declines the waiting card.`; `Clear this chat? Actions already done stay in the Activity log and History.`; `Clear every project's chat`; `With an agy runner: agy runs with its own tools off (no shell, no files). The check fails if agy tries to use one.` is **not** shown in A1b (agy runners are refused until A1c); instead an agy runner is a disabled option reading `<name> (agy comes in A1c)`, and a batch runner `<name> (batch)`.
- Settings group rename: the last `SECTION_GROUPS` entry becomes `{ name: 'App', items: [assistant, access] }`, with `{ id: 'assistant', label: 'Assistant' }` first. Assistant settings are app-wide and open to any session (same as runners; no `IsHostContext` gate).
- The panel never shows a tool result body (`result` is not in `message_out`) and never stores the token or a key.

## Review Focus

1. A turn ends while the panel is closed, or on another page: the nav dot clears and the reply is there on open (provider polls while closed). Task 3: `keeps polling while the panel is closed and clears running`.
2. Another tab or device clears the chat (or Settings › Clear every project's chat): the panel drops the old messages and does not miss new ones even though SQLite restarts ids at 1. Tasks 1 and 2: `last_id` and `mergeChat resets when last_id is below the cursor`.
3. A card settles (ran, failed, cancelled, declined, or `running` after a restart) after the panel already holds it as pending: the delta must still carry the changed card row. Task 1: `test_after_resends_a_card_that_settled_or_is_running`.
4. Polls answer out of order (a slow poll lands after a newer one, or after a Clear): an older response must not bring back `running: true` or cleared rows. Task 3: `ignores a response older than the last one applied`.
5. Text from the model that looks like a link or markup (`[x](https://evil)`, `<img>`, `/p/other-project/...`, `javascript:`): only `#id` and paths into **this** project become links; everything else is plain text. Task 2: `linkify keeps foreign and external links as text`.

---

### Task 1: Backend: a delta the panel can poll

**Files:**
- Modify: `backend/app/api/assistant.py` (`state`, the three POST routes)
- Modify: `backend/app/assistant/store.py` (`message_out` gains `label`)
- Modify: `backend/app/assistant/tools/read.py` (`_tool`: sentence-case label, short summary)
- Test: `backend/tests/api/test_assistant_api.py`, `backend/tests/assistant/test_store.py`, `backend/tests/assistant/test_read_tools.py`

**Interfaces:**
- Produces: `GET /assistant?after=N` returns `messages` = rows with `id > N`, **plus** every `card` row with `id <= N` whose `card.state == "running"` or whose `card.tool_call_id` is the `tool_call_id` of a `tool` row in this delta; sorted by id, no duplicates. New top-level field `last_id: int | None` (max `assistant_message.id`, `None` when empty).
- Produces: `POST /assistant/messages`, `POST /assistant/cards/{id}`, `POST /assistant/stop` take the same `after` query (default 0, same bounds) and return `state(request, ctx, after)`.
- Produces: `message_out(m, label=None)` adds `"label"`; `state` passes the registry label for `tool` rows (`tool_name`) and `card` rows (`card["tool"]`), `None` for others and for an unknown name (use `engine`'s registry, `default_registry()` built once at module level in `api/assistant.py`).
- Produces: read tool labels are sentence case (`name.replace('_', ' ').capitalize()`, e.g. `Speakers without character`); a read tool's `ToolResult.summary` is short: `f'{n} found'` when the handler returned a list, `f'{n} found'` from the first list value when it returned a dict holding one, else `'Done'`. The model-facing `result` is unchanged.

- [ ] **Step 1: Write the failing tests**
  - `test_after_resends_a_card_that_settled_or_is_running`: Approval mode, scripted write call; take `last_id` while the card is pending; answer `cancel`; `wait_idle`; `GET ?after=<that last_id>` holds the card row with `card.state == "cancelled"` and its tool row; a second `GET ?after=<new last_id>` holds neither. Same with a card forced to `state: "running"` in the DB: every `GET ?after=last_id` holds it.
  - `test_last_id_is_none_when_empty_and_max_id_otherwise`; `test_last_id_drops_after_clear` (clear, then one message: `last_id` is smaller than before).
  - `test_post_routes_honour_after` (each of the three POSTs with `?after=<last id>` returns no row at or below it except a resent card).
  - `test_message_out_has_label_for_tool_and_card_rows` (`tool` row of `search_lines` has `label == "Search lines"`, user row `label is None`).
  - `test_read_tool_summary_is_a_count` (`speakers_without_character` with 2 speakers: summary `2 found`; `project_status`: `Done`).
- [ ] **Step 2: Run them to see them fail.** Run: `cd backend && .venv/bin/python -m pytest tests/api/test_assistant_api.py tests/assistant -q`. Expected: FAIL.
- [ ] **Step 3: Implement** as in Interfaces. Fix any existing test that asserted a Title Case read label or the long read summary (the description stays in the tool schema).
- [ ] **Step 4: Run the full backend suite.** Expected: PASS (`test_a_crash_ends_a_worker_waiting_out_a_pause` is a known flake; rerun alone).
- [ ] **Step 5: Commit** `feat: assistant chat delta resends changed cards and carries labels`

### Task 2: Types, API client and the pure chat helpers

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/services/api.ts`
- Create: `frontend/src/components/assistant/chatModel.ts`, `frontend/src/components/assistant/linkify.tsx`
- Test: `frontend/src/components/assistant/chatModel.test.ts`, `frontend/src/components/assistant/linkify.test.tsx`, `frontend/src/services/api.test.ts`

**Interfaces:**
- Produces in `types.ts`: `AssistantMode = 'approval' | 'yolo'`; `CardState = 'pending' | 'running' | 'ran' | 'cancelled' | 'declined' | 'failed'`; `AssistantCard` (`tool_call_id, tool, args, summary, reason, ask: 'mode' | 'always' | 'locked', notice: string | null, diff: {japanese: string; current: string | null; proposed: string} | null, snapshot, state: CardState, outcome: string | null`); `AssistantMessage` (`id, role: 'user' | 'assistant' | 'tool' | 'card', kind: 'text' | 'error' | 'note' | 'limit' | 'late', text, tool_calls, card: AssistantCard | null, context, summary, ok, tool, label, tokens_in, tokens_out, cost, model, created_at`); `ChatState` (`messages, turn: {running: boolean}, card: AssistantMessage | null, mode, runner: {name: string | null; ok: boolean}, limits: {max_tool_calls: number}, last_id: number | null`); `PageContext` (`page?: string; line_id?: number; job_id?: number; file_id?: number`); `AssistantGroups` (six bools of `AssistantGroups` in `backend/app/core/config.py`); `AssistantSettings` (`runner: string | null, default_mode, max_tool_calls, groups`) and `AssistantSettingsOut = AssistantSettings & {runner_ok: boolean}`.
- Produces in `api.ts`: `getChat(slug, after = 0)`, `sendMessage(slug, text, context, after)`, `answerCard(slug, cardId, answer: 'run' | 'cancel', after)`, `stopTurn(slug, after)`, `putAssistantMode(slug, mode)`, `clearChat(slug)` (DELETE, 204), `getAssistantSettings()`, `putAssistantSettings(body)`, `clearAllChats()` → `{cleared: number}`. `after` goes in the query string through the existing `query()`.
- Produces in `chatModel.ts`: `mergeChat(held: AssistantMessage[], incoming: ChatState): AssistantMessage[]` (upsert by id, sorted by id; returns `incoming.messages` alone when `incoming.last_id === null` or `incoming.last_id < cursorOf(held)`, i.e. the chat was cleared elsewhere); `cursorOf(messages): number` (max id, 0 when empty); `turnTokens(messages, index): {tokens_in: number; tokens_out: number; cost: number | null} | null` (sums the `assistant` rows after the previous `user` row or previous shown answer, up to and including `index`; `null` when every count is null); `cardTools(messages): Set<string>` (the `tool_call_id`s held by card rows, so the paired tool rows are not drawn twice).
- Produces in `linkify.tsx`: `linkify(text: string, slug: string): ReactNode[]`: `#<1-15 digits>` becomes `<LineLink>`; a markdown link `[label](/p/<slug>/<path>)` and a bare `/p/<slug>/<path>` become a router `<Link>` (label or path as text); any other markdown link renders its label plus the raw URL as plain text; nothing else is parsed (no HTML, no bold).

- [ ] **Step 1: Write the failing tests**
  - `chatModel.test.ts`: `mergeChat upserts a changed card by id and keeps order`; `mergeChat resets when last_id is below the cursor`; `mergeChat resets when last_id is null`; `turnTokens sums the steps of one answer and skips null counts`; `turnTokens returns null when nothing was counted`; `cardTools lists card call ids`.
  - `linkify.test.tsx`: `#3366 links to /p/dc5/lines?line=3366`; `a /p/dc5/logs path and a [run](/p/dc5/run) link become router links`; `linkify keeps foreign and external links as text` (`/p/other/lines`, `[x](https://evil.example)`, `javascript:alert(1)`, `<img src=x>` all render as text, no `<a>` and no `<img>`); `#1234567890123456 (16 digits) stays text`.
  - `api.test.ts`: `getChat sends after`, `answerCard posts the answer with after`, `clearChat sends DELETE`.
- [ ] **Step 2: Run them to see them fail.** Run: `cd frontend && npx vitest run src/components/assistant src/services/api.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: assistant types, api client and chat helpers`

### Task 3: The provider: state, polling, actions and page context

**Files:**
- Create: `frontend/src/components/assistant/AssistantProvider.tsx`, `frontend/src/components/assistant/assistantContext.ts`
- Modify: `frontend/src/components/layout/ProjectShell.tsx` (wrap the rail and `<main>` in `<AssistantProvider slug>`)
- Modify: `frontend/src/pages/AllLinesPage.tsx`, `NeedsYouPage.tsx`, `SpotCheckPage.tsx`, `LogsPage.tsx`, `RunPage.tsx` (one `useAssistantFocus` call each)
- Test: `frontend/src/components/assistant/AssistantProvider.test.tsx`

**Interfaces:**
- Consumes: Task 2.
- Produces in `assistantContext.ts`: `interface AssistantApi { chat: ChatState | null; messages: AssistantMessage[]; loadError: string | null; actionError: string | null; busy: boolean; open: boolean; setOpen(open: boolean): void; context: PageContext; send(text: string): Promise<void>; answer(cardId: number, answer: 'run' | 'cancel'): Promise<void>; stop(): Promise<void>; clear(): Promise<void>; setMode(mode: AssistantMode): Promise<void>; reload(): void }`; `useAssistant(): AssistantApi` (a no-op default outside the provider); `useAssistantFocus(focus: Omit<PageContext, 'page'>): void` (sets the page's ids on mount and change, clears them on unmount; plain numbers only, so an effect dependency array of the three ids).
- Produces: `PAGE_LABELS: Record<string, string>` (`run` Run, `needs-you` Needs you, `spot-check` Spot-check, `setup` Setup, `lines` All lines, `patch` Patch, `logs` Logs, `settings` Settings) and `context.page` from the path segment after `/p/<slug>/`.
- Rules: first read `getChat(slug, 0)`; a delta read with `cursorOf(messages)` on every `pathname` change, on `setOpen(true)` and on `reload()`; the poll timer as in Global Constraints, also while the panel is closed; each response carries a sequence number and a response older than the last applied one is dropped; a Clear or a slug change bumps the sequence and empties `messages`. `send` posts `context` and the cursor, then applies the response; a 409 sets `actionError` to the server's `detail` (`detailMessage` from `components/common/errors.ts`). `busy` is true while a POST/PUT/DELETE is out. `open` is read from and written to `localStorage` (Global Constraints). Pages pass: All lines `line_id` of the inspector's line while open, `file_id` of the file filter; Needs you and Spot-check the selected line; Logs the selected run; Run the shown job's id.

- [ ] **Step 1: Write the failing tests** (fake timers, mocked `services/api`): `reads the whole chat once, then deltas with after`; `polls every second while a turn runs and stops when it ends`; `keeps polling while the panel is closed and clears running`; `polls while a held card is running`; `reads a delta on navigation and on open`; `ignores a response older than the last one applied`; `send posts the page context and the cursor`; `a 409 on send shows the server's detail`; `clear empties the chat and reads from 0`; `a slug change drops the old project's chat`; `open state survives a remount and a throwing localStorage`; `useAssistantFocus sets and clears the line id`.
- [ ] **Step 2: Run to see them fail.** Run: `cd frontend && npx vitest run src/components/assistant/AssistantProvider.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement**, then the five page hooks.
- [ ] **Step 4: Run the file, then `npm test`.** Expected: PASS (the existing page tests must not change; `NeedsYou.test.tsx` "a group that empties falls back to All" is a known 1-in-6 flake).
- [ ] **Step 5: Commit** `feat: assistant provider with delta polling and page context`

### Task 4: Message rows

**Files:**
- Create: `frontend/src/components/assistant/MessageList.tsx`, `frontend/src/components/assistant/MessageRow.tsx`
- Test: `frontend/src/components/assistant/MessageRow.test.tsx`, `frontend/src/components/assistant/MessageList.test.tsx`

**Interfaces:**
- Consumes: Task 2 (`linkify`, `turnTokens`, `cardTools`), Task 3 (`useAssistant`).
- Produces: `MessageList({ slug, messages, renderCard }: { slug: string; messages: AssistantMessage[]; renderCard: (row: AssistantMessage) => ReactNode })` (a `ScrollRegion`, scrolls to the end when a row is added, `aria-live="polite"`); `MessageRow({ slug, row, tokens })`.
- Rendering, by row:
  - `user`: text in an `bg-indigo-tint rounded-card` block, right side, `whitespace-pre-wrap`.
  - `assistant` `text` with text: `linkify` output, `whitespace-pre-wrap break-words`; under it a meta line from `turnTokens` reading `1,234 in · 210 out` and ` · $0.0012` when cost is known (`tokensText`/`costText` from `components/logs/format.ts` if they fit, otherwise the same format). An assistant row with calls and no text renders nothing.
  - `assistant` `error`: crimson text with `CircleAlert`. `limit`: an ochre-tint block with the text and a secondary `Continue` button that calls `send('continue')`. `note`: muted text (`Stopped.`).
  - `tool` (not paired with a card): one line `label · summary` (fall back to `tool` when `label` is null); `ok === false` makes the summary crimson; `kind === 'late'` adds a muted `finished after Stop`.
  - `card`: `renderCard(row)`.

- [ ] **Step 1: Write the failing tests**: `user and assistant text render, with #id as a line link`; `token meta sums one answer's steps`; `error row is crimson and says what failed`; `limit row has Continue which sends continue`; `note row shows Stopped.`; `tool row shows label and summary, failed in crimson`; `late tool row says finished after Stop`; `a tool row paired with a card is not drawn`; `an assistant row with only calls draws nothing`; `no all-caps or monospace classes in the rows` (class scan for `uppercase` and `font-mono`).
- [ ] **Step 2: Run to see them fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: assistant message rows`

### Task 5: The action card

**Files:**
- Create: `frontend/src/components/assistant/ActionCard.tsx`
- Test: `frontend/src/components/assistant/ActionCard.test.tsx`

**Interfaces:**
- Consumes: `AssistantMessage` with `card`, `diffRows` and `HistoryDiff` (`components/lines`), `MaskedText`, `linkify`.
- Produces: `ActionCard({ slug, row, disabled, onAnswer }: { slug: string; row: AssistantMessage; disabled: boolean; onAnswer: (answer: 'run' | 'cancel') => void })`, a `Card` with:
  - title `row.label ?? card.tool`, then `card.summary` through `linkify`;
  - `Why: <reason>` in `text-why`;
  - `card.notice` split on `\n`, each line in an ochre-tint block (the server writes `Line edits always ask, even in Yolo`, `This replaces a line you reviewed`, the Spot-check line);
  - with `card.diff`: the Japanese in `MaskedText`, then `HistoryDiff` of `diffRows(diff.current, diff.proposed)`;
  - by `card.state`: `pending` shows the primary button (`Save edit` for tool `edit_line`, `Approve` for `approve_line`, `Run` otherwise) and secondary `Cancel`, both disabled when `disabled`; `running` shows `Running` with Lucide `LoaderCircle` (`animate-spin`, `aria-hidden`) and no buttons; `ran` moss `Done: <outcome>`; `failed` crimson `Failed: <outcome>`; `cancelled` muted `Cancelled`; `declined` muted `Not run: you sent a new message`.
- [ ] **Step 1: Write the failing tests**: `pending run card shows summary, reason and Run and Cancel`; `edit card says Save edit and shows the Japanese and the word diff`; `approve card says Approve`; `every notice line is shown`; `Run and Cancel call onAnswer`; `disabled pending card cannot be clicked`; `running card has no buttons and says Running`; `ran, failed, cancelled and declined show their outcome text`; `a #id in the summary is a line link`.
- [ ] **Step 2: Run to see them fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: assistant action card`

### Task 6: The panel and the nav item

**Files:**
- Create: `frontend/src/components/assistant/AssistantPanel.tsx`, `frontend/src/components/assistant/ModeSwitch.tsx`
- Modify: `frontend/src/components/layout/NavRail.tsx`, `frontend/src/components/layout/ProjectShell.tsx` (render `<AssistantPanel slug>` inside the provider)
- Test: `frontend/src/components/assistant/AssistantPanel.test.tsx`, `frontend/src/components/layout/NavRail.test.tsx`

**Interfaces:**
- Consumes: Tasks 3 to 5.
- Produces: `AssistantPanel({ slug })`, rendered only when `open && chat?.runner.ok`, a `role="dialog"` `aria-label="Assistant"` (non-modal: the page stays usable) with:
  - header: `Assistant`, `ModeSwitch`, `Clear` (secondary; disabled while a turn runs), close (`X`, `aria-label="Close assistant"`);
  - under it the context chip: `Looking at <page>` plus ` · #<line_id>`, ` · run #<job_id>`, ` · file <file_id>` for what is set (pill, `bg-paper`);
  - Clear's inline confirm in place of the body top: `Clear this chat? Actions already done stay in the Activity log and History.` with danger `Clear` and secondary `Keep`;
  - `MessageList` with `ActionCard` (`disabled` = `busy || chat.turn.running`);
  - composer: a `textarea` (`maxLength` 4000, Enter sends, Shift+Enter is a new line, disabled while running), `Send` (primary) replaced by `Stop` (danger) while a turn runs; `Sending declines the waiting card.` under it when `chat.card` is set; `actionError` and `loadError` shown in crimson with `role="alert"`;
  - Esc closes the panel when focus is inside it (not a global key, so All lines and Needs you keep their own Esc).
- Produces: `ModeSwitch({ mode, onChange, disabled })`, a two-option radio group (`Approval`, `Yolo`) styled like `ThemeSwitch`; `Yolo` selected uses the ochre tint.
- NavRail: an `Assistant` button (not a `NavLink`; `aria-pressed` = open) after `Settings`, `MessageSquare` icon, hidden unless `chat?.runner.ok`; a small indigo dot (`aria-label="Turn running"`) while `chat.turn.running`, else an ochre dot (`aria-label="Waiting for you"`) while `chat.card` is set (my call: a pending card is the one moment the owner must act).

- [ ] **Step 1: Write the failing tests**: `nav item is hidden without a runner and toggles the panel`; `nav item shows the running dot and the waiting dot`; `panel shows the context chip for All lines and a line`; `Enter sends and Shift+Enter adds a line`; `Stop replaces Send while running and calls stop`; `the second message is refused while running with the server's text` (409 detail shown); `Clear asks first and Keep leaves the chat`; `Clear is disabled while a turn runs`; `mode switch puts the mode`; `Esc inside the panel closes it, Esc on the page does not`; `waiting card note shows when a card is pending`; `no Sparkles or Bot icon and no shadow class in the assistant files` (read the source files of `components/assistant/` with `node:fs` like `styles/guards.test.ts` and assert none of `Sparkles`, `Bot`, `Wand`, `shadow`, `uppercase`, `gradient`).
- [ ] **Step 2: Run to see them fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the files, then `npm test` and `npm run build`.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: assistant panel and nav item`

### Task 7: Settings › App › Assistant

**Files:**
- Modify: `frontend/src/components/settings/sections.ts` (`SectionId` gains `'assistant'`; group `Access` becomes `App`)
- Create: `frontend/src/pages/settings/AssistantPage.tsx`, `frontend/src/components/settings/AssistantSettingsForm.tsx`
- Modify: `frontend/src/pages/settings/settingsRoute.tsx`
- Test: `frontend/src/components/settings/AssistantSettingsForm.test.tsx`, `frontend/src/pages/SettingsPage.test.tsx` (the group name)

**Interfaces:**
- Consumes: `getAssistantSettings`, `putAssistantSettings`, `clearAllChats`, `getSettings().runners`, `useSettings().setDirty`, `useAssistant().reload`.
- Produces: `AssistantPage` (a `SectionPage` titled `Assistant`, help `A chat that reads this project and acts on it through the app's own screens. These settings apply to every project.`) holding `AssistantSettingsForm({ value, runners, onSaved, onDirtyChange })`. Fields:
  - **Assistant runner**: a `select` with `Off` and every runner; batch runners disabled as `<name> (batch)`, agy runners disabled as `<name> (agy comes in A1c)`; no help text. When `runner` is set and `runner_ok` is false: crimson `The runner <name> cannot be used. Pick another.`
  - **New chats start in**: `Approval` or `Yolo` radio.
  - **Tool calls per message**: number input 1 to 30 (refuse Save outside it with `Between 1 and 30.`).
  - **What it can do**: a table, columns `What`, `In Approval`, `In Yolo`, one switch per row: `Read` (switch on and disabled; project status, Needs you, lines, runs, characters, glossary, Setup proposals, style guide; Runs / Runs), `Run control` (`run_control`; start, pause, resume and stop runs, prepare, Re-check QC; Asks / Runs), `Setup and names` (`setup_names`; name speakers, proposals, glossary, characters, VNDB import; Asks / Runs), `Line repair` (`line_repair`; re-translate, auto-fix, Dismiss, Fix punctuation; Asks / Runs, asks on a line you reviewed or approved), `Line edit and approve` (`line_edit`; change a translation, approve a line; Always asks / Always asks), `Try a prompt` (`try_prompt`; Prompt Studio Try it, writes nothing; Runs / Runs), `Spot-check` (`spot_check`; draw a sample, report what is left; Asks / Runs); then a `Never` row: `Launch, Dump by playing, install and uninstall, the token, API keys, the LAN switch, prompt template saves, text box and parser settings, new projects, game paths, extracting scripts, Spot-check verdicts.`
  - `Save` (primary) and `Saved` status; a 422 shows the server's `detail`; dirty state goes to `onDirtyChange` (the Settings leave guard); after a save `reload()` so the nav item follows.
  - **Chats**: `Chats are stored per project on the server.` and danger `Clear every project's chat` with an inline confirm (`Clear` / `Keep`); afterwards `Cleared <n> messages.`; a 409 shows `A turn is running in a project. Stop it first.`
- [ ] **Step 1: Write the failing tests**: `lists runners with batch and agy disabled`; `Off saves runner null`; `save sends the whole block and reports Saved`; `tool calls outside 1 to 30 cannot be saved`; `Read switch is on and cannot be turned off`; `each group switch is saved`; `a gone runner shows the cannot-be-used note`; `editing marks the section dirty and saving clears it`; `a 422 shows the server's detail`; `clear every project's chat asks, then says how many`; `clear all 409 says to stop the turn first`; `SettingsPage.test`: `the last group is App with Assistant and Host and access`.
- [ ] **Step 2: Run to see them fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `npm test`, `npm run build`, `npm run lint`.** Expected: PASS (lint: no new warnings).
- [ ] **Step 5: Commit** `feat: assistant settings section`

### Task 8: End-to-end smoke and the docs

**Files:**
- Modify: `frontend/e2e/fake_openai.py` (answer a `tools` request: one `search_lines` call, then text with `#<id>`), `frontend/e2e/seed.py` (an `api` runner pointing at the fake, set as the assistant runner), `frontend/e2e/smoke.spec.ts` (or a new `assistant.spec.ts`)
- Modify: `AGENTS.md`, `docs/superpowers/plans/2026-10-23-master-plan.md` (A1b status line, the delta contract from Task 1, the known limits below)

**Interfaces:** consumes everything above; no new production code unless the smoke finds a defect (fix it in the owning task's file).

- [ ] **Step 1: Write the smoke**: open a seeded project, click `Assistant`, type `find line 1`, see a tool row `Search lines · ...` and an answer with a `#id` link, click the link and land on All lines with that line open; reload, the panel is still open and the chat is still there; toggle `Yolo` and back; Clear with confirm; the chat is empty. Run it in Light and Dark (the theme spec's pattern).
- [ ] **Step 2: Run it.** Run: `cd frontend && npm run e2e`. Expected: PASS (4 or more specs).
- [ ] **Step 3: Update the docs.** AGENTS.md: A1b done-or-awaiting-field-check, test counts, the next part A1c; known limits: the panel does not poll while idle (another device's turn shows on the next navigation or open), Esc closes only from inside the panel, agy runners are disabled in the slot until A1c.
- [ ] **Step 4: Run everything.** Run: `cd backend && .venv/bin/python -m pytest -q` and `cd frontend && npm test && npm run build && npm run lint && npm run e2e`. Expected: PASS.
- [ ] **Step 5: Commit** `test: assistant panel smoke and A1b docs`

---

## Field check (after the merge question, with the owner)

A1a and A1b together, on dc5 from the owner's Windows server, Chrome DevTools MCP, both themes; the owner gives the token URL and picks the `api` runner for the assistant slot (it must support tool calling). The branch must reach the Windows box first: ask the owner how (they pull, or a push they approve). The spec's Done-when script: on All lines with #1478 selected ask why it is in Needs you (answer uses History); ask to name speakers without a character (dc5 has none, so expect the 409 `no speakers to name` as a tool error, which is itself a check) and to run one file with review; see the cards in Approval, Run them, see the job on Run and Logs; switch to Yolo and repeat a small action with no card; ask for a line edit in Yolo and get a card with the reason, then Cancel it; Stop a turn; Clear the chat. From the Mac over the LAN: no host action is offered and the switch rule holds. Any write to dc5 is undone or reported (field-check hygiene).

## Decisions this plan makes where the spec is silent (flag any the owner dislikes)

- Backend change in A1b: the delta resends a card row that is running or settled in that window, and adds `last_id` (SQLite restarts ids after a Clear, so the cursor needs a reset rule); rows carry the tool's `label`; read tools get short sentence-case summaries (`2 found`).
- The chat state lives in `ProjectShell`, so a turn's end clears the nav dot on any page; no polling while idle.
- A tool row paired with a card is hidden; the card carries the outcome.
- An ochre "waiting for you" dot on the nav item while a card is pending.
- `Continue` button on the tool-limit row (sends `continue`).
- Esc closes the panel only when focus is inside it.
- Agy runners are listed but disabled in the slot until A1c; the agy notice from the spec lands with A1c.
- `Chats` in Settings shows a sentence and the clear-all button, no per-project counts (no route counts them).
