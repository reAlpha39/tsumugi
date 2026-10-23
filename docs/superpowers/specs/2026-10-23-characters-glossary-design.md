# Characters, Glossary and VNDB Import in the Draft (M2a)

**Design Specification**
**Date:** 2026-10-23
**Status:** Draft, awaiting owner approval
**Extends:** `2026-10-21-game-translator-design.md` (the "v1 spec") sections 3 (Character, GlossaryEntry), 4.2 (export), 5.4, 5.5 and 7 (Settings, and its paragraph on VNDB). Everything not mentioned here stays as the v1 spec says. This is part M2a of `docs/superpowers/plans/2026-10-23-master-plan.md`. On 2026-10-23 the owner asked to merge the VNDB import into this part, so characters can be added automatically and by hand in one place.

---

## 1. Intent

Let the translator know who the characters are and what the recurring terms mean, so every draft chunk carries the right English names and glossary, and the patch shows English speaker names in the game. Characters come in two ways that work together: imported automatically from VNDB, and added or edited by hand.

**Why:** the draft prompt already has `{{characters}}` and `{{glossary}}`, but both are empty (`pipeline.py` fills them with `""`). The D.C.5 field check (2026-10-23) showed what that costs: names romanized differently from scene to scene, with nothing to keep them the same across 3,500 lines. The owner wants character names to come from VNDB, and to be able to correct and extend them by hand.

### 1.1 Goals

1. Characters and glossary entries can be added, edited and deleted in Settings, by any session.
2. Characters can also be imported from VNDB for the project's visual novel, and updated from VNDB later without losing anything the owner typed.
3. A speaker tag in the scripts resolves to at most one character, and every line records which one.
4. Each chunk's prompt lists the profiles of the characters in it and the glossary entries whose term appears in it.
5. Export writes a character's English name as the speaker, where the character has one.
6. Existing projects (D.C.5) gain the new tables the next time they open, with no data lost.

### 1.2 Non-goals

- Proposals from an agent and the Setup screen (M2d).
- The `GLOSSARY_CONSISTENCY` QC rule (M2e).
- The character card in the All lines inspector (with M2b, History).
- Anything from VNDB beyond a visual novel's characters: releases, traits, tags, images, relations, user lists. No VNDB login.
- A VNDB field in the New project form. The same search is available in Settings.
- Translating the speaker labels inside the prompt's `lines` and `history`.
- Fuzzy matching of names, and automatic re-drafting of lines already drafted.

### 1.3 Anti-goals (failure even if it technically works)

- A speaker tag that resolves to two characters, or lines left pointing at a character that no longer has that tag.
- A name or note the owner typed being overwritten by a VNDB update: the editor must record which fields the owner set (`user_edited_fields`) from the first save.
- VNDB spoilers reaching the database, the prompt or the screen: spoiler text in descriptions, and the spoiler value of `sex` and `gender`.
- A family name shared by two characters being given to one of them, so lines are attributed to the wrong person.
- A VNDB outage or slow reply blocking the app, a run, or manual editing.
- VNDB text rendered as HTML, or an empty or malformed name written into a game script.
- A prompt that balloons because one character has a page-long description.
- Any change to how the draft stage, QC or export treat lines that have no character.

---

## 2. Decided

### 2.1 Data

`Character` and `GlossaryEntry` are as in the v1 spec section 3, with these rules:

- `Character.name_jp` is required, trimmed and unique. `aliases` is a list of trimmed, non-empty, distinct strings. A character's **keys** are `name_jp` and its aliases. A key belongs to one character: saving a character with a key that another character holds fails with 409 and names that character.
- `name_en`, `gender`, `notes` and `personality_prompt` may be empty. `name_en` may not contain `[`, `]` or a line break (422), because it is written into scripts. `vndb_char_id` is set only by the import and is unique when set.
- `user_edited_fields` lists the fields the owner changed through the editor (`name_jp`, `name_en`, `aliases`, `gender`, `notes`, `personality_prompt`). The editor adds to it on every save and never removes from it. The import never writes it.
- `GlossaryEntry.source_term` is required, trimmed and unique. `target_term` is required. `category` is `location`, `item`, `concept` or `other`.
- `Line.character_id` stays a plain integer column with no foreign key: SQLite cannot add one to an existing table, and projects already exist. The application keeps it consistent (2.2).
- The tables are created by `open_db` (`create_all`) the next time a project opens. No migration step, no change to existing rows.

### 2.2 Resolving speakers

- A line's `speaker_raw` is compared, exactly as stored, with the keys of every character. A match sets `Line.character_id`. No speaker, or no match, leaves it null.
- A resolve pass sets `character_id` for all lines. It runs after an import or re-import of scripts, and inside the same transaction as any character create, update or delete and any VNDB import. A deleted character's lines go back to null.
- Editing an alias therefore takes effect on every line at once, with no job to run.

### 2.3 Settings

Two sections on the project's Settings screen, in the style of the runner editor: plain tables, no cards, no shadows, no all-caps, no emoji. Any session may edit them (they are not host-only, like runners).

- **Characters.**
  - **VNDB** row at the top: a search box ("Title or v<id>") with a Search button, and the results as a plain list (title, original title, release date, each with "Use this"). Once a novel is linked the row shows its id as a link to `vndb.org/<id>` and an "Import characters" button (labelled "Update from VNDB" after the first import). After an import it shows one plain sentence with the counts (2.4).
  - The table. Columns: Japanese name, English name, Gender, Aliases (comma-separated), Notes, Speaking style, and the number of lines resolved to it. A character with no English name shows the plain sentence "No English name yet" in its row.
  - Below the table, **Speakers without a character** lists each distinct `speaker_raw` that no character holds, with its line count, most lines first. Each row has "Add as character" (creates a character whose Japanese name and only key is that tag) and a choice of existing characters to "Add as alias of".
- **Glossary.** Columns: Japanese term, English term, Category, Notes. Add, edit and delete like the runner rows.
- One plain sentence under both: "Characters and terms apply to chunks sent from now on. Lines already drafted keep their text until you draft them again."

### 2.4 VNDB import

Reads only, through the public Kana API (`https://api.vndb.org/kana`), which needs no authentication. The host makes the calls; a LAN session triggers them through the app. Treat every response as untrusted (v1 spec section 8).

- **Link.** The project's `vndb_id` (`v` and digits) names the novel. The search box accepts a title, which calls `POST /vn` with `["search", "=", <title>]`, fields `title, alttitle, released`, 10 results; or a `v<id>`, which looks that novel up by id.
- **Fetch.** `POST /character` with `["vn", "=", ["id", "=", <id>]]`, fields `name, original, aliases, description, sex, gender`, 100 per page, following `more` for at most 10 pages. Every character is imported, whatever its role: an `appears` character can still speak in the scripts (D.C.5 lists 6 of its 18 characters that way).
- **Request rules.** HTTPS only, 10 second timeout, a `User-Agent` that names this app, JSON in and out. A 429 reads "VNDB is busy, try again in a minute". Any other failure, an invalid body or an oversize reply reads "Could not reach VNDB". The import is one transaction: on failure nothing is saved.
- **Mapping.**

  | Character field | From VNDB |
  | :--- | :--- |
  | `vndb_char_id` | `id` |
  | `name_jp` | `original`, trimmed. A character with no `original`, or whose `original` an earlier imported character already has, is skipped (D.C.5 lists 白河 灯莉 twice). |
  | `name_en` | `name`, as VNDB writes it. |
  | `aliases` | VNDB `aliases` that contain a Japanese character; plus the parts of `original` split on spaces (family and given name) and `original` with its spaces removed. |
  | `gender` | the first (non-spoiler) value of `gender`, else of `sex`: `m` male, `f` female, `o` non-binary, `a` ambiguous, `b` both, `n` none; empty when null. The second value is never read. |
  | `notes` | `description` cleaned (below). |
  | `personality_prompt` | not from VNDB; left alone. |

- **Cleaning a description.** Remove `[spoiler]…[/spoiler]` blocks together with their content. Turn `[url=…]text[/url]` into `text`. Remove any other bracketed formatting code and keep its content. Collapse whitespace. Names are cut to 200 characters and descriptions to 5,000. Everything is stored and shown as plain text.
- **Ambiguous keys.** A name part (family or given name) that two or more imported characters share is added to none of them, so lines are never attributed by guess. The count is over the characters actually imported, after duplicates are skipped. In D.C.5 that leaves 八坂 and 常坂 (each shared by two sisters or siblings) with no owner, while 白河 and 灯莉 resolve. A generated key that a character already holds (by hand or from an earlier import) is not added. Those speakers stay in "Speakers without a character" for the owner to place.
- **Matching on an update.** By `vndb_char_id`. A character the owner added by hand whose `name_jp` equals a VNDB `original` and that has no `vndb_char_id` is linked to it instead of duplicated. Anything else is added.
- **What an update may change.** Only the fields not listed in `user_edited_fields`, and aliases are only added, never removed. A character that has since disappeared from VNDB, and every hand-made character, is left alone. Nothing is ever deleted by an import.
- **Result.** The reply and the sentence under the VNDB row give the counts: added, updated, linked to an existing character, skipped (no Japanese name, or a name already taken), keys left out as ambiguous, and lines newly resolved.

### 2.5 The prompt

The text used to find names and terms is the chunk's source with its ruby hints (`《…》`) and `[[Tn]]` placeholders removed, so `杉《すぎ》並《なみ》` matches `杉並`. Call it the **plain source**.

- **`{{characters}}`** holds a character when either:
  - it is the resolved character of any line in the chunk or in its history; or
  - one of its keys, at least two characters long, appears in the chunk's plain source (a name used in narration, or by someone else in dialogue).
  - Order: speakers in the chunk (most lines first), then history speakers, then characters only mentioned. At most 25 per chunk.
  - One line each: `- <name_jp> → <name_en> (<gender>): <notes>. Speaks like: <personality_prompt>`. Empty parts are left out. A character without an English name is written `- <name_jp> (no English name yet)`. Notes are cut to 300 characters.
- **`{{glossary}}`** holds every entry whose `source_term` appears in the chunk's plain source (history and preview excluded), one per line as `source → target (notes)`, in order of first appearance.
- When a block would be empty its value is `(none)`.
- `lines` and `history` keep `speaker` as the script's own tag. The characters block is what maps the tag to an English name.
- Both blocks are read from the database for each chunk sent. An edit made during a run applies from the next chunk; chunks already sent are not redone.

### 2.6 Export

- For a line whose `character_id` is set and whose character has a non-blank `name_en`, the exported speaker is that `name_en`. Every other line exports its original speaker, as today.
- `.ks`: through the speaker setting (v1 spec 4.2). `.scn`: the entry's `name`.
- **Risk to check in the game.** Whether D.C.5 shows the English name correctly and nothing else keys off the original `name` (voice lookups, the backlog) is unknown. The field check on D.C.5 decides. If the game breaks, `.scn` export keeps the original speaker (one guard in the export) and this section is updated.

### 2.7 API

Under `/api/projects/{slug}`:

- `GET` and `POST /characters`; `PATCH` and `DELETE /characters/{id}`; `GET /speakers` (the speakers without a character, with counts).
- `GET` and `POST /glossary`; `PATCH` and `DELETE /glossary/{id}`.
- `GET /vndb/search?q=` (a title or `v<id>`, at most 100 characters) and `POST /vndb/import` (body `{"vndb_id": "v123"}`; without a body it re-uses the project's `vndb_id`).

Bodies are validated with pydantic. Errors: 404 for an unknown id, 409 for a key or `source_term` already taken or an import with no linked novel, 422 for an invalid value or a malformed `vndb_id`, 502 for a VNDB failure (with the messages in 2.4).

### 2.8 Testing

Following the v1 spec's testing section. No test reaches the network: VNDB is served by a mock transport, as the API runner's tests do.

- Resolve pass: exact match, no match, a key held by two characters refused, an alias change re-resolves, a delete clears.
- Prompt: characters chosen by speaker, history and mention (with ruby hints in the source), the 25 cap and its order, notes cut at 300, glossary matching and order, `(none)` when empty.
- Export: `.ks` and `.scn` speaker replaced, blank `name_en` keeps the original, `[`, `]` and line breaks refused.
- VNDB, with a fixture that is a trimmed copy of D.C.5's real response (`v36687`): search by title and by id; paging with `more`; every role imported; a duplicate `original` skipped; the field mapping; a description with spoiler, url and other codes cleaned; spoiler `sex` and `gender` values never stored; an ambiguous family name given to nobody; a hand-made character linked and not duplicated; an update that keeps `user_edited_fields` and never removes an alias or a character; a 429, a 5xx, a timeout and an invalid body each leaving the database unchanged.
- API validation and status codes; `open_db` on a database made before this part creates the tables and keeps its data.
- UI: both editors, the VNDB row (search, use, import, the result sentence), and the Speakers without a character list with its two actions.

---

## 3. Left to the Builder

- Table layout, column widths and the exact wording of validation messages.
- How the resolve pass is written (one statement per character or one pass over the lines) and any index it needs.
- Where the line counts in the Characters table come from.
- The exact list of VNDB formatting codes to clean: the spec names `[spoiler]` and `[url]`; check the site's formatting guide (`vndb.org/d9`) when building.
- **D.C.5's VNDB data** (checked on 2026-10-23 against the public API): the novel is `v36687`, "D.C.5 ~Da Capo 5~", released 2023-01-27. It has 18 characters (1 main, 5 primary, 6 side, 6 appears), all with a Japanese name. VNDB writes names family-first (`Kujou Souma`). Japanese aliases exist (`いっちゃん`, `雪姉`, `白河 あいか`) next to Latin ones. Descriptions use only `[url=…]` and `[spoiler]`.
- **D.C.5's real speaker tags** were not looked at (the session that could read them had expired). The plan starts with a read-only count of D.C.5's distinct speaker tags and checks the rules in 2.2 and 2.4 against them (tags such as `？？？`, two names in one tag, tags that are a family name only).
- This is the largest part. The plan may run it in two phases with a checkpoint between them: (A) data, editors, prompt and export; (B) VNDB.

---

## 4. Decision Log

**Owner's decisions (2026-10-23):** character names will come from VNDB; the work is cut into smaller parts and this one goes first; the VNDB import is merged into this part so characters can be added automatically and manually together.

**Assistant's calls (check these):**

- Keys are `name_jp` plus aliases, each held by one character, matched exactly.
- `character_id` has no foreign key, and is kept consistent by resolving inside the same transaction as every character write.
- A character is included in a prompt when it speaks in the chunk or its history, or its name appears in the chunk. The cap of 25, the notes cut at 300 characters and the two-character minimum for a mention key are starting values.
- Names and terms are matched on the source with ruby hints removed, because D.C.5 splits names across ruby (`杉《すぎ》並《なみ》`).
- Empty blocks say `(none)`. The speaker labels inside `lines` and `history` stay Japanese.
- Nothing is re-drafted automatically; the owner uses `include_drafted`.
- `name_en` may not hold `[`, `]` or a line break. Editing is open to any session, not host-only.
- "Speakers without a character" is the manual way to create characters; the VNDB import is the automatic one.
- VNDB: every role is imported, including `appears`; `name_en` is VNDB's romanized `name` as written, which is family-first (the style guide decides the order the draft uses, and the owner edits `name_en` to match); only Japanese-script aliases are imported; family and given names become aliases unless shared; spoiler text and spoiler `sex` and `gender` are dropped; an update never deletes or overwrites an owner edit; the limits (10 pages, 10 second timeout, 200 and 5,000 characters) are starting values.
- `.scn` export falls back to the original speaker if the in-game check fails.
