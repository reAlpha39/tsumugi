# Bundled tools

Third-party Windows programs that open game archives and build or load patches. If one is missing, unpack the release zip
again.

| Tool | What it does here | License |
|---|---|---|
| [GARbro-Mod](https://github.com/crskycode/GARbro), a fork of [GARbro](https://github.com/morkt/GARbro) | Opens the archives of many games | MIT |
| [msg-tool](https://github.com/lifegpc/msg-tool), from [our fork](https://github.com/reAlpha39/msg-tool) | Opens archives GARbro-Mod could not | GPL-3.0 |
| Cxdec_Tools by bfloat16 | Opens protected Kirikiri Z archives (`Hxv4`) | MIT |
| [xp3-brute](https://github.com/xmoezzz/xp3-brute), from [our fork](https://github.com/reAlpha39/xp3-brute) | Last try: runs the game's own decryption in an emulator | GPL-2.0 |
| `KirikiriDescrambler` from [KirikiriTools](https://github.com/arcusmaximus/KirikiriTools) | Opens scrambled `.ks` files | MIT |
| `Xp3Pack` from KirikiriTools | Builds a Kirikiri patch | MIT |
| `version.dll` from KirikiriTools | Loads the patch in the game; also does Dump by playing | MIT |
| [KrkrPatch](https://github.com/crskycode/KrkrPatch) | Loads the patch in games that reject `version.dll` | GPL-3.0 |

## Which tool runs when

**Extract with bundled tools** tries them in this order and stops at the first one whose scripts pass the check. The tools
only read the game folder.

| Engine | Order |
|---|---|
| Kirikiri | Tsumugi's own reader for a game whose exe holds the archive key; then GARbro-Mod, msg-tool, Cxdec_Tools, xp3-brute |
| BGI, Artemis | GARbro-Mod, then msg-tool for an archive it could not read whole |
| Yu-ris, AdvHD, NScripter2, CatSystem2, Hibiki | Tsumugi's own reader; for an archive it cannot open, GARbro-Mod, then msg-tool |
| SiglusEngine, TyranoScript | none from this folder |

If msg-tool or xp3-brute is missing, the log says so and its step is skipped.

## Versions and license files

- **GARbro-Mod** `1.0.2.3`, commit `009c09de1ba67754d9aa8a580a7b2e21a1831cd6`. The author's files, without the parts Tsumugi
  does not need, and with one line added to `GARbro.Console.exe.config`. License: `GARbro/LICENSE-GARbro.txt`; its libraries:
  `GARbro/LICENSES-libraries.txt`.
- **msg-tool** `v0.4.0-alpha.3-tsumugi.1`. Our build; `msg-tool/CHANGES-TSUMUGI.md` lists our changes. License:
  `msg-tool/COPYING`; the parts inside it: `msg-tool/LICENSES.txt`.
- **Cxdec_Tools** commit `c25804340610`. Our build, with `rustc 1.97.1`. Its repository was gone from GitHub on
  2026-12-23. License: `Cxdec_Tools/LICENSE-Cxdec_Tools.txt`.
- **xp3-brute** `v0.3.7-tsumugi.1`. Our build; it includes [Unicorn](https://github.com/unicorn-engine/unicorn). License:
  `xp3-brute/COPYING`; the parts inside it: `xp3-brute/LICENSES.txt`.
- **KirikiriTools** [`1.7`](https://github.com/arcusmaximus/KirikiriTools/releases/tag/1.7). The author's files, unchanged.
  License: `LICENSE-KirikiriTools.txt`.
- **KrkrPatch** `v1.2`. The author's files, unchanged. License: `KrkrPatch/LICENSE-KrkrPatch.txt`; source:
  `KrkrPatch/KrkrPatch-1.2-source.zip`.

Check the files against `SHA256SUMS`, from the repository's main folder:

```
shasum -a 256 -c tools/SHA256SUMS
```

How we built each tool, why we changed it and what to test before an update:
[docs/bundled-tools.md](https://github.com/reAlpha39/tsumugi/blob/main/docs/bundled-tools.md).

## Files to attach to every release

The GPL asks for the source of the programs we changed, so the release workflow (`.github/workflows/release.yml`) puts
these two files beside the zip. After an update of one of the programs, change its link there and both checksums in
`packaging/sources.sha256`; the workflow stops when they do not match.

- `msg-tool-v0.4.0-alpha.3-tsumugi.1-source.tar.gz`, from [the msg-tool fork's release](https://github.com/reAlpha39/msg-tool/releases/tag/v0.4.0-alpha.3-tsumugi.1)
- `xp3brute-v0.3.7-tsumugi.1-source.tar.xz`, from [the xp3-brute fork's release](https://github.com/reAlpha39/xp3-brute/releases/tag/v0.3.7-tsumugi.1)

## Also in the release zip

- Python (PSF license) and the Python packages the backend uses, each with its license in `python\Lib\site-packages`.
- `Tsumugi.exe` and `python\TsumugiServer.exe` are ours, built from `packaging/host.rs`. They stand in for `pythonw.exe`
  and `python.exe`, which the zip leaves out.

## VNTranslationTools (not bundled any more)

Tsumugi's readers for BGI, AdvHD, Yu-ris, Artemis and Kirikiri `.scn` scripts follow `VNTextPatch` from
[VNTranslationTools](https://github.com/arcusmaximus/VNTranslationTools), so its MIT license stays here:
`LICENSE-VNTranslationTools.txt`. The program itself was removed on 2026-12-26.

To compare with it again, see `git show 22c4d84b:tools/README.md`, or build
[our fork](https://github.com/reAlpha39/VNTranslationTools). It includes FreeMote, which is for non-commercial use only.

# For developers

## Machine-local paths

Some backend tests read a real game. Tell them where it is in `local.env`, which git ignores:

```
cp local.env.example local.env
```

`local.env.example` explains each key. Two games in one key are split by `;`. Tsumugi itself never reads this file.

## Adding a BGI opcode

A new game may use an opcode our table lacks. The extraction log names the first one:

```
Could not read setup: Opcode 0x020D at 0x724 is not in the operand table
```

1. Unpack that script from the game's archive with GARbro. `dump/` holds only scripts that could be read.
2. Look for its operands. `--solve` suggests shapes, but a suggestion is not proof:

   ```
   python tools/bgi_opcodes.py <script or dump folder> [--solve]
   ```

3. Add the opcode and its operands to `backend/app/engines/bgi/opcodes_table.json`.
4. Restart the server and extract the game again.

## Adding an AdvHD opcode

The import log names the opcode in the same way. The game's program holds the shape of every opcode it runs, so ask it (this
cannot read a packed program):

```
python tools/ws2_opcodes.py path/to/AdvHD.exe
8D  ours: -  program: ?ssbbhs
```

1. Run it on every AdvHD game you have. All games share the table, so add a shape only when they agree.
2. Replace each `?` in the shape: write `a` if the number points at an instruction in every script that has it, else `i`.
3. Add the shape to the game's version in `backend/app/engines/advhd/opcodes_table.json`.
4. Restart the server and import the game again.

| Letter | Meaning |
|---|---|
| `b` | 1 byte |
| `h` | 2 bytes |
| `i` | 4-byte number |
| `a` | 4-byte address |
| `f` | float |
| `s` | string |
| `x*` | a 1-byte count, then that many `x` |

`8C`, `8D`, `8E`, `B5`, `B8`, `B9` and `BE` are left out on purpose: their shape differs between games.
