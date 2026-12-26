# Artemis `.ast` scripts read and written in our own Python

Date: 2026-12-26. Status: approved by the owner the same day, and again after the in-game test added the text rules in
decision B and a second review tightened B and D.

## Problem

Artemis is the last engine that uses VNTextPatch. The tool rewrites every message of a script, so one translated line is
enough to change all the others in the same script. Measured on the Windows box on 2026-12-26, on copies: each `.ast`
with text was written with nothing changed, the way our export does it, and compared with a real Lua interpreter.

| | Aibeya 3 | Toshiue Kanojo 2 |
|---|---|---|
| Scripts changed, of those written | 42 of 42 | 32 of 32 |
| Messages that lose their last line break (`{"rt2"}`) | 6,457 of 6,457 | 7,761 of 7,761 |
| A full-width space lost at the end of a message | none | 1 |
| Any other changed value, name, command, voice or label | none | none |

No visible text is lost, so this is milder than in BGI, AdvHD and Yu-ris. Five lines of `toshi_08` looked the same in game
with and without the last break, and so did the phone chat, where the game measures the height of the text.

Writing a test marker into every text also worked: all 14,218 landed in the right message, in two rounds, and nothing
else changed. Unusual text did not work:

- **A `[word]` in a translation becomes a game command instead of text.** Our check after writing uses the same tool, so
  it sees nothing wrong. On screen the word is gone: `Here is [world] and the rest.` shows as `Here is  and the rest.`
- **A row that starts with `$` is not shown at all.** The engine calculates it instead. `$500 for that?` left an empty
  text box, and a second row `$5 + 3 …` was missing. A long line that wraps in front of a price does this too. Our check
  sees nothing wrong here either.
- A `\`, a space at the end, or `[two words]` refuses the Build. For a text ending in `\` the tool even writes a script
  Lua cannot load, but the check catches it. An empty row and a space at the start are refused too, but the app removes
  both before the export.
- `toshi_19.ast` cannot be read at all, because it holds the word `true` (`hide=true`, ten times), which the tool does
  not know. The script is sound: Python reads it and finds 125 lines.

## Goal

Extraction, import and Build of an Artemis game no longer call VNTextPatch. Entries, line numbers and hashes stay the
same. A build changes only what we translated, and checks each script against its source before it finishes. The first
name of a speaker never changes. The `scenario/*.lua` path stays as it is.

## What was proven, and what was not

- **Reading.** A throwaway reader gives the same entries as VNTextPatch for all 14,218 lines in 74 scripts, and none for
  the 18 stubs. It takes under a second for both games. It also reads all 67 scripts of Real Eroge Situation 2.
- **Writing.** With each line's own Japanese written again, all 93 scripts decode the same, and 90 are the same bytes
  (the other three hold the `[[…]]` texts below). With test text in every second message (7,192, with quotes, `\`,
  brackets, empty rows, font tags and English names), all 75 scripts decoded in Lua exactly as meant, and nothing else
  changed. VNTextPatch read the same result from the 74 it can open.
- **How the format writes `"` and `\`.** An `.ast` is a Lua program: the game loads it with `e:include`, and both exes
  hold Lua 5.1. So `\"` and `\\` work as in any Lua string. The scripts themselves write a text with `"` as `[[…]]`
  (seven times, all in Aibeya 3). No script holds a `\`, and no name holds either character.
- **In the game.** See "In-game test".
- **Not proven:** choices, because neither test game has one in the layout VNTextPatch reads, and a font tag on its whole
  way from the database into a script (six messages have one).

### In-game test

Done on 2026-12-26 in a copy of Toshiue Kanojo 2 with an empty save folder, with scripts from the throwaway writer.

| Tested | On screen |
|---|---|
| Normal lines, two rows, the last break kept | right |
| A name with `"`, a name with `\` | right, in the name box and in the backlog |
| In the message box: `\` in a text and at its end, `[world]`, `[two words]`, `"`, `{ }`, `]]`, `--`, `%`, `@`, `;` | right |
| `é ū ♥ — … “ ” ☆ ～` | right |
| A font tag (`toshi_20`), a voiced line, `toshi_19` | right, the voice itself was not listened to |
| The phone chat | readable, on the hero's side, but words break in the middle: the bubble is narrower than our rows |
| A row or a name that starts with `$` | **the row is gone, the name shows as `0`**; one space in front fixes the row (not tried on a name) |
| A tab, a zero-width space (U+200B), a word joiner (U+2060) | **drawn as a box** |

## Decisions

### A. One reader for import, writer and check: `engines/artemis/ast_script.py`

- One walk gives the entries and the places their text is stored, so the two cannot drift apart.
- Entries equal today's JSON, in the same order: choices first, then the message with its names. The message is trimmed
  at both ends, full-width spaces included; a choice is not.
- It accepts quoted and `[[…]]` strings, numbers, `true`, `false`, `nil`, and keys written as `name=`, `[1]=` or
  `["name"]=`. In a quoted string only `\"` and `\\` are accepted. That covers all 160 scripts on the box.
- Anything else makes that script unreadable, named with its line: a comment, another escape, the same key written
  twice in a table, names that stand after their text, a file that is not UTF-8 or starts with a byte-order mark, or an `astver`
  other than 2.0.
- `lua_scenario.py` is not touched or merged with it.

### B. The writer replaces only the translated pieces

- It swaps the pieces of a translated message and the second name. Every other byte stays, including the last line
  break and the names, voices and commands of untranslated lines.
- Rows are separated by `{"rt2"}`, as in the source. A row that is empty after its `《…》` is dropped is left out.
- Only a tag the source line had (`[T0]` in the translation) becomes a game command, copied from the source. `[Tn]` counts
  the `exfont` commands of the line, as `markup.py` does today. Every other
  bracket is text. This ends the silent fault above. `from_plain` joins tags and text into one string, so the `.ast`
  writer gets its own step, and `from_plain` stays as it is for `scenario/*.lua`.
- Text, names and choices go into `"…"` with `\"` and `\\`.
- One step turns a translation into its final strings, and both the writer and the check use its result. Last in that
  step, each string of a text, a name or a choice gets these rules: invisible format characters (Unicode class Cf, such
  as a zero-width space) are dropped, a tab becomes a space, and a string that starts with `$` gets one space in front.
  Any other control character (class Cc) refuses the build and names the line.
  Added after the final review: the variation marks (U+FE00 to U+FE0F) are dropped too, and the line and paragraph
  separators (U+2028, U+2029) become a space.
- The space for `$` is on purpose. Writing the `$` as `$'$'` also shows it in the text box, but the save list joins all
  strings of a message into one, and there it would show as typed or break the text.
- A translation with nothing left after its `《…》` is dropped is not written. The line keeps its Japanese text and name
  and is logged.
- The rows of a translated choice are joined with a space, because a choice is one string.

### C. Names

- The rules stay: the first name is never written, a second name is added or replaced, and one without English stays in
  Japanese and is logged.
- The first name lies outside every edit, so its bytes cannot change.
- A name with `"` or `\` no longer refuses the build.

### D. Every build checks its own output

After writing, each script is read back and compared with its source, without using the writer's own list of edits. The
build is refused with the script's name unless:

- each translated message holds exactly the intended pieces, compared as text or command, never joined together;
- each translated choice is one string with the intended text;
- each second name is the intended one, and each first name equals the source;
- no string we wrote starts with `$`;
- every other value, key and command equals the source, in the same order.

The check reads with the same reader as the import, so a wrong idea about escapes would pass it. That is why A accepts
only two escapes, the tests compare exact bytes, and the gate uses real Lua.

Before writing, the entries read from `source/<name>.ast` must equal its stored JSON. If not, the build is refused as
stale, and the Patch page offers Extract again.

### E. Scripts from the older layout

Real Eroge Situation 2 has no `astver` line and keeps its text per language. It stays unsupported on purpose and still
ends in the `NO_TEXT` refusal, which no longer names VNTextPatch. VNTextPatch could also read messages from other games
of that older layout. We have no such game, so that is not carried over: these scripts give no entries, and the log says
why.

### F. What changes for projects

Nothing. No project holds `.ast` lines. A new import of Toshiue Kanojo 2 gets 125 more lines, from `toshi_19`.

## What still uses VNTextPatch afterwards

| Where | What for |
|---|---|
| `app/extracting.py`, four places in the agent's instructions, and one test | "Let an agent extract" is told to look at a Kirikiri `.scn` with it |
| `tests/engines/catsystem2/test_real_game.py` | second reader, on Windows and only when a real game is set in `local.env` |
| A stand-in file in `test_cxdec_extract.py`; sample messages in `test_patching.py` and `failures.test.ts` | nothing real |
| `tools/VNTextPatch/` (9.8 MB, 37 files) with its patches and licence; `tools/README.md`, `README.md`, `CHANGELOG.md` | |

`scn.insert` goes in this part, because nothing calls it afterwards. With it go its two tests in `test_scn.py`, and
the watch for the tool in two Kirikiri test fixtures and one test of `test_lua_adapter.py`. The tool's path (`VNTEXTPATCH`) moves into the CatSystem2 test, its
only user, which then calls `run_tool` directly. `to_psb` stays: `scn.write` uses it.

**Remove the tool? Yes (owner, 2026-12-26), as recommended here:**

- For: the app would never run it. FreeMote, the only part of the bundle limited to non-commercial use, goes with it.
- Against: it is the second reader our checks compare with, and the CatSystem2 test loses its comparison.
- Recommendation: remove it, as a separate commit after this part's field check, and delete its lines from the agent's
  instructions. The agent still checks how a `.scn` starts, and the import names each script it cannot read. The tool
  stays available in the git history and the owner's fork.

## Not in this part

- A Stop for a build. The 600-second wait for a hung tool disappears with the tool.
- **English second names in places other than the name box.** All of this is so today and goes into
  `docs/known-limits.md`. The Favourites screen looks up its icon by the shown name first. A game with
  `game_checknamefg` or `game_checknameblog` on finds the face by the second name, so English would lose it. A game with
  `mw_namemode="img"` draws the name from an image file. Neither test game sets one of these. The phone chat uses only
  the first name.
- **Rows in the phone chat.** Toshiue Kanojo 2 has three such messages. Our rows are longer than its bubble, so the game
  breaks them again, also inside a word.
- **A leading `$` in `scenario/*.lua`.** There a message is one string, so a translation that starts with `$` may not show
  at all. This was not checked, and this part does not change that writer. No line of `rearohx3-2` is translated yet, so
  nothing is broken today.
- **Save, Continue and Favourites lists.** The game joins the rows of a message there without a space (`talkto you`). It
  does so today too.
- **`{ }` outside the message box.** In names, the backlog, the chat and the lists, the game reads `{i}` or `{b}` as a
  style and drops some other braces. It does so today too.
- **Row width with brackets.** The wrapper counts `[…]` as no width, so a line with a long bracketed phrase gets a row
  that is too wide. Today such a line refuses the Build. The wrapper is shared with BGI, where this is a known limit, so
  it is written down and not changed here. The space in front of a `$` can also make a full row one character too wide.

## Order of work

1. In-game test before product code: done, see above.
2. Tests, then the module, then extraction and export, then texts and docs.
3. **Gate on Windows, on copies.** Old and new code give the same JSON for every script the old one reads. A build with
   test text in both games, started from saved translations and with the font tags in it, decodes in real Lua exactly as
   meant. It runs in temporary projects with their own config folder, because no project holds `.ast` lines. For a copy
   of `rearohx3-2`, old and new code give the same 32,156 entries and, with the same test text, the same written files.
4. **Field check on Aibeya 3, with the owner's OK:** Extract, Build, Install, a scene with a face and a two-name line,
   a row that starts with `"` and one with `$`, a line with `♥️`, the save list, then Uninstall.

## Tests

- Small invented scripts: each kind of string and key, `true`, one and two names, a font tag, ruby, a choice, a stub, the
  older layout, and nothing translated giving the same file back. Written scripts are compared with exact bytes.
- Each fault above: the last break kept, `[word]` kept as text, `\`, a space at the end, a `$` at the start of a text, of
  a second row, after a font tag, of a name and of a choice, a tab, a zero-width space, a translation that is only `《…》`.
- Refusals: everything A calls unreadable, a stale JSON, a control character in a text and in a name, and a read-back
  with a string that starts with `$`, a changed first name, a wrong choice, another line's text or a command in place of text.
- `render` in `tests/engines/artemis/helpers.py` writes an invented file that no real reader accepts. It must write the
  real layout, so most `.ast` tests change with it. `fake_artemis_vntextpatch.py` and the `set_names` tests go.
- The `scenario/*.lua` tests keep what they expect of `.lua`. Three change because they name the tool: two that count its
  calls and one that fails if it runs.
- The extraction job no longer asks for VNTextPatch before it starts. Its two tests for a missing tool change with it.

## Docs to change with it

`docs/known-limits.md` (names with `"` or `\`, the build with no Stop, Real Eroge Situation 2, and the limits under "Not in this part"),
`docs/architecture.md`, `tools/README.md` and `AGENTS.md`.

## Review

An Opus agent reviewed this twice on 2026-12-26 with its own reader, against the code, VNTextPatch's source, the games'
Lua, the copied scripts and the pictures of the in-game test. Both verdicts: approve with changes, and the numbers held.

- After the first: the check of choices, the accepted escapes, other `astver` values, a row that starts with `$`, the font
  tag's way into a script, second names outside the name box, the row width, and the test list.
- After the second: where the text rules run and how the check covers `$`, invisible characters, the save lists, braces,
  and what a plan would have had to guess.
