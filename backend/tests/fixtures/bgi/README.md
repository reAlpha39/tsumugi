# BGI test fixtures

Two real scripts from Triple Pairing (`E:\OFFICELOVE\トリプルペアリング -Triple Pairing-`), cut from
`Archive\data01530.arc` (`nasuka_09`) and `Archive\data01520.arc` (`com08b_ins_01`) with the bundled GARbro console,
then read with `tools/VNTextPatch/VNTextPatch.exe extractlocal`.

| file | source entry | messages |
|---|---|---|
| `scene_a.bgi` | `nasuka_09` | 35 |
| `scene_b.bgi` | `com08b_ins_01` | 50 |

The `.json` beside each is exactly what `extractlocal` produced for it, so a test can assert the adapter's import
matches the real tool rather than a hand-written expectation.

These are real `BurikoCompiledScriptVer1.00` bytecode. Do not synthesise replacements: the format is a disassembled
instruction stream, and a hand-made file would exercise nothing.
