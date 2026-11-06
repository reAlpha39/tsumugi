# Parser settings as blocks

2026-11-06. Owner-approved mockup: `assets/2026-11-06-parser-blocks-mockup.html` (three states: a project with five settings, the Add setting menu open, a project with none).

## Why

Settings > Text box shows the Kirikiri parser settings as one JSON text box. Nothing on the screen says which keys exist, what each does, what type it takes, what its default is, or whether it takes effect after a re-import or on the next Build. The owner learns a key from the docs or from a refused save (`unknown parser_config key: …`). The keys added on 2026-11-06 for `daunyasan` (`speaker_tag_shown_after_slash`, `speaker_tag_keep`) made this worse: they only matter on export, and nothing tells the owner that.

## What changes

The Parser card becomes a list of **blocks**, one per key the project stores, plus a menu to add a key. It replaces the JSON box as the default view; the JSON box stays behind **Edit as JSON**.

### The blocks

- One block per stored key, in the order of the schema (below), never two blocks for one key.
- A block shows: the label; `Default: <value>` (one line, plain words); the key name in small monospace; the control for the key's type; a pill saying when it takes effect (`After a re-import`, or `On the next Build` in the indigo tint); and **×**, which removes the block and so returns the key to its default (aria-label and title "Remove, back to the default").
- A key stored with its default value still shows as a block. Stored means held: speaker detection never writes a held key (`detect.py`, spec `2026-11-06-ks-speaker-detection-design.md` section 4), so the screen must not hide or drop one.
- Below the blocks: the existing **Detect speakers** control (its Apply still saves the keys it found, which then show as blocks), and **Save parser** on the right.
- With no block: "Every setting uses its default." followed by the defaults in one sentence ("Messages end at p, cm or er; a speaker is read from 【name】 at the start of a line; choices are link … endlink."), Detect speakers, and Save parser disabled until something changes.

### The Add setting menu

- A button **+ Add setting** in the card header, before **Edit as JSON**, opens a menu (the one element with a shadow, as the design system allows for popovers).
- Grouped as Messages, Speakers, Writing speakers back, Choices and text, each with its pill. Each item: label, one line of help, `Default: …`.
- A key already added is not listed; a group with none left says "All are added." (the mockup's "All three are added." is the same rule with a count, at the builder's choice).
- Choosing an item adds its block with the default value filled in, focused, and the card dirty. Keyboard: the menu is a `menu` with `menuitem`s, arrow keys move, Enter adds, Escape closes and returns focus to the button.
- **Ruby tag class** (`tag_classes`) is listed but opens the JSON editor, because it is an object with no simple control. A stored `tag_classes` shows as a block with its value summarised (`ruby: ruby, rb`) and an **Edit as JSON** link instead of a control.

### Controls by type

| Type | Keys | Control |
|---|---|---|
| on/off | `blank_line_ends_message`, `speaker_tag_export`, `speaker_tag_shown_after_slash` | the app's checkbox (`accent-indigo-solid`) labelled On |
| list of tag names | `boundary_tags`, `text_attrs` | chips with × and **+ Tag** / **+ Attribute** (an input that adds on Enter) |
| list of names | `speaker_tag_keep` | the same chips, **+ Name** |
| list of pairs | `skip_blocks`, `choice_pairs` | one `start … end` chip per pair with ×, **+ Pair** opening two small inputs |
| pattern | `speaker_pattern`, `speaker_tag_pattern` | a monospace text field |
| tag and attribute | `speaker_tag` | two monospace fields joined by `.` |
| object | `tag_classes` | summary plus Edit as JSON (above) |

Chips and fields use monospace for tag names and patterns only; Japanese names (`心の声`) stay in IBM Plex Sans JP.

### Validation and Save

- The server stays the one validator (`ParserConfig.from_dict`). Patterns are Python regular expressions, which a browser `RegExp` does not check the same way, so the screen does not try.
- Before saving, the screen refuses only what is plainly empty: a tag, name or attribute chip with no text, a pair with an empty side, an empty `speaker_tag` side. The refusal shows under that block.
- Save sends the whole `parser_config`: every block's value plus every stored key the blocks do not show (the extraction keys `siglus_const_profile`, `siglus_font`, `siglus_game_font`, `advhd_reader`), unchanged. A save never drops a key it did not show.
- A refused save whose detail names a key (`invalid value for parser_config key: speaker_pattern`) puts the message under that key's block, with the field marked (red rule); any other refusal shows where it does today.
- The re-import note after a save stays as today (`regionChanges`), so changing a `On the next Build` key never asks for a re-import.

### Edit as JSON

- Swaps the blocks for today's JSON box in the same card; the button becomes **Edit as form**.
- Unsaved block edits come along into the JSON, and unsaved JSON comes back into the blocks. Switching never saves.
- Back to the form needs JSON the form can show: an object whose known keys have values of the right type. Otherwise the card stays in JSON and says why under the box ("speaker_tag_keep must be a list of names"). An unknown key keeps the card in JSON too, with the server's word for it.
- The page always opens on the form.

### One schema

- `frontend/src/components/settings/parserKeys.ts` (name at the builder's choice) lists every key the form knows: key, label, help, group, when (`reimport` or `build`), control type, and the default as words. The form, the menu, the empty-state sentence and the JSON check all read it.
- A backend test reads that file and fails when a key in `ks_parser._CHECKS` is in neither the schema nor the list of extraction keys the form leaves alone. A new parser key cannot land without its block.

### Where the card shows

Unchanged: the Parser card shows for every engine it shows for today, and BGI and Artemis keep their one-line note. The Siglus message font section keeps writing `siglus_font` beside it; the blocks never show the extraction keys.

## Changed after the field check (2026-11-07)

The owner removed the card's second heading ("Parser settings"), the line "Everything else uses the defaults." and the Edit as JSON item at the foot of the Add setting menu. The Edit as JSON link beside + Add setting stays.

## Not in this part

- Detecting which speaker names a game hides (`speaker_tag_keep` stays the owner's list).
- Encrypting `patch.xp3` with a game's XOR key so no DLL is needed.
- A live pattern tester against sample lines.

## Checks

- vitest: add from the menu (listed keys hidden, group "All are added."), remove with × (back to default, card dirty), each control type edits its value, Save sends the blocks plus the hidden keys, a key-named refusal lands under its block, Edit as JSON round trip with unsaved edits both ways, invalid JSON keeps the card in JSON, the empty state, Detect speakers' Apply adds blocks.
- Backend: the schema coverage test, failing when a `_CHECKS` key is missing.
- e2e `layout.spec.ts`: Settings > Text box with the blocks and with the menu open, Light and Dark, 896 and 1440 px, no horizontal scroll, the menu inside the viewport.
- Field check on the owner's box: `daunyasan` shows its five blocks; remove `speaker_tag_keep`, save, Build, and `心の声/Inner Voice` is written again; add it back the same way; Edit as JSON and back; a new Kirikiri project shows the empty state.
