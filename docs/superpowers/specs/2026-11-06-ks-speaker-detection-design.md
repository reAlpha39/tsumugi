# Kirikiri `.ks`: detect the speaker and message-end conventions

**Date:** 2026-11-06
**Status:** built on branch `feat/ks-speaker-detection`, not merged; field check outstanding
**Test games:** `daunyasan` (ダウニャーさんと飼い主くん, `E:\OFFICELOVE\[v60462] Daunya-san to Kainushi-kun\ダウニャーさんと飼い主くん`,
not imported yet), `clayedpain`, `s-tran-c-xe`, `rearo` (control)

## Intent and why

The `.ks` parser reads a speaker only when the project's `parser_config` names the game's convention. The default
(`speaker_pattern` `^【(.+?)】`, no `speaker_tag`) fits games like `rearo` and nothing else, and nobody sets the
config by hand before the first import. So a `.ks` game with any other convention imports with **no speaker on any
line**. Every later stage then works blind: the prompts cannot say who speaks, characters are never resolved, and
gender and speaking style never reach the draft.

Measured on the owner's box (2026-11-06):

| Project | Messages | Read with a speaker today | Convention in the script | Messages it names |
|---|---|---|---|---|
| `daunyasan` | 8,888 | — (not imported) | `@Talk name=莉愛` before the text, `@Hitret id=N` after it | 8,886 |
| `clayedpain` | 6,017 | 0 | `[【澪】]「…」[pcms]`: the whole tag name is the speaker | 3,194 |
| `s-tran-c-xe` | 12,431 | 0 | `[【リリム】]"…"[pcms]`, same shape | 6,499 |
| `rearo` | 26,993 | 19,084 | `【花沙音】` as text on its own line (the default) | 19,084 |

The other engines (BGI, Yu-ris, Artemis, Siglus, AdvHD) and Kirikiri `.scn` get speakers from their bundled tools and
are out of scope; every project on them already has speakers.

The owner asked for this to be automatic: a new project should come in with speakers, and the two existing projects
should be able to gain them without losing work.

## Goals

1. **First import of a `.ks` project picks the convention by itself**, the same way it already decides
   `blank_line_ends_message`: it reads the scripts, picks a speaker convention and (where the defaults do not fit) a
   message-end command, saves them into `parser_config`, and says so in the import's `parser_note`.
2. **A `[【name】]` tag can be a speaker.** The parser gains a way to take the speaker from a tag's *name*.
3. **An existing `.ks` project can detect again** (Settings > Text box): the app shows what it would change and how
   many lines gain a speaker, the owner applies it, and the existing Import again re-reads the lines with every
   translation kept.

## Non-goals

- Engines other than Kirikiri `.ks`.
- Writing English speaker names into tag-form speakers (below). Name boxes in those games stay Japanese.
- `lovelet01`, whose import picked up a system script (`brows.ks`) instead of the story. A different problem.
- Changing message boundaries on a project that already has lines (only the first import may).

## Anti-goals

- A re-import that orphans translated lines because detection changed something. Detecting again on an existing
  project must leave every `source_hash` as it is.
- Overriding what the owner set. Detection writes a key only when the project's `parser_config` does not hold it.
- A game that no longer runs because the export renamed a macro or a character key.

## Decisions

### 1. Three speaker conventions, one picked per game

For every message region, look at the tags and commands between the previous message end and the first text, and
count, across all scripts:

| Convention | Matches | Saved as |
|---|---|---|
| Text pattern | the message text starts with `【…】` (today's default) | `speaker_pattern` (unchanged) |
| Tag attribute | a tag or `@` command with an attribute whose value `_translatable` accepts (`@Talk name=莉愛`) | `speaker_tag: "Talk.name"` |
| Tag name | a tag whose whole name matches `^【(.+?)】$` (`[【澪】]`) | `speaker_tag_pattern: "^【(.+?)】$"` (new key) |

Each tag-attribute pair (`Talk.name`, `messageFrame.type`, …) is its own candidate. A candidate is counted the way
`_parse` reads it: the last tag of that name before the text, and only when that tag's value is translatable.
To pass, a candidate must:

- name at least 20% of all messages and at least 50 messages;
- have at least 2 distinct names;
- look like a cast, not a per-line value: distinct names at most `max(50, 2%)` of the messages it names. A voice
  file or an image name is different on almost every line and fails this; a cast repeats (`daunyasan` has under 30
  names over 8,886 messages, `clayedpain` 5 over 3,194).

The winner is the passing candidate that names the most messages. When the text pattern already names 20% or more,
nothing is changed. When nothing passes, nothing is changed and the note says no speaker convention was found.

Why 20%, not a majority: narration has no speaker. In `clayedpain` and `s-tran-c-xe` the right convention names
53% and 52%; the next candidate in `daunyasan` (`messageFrame.type`) names a handful.

When more than one convention is configured, the parser takes the first that gives a speaker, in this order: text
pattern, `speaker_tag`, `speaker_tag_pattern`. Among several tags of the same convention before one text, the last
wins, as `speaker_tag` does today. (My call.)

The first import applies the winner without asking: the owner asked for it to be automatic. The import note and the
Detect speakers result say what was picked, and Settings > Text box can undo it.

### 2. Message-end command, first import only

Today the first import turns on `blank_line_ends_message` when fewer than 10% of text-bearing scripts hold one of the
`boundary_tags` (the check matches `[tag]` only, not `@cmd`). The new step runs **only when that test would turn the
blank-line fallback on**, so a game whose `[p]`, `[cm]` or `[er]` already split it is untouched (`clayedpain` and
`s-tran-c-xe` keep their 6,017 and 12,431 messages on a fresh import), and `[r]` can never be picked in a normal KAG
game.

A text run is a maximal stretch of text and newline tokens. The token that ends it is the next tag, `@` command or
label, skipping blank lines and comments. If one name ends at least 90% of the text runs and is not in
`tag_classes` (so not `r`, `l` or `p`), it is the game's message end: write `boundary_tags` = the defaults plus that
name, and `blank_line_ends_message: false` explicitly. Otherwise keep today's blank-line decision. (90% is my call: in
`daunyasan` `@Hitret` ends all but a few runs; a looser floor would merge the unmatched runs into the next message,
which the blank-line fallback would have split.)

This step runs before speaker detection, because the speaker counts depend on where messages end.

`daunyasan` needs this: `@Hitret` is the game's own "show this message" call. Splitting on blank lines gives 8,892
messages, 4 more than `@Hitret`, because in four places of `04_01`, `08_01` and `10_01` the blank lines do not match the
game's message ends.

### 3. Speakers read from tags are not written back (`speaker_tag_export`)

Export writes the English speaker over the speaker's span. For both tag conventions that changes what the game runs:

- `daunyasan`'s `talk` handler looks the character up by `name` (`NAME_TO_INDEX[name]`, built from
  `charData.csv`), so `name=Ria` loses that lookup.
- `[【澪】]` is a macro call. `[【Mio】]` calls a macro that does not exist.

So:
- A tag-name speaker has no `speaker_span`. Export never writes it.
- New key `speaker_tag_export: bool`, default `true`, so a `speaker_tag` an owner set by hand keeps exporting as it
  does today. Detection sets it to `false` whenever it sets `speaker_tag`.

The name box in these games stays Japanese (a known limit, as for Artemis `scenario/*.lua`). The speaker still does its
main job: prompts, characters and Triage.

`daunyasan`'s `talk` splits `name` on `/` (`name[0]` is the character, `name[1]` the shown name), so `莉愛/Ria` would
show English and keep the lookup. That is one game's convention. Not in this part; a later part can add it.

Built 2026-11-06: `speaker_tag_shown_after_slash: bool` (default `false`, written to the stored config only when `true`, not a speaker key for detection). With it on, the export writes a tag speaker as `<the value before its first />/<the English after the last / of the speaker's English name>` for every translated line, whatever `speaker_tag_export` says; with no English to show it leaves the tag as it is.

### 4. What "held" means, and what gates each decision

A key is held when it is present in the project's stored `parser_config`, whatever its value (`null` included: an
owner who saved a full config held it on purpose). Detection never writes a held key and never edits one
(`boundary_tags` held means no message-end step at all).

The first import is the gate (`first_import`, no lines yet). Inside it each decision checks only its own keys:

- message end: runs when neither `boundary_tags` nor `blank_line_ends_message` is held;
- speakers: run when none of `speaker_pattern`, `speaker_tag`, `speaker_tag_pattern` is held.

Today one condition gates the blank-line decision (`first_import and "blank_line_ends_message" not in config`); it
splits into these two.

`ImportResult` gains what the adapter decided (a dict of the keys to write), replacing the single `blank_lines`
field, and `api/projects.py` writes it after `_apply` as it writes `blank_lines` today. The parse in that same import
uses the decided config.

### 5. Detect again on an existing project: speakers only

A new route reads the project's staged `source/` scripts and returns a proposal without saving anything: the keys it
would set, the number of messages, and the number that would gain a speaker. It proposes only the three speaker keys
(`speaker_tag`, `speaker_tag_pattern`, `speaker_tag_export`), never `boundary_tags` or `blank_line_ends_message`.
It proposes nothing when the project already reads speakers for 20% or more of its messages, and nothing when any
of the speaker keys is held (it then says the speaker is set by hand).

Speaker tags sit outside a region's `raw` (the region starts at its first text token), so `source_hash` does not
change and Import again keeps every line by rule 1 of `importer.py`. Only `speaker_raw` changes. The route and the
apply path are refused for a `.scn` project and for engines other than Kirikiri.

Applying is the existing flow: the proposal is saved with the existing `PATCH` of `parser_config`, then the existing
Import again on Settings > Text box. The import's summary is the proof (`kept` = all lines, `orphaned` = 0).

### 6. Where it shows

Settings > Text box, beside the parser config editor: a **Detect speakers** button. It shows one line of result
("`[【…】]` tags name 3,194 of 6,017 messages; set `speaker_tag_pattern`") and an **Apply** button that writes the keys
into the editor and saves, after which the page's existing "Import again below" note appears (so `REGION_SETTINGS` in
`TextBoxPage.tsx` lists `speaker_tag_pattern` and `speaker_tag_export`). When nothing is found it says so in one line.
The button shows only for a Kirikiri project whose lines come from `.ks`; the route says whether it applies (the UI
only knows `engine`, and a `.scn` project is Kirikiri too). The owner's UI rules apply (no new colours, no icons
beyond Lucide, IBM Plex Sans).

The first import's note names what it picked. `parser_note` today is a constant sent only for the blank-line case and
read by no screen: it reaches the owner as a line in the extraction job's log (`extracting.py`), which is where a
first import of a `.ks` game usually happens. The note becomes built from what was decided; the job log stays its
only place on screen. (My call: the Detect speakers line covers an owner who wants to see it later.)

## Constraints

- Detection is pure Python over decoded script text: no tool call, no model call. It runs inside the import on the
  first import and inside the detect route, and must stay fast on 30,000-message games (one pass of the tokenizer per
  script).
- `ParserConfig` gains `speaker_tag_pattern: str | None = None` and `speaker_tag_export: bool = True`, each with a
  `_CHECKS` entry (`speaker_tag_pattern` uses the existing `_check_pattern`: compiles, at least one group, group 1 is
  the name). `to_dict` and `from_dict` round-trip them; the frontend types follow.
- `speaker_tag_export: false` is enforced inside `render_script` (it already receives the config): a `speaker_tag`
  speaker then gets no edit. A tag-name speaker has no `speaker_span`, and export already splices only where a span
  exists.
- Tests first for every rule: each convention picked from a fixture, the 20% / 50 / 2-names floors, an owner-set key
  never overwritten, the message-end command over the blank-line fallback, a re-import after Apply keeping every
  translation (`kept` = all, `orphaned` = 0), export leaving tag-name speakers and `speaker_tag_export: false`
  attributes untouched while still writing them when `true`.
- Thresholds are named constants beside the detector.

## Left to the builder

- Module layout (the existing `_has_text_line` / blank-line decision in `adapter.py` should move beside the new
  detector, not be duplicated).
- How the detector walks the tokens (it should reuse `tokenize` and the region rules in `_parse`, not a second
  parser).
- The route's path and response shape, and its gate (follow the import route's).
- The exact wording of the note and the one-line result.

## Field check (owner's Windows box)

1. **daunyasan**, after the XOR extraction fix (`afaaf21`): Extract with bundled tools. The first import picks `Hitret`
   and `Talk.name` with `speaker_tag_export: false`, about 8,888 messages, speakers 心の声, 莉愛, 広斗 and the rest;
   the note says what it picked.
2. **clayedpain**: Detect speakers proposes `speaker_tag_pattern`, about 3,194 of 6,017. Apply, Import again: 6,017
   kept, 0 orphaned, every existing translation still there, speakers on the Scripts page. Build, Install, launch:
   the game runs and the name box is Japanese. Uninstall.
3. **s-tran-c-xe**: Detect speakers proposes the same key, about 6,499 of 12,431. Apply and Import again, 0 orphaned.
4. **rearo**: Detect speakers says nothing to change.
5. **dc5** (`.scn`): no Detect speakers button.
6. Settings > Text box in Light and Dark at 896 and 1440 px.
