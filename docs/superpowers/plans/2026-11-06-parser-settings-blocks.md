# Parser settings as blocks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Settings > Text box shows the parser settings as one block per stored key, with an Add setting menu and Edit as JSON, instead of a bare JSON box.

**Architecture:** One schema file (`parserKeys.ts`) lists every key the form knows; pure functions in `parserForm.ts` check JSON for the form, find empty values and map a save error to its key. `ParserBlocks` renders the blocks and their controls from a config object; `ParserSection` (moved out of `TextBoxPage.tsx`) holds the draft, the form/JSON mode, the menu, Detect speakers and Save. A backend test ties the schema to `ks_parser._CHECKS`.

**Tech Stack:** React, TypeScript, Tailwind, vitest, Testing Library, Playwright; Python pytest for the coverage test.

**Spec:** `docs/superpowers/specs/2026-11-06-parser-settings-blocks-design.md` (mockup `docs/superpowers/specs/assets/2026-11-06-parser-blocks-mockup.html`, open it in a browser).

## Global Constraints

- Branch `feat/parser-blocks` in the worktree `/Users/spica/code/oss/game-translator-judge`. Every subagent on sonnet. Do not push or merge.
- Tests first; each new rule or branch gets a passing and a failing test.
- UI must not look AI-generated: no gradients, no shadows except the Add setting menu (a popover), no emoji, robot or sparkle icons, no all-caps labels; sentence case; IBM Plex Sans (Plex Sans JP for Japanese); flat cards (10px radius, 1px rule); 6px controls; pills for the when-it-applies marks; Light and Dark through the existing tokens (`bg-surface`, `border-rule`, `text-muted`, `bg-indigo-tint`, `text-indigo`, `border-indigo-line`, `text-crimson`).
- Monospace (`font-mono`) only for key names, tag names and patterns; never for Japanese names.
- All HTTP through `request()` in `frontend/src/services/api.ts` (the section uses `updateProject` and `detectSpeakers` as today).
- The server stays the only validator of values (`ParserConfig.from_dict`); the screen refuses only empty values.
- A save never drops a stored key, shown or not.
- Check both themes at 896 and 1440 px; `e2e/layout.spec.ts` must keep passing apart from the known `log prose stays whole while paths wrap inside a narrow pane` failure.

## Review Focus

1. A project whose stored config holds every key at its default (older saves wrote the full config) shows every key as a block, and Save with no edit sends exactly the stored config back. (Task 3.)
2. The extraction keys (`siglus_const_profile`, `siglus_font`, `siglus_game_font`, `advhd_reader`) never show as blocks and survive a form save; the existing Siglus font tests keep passing. (Task 3.)
3. Removing a block and adding the same key again from the menu gives the default value, not the removed one. (Task 3.)
4. Japanese names with `/`, `・`, full-width letters or spaces (`トモコさん/？？？`, `女子生徒Ａ・Ｂ`, `Female Student A`) come through form, JSON and form again unchanged. (Task 1.)
5. Enter in a chip's input adds the chip and does not save; Escape in the menu closes it and puts focus back on **+ Add setting**. (Tasks 2 and 3.)

---

### Task 1: The schema, the form rules and the coverage test

**Files:**
- Create: `frontend/src/components/settings/parser/parserKeys.ts`
- Create: `frontend/src/components/settings/parser/parserForm.ts`
- Test: `frontend/src/components/settings/parser/parserForm.test.ts`
- Test: `backend/tests/engines/test_parser_keys_schema.py`

**Interfaces:**
- Produces:
  ```ts
  export type ParserControl = 'toggle' | 'tags' | 'names' | 'pairs' | 'pattern' | 'tagAttr' | 'object'
  export type ParserGroupId = 'messages' | 'speakers' | 'writing' | 'choices'
  export interface ParserGroup { id: ParserGroupId; label: string; when: 'reimport' | 'build' }
  export interface ParserKeySpec {
    key: string; label: string; help: string; group: ParserGroupId; control: ParserControl
    defaultValue: unknown; defaultWords: string; addLabel?: string  // addLabel: the chip input's button, "+ Tag"
  }
  export const PARSER_GROUPS: readonly ParserGroup[]
  export const PARSER_KEYS: readonly ParserKeySpec[]          // in this order; blocks and menu follow it
  export const EXTRACTION_KEYS: readonly string[]
  export const DEFAULTS_SENTENCE: string
  export function specFor(key: string): ParserKeySpec | undefined
  // parserForm.ts
  export function formProblem(config: Record<string, unknown>): string | null
  export function emptyProblems(config: Record<string, unknown>): Record<string, string>
  export function keyFromSaveError(message: string | null): string | null
  ```

The schema, exactly (`when` comes from the group):

| Group (`label`, `when`) | key | label | help | control | defaultValue | defaultWords | addLabel |
|---|---|---|---|---|---|---|---|
| messages (`Messages`, reimport) | `boundary_tags` | Message ends | Tags that end a message. | tags | `['p','cm','er']` | p, cm, er | + Tag |
| | `blank_line_ends_message` | Blank line ends a message | For scripts with no end tag between messages. | toggle | `false` | off | |
| | `skip_blocks` | Skipped blocks | Code between these tags is never read. | pairs | `[['iscript','endscript'],['macro','endmacro']]` | iscript … endscript, macro … endmacro | + Pair |
| speakers (`Speakers`, reimport) | `speaker_pattern` | Speaker in the text | A pattern; group 1 is the name. | pattern | `'^【(.+?)】'` | ^【(.+?)】 | |
| | `speaker_tag` | Speaker tag | The tag and attribute that name the speaker. | tagAttr | `null` | none | |
| | `speaker_tag_pattern` | Speaker tag name | A pattern on a tag's own name, as in [【澪】]. | pattern | `null` | none | |
| writing (`Writing speakers back`, build) | `speaker_tag_export` | Write English into the speaker tag | Off when the game looks the character up by this name. | toggle | `true` | on | |
| | `speaker_tag_shown_after_slash` | Write the shown name after a slash | 莉愛 becomes 莉愛/Ria. Wins over the switch above. | toggle | `false` | off | |
| | `speaker_tag_keep` | Names never written | Speakers the game hides; they stay as written. | names | `[]` | none | + Name |
| choices (`Choices and text`, reimport) | `choice_pairs` | Choice tags | The text between these tags is a choice. | pairs | `[['link','endlink']]` | link … endlink | + Pair |
| | `text_attrs` | Text attributes | Tag attributes that hold text to translate. | tags | `[]` | none | + Attribute |
| | `tag_classes` | Ruby tag class | Opens the JSON editor; it is an object. | object | `{keep:['voice','wait','playse','font','resetfont','l','p'], reflow:['r'], ruby:['ruby']}` | ruby | |

`EXTRACTION_KEYS = ['siglus_const_profile', 'siglus_font', 'siglus_game_font', 'advhd_reader']`. `DEFAULTS_SENTENCE = 'Messages end at p, cm or er; a speaker is read from 【name】 at the start of a line; choices are link … endlink.'`

`formProblem` returns null when the form can show the config, else the first reason, checked in `PARSER_KEYS` order after unknown keys:
- a key in neither `PARSER_KEYS` nor `EXTRACTION_KEYS`: `unknown parser_config key: <key>`
- toggle not boolean: `<key> must be on or off`
- tags/names not an array of strings: `<key> must be a list of names`
- pairs not an array of two-string arrays: `<key> must be a list of pairs`
- pattern not a string or null: `<key> must be text`
- tagAttr not null and not a string with exactly one `.`: `<key> must be "tag.attribute"`
- object not a plain object: `<key> must be an object`

`emptyProblems` returns, per key, `Fill in or remove the empty value.` for: an empty string in a tags/names list, a pair with an empty side, a tagAttr with an empty side (`'Talk.'`, `'.name'`, `'.'`), and `speaker_pattern` as `''` (an empty pattern would match every line). `keyFromSaveError` returns the key from `… parser_config key: <key>` (`unknown` or `invalid value for`), else null.

- [ ] **Step 1: Write the failing tests** in `parserForm.test.ts`:
  - `formProblem` is null for `{}`, for daunyasan's `{blank_line_ends_message: true, speaker_tag: 'Talk.name', speaker_tag_export: false, speaker_tag_shown_after_slash: true, speaker_tag_keep: ['心の声']}`, for a config holding every key at its `defaultValue` plus `siglus_font: 'ＭＳ ゴシック'`, and for `speaker_tag_keep: ['トモコさん/？？？', '女子生徒Ａ・Ｂ', 'Female Student A']` (and `JSON.parse(JSON.stringify(c))` of it equals it).
  - each reason above, one case each, e.g. `formProblem({speaker_tag_keep: '心の声'})` is `'speaker_tag_keep must be a list of names'`, `formProblem({speaker_tag: 'Talk'})` is `'speaker_tag must be "tag.attribute"'`, `formProblem({bogus: 1})` is `'unknown parser_config key: bogus'`.
  - `emptyProblems({boundary_tags: ['p', ''], skip_blocks: [['a', '']], speaker_tag: 'Talk.', speaker_pattern: ''})` has those four keys; `emptyProblems` of daunyasan's config is `{}`.
  - `keyFromSaveError('invalid value for parser_config key: speaker_pattern')` is `'speaker_pattern'`; `'unknown parser_config key: bogus'` gives `'bogus'`; `'Could not save.'` and `null` give null.
  - `PARSER_KEYS.map(k => k.key)` has no duplicates and every `group` is in `PARSER_GROUPS`.
- [ ] **Step 2: Write the failing backend test** `test_parser_keys_schema.py`: read `frontend/src/components/settings/parser/parserKeys.ts` (path from `Path(__file__).parents[3]`), collect `key: '<name>'` from `PARSER_KEYS` and the names in `EXTRACTION_KEYS`; `test_every_parser_key_has_a_block_or_is_an_extraction_key` asserts that set equals `set(ks_parser._CHECKS)`, failing with the missing or extra names.
- [ ] **Step 3: Run** `cd frontend && npx vitest run src/components/settings/parser` and `cd backend && .venv/bin/python -m pytest tests/engines/test_parser_keys_schema.py -v` — Expected: FAIL (modules missing).
- [ ] **Step 4: Implement** `parserKeys.ts` and `parserForm.ts` with the table and rules above.
- [ ] **Step 5: Run** both commands — Expected: PASS.
- [ ] **Step 6: Commit** — `git commit -m "feat: the parser keys schema and its form rules"`

### Task 2: The blocks and their controls

**Files:**
- Create: `frontend/src/components/settings/parser/ParserBlocks.tsx`
- Create: `frontend/src/components/settings/parser/blockControls.tsx`
- Test: `frontend/src/components/settings/parser/ParserBlocks.test.tsx`

**Interfaces:**
- Consumes: `PARSER_KEYS`, `PARSER_GROUPS`, `specFor`, `EXTRACTION_KEYS` (Task 1).
- Produces:
  ```tsx
  export function ParserBlocks(props: {
    config: Record<string, unknown>
    problems: Record<string, string>          // shown under the block, field ruled text-crimson
    onChange: (next: Record<string, unknown>) => void   // a new object; never mutates config
    onEditJson: () => void                    // the tag_classes block's "Edit as JSON" link
  }): JSX.Element
  ```

One block per key of `config` that has a spec, in `PARSER_KEYS` order (extraction and unknown keys are not rendered). Layout per the mockup: a grid of label column (label `font-medium`; `Default: <defaultWords>` muted 12px; key name muted 11px mono), the control, the pill (`After a re-import` on `bg-paper border-rule text-muted`, `On the next Build` on `bg-indigo-tint border-indigo-line text-indigo`), and the × button (aria-label and title `Remove, back to the default`), which calls `onChange` without that key. Below `xl` the control moves to its own row under the label. Controls:
- toggle: `<input type="checkbox" className="accent-indigo-solid">` labelled `On`, aria-label = the block label.
- tags/names: chips (pill, × aria-label `Remove <value>`), then a button with `addLabel` that shows a small input; Enter adds the trimmed text (ignored when empty or already present) and keeps the input open for the next; Escape closes it; Enter must not submit or save anything.
- pairs: a chip `start … end` per pair with ×; `+ Pair` shows two inputs (aria-labels `Start tag`, `End tag`); Enter in the second adds.
- pattern: a `font-mono` text input, aria-label = label; an empty input stores `null` for `speaker_tag_pattern` and `''` for `speaker_pattern` (which `emptyProblems` then refuses); any other text is stored as typed, and the server refuses a bad one.
- tagAttr: two `font-mono` inputs (aria-labels `Tag`, `Attribute`) joined by `.`; stores `'<tag>.<attr>'`.
- object: a one-line summary, `ruby: ` and `tag_classes.ruby` joined with `, ` (`ruby: ruby, rb`), or `custom` when there is no `ruby` list, and a link-styled button `Edit as JSON` calling `onEditJson`.

- [ ] **Step 1: Write the failing tests:**
  - daunyasan's five keys render as five blocks in schema order, each with its pill text (`After a re-import` for the first two, `On the next Build` for the rest), and `siglus_font` in the config renders nothing.
  - × on `speaker_tag_keep` calls `onChange` with the config minus that key.
  - the toggle flips `speaker_tag_export` to `true`.
  - `+ Name`, type `女子生徒Ａ・Ｂ`, Enter: `onChange` gets `speaker_tag_keep: ['心の声', '女子生徒Ａ・Ｂ']`, and a surrounding `<form onSubmit={submit}>` in the test never sees `submit` called; Enter on an empty input or a name already present calls nothing.
  - `Remove 心の声` gives `speaker_tag_keep: []`.
  - `+ Pair` on `skip_blocks`, `iscript`/`endscript`, Enter: the pair is appended.
  - editing `Attribute` to `id` gives `speaker_tag: 'Talk.id'`.
  - a `problems` entry shows its text under that block.
  - a `tag_classes` block shows `ruby: ruby` and its `Edit as JSON` calls `onEditJson`.
- [ ] **Step 2: Run** `cd frontend && npx vitest run src/components/settings/parser/ParserBlocks.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement** both files.
- [ ] **Step 4: Run** the test, then `npm run build && npm run lint` — Expected: PASS (lint: only the three existing warnings).
- [ ] **Step 5: Commit** — `git commit -m "feat: show the parser settings as blocks"`

### Task 3: The section: menu, Edit as JSON, Save and Detect speakers

**Files:**
- Create: `frontend/src/components/settings/parser/ParserSection.tsx` (today's `ParserSection`, `DetectSpeakers`, `REGION_SETTINGS` and `regionChanges` move here from `TextBoxPage.tsx`)
- Create: `frontend/src/components/settings/parser/AddSettingMenu.tsx`
- Modify: `frontend/src/pages/settings/TextBoxPage.tsx` (import `ParserSection`; keep its props `project`, `onSaved`, `onDirtyChange` and the `key={parserKey}` remount)
- Test: `frontend/src/components/settings/parser/ParserSection.test.tsx`, `frontend/src/pages/settings/TextBoxPage.test.tsx`

**Interfaces:**
- Consumes: Task 1's schema and rules, Task 2's `ParserBlocks`.
- Produces: `ParserSection({project, onSaved, onDirtyChange})` as today; `AddSettingMenu({config, onAdd: (key: string) => void, onEditJson: () => void})`.

Behaviour (spec sections "The blocks", "The Add setting menu", "Validation and Save", "Edit as JSON"):
- State: `draft` (the config object), `mode` (`'form'` on open), `text` (the JSON box), the saved copy for `regionChanges`. Dirty = `JSON.stringify(draft)` (form) or `text` (JSON) against the last saved copy, through `useBaseline`.
- Header: title `Parser`, then `+ Add setting` (hidden in JSON mode), then `Edit as JSON` / `Edit as form`.
- Menu: the one element with `shadow` (use `shadow-lg`); `role="menu"`, `aria-label="Add a parser setting"`, `menuitem`s; groups in `PARSER_GROUPS` order with their pills; per item the label, help and `Default: <defaultWords>`; keys already in `draft` are left out, and an empty group says `All are added.`; arrows move, Enter or click adds, Escape or a click outside closes and focuses the button. Adding sets `draft[key] = structuredClone(defaultValue)` (for `speaker_tag` the value `'.'` so both fields show empty) and focuses the new block's first control; adding `tag_classes` switches to JSON with it added.
- Footer with blocks: `Everything else uses the defaults.`, `DetectSpeakers` (as today, shown when `project.reads_ks`), and `SaveRow` (`Save parser`, the re-import note as today). With no block: `Every setting uses its default.` (bold) + `DEFAULTS_SENTENCE` + ` Add a setting to change one.`, `DetectSpeakers`, and Save disabled until dirty.
- Save (form): `emptyProblems(draft)` non-empty → show them on the blocks, `state.fail('Fill in or remove the empty values first.')`, send nothing. Else send `draft` (it already holds the hidden keys, which were never removed from it). On a refusal, `keyFromSaveError(state.error)` names the block that gets the message. On success, `draft` and `text` become the saved config.
- Save (JSON): as today (`parseEditor`).
- To JSON: `text = JSON.stringify(draft, null, 2)`. To form: parse `text` (today's two messages for bad JSON or a non-object), then `formProblem`; a reason keeps the card in JSON and shows under the box; else `draft = parsed`.
- Detect speakers' Apply: merges its keys into `draft` (form) or into the parsed `text` (JSON, today's rule), then saves once.

- [ ] **Step 1: Update the existing tests** in `TextBoxPage.test.tsx` that type into the `Parser settings` box: each first clicks `Edit as JSON`. `a kirikiri project keeps the parser fields` now expects the `+ Add setting` button instead of the box. Run them — Expected: FAIL (no button yet).
- [ ] **Step 2: Write the failing tests** in `ParserSection.test.tsx` (mock `updateProject` / `detectSpeakers` with `vi.spyOn(api, …)`, as `TextBoxPage.test.tsx` does):
  - the menu lists the keys not in daunyasan's config, says `All are added.` under `Writing speakers back`, and choosing `Message ends` adds a block showing `p`, `cm`, `er`.
  - remove `speaker_tag_keep`, then add it from the menu: the block holds no name (Review Focus 3).
  - Escape closes the menu and focus is on `+ Add setting`; ArrowDown then Enter adds the second listed item (Review Focus 5).
  - a config with every key at its default plus `siglus_font`: twelve blocks; Save with no edit sends exactly that config (Review Focus 1, 2).
  - Save after a toggle sends `draft` with `siglus_const_profile` and `siglus_font` unchanged (Review Focus 2).
  - an empty chip value refuses the save, shows `Fill in or remove the empty value.` on its block and calls nothing.
  - a 422 `invalid value for parser_config key: speaker_pattern` shows under the `Speaker in the text` block.
  - Edit as JSON shows the unsaved toggle in the text; editing the text and going back shows the edit in the blocks; `{"speaker_tag_keep": "x"}` keeps the card in JSON with `speaker_tag_keep must be a list of names`; text `{` keeps it there with `The parser settings are not valid JSON.`
  - adding `Ruby tag class` switches to JSON with `tag_classes` in the text.
  - `{}` shows `Every setting uses its default.` and the defaults sentence, and Save is disabled.
  - Detect speakers' Apply in form mode saves `draft` merged with the found keys once.
  - the page is dirty after a block edit and clean after Save.
- [ ] **Step 3: Run** `cd frontend && npx vitest run src/components/settings/parser src/pages/settings/TextBoxPage.test.tsx` — Expected: FAIL.
- [ ] **Step 4: Implement**, keeping `TextBoxPage.tsx` to the page frame and the two other sections.
- [ ] **Step 5: Run** `cd frontend && npm test && npm run build && npm run lint` — Expected: PASS (lint: the three existing warnings).
- [ ] **Step 6: Commit** — `git commit -m "feat: add, remove and save parser settings as blocks, with JSON behind a switch"`

### Task 4: Layout check and hand-off

**Files:**
- Modify: `frontend/e2e/layout.spec.ts`
- Modify: `AGENTS.md` (the part under "Built, field check outstanding"; the Frontend paragraph names `components/settings/parser/`), `docs/superpowers/plans/2026-10-23-master-plan.md` (the part's entry), `docs/known-limits.md` (one line: patterns are checked by the server only, so a pattern Python refuses shows its error after Save, under its block)

- [ ] **Step 1: Write the e2e test** `parser blocks and the add setting menu fit at both widths and themes`: give the `layout` project a parser config through `PATCH /api/projects/layout` (`{"parser_config": {"speaker_tag": "Talk.name", "speaker_tag_export": false, "speaker_tag_shown_after_slash": true, "speaker_tag_keep": ["心の声", "女子生徒Ａ・Ｂ"]}}`, restoring the old config at the end), open `/p/layout/settings/text-box`, and for Light and Dark at 896 and 1440 px: four blocks visible, no horizontal scroll (`scrollWidth - clientWidth <= 2`), open `+ Add setting` and the menu's bounding box sits inside the viewport.
- [ ] **Step 2: Run** `cd frontend && npm run build && npx playwright test e2e/layout.spec.ts` — Expected: PASS apart from the known `log prose` failure; look at the four screenshots against the mockup.
- [ ] **Step 3: Run the full suites** — `cd backend && .venv/bin/python -m pytest -n auto`; `cd frontend && npm test && npm run build && npm run lint && npm run e2e` — record the counts.
- [ ] **Step 4: Write the docs**, with this field check on `daunyasan`: Settings > Text box shows its five blocks; remove `speaker_tag_keep`, Save, Build, and `心の声/Inner Voice` is written again; add it back from the menu with `心の声`, Save, Build, and `心の声` stays; Edit as JSON and back; a new Kirikiri project shows the empty state; Light and Dark at 896 and 1440 px.
- [ ] **Step 5: Commit** — `git commit -m "docs: record the parser blocks and their field check"`
