# TyranoScript: games whose archive carries file hashes

**Date:** 2026-12-25
**Status:** approved by the owner, 2026-12-25.
**Changes:** the Install section of `2026-12-25-tyranoscript-engine-design.md`, which refuses any changed script marked
`integrity`.

## Intent and why

The packer that makes `app.asar` has written a hash for every file, called `integrity`, since version 3.1.0
(September 2021). Install refuses to change a script that has one, because no such game had been tested. So a newer
TyranoScript game can be imported and translated in full, and then be refused at Install.

The hash does nothing in most games. Electron looks at it only when the game's maker turned a switch on inside the exe,
and that switch is off unless they do. Install should patch those games, and a game with the switch on should be refused
before anyone translates it.

## Checked on Windows, 2026-12-25

A small Electron 33.4.11 app, packed with Electron's own tools, was run on the owner's PC from a temporary folder. It
reads one script the two ways a game can: through `fs` and as a web request. "Changed" is an archive written by our
`asar.rewrite`, with the script's old hash left in or with a new one.

| Switch in the exe | Archive | Result |
|---|---|---|
| off | the packer's own | runs |
| off | changed, old hash | runs, shows our text |
| off | changed, new hash | runs, shows our text |
| on | the packer's own | runs |
| on | changed, old or new hash | stops at once, before any of the game's code: `Integrity check failed for asar archive` |
| on, and the exe's own hash corrected | changed, new hash | runs, shows our text |
| on, and the exe's own hash corrected | changed, old hash | stops when it reads the script |

- With the switch on, the exe holds a hash of the archive's whole table. Any patch changes the table, so new hashes for
  the scripts alone cannot help such a game.
- The switch is one character in the exe, after a fixed 32-byte text. The hash is a Windows resource, `INTEGRITY` /
  `ELECTRONASAR`, which `engines/pe.py` already reads. Reading both from a 189 MB exe takes 0.1 s.
- Our hash of a script equals the packer's own for the same bytes.
- The exe of 魔蟲ノ檻 (Electron 7.1.2) has no such switch.

From Electron's source and documentation: the switch is off in a stock Electron, and Windows checks it from Electron 30.

## Approaches

| | What it does | For | Against |
|---|---|---|---|
| **A. New hashes, and refuse a switched-on game (recommended)** | Install writes a correct hash for each changed script. Import and Install refuse a game whose exe checks the archive | Covers every game with the switch off. No game is translated and then refused. The game's exe is never touched | A game with the switch on cannot be translated |
| B. Leave the old hash, or drop it | Install stops refusing, and the entry keeps a wrong hash or none | A few lines less. It works today, because nothing reads the hash while the switch is off | The table is wrong or half marked, and C would need correct hashes anyway |
| C. A, and also correct the hash in the exe | Install changes 64 characters in the exe and keeps a backup | Covers every game; it worked in the test | A second big file to swap, back up and put back, and it breaks a signed exe. No game that needs it is known |

In A the new hash changes nothing for the player today. It keeps the table true for a few lines of code. C can be added
later without undoing A.

## Goals

- A game with hashes and the switch off can be built, installed and uninstalled like 魔蟲ノ檻.
- A game with the switch on is refused at the first import, with the reason.

**Not in this part:** changing the exe (C), and scripts marked `unpacked` or stored as links, which stay refused.

## What changes

**Install (`asar.py`).** A changed file whose entry has `integrity` gets a new one, as the packer writes it: `algorithm`
`SHA256`, `hash` of the whole file, `blockSize` 4,194,304, and `blocks`, one hash for each piece of that size. An empty
file has one block. Hashes are lowercase hex. A file whose entry had none gets none, `tsumugi.json` included, so a
patch for a game without hashes is byte for byte what it is today.

**The switch (new `electron.py`).** One function says whether a game folder's exe checks its archive. It looks at each
`*.exe` directly in the game folder, and says yes when both are true:

- after the text `dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX` come the version byte 1, a length byte of 5 or more, and `1` as the
  fifth character that follows;
- the exe has the `INTEGRITY` / `ELECTRONASAR` resource. With the switch on, Electron 30 or later does not start without
  it, so an exe that lacks it is an older one, which does not check on Windows.

An older Electron that has both is refused although it could be patched. A recent packer can make such an exe. The rule
errs on the safe side here, and `docs/known-limits.md` will say so.

An exe without the text, such as an uninstaller, says no. So does a folder with no exe.

**Import and Install.** Import asks before it reads any script, and fails with:

> this game's exe checks app.asar and would not start with a patched one, so Tsumugi cannot patch this game

Install asks the same before it writes anything, and refuses with the same text. This covers a project that was imported
before this change, and an exe that was replaced later. Detection does not ask, so New project still names the engine.

## Tests

- **Hashes:** a changed script's entry equals one written by the real packer (values kept from the test above); a file
  of more than 4 MiB has two blocks; an empty one has one; the marks of unchanged files stay as they were.
- **No hashes:** the archive of a game without them has the same bytes as before this change.
- **Still refused:** `unpacked` and links.
- **The switch:** made-up exes with it on, off, removed (`r`), too short a list, no resource, no text, and cut off.
- **Import and Install:** a switched-on game is refused by both with that text. The import leaves no `source.new`, and
  Install leaves the game folder as it was. The existing test that expects `integrity` to be refused is turned around.

## Field check

No game with these hashes is on the owner's PC, so there are two halves:

1. The Electron 33 test app again, dressed as a TyranoScript game so that Tsumugi detects it, in a temporary
   folder. With the switch off: import, Build, Install, run it and see our text, Uninstall, and the archive's hash is as
   before. With the switch on: the import is refused with the text above. Afterwards remove the temporary folder and
   the app's own profile folder in `%APPDATA%`.
2. 魔蟲ノ檻 with `TYRANOSCRIPT_REAL_GAME`: a build, install and uninstall as before.

The first newer TyranoScript game the owner gets is the real test. `docs/known-limits.md` says so until then.

## Docs to change

The limit in `docs/known-limits.md` about `integrity`, the Install section and test list of the engine spec, `AGENTS.md`
and the master plan, in one commit.
