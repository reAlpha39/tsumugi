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
5. Export writes a character's speaker name as the speaker when it is set, else its English given name, else its full English name; a character with none of them keeps the original speaker.
6. Existing projects (D.C.5) gain the new tables the next time they open, with no data lost.
7. A speaker tag no character holds gets an English name automatically when a draft run starts, so its name box is translated too (2.9).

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
- `name_en`, `family_en`, `given_en`, `speaker_en`, `gender`, `notes` and `personality_prompt` may be empty. The four English name fields (`name_en`, `family_en`, `given_en`, `speaker_en`) may not contain `[`, `]`, `【`, `】` or a line break (422; a line break here includes U+0085, U+2028 and U+2029 and the vertical tab and form feed), because they are written into scripts or the prompt (`【` and `】` frame the speaker on a line, and one inside a name would end it early). `vndb_char_id` is set only by the import and is unique when set.
- `family_en` and `given_en` are the two parts of the English name, and `name_en` is the full name the prompt uses: family then given, joined by one space (`Kujou` and `Souma` give `Kujou Souma`; with one part empty, the other alone). The server keeps the three in step. A write that carries a part sets the parts (a part left out keeps its stored value) and rebuilds `name_en`, and a `name_en` in the same write is ignored. On create, a part given as an empty string counts as not given (so `{"name_en": "Rin", "family_en": "", "given_en": ""}` keeps `Rin`); on update, an empty part is a supplied empty part and clears that part. A write that carries only `name_en` stores it, rejoined from the derived parts with one space, and derives the parts: exactly two space-separated parts in both `name_en` and `name_jp` give family and given in that order; anything else puts the whole name in `given_en` and leaves `family_en` empty. A `name_en` equal to the stored one changes nothing. A project database made before the parts existed gets them once, by that same derivation, the next time it opens. A database made by the first speaker-name build keeps no stale speaker name: when it opens, a `speaker_en` that equals the given name and is not in `user_edited_fields` is cleared (the export is unchanged at that moment, and the given name then drives it).
- `speaker_en` is the short name the game's name box shows (2.6). When it is empty, export uses `given_en`. D.C.5's speaker tags are given names, so most characters never need it.
- `user_edited_fields` lists the fields the owner changed through the editor (`name_jp`, `name_en`, `family_en`, `given_en`, `speaker_en`, `aliases`, `gender`, `notes`, `personality_prompt`). The editor adds to it on every save and never removes from it; a field the server derives itself (`name_en` from the parts, or the parts from `name_en`) is not listed, and an edit to any one of the three English name fields protects all three from the import (2.4). The import never writes it.
- `GlossaryEntry.source_term` is required, trimmed and unique. `target_term` is required. `category` is `location`, `item`, `concept` or `other`.
- `Line.character_id` stays a plain integer column with no foreign key: SQLite cannot add one to an existing table, and projects already exist. The application keeps it consistent (2.2).
- `auto_named` is true for a character the draft's naming step created (2.9) and false for every other. A save that changes `name_jp` or any English name field sets it to false, and so does a VNDB update that writes the English name fields. Creating a character through the API or the editor never sets it. The column is added to an older database with false in every row.
- The tables are created by `open_db` (`create_all`) the next time a project opens. No migration step, no change to existing rows.

### 2.2 Resolving speakers

- A line's `speaker_raw`, after trimming the whitespace around it (space, tab and U+3000), is compared exactly with the keys of every character. The editor trims keys the same way, so a tag such as `【リン　】` can be held. `speaker_raw` itself stays as extracted. A match sets `Line.character_id`. No speaker, or no match, leaves it null.
- The Speakers list (2.3) shows the trimmed tag, and lines whose tags trim to the same text count together.
- A resolve pass sets `character_id` for all lines. It runs after an import or re-import of scripts, and inside the same transaction as any character create, update or delete and any VNDB import. A deleted character's lines go back to null.
- Editing an alias therefore takes effect on every line at once, with no job to run.

### 2.3 Settings

Two sections on the project's Settings screen, in the style of the runner editor: plain tables, no cards, no shadows, no all-caps, no emoji. Any session may edit them (they are not host-only, like runners).

- **Characters.**
  - **VNDB** row at the top: a search box ("Title or v<id>") with a Search button, and the results as a plain list (title, original title, release date, each with "Use this"). Once a novel is linked the row shows its id as a link to `vndb.org/<id>` and an "Import characters" button (labelled "Update from VNDB" after the first import). After an import it shows one plain sentence with the counts (2.4), for example "Added 12, updated 3, linked 1, skipped 1, 2 names left out as ambiguous, 40 lines now have a character."
  - The table. Columns: Japanese name, Family name, Given name, Speaker name, Gender, Aliases (comma-separated) and the number of lines resolved to it. Family name and Given name are the English parts; the editor sends the parts and the server builds the full English name. Notes and Speaking style are labelled text areas on a second line of each row, not columns. A character with no English name (both parts empty) shows the plain sentence "No English name yet" in its row. A character the draft named (`auto_named`) shows the plain note "Named automatically" in its row until its name is changed. Under the table, one plain sentence: "Family name and Given name make the full English name, family first, that the prompt uses. Speaker name is the name shown in the game's name box. When it is empty, the Given name is used."
  - Below the table, **Speakers without a character** lists each distinct `speaker_raw` that no character holds, with its line count, most lines first. Each row has "Add as character" (creates a character whose Japanese name and only key is that tag) and a choice of existing characters to "Add as alias of".
- **Glossary.** Columns: Japanese, English, Category, Notes. Add, edit and delete like the runner rows.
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
  | `name_jp` | `original`, trimmed. A character with no `original`, or whose `original` another character already holds as a key, is skipped (see Result; D.C.5 lists 白河 灯莉 twice). |
  | `name_en`, `family_en`, `given_en` | `name`, without `[`, `]`, `【`, `】` and line breaks (the characters 2.1 refuses). VNDB has no family or given field, only the one `name`, so the parts come from the space: when `original` and `name` each split on spaces (U+3000 too) into exactly two parts, `family_en` and `given_en` are the parts of `name` in that order (VNDB writes both family-first: `Kujou Souma` and `玖星 創眞` give `Kujou` and `Souma`); otherwise `family_en` is empty and `given_en` is the whole name (`Suginami`, `Charles Maroth`). `name_en` is the two joined. An update sets all three only when none of them is in `user_edited_fields`; if the owner changed any one of them the import leaves all three alone. |
  | `speaker_en` | not from VNDB, left alone: export falls back to `given_en` (2.6). |
  | `aliases` | VNDB `aliases` that contain a Japanese character; plus the parts of `original` split on spaces (family and given name) and `original` with its spaces removed. |
  | `gender` | the first (non-spoiler) value of `gender`, else of `sex`: `m` male, `f` female, `o` non-binary, `a` ambiguous, `b` both, `n` none; empty when null. The second value is never read. |
  | `notes` | `description` cleaned (below). |
  | `personality_prompt` | not from VNDB; left alone. |

- **Cleaning a description.** Remove `[spoiler]…[/spoiler]` blocks together with their content. Turn `[url=…]text[/url]` into `text`. Remove any other bracketed formatting code and keep its content. Collapse whitespace. Names are cut to 200 characters and descriptions to 5,000. Everything is stored and shown as plain text.
- **Ambiguous keys.** The rule covers every key the import generates, not only name parts: the name parts (family and given name), the joined form, and the Japanese-script VNDB aliases. A generated key that two or more imported characters would each add goes to none of them, so lines are never attributed by guess. The count is over the characters actually imported, after duplicates are skipped. In D.C.5 that leaves 八坂 and 常坂 (each shared by two sisters or siblings) with no owner, while 白河 and 灯莉 resolve. A character's whole name (`name_jp`) beats another character's generated key: the key is not added to the other character. A key the character already holds is neither added nor counted; a key another character already holds (by hand or from an earlier import) is not added, and is counted. Those speakers stay in "Speakers without a character" for the owner to place.
  - **Limitation.** If VNDB later adds a second character with the same family name, the first character keeps the key it was given, because an import never removes an alias. The owner can remove it in the editor.
- **Matching on an update.** By `vndb_char_id`. A character the owner added by hand whose `name_jp` equals a VNDB `original` and that has no `vndb_char_id` is linked to it instead of duplicated. Anything else is added.
- **What an update may change.** Only the fields not listed in `user_edited_fields`, and aliases are only added, never removed. A character that has since disappeared from VNDB, and every hand-made character, is left alone. Nothing is ever deleted by an import.
- **Result.** The reply and the sentence under the VNDB row give these counts:
  - `added`: new characters.
  - `linked`: hand-made characters now tied to a VNDB id. One that also changed is counted here, not in `updated`.
  - `updated`: characters matched by VNDB id where a field or an alias changed.
  - `skipped`: characters with no `original`, and characters whose `original` is a key of an existing character (other than the one they match) or the `name_jp` of an earlier kept one.
  - `ambiguous_keys`: each shared key once, plus each key refused because another character holds it.
  - `lines_resolved`: lines newly resolved.
  - An id VNDB does not know is stored as the project's `vndb_id` and answers zero counts.
  - A character the owner deleted by hand is added again on the next import, because nothing matches its VNDB id any more.

### 2.5 The prompt

The text used to find names and terms is the chunk's source with its ruby hints (`《…》`) and `[[Tn]]` placeholders removed, so `杉《すぎ》並《なみ》` matches `杉並`. Call it the **plain source**.

- **`{{characters}}`** holds a character when either:
  - it is the resolved character of any line in the chunk or in its history; or
  - one of its keys, at least two characters long, appears in the chunk's plain source (a name used in narration, or by someone else in dialogue).
  - Order: speakers in the chunk (most lines first), then history speakers, then characters only mentioned. At most 25 per chunk.
  - One line each: `- <name_jp> → <name_en> (<gender>): <notes>. Speaks like: <personality_prompt>`. Empty parts are left out. A character without an English name is written `- <name_jp> (no English name yet)`. Notes and speaking style are each cut to 300 characters.
- **`{{glossary}}`** holds every entry whose `source_term` appears in the chunk's plain source (history and preview excluded), one per line as `source → target (notes)`, in order of first appearance. Notes are cut to 300 characters.
- **One line each.** Notes, speaking style, glossary notes, names (`name_jp`), gender and glossary terms are flattened to one line (line breaks and runs of spaces become one space; a cut to 300 applies to the flattened text), so text from VNDB or the owner cannot start a second entry. Matching uses the stored term, not the flattened one.
- When a block would be empty its value is `(none)`.
- `lines` and `history` keep `speaker` as the script's own tag. The characters block is what maps the tag to an English name.
- Both blocks are read from the database for each chunk sent. An edit made during a run applies from the next chunk; chunks already sent are not redone. That includes the chunk's own lines: their `character_id` is read from the database when the chunk is built, not from when the job selected them.

### 2.6 Export

- For a line whose `character_id` is set, the exported speaker is the character's `speaker_en` when it is non-blank, else its `given_en`, else its `name_en` (stripped each time; the first non-blank one wins). Every other line exports its original speaker, as today.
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

- Resolve pass: exact match after trimming the tag, no match, a key with an inner space not matched by a tag without it, a key held by two characters refused, an alias change re-resolves, a delete clears.
- Prompt: characters chosen by speaker, history and mention (with ruby hints in the source), the 25 cap and its order, notes, speaking style and glossary notes cut at 300, names, gender and terms kept on one line, a chunk's own lines resolved as of the chunk, glossary matching and order, `(none)` when empty.
- Export: `.ks` (tag form and the `【】` form) and `.scn` speaker replaced; `speaker_en` wins over `given_en`, a blank `speaker_en` falls back to `given_en`, then to `name_en`, and all blank keeps the original; `[`, `]`, `【`, `】` and line breaks refused in all four English name fields; the parts and `name_en` stay in step on create and update (parts win over a `name_en` in the same write; a `name_en` alone derives the parts).
- VNDB, with a fixture that is a trimmed copy of D.C.5's real response (`v36687`): search by title and by id; paging with `more`; every role imported; a duplicate `original` skipped; the field mapping; a description with spoiler, url and other codes cleaned; spoiler `sex` and `gender` values never stored; an ambiguous family name given to nobody; a hand-made character linked and not duplicated; an update that keeps `user_edited_fields` and never removes an alias or a character; a 429, a 5xx, a timeout and an invalid body each leaving the database unchanged.
- API validation and status codes; `open_db` on a database made before this part creates the tables and keeps its data, and on one whose `character` table lacks `speaker_en`, `family_en` or `given_en` adds the columns, keeps its rows and fills the name parts once from `name_en` and `name_jp`.
- Naming speakers (2.9): the tags chosen (trimmed, no character, in order, capped at 40), the request (numbered tags cut to 80 characters, two examples each, the known names ranked so those a tag or its examples mention come first, style guide), cleaning and skipping of replies (a reply of only question marks written with ASCII marks before it is compared with the tag), the retry events of the naming call, the characters created (fields, `auto_named`, lines resolved), a runner error or a stop leaving the run going, no extra call when nothing needs a name, and the chunks of the same run already seeing the new characters in the prompt.
- UI: both editors, the VNDB row (search, use, import, the result sentence), and the Speakers without a character list with its two actions.

### 2.9 Naming speakers in a draft run

- **When.** A draft run, after it has selected its lines and before it sends the first chunk, looks at the speaker tags of the selected lines (trimmed as in 2.2) that no character holds. If there are none, nothing extra happens and no extra call is made.
- **The call.** For up to 40 of those tags (in order of first appearance; the rest are not asked, and the log says how many: "N more speakers have no character; add them in Settings.", because a UI run selects only untranslated lines and so does not ask for them again) it makes one extra call to the stage's runner, in the same numbered form the chunks use (the tags are numbered 1 to n and the reply is one JSON object from number to name). The request has the tags (each cut to 80 characters in the request; the character keeps the whole tag) with two short example lines each (plain source, cut to 60 characters), the languages, the project's style guide when it is set, and the Japanese and English names of the existing characters, at most 40, so a label like `放送の杉並` can follow `杉並`. The names are ranked before the cut: a character with an English name and a key (`name_jp` or an alias) of at least two characters that occurs in a tag or in its example lines comes first, then the others, each group by id, so a long cast never pushes the name a label refers to out of the request. It asks for a short English name of one to three words for the game's name box: romanize a person's name, translate a description (`少女` is `Girl`), and answer a label of only question marks with ASCII question marks (`？？？` is `???`).
- **The result.** A reply is used when it is non-empty after cleaning (the characters 2.1 refuses removed, whitespace collapsed, cut to 40 characters) and different from the tag. A cleaned reply made only of `?` or `？` is first written as the same number of ASCII `?`, before the comparison, so a full-width `？？？` echoed back still gets a character named `???` (the largest group in D.C.5 is such a label) while an ASCII `???` tag answered with `???` gets none. Each one creates a character: `name_jp` the tag, `given_en` and `name_en` the name, `family_en` and `speaker_en` empty, `auto_named` true, `user_edited_fields` empty. The resolve pass then runs, so the chunks of the same run already see these characters in `{{characters}}` (2.5), and export writes the name. A tag that gained a character in the meantime is skipped. One log line says "Named N speakers: 少女 → Girl, …" with the pairs in the event data.
- **Best effort.** A runner error, an unreadable reply, or a Stop sent before the call, never fails the run: the log says "Could not name N speakers (the reason). Drafting goes on." and the chunks follow. A retry the runner makes during the call is logged as a chunk's retry is (a `retry` event written at once, so the log shows the wait). A tag the reply left out stays without a character; a later run asks for it again only when its lines are selected again (a run selects untranslated lines, or drafted ones with `include_drafted`), and the owner can add it in Settings.
- **Not done.** Existing characters are never renamed, and there is no setting to turn it off; the owner edits or deletes a wrong name in Settings, where `auto_named` marks it.
- **Known limit.** The names are guesses. If the owner imports from VNDB after a run named given-name tags, the VNDB character is still added, but its generated key equal to such a tag is refused (2.4: the key stays with the auto-named character and counts in `ambiguous_keys`), so the lines stay with the auto-named character. Deleting the auto-named character and importing again fixes it; importing before drafting avoids it. A VNDB character whose whole `original` equals an auto-named tag is linked to that character instead, as 2.4 links a hand-made one (an auto-named character has no `vndb_char_id` either): VNDB's names replace the guess and `auto_named` becomes false.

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

**Owner's decisions (2026-10-23):** character names will come from VNDB; the work is cut into smaller parts and this one goes first; the VNDB import is merged into this part so characters can be added automatically and manually together. After the D.C.5 field check: names in the prompt are family-first as VNDB writes them, and the name box shows the given name, so a character gets a separate `speaker_en` field used for export. Then: the English name is shown and edited as two boxes, Family name and Given name, and the speaker name defaults to the given name. Then: a speaker with no character is named automatically when a draft run starts, and marked so the owner can review it.

**Assistant's calls (check these):**

- Keys are `name_jp` plus aliases, each held by one character, matched exactly.
- `character_id` has no foreign key, and is kept consistent by resolving inside the same transaction as every character write.
- A character is included in a prompt when it speaks in the chunk or its history, or its name appears in the chunk. The cap of 25, the cut at 300 characters (notes, speaking style and glossary notes) and the two-character minimum for a mention key are starting values.
- Names and terms are matched on the source with ruby hints removed, because D.C.5 splits names across ruby (`杉《すぎ》並《なみ》`).
- Empty blocks say `(none)`. The speaker labels inside `lines` and `history` stay Japanese.
- Nothing is re-drafted automatically; the owner uses `include_drafted`.
- `name_en` may not hold `[`, `]`, `【`, `】` or a line break: the `【】` speaker form would end early on export, and the VNDB import strips the same set. Editing is open to any session, not host-only.
- A speaker tag is compared after trimming the space, tab and U+3000 around it, because the editor trims keys and `【リン　】` could otherwise never be given a character. The stored `speaker_raw` is not changed.
- The ambiguous-key rule covers every generated key (name parts, the joined form, Japanese-script aliases), and a `name_jp` beats another character's generated key. If VNDB later adds a second character with a shared family name, the first keeps the key (aliases are never removed); the owner removes it by hand.
- The VNDB result sentence says "names left out as ambiguous", because the count is of keys, not only name parts. Each count has one unit (2.4 Result). An id VNDB does not know is stored and answers zeros. A character the owner deleted is added again on the next import.
- Names, gender and glossary terms are flattened to one line in the prompt, and speaking style and glossary notes are cut to 300 like notes, because VNDB text is untrusted and the prompt goes to an LLM. Matching still uses the stored glossary term.
- A chunk's own lines use the current `character_id`, so "an edit applies from the next chunk" is true for the chunk's own speakers too.
- Notes and Speaking style are text areas on a second line of each character row, not table columns.
- "Speakers without a character" is the manual way to create characters; the VNDB import is the automatic one.
- VNDB: every role is imported, including `appears`; `name_en` is VNDB's romanized `name` as written, which is family-first (the style guide decides the order the draft uses, and the owner edits `name_en` to match); only Japanese-script aliases are imported; family and given names become aliases unless shared; spoiler text and spoiler `sex` and `gender` are dropped; an update never deletes or overwrites an owner edit; the limits (10 pages, 10 second timeout, 200 and 5,000 characters) are starting values.
- `.scn` export falls back to the original speaker if the in-game check fails.
- Naming speakers (assistant's calls after the owner's decision above): the call reuses the runners' numbered-id reply form, so no runner or reply parser changes; it runs once per draft run before the chunks, because the chunks then see the new characters; it is best effort and never fails a run; the cap of 40 tags, two examples of 60 characters, a tag cut to 80 characters in the request and a name of at most 40 characters are starting values; there is no off switch (YAGNI, the mark and the log are the review); an owner-made or VNDB character is never touched; the "named automatically" mark is cleared by the owner's first name edit and by a VNDB update of the name fields.
- Naming speakers, after the whole-branch review: the known names are ranked before the cut of 40 (those a tag or its examples mention first, then by id), because a cast longer than 40 in VNDB order could otherwise drop the one name a label refers to; a reply of only question marks is written with ASCII `?` before the comparison with the tag, because `？？？` is the largest label in D.C.5 and a model that keeps it as it is would otherwise never get it a character and be asked again whenever its lines are selected again (for example by a run that includes drafted lines); tags beyond the cap are reported as having no character, because a UI run does not ask for them again.
- `family_en`, `given_en` and `speaker_en` (assistant's calls after the owner's decisions above): VNDB's character has no family or given field, only one `name` and one `original`, so the parts come from the space, trusted only when `name` and `original` both have exactly two parts (a different count means they do not line up part for part, as `Charles Maroth` against `シャルル・マロース`); everything else goes whole into `given_en`, so the speaker default is then the full name. `name_en` stays stored and is rebuilt from the parts, so the prompt, the export fall-back and the existing API keep working. The speaker name is no longer filled from VNDB, because it defaults to the given name. An owner edit to any of the three English name fields protects all three from the import (so VNDB's spelling never replaces the owner's, in the prompt or the name box). The prompt keeps using `name_en` only, since the model handles a full name well and the speaker label is never translated. Known limit: a Western name written in katakana with a space, given name first (`シャルル マロース`), is split family-first and shows the wrong part as the given name until the owner edits it.
