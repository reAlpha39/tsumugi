# AdvHD test fixtures

`scene_a.ws2` and `scene_b.ws2` are invented byte strings, not real game scripts. VNTextPatch's real AdvHD reader
parses bytecode, so a fake tool (`tests/fake_advhd_vntextpatch.py`) stands in for it and matches a script by its
bytes: each `*.ws2` here has its `*.json` beside it, written in exactly the shape the real tool produces
(`[{"name": ..., "message": ...}, ...]`, `name` absent for narration). The bytes are arbitrary and deliberately
not a valid script: what is under test is the adapter's handling of the pair, not the disassembler.
