# AdvHD test fixtures

`scene_a.ws2` and `scene_b.ws2` are invented byte strings, not real game scripts. VNTextPatch's real AdvHD reader
parses bytecode, so a fake tool (`tests/fake_advhd_vntextpatch.py`) stands in for it and matches a script by its
bytes: each `*.ws2` here has its `*.json` beside it, written in exactly the shape the real tool produces
(`[{"name": ..., "message": ...}, ...]`, `name` absent for narration). The bytes are arbitrary and deliberately
not a valid script: what is under test is the adapter's handling of the pair, not the disassembler.

The readers line the real tool prints (`AdvHdReaders: <file> used=<reader> accepted=<reader>,...`) is faked from a
`<name>.readers` file beside a fixture, the readers that reach its end, space separated, in canonical order (`cp932-1`
to `cp932-3`, `utf16-1` to `utf16-3`); with none a script is accepted by `cp932-3` only, as `scene_a` and `scene_b`
are. A reader returns `<name>.<reader>.json` when it exists, else `<name>.json`.

- `scene_c`: accepted by `cp932-1` and `cp932-3`, which disagree: `scene_c.cp932-1.json` has two entries, `scene_c.json`
  (the `cp932-3` read) three. The first reader reads less than a later one.
- `scene_d`: accepted by `utf16-2` only, a script no cp932 reader reads.
- `scene_g`: accepted by `cp932-1` and `utf16-1`, a script that never reads with `cp932-3`.
- `scene_e`: accepted by `utf16-1` only and holds no text (`[]`): a script that does not vote, and one the game's reader
  cannot read.
- `scene_h`: accepted by `cp932-1` and `cp932-3`, where the first reads more: `scene_h.cp932-1.json` has three entries,
  `scene_h.json` (the `cp932-3` read) two. A pinned re-read that finds fewer entries keeps the first read.
- `scene_i`: accepted by `utf16-1` and `utf16-2` only, so it shares no reader with `scene_c`.
- `scene_j`: accepted by `cp932-1` and `cp932-3`, where the later reader finds a message in the middle:
  `scene_j.cp932-1.json` has two entries (the first and last of the three in `scene_j.json`, the `cp932-3` read).
