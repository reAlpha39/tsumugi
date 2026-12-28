# Kirikiri: read an archive whose key is in the game's own exe

**Date:** 2026-12-28
**Status:** approved by the owner, 2026-12-28.
**Changes:** the order of "Extract with bundled tools" in `2026-12-26-garbro-mod-and-msg-tool-design.md`, for Kirikiri games.

## Intent and why

D.C.4 Fortunate Departures and D.C.4 Sweet Harmony use the older Wamsoft protection (`CxEncryption`): file names are
readable, contents are scrambled. No bundled tool opened Fortunate Departures, because each tool needs the game's key
data in a list. The game's exe holds that data itself, in a DLL packed with zlib after the text `internal module`. So our
own reader can take it from there, for any game packed the same way, without a list and without starting the game.

Of about 50 Kirikiri game folders on the owner's disk, these two have the record. `Hxv4` games do not.

## What it reads

In the unpacked DLL, `--data--PARAMS\0`, a u16 length (22), then:

| Bytes | Meaning |
|---|---|
| 8, 6, 3 | for each branch of the program builder (even, odd, prolog), the random value that picks it |
| 1 | the random generator: 0 is the plain one; the DLL also has a second one |
| u16, u16 | mask and offset: a file's key changes at `(checksum & mask) + offset` |

Then `TABLE\0`, a u16 length (4,096) and the control block, used as it is.

## Decisions

1. **`engines/kirikiri/cx.py`** finds the record (`find_key`) and decodes a file (`CxCipher.decode`). It runs no code from
   the exe: the program the DLL would generate is built as a small expression and evaluated.
2. **It is the first step of the chain for every Kirikiri game**, before GARbro. It starts no tool and copies nothing. A
   game without the record goes on to GARbro with no log line.
3. **Every script must match the checksum its archive stores.** One that does not, an archive that hides its names, an
   unsafe name or an unreadable archive fails the step, with the reason in the log, and the tools run as before.
4. **The second generator is refused**, with a log line: no game that uses it has been seen, so nothing could test it.
5. `xp3_reader.Xp3Entry` keeps the entry's checksum. Reading a plain archive does not change.

## Not in this part

Build and Install on such a game (a patch for D.C.4 is untested), pictures and voices, and a game whose hidden DLL has no
such record (Yomegami).

## Done when

- Tests for the record, the decoding, each reason to go on to the tools, and Stop.
- On the owner's PC both D.C.4 games give all their scripts through the chain step, each matching its checksum.
