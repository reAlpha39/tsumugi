# History and diff (M2b)

**Design Specification**
**Date:** 2026-10-25
**Status:** Built (field-checked on D.C.5, 2026-10-25)
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`: Revision and AiResponse in section 3, All lines and Needs you in section 7). Everything not mentioned here stays as the v1 spec says. The part's place in the plan is M2b in `docs/superpowers/plans/2026-10-23-master-plan.md`; the reason it comes first is the G1 section there.

---

## 1. Intent

3,556 lines of D.C.5 were accepted with nobody looking. The v1 spec requires that every accepted line can be audited: who wrote it, which stage changed it, and why. The data is already stored (`Revision` holds each text, `AiResponse` holds each action and note), but the only trace of it today is the latest note: an icon with a tooltip in each grid row, and text in Needs you, where an accepted line never appears. M2b makes that data visible for any line, and it builds the inspector that M2c (Spot-check) reuses.

### 1.1 Goals

1. Any line, accepted or not, can be opened to show its history: each stage that touched it, who did it, when, what it did, why, and what the text changed from and to.
2. The history opens from All lines, beside the grid, without leaving the grid.
3. The speaker's character card is shown next to the line.
4. Needs you shows the same history in place of its plain notes.

### 1.2 Non-goals

- Recording approvals. `approve` only changes a status and writes no row; the timeline shows what produced the text, not who clicked Approve.
- Restoring an old revision. The v1 spec says the text "can be restored"; that is a later part.
- Comparing any two revisions. Each entry is compared with the one before it.
- The scene context lines and the QC issue list that the v1 spec sketches for the inspector. The grid's state cell already marks QC issues, and Needs you keeps its own context. Add them if M2c wants them.
- Any change to what a run writes. Stages that do not exist yet (review, fluency, auto-fix) will appear in the timeline when they write rows.
- Editing from the inspector. It is read-only; editing and approving stay in the grid.

### 1.3 Anti-goals

- A history that disagrees with the stored rows: a missing entry, a wrong order, or a diff against the wrong text.
- A diff that shows raw script tags where the grid shows `[[Tn]]` chips.
- A pane that makes the grid hard to use: lost focus, lost scroll position, or broken hotkeys.
- Colour as the only mark of a change in the diff.
- Any write to the database from these reads.

---

## 2. Decided

### 2.1 The history endpoint

`GET /api/projects/{slug}/lines/{line_id}/history` returns `{ "entries": [...] }`, newest first. It is a new endpoint beside `detail`, `approve` and `retranslate`, which are all `/lines/{line_id}/...`. A missing line is a 404 as in the other routes. It only reads.

An entry is `{ stage, author, action, note, text, created_at }`:

- One entry per `AiResponse` row. If it has a `revision_id`, that revision supplies `text`; otherwise `text` is null (a `kept` or `flagged` result).
- One entry for each `Revision` that no `AiResponse` points at, which today means a human edit. Its `action` is `edited`, or `cleared` when the text is empty (a discard). A revision of any other stage with no response gets `wrote`. `note` is null.
- `text` is the masked view, the same one the grid shows: `mask_translation` against the line's masked source, and the raw text when the source no longer parses (the rule `_views` in `lines.py` already follows). The text is stored raw and unmasked.
- Order is `created_at` descending, ties by newest row first. There is no paging: a line has one entry per stage per run.

The `detail` endpoint stops returning `responses`: history replaces it, and `NeedsDetail` is its only reader. The rest of `detail` is unchanged.

### 2.2 The diff

The look of the diff (struck and underlined words) is replaced by a row diff in 2026-10-25-ui-redesign-design.md section 2.6; the tokenizer and the compare-with-the-older-text idea stay.

The diff is computed in the browser, between an entry's `text` and the `text` of the nearest older entry that has one.

- Tokens: runs of whitespace, `[[Tn]]` placeholders (kept whole), and runs of other characters. A word-level longest-common-subsequence over those tokens is enough; lines are short. No new dependency (`package.json` has none for this).
- An entry with no older text shows its text plainly. An entry whose text equals the older one shows it plainly. An empty `text` (cleared) shows the older text as removed.
- Removed tokens are struck through in the `crimson` token, added tokens are underlined in `moss`, both as `<del>` and `<ins>`. No coloured blocks. Placeholders render as the existing chips (`MaskedText`).

### 2.3 The inspector pane on All lines

A pane to the right of the grid, as in the approved mockup (layout A of the visual companion, `inspector-layout.html`).

- **Active line.** The row last focused or clicked: focus in its textarea or Approve button, or a click anywhere on the row (an orphaned row has no textarea). Alt+Up and Alt+Down move focus to the next row, so the pane follows them. When focus goes elsewhere, for example to the filter bar, the pane keeps its line. The pane holds a copy of the active `LineOut`, not an index or an id to look up: the grid drops its whole cache when the filters change (`useLinePages`) and has no lookup by id. The copy is replaced whenever the grid replaces that line (a save, approve, discard or re-translate), and is frozen once the line leaves the cache, for example after a search that no longer matches it. The pane stays open on the frozen copy; its history is fetched by id and still works. The active row is marked with the `indigo-tint` background and an `indigo` left bar.
- **Open and close.** Hidden until a row is first activated. A close button hides it, and it stays hidden until a row is activated again.
- **Content, top to bottom:** the file, line number and line type; the textbox preview (`MessageWindow`, using the line's `preview` and speaker); the History; the character card. Context lines and the QC list are not shown (1.2).
- **History** is a list, newest first. Each entry has its stage, author and relative time on one line, its note, then its text with the diff. The newest entry has an `indigo` left bar and older entries a grey `rule` bar. An entry with no note shows none. An entry with no text (kept, flagged) shows its action instead, for example "Kept as is".
- **Data.** The pane gets the active line from the grid, so its preview and status are always current. It fetches the history by line id. It fetches again whenever it gets a new copy of the line, not only when the translation or status differs: a re-translate that returns the same text still writes a new revision and response, and that is the case an audit most wants to see. So a save in the grid shows its new `human` entry at once.
- **Docking.** The pane is 340px wide and always sits next to the grid; there is no overlay mode. The grid's columns today are Line 120px, Speaker 120px, Japanese and English (both flexible) and State 170px, with 16px gaps and 16px side padding. While the pane is open the grid hides the Line column, because the pane shows the file and line number (the approved mockup also has no Line column). The two text columns then shrink, down to 200px each, which makes the grid at least 770px wide. A window narrower than about 1320px (the 208px nav rail, the 340px pane and those 770px) makes the grid scroll sideways, header and rows together, so the State column and its Approve button stay reachable; Ctrl+Enter still approves from the English box. These numbers are my estimate; the builder checks them in a browser. No shadow: a `rule` border on the pane's left edge.
- **Structure.** An `aside` labelled "Line inspector". The history is an ordered list. The hotkeys and focus rules of the grid are unchanged, and the pane takes no focus on its own.

### 2.4 The character card

- `LineOut` gains `character_id` (number or null), from `Line.character_id`.
- `AllLinesPage` loads the characters once with the existing characters request and gives them to the pane, which looks the card up by `character_id`. A failed load leaves the card out and the rest of the pane works.
- The card shows the English name (`name_en`), the name box (`speaker_en`) only when it is set, gender, and speaking style (`personality_prompt`). An empty field is left out. A link to the Settings page ("Edit in Settings"); there is no per-character link today.
- Narration, and a speaker tag with no character, show no card.

### 2.5 Needs you

`NeedsDetail` drops the `Note` list under "Why it's here" and gets a separate "History" section below it, using the same list as the pane. It refetches the history whenever it refetches the detail (after a re-translate). Its layout is otherwise unchanged and it gets no character card.

---

## 3. Calls I made

These were not decided by the owner; the owner may overrule them.

- The card gets its data from `character_id` plus the characters list, not from a `character` object on `detail`. The pane already has the line, so a detail call would fetch context and reasons it does not show.
- `responses` leaves `detail`, because nothing reads it once history exists.
- No overlay mode: the pane always docks, the Line column hides while it is open, and a narrow window scrolls the grid sideways. An overlay would cover the State column and Approve button on most laptop windows. Also a close button with no Esc key.
- The pane holds a frozen copy of the line when a filter change removes it from the grid, and refetches history on every new copy of the line.
- Revision-only entries use the actions `edited`, `cleared` and `wrote`.
- The pane is read-only and leaves out context lines and the QC list.
- The link from the card goes to the Settings page, not to a character.

## 4. Left to the builder

File and component names, the exact diff tokenizer, relative-time wording (reuse `relativeTime` from `NeedsDetail` or move it to a shared place), where the active line state lives in the grid, whether the pane scrolls independently of the page, the history entry labels for actions with no text, and the exact column and window widths after trying them. Removing `responses` from `detail` breaks existing uses that the builder updates: `backend/tests/api/test_lines_api.py`, `NeedsYou.test.tsx` and `test/factories.ts`.

## 5. Tests

Written first, each with a passing and a failing case.

- **Backend:** the merge (a response with a revision, a response without, a revision without a response); `edited` and `cleared`; masked text, and raw text when the source no longer parses; order and ties; 404; a read writes nothing; `detail` no longer has `responses`; `character_id` is on every line.
- **Frontend:** the diff (identical, insert, delete, replace, placeholders kept whole, empty text); the history list (newest bar, no-note, no-text, plain first entry); the pane (hidden at first, opens on focus and on click, follows Alt+Up and Alt+Down, keeps the line when focus leaves, keeps a frozen copy after a filter change removes the line, close and re-open, refetch after a save and after a re-translate that returns the same text, Line column hidden while open); the card (set and unset name box, no character, failed load); `NeedsDetail` shows the history and refetches after a re-translate.
- The existing e2e smoke still passes.

## 6. Done when

Any accepted line shows who wrote it, which stage changed it, and why. Checked on D.C.5 with: one line the G1 run accepted (a single draft entry with its note), one of the 138 early re-drafts (two drafts with a diff), one of the 24 hand-reviewed lines (a human entry), an orphaned line, and a narration line (no card).
