# AdvHD: accept the symbols a game's own script uses

Date: 2026-12-26. Status: approved by the owner 2026-12-26 after an opus review (see "Review"), and built. The owner's idea: let the import read which symbols the original script
uses, and adapt the check to that.

## Problem

QC and Build check every AdvHD line against Shift-JIS (`AdvhdAdapter.writes_cp932()` is always True). A line that fails
gets an `ENCODING` error and ships as Japanese.

- `tengoku-no-vinea` is a UTF-16 game and its own text holds `❤` in 895 lines. 701 English lines are refused, 699 for `❤`
  and 2 for `♥`. No other QC rule stops any of them.
- Auto-fix takes a drafted line whose QC is not clean, unless it already kept that line with the same text and issues
  (`select_autofix_lines`). So a run spends calls on these lines, and the only way to pass is to remove the heart.
- `eromanga` is a Shift-JIS game with its own heart in 653 lines, stored as `F8 9F` and read as the private character
  U+E63E. The check refuses it too. A model sees a character without a meaning, and the screens show an empty box.

Measured on the saved lines of all four games:

| Game | Reader | Own symbols the check refuses | English lines refused |
|---|---|---|---|
| `tengoku-no-vinea` | `utf16-3` | `❤`, 895 lines | 701 |
| `toriko` | `utf16-3` | none | 0 |
| `torikoifshirabe` | `cp932-3` | none | 0 |
| `eromanga` | `cp932-3` | U+E63E, 653 lines | 0 (77 lines translated) |

All these hearts are in spoken lines; no speaker name has one.

## Design

### A. The import stores the game's own symbols

- The AdvHD import collects every character of its message texts that `unstorable` refuses and returns them in
  `parser_keys` as `game_symbols`: one string, each character once, sorted. `parser_config` is part of the export digest,
  so the order must never change by itself.
- The key is written only when it is not empty, or when the project already has one. So `toriko` and `torikoifshirabe`
  keep their config, and their patches do not turn out of date. An import can only add or replace a key, so a set that
  became empty is stored as `""`.
- When the set changed, the import's `parser_note` names the symbols, beside the reader it already names.
- It is declared where `advhd_reader` is: the `ParserConfig` field, `_CHECKS`, `to_dict`, and `EXTRACTION_KEYS` in the
  frontend, so a Save in Settings keeps it.

### B. QC and Build accept them

- `exportable`, `unstorable`, `with_lookalikes` and `unencodable` (`engines/bgi/encoding.py`) take the symbols as an
  optional argument, empty by default. A character in it is stored as it is and never swapped.
- A new `EngineAdapter` method hands out the symbols from the stored config. It gives an empty string by default, and
  only AdvHD overrides it. `qc_env` puts the value in `QcEnv` beside `cp932`, and `_build` calls the same method, so QC and
  Build cannot differ. Reading the key directly would be wrong: a project pointed at another engine's game keeps its
  `parser_config`, and BGI's own check would then refuse the whole Build.
- They count for message text only. A speaker name keeps today's rule, because no speaker name in the four games holds one.
- `writes_cp932()` stays True, and the swaps `é` to `e` and `—` to `―` stay. A character is accepted only when the game's
  own text proves that its font draws it.

### C. Every heart becomes the game's heart

Models write `❤`, `♥` or `♡`, sometimes followed by the invisible U+FE0F. When `game_symbols` holds a heart, `exportable`
turns each heart that is not in it into the game's own (the first of `❤ ♥ ♡` it holds), and drops the U+FE0F after any
heart. The stored translation keeps what was written, as with `é`. Without a heart in `game_symbols` nothing is turned, and
the line is refused as today. The heart pattern moves from `engines/nscripter2/english.py` to `encoding.py`, which
`english.py` already imports from.

So the 2 `♥` lines of `tengoku-no-vinea` need no edit by hand.

### D. The private heart is shown as `❤`

For a Shift-JIS reader, the AdvHD import turns U+E63E into `❤` in the message text, and the export turns `❤` back into
U+E63E. This happens in `advhd/markup.py` (`to_plain`, `from_plain`), as an AdvHD constant. `_stage` and `_translated` pass
the reader down, which those functions do not get today. A UTF-16 script is left alone, because it can hold both characters.

- The owner saw this character drawn as a heart in `eromanga` on 2026-12-26. That is the only game it is proven in: a
  private character looks the way the font draws it. This goes into `known-limits.md`.
- `game_symbols` is collected after this step, so `eromanga` stores `❤`, and parts B and C work without a special case.
- `source_hash` stays over the raw script text, so a new import keeps every line and only refreshes the shown source.
- Prompts, screens and QC see a heart. The content guard sees it too, so with the guard on, Codex and agy no longer get
  prompts that hold one of these lines. `tengoku-no-vinea` works that way already, and most such prompts in `eromanga` are
  blocked today by other words.

### E. The import checks the affected lines again

The owner does not have to press Re-check QC. If that step were forgotten, Auto-fix could remove the hearts.

- `_apply` already compares each translated line before and after the import and runs QC again on those that changed. The
  comparison also gets what `unstorable` refuses in the translation: with the old symbols before, with the new ones
  after. It is worked out only when the set changed. This also covers a set that shrinks; without it, a line that looks
  clean would make the whole Build refuse.
- The new keys are stored after the old state is taken and before `apply_import` runs. Today they are stored after
  `_apply`, so every QC pass inside it would judge with the old symbols.
- Lines that name a person term are checked again on every import already (`resolve_speakers`). That does not change.

## Not chosen

- **Accept everything in a UTF-16 game.** The file can hold any character, but nothing shows that the font can draw it.
- **Read the glyphs from the font.** The font differs by game and by player setting. The game's own text is proof enough.
- **Collect the symbols from the database at each check.** No new import would be needed, but QC loads its settings for
  every chunk, and one pass over `tengoku-no-vinea` takes 0.16 s.
- **Leave part E out and press Re-check QC once.** Less code, but a forgotten click costs hearts.

## Not in this part

- Other engines. The same key could serve them, but no game needs it: a scan of all projects on 2026-12-26 found one refused
  character outside AdvHD and NScripter2 (a rare kanji in one line of `anemoi`), and NScripter2 has its own way for hearts.
- 194 lines of `tengoku-no-vinea` whose Japanese has a `❤` and whose English has none. They ship as they are.
- Row width: a heart counts as one character, as `○` does today. The game may draw it wider.

## Tests

- Import: the four symbol sets of the table; sorted; no key for a game without symbols; a key that became empty is
  stored as `""`; a kept line gets the new source text and stays the same line.
- `encoding.py`: a symbol in the set passes, one outside is refused; each heart, with and without U+FE0F, becomes the
  game's; without a heart in the set `❤` is refused; `é` and `—` are still swapped; a call without symbols gives what it
  gives today.
- QC and Build agree on the same text. A speaker name with a heart is still refused. A project that holds the key but is
  now another engine's gets no symbols.
- Export: `❤` in a Shift-JIS script is written as `F8 9F` and passes the read-back check; in a UTF-16 script it stays
  U+2764.
- Import re-check: a refused line turns clean; with a set that shrinks, a clean line turns into an error; an accepted line
  that names no person term and has no changed result is not touched.
- Frontend: Save keeps `game_symbols`.
- **Check on copies before the merge:** import and Build of all four games, old code against new. Every line kept, 701
  refused lines become 0, and the only other differences in the built archives are those 701 texts.

## Field check

1. The owner deploys. (Job 6 of `tengoku-no-vinea` was meant to stay stopped until step 2, but it had already ended, and its
   Auto-fix took the hearts out of all 701 lines. They have to be put back after step 2.) After step 2 an older checkout cannot
   read these two projects, because it does not know the key. To go back, remove `game_symbols` from their config first.
2. Import `tengoku-no-vinea` and `eromanga` again. Expect every line kept.
3. `tengoku-no-vinea`: Build, Install, and read two heart lines in the game, one of them in a nearly full row. Saves made
   with the old patch can load in the wrong place.
4. `eromanga`: a test line with a `❤`, Build, Install, read it, Uninstall, discard the line.

## Docs to change with it

`docs/known-limits.md` (three AdvHD lines: the cp932 check on UTF-16 games, the check on both encodings, and "English
cannot hold one"; and new, the private heart proven in one game only), `docs/architecture.md` if it describes the check, `AGENTS.md` (the `parser_config` keys, and the field
check line).

## Review

Opus review 2026-12-26, verdict approve with changes. Applied: part E rewritten around `_apply`'s own comparison, with the
keys stored first and a set that shrinks covered; the symbols handed out by the adapter, so another engine never sees them;
the reader passed down for part D, and its proof limited to one game; the way back to an older version; an empty set stored
as `""`; U+FE0F dropped after every heart; the heart pattern in `encoding.py`; Auto-fix described exactly; the symbols named in
the import's note. Not taken: leaving part E out. Checked by the reviewer: every number above; every line is kept by an import and
passes the export's stale check; every path that runs QC uses the project's own config; `❤` is written as `F8 9F` in
Shift-JIS and stays U+2764 in UTF-16, and both pass the read-back; a prototype of parts A to C takes 701 refused lines to 0 and
changes nothing in the other three games. Not checked: a Build from the real archives, and how the games draw an English
line with a heart. Both are in the checks above.
