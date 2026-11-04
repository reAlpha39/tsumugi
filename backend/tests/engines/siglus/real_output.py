"""Measured `siglus-ssu` 0.5.8 output, kept verbatim so the parsers are tested against what the tool really prints.

Captured on a real game (サヤガタリ, profile 0): `-a` for the counts, `-a --payload ORIG BUILT --angou ORIG` for the
comparison, `-m --apply` for the applied count. Trailing spaces are trimmed and the `key source` lines removed (the
tool prints the game's key on every call; `tool.scrub` strips them before anything reads the output). The counts block
is cut after the first two structure rows, which the parser never reaches; every other line is as the tool printed it.

These are fixtures, not a summary: an approximated table once let a build ship that could not read a real archive.
"""

COUNTS_OUTPUT = """\
==== Analyze ====
file: D:\\tmp\\sig2\\Scene.pck
type: pck
size: 2281492 bytes (0x0022D014)
mtime: 2026-11-04 16:42:29
sha256: 0c7be7aacbaf4e12cadf4b65bf738fee880e5d5ed3a2b561d323bcde674c8a1f

header:
  header_size=92
  scn_data_exe_angou_mod=1
  original_source_header_size=614
original_sources: 108 files
counts:
  inc_prop=0  inc_cmd=455
  scn_name=92  scn_data_index=92  scn_data_cnt=92
scene_names (preview): '00_シナリオフロー', '00_妖刀01_01', '00_妖刀01_02', '00_妖刀01_03', '00_妖刀02_01', '00_妖刀02_02', '00_妖刀02_03', '00_妖刀03_01' ...
inc_cmd_names (preview): '$$force_auto', '$$common_ed', '$$play_ed_bgm', '$$exists_g00', '$$reverse_flag', '$$strcode_to_num', '$$trim_str', '$$is_alphabet' ...
read_flags: 9391
read_flags_scenes: 26
top5_read_flags_scenes: 999_サンプルスクリプト(1839), 00_妖刀02_03(728), 00_妖刀06_02(616), 00_妖刀04_02(613), 00_妖刀03_03(536)

==== Structure (ranges) ====
SYM  START       LAST              SIZE  ID    NAME
---  ----------  ----------  ----------  ----  ----------------------------------------
  H  0x00000000  0x0000005B          92  -     pack_header
  C  0x0000005C  0x00000E93        3640  -     inc_cmd_list
"""

PAYLOAD_OUTPUT = """\
==== Compare ====
file1: C:\\tmp\\orig.pck
file2: C:\\tmp\\Scene.built.pck
type1: pck  size1=5719204 (0x005744A4)
type2: pck  size2=4843710 (0x0049E8BE)
sha256_1: 6de1b420adce585c64e7366a3db58c80b07c5955ba219ed7abee9bfe1673e3fa
sha256_2: d7a69f86f7885fd846865fc2de85417244735843f20a97d738a022bb6632e870

Header differences:
  original_source_header_size: 614 -> 358

Section differences:
START1      LAST1       SIZE1       START2      LAST2       SIZE2       ID         PAYLOAD     NAME
----------  ----------  ----------  ----------  ----------  ----------  ---------  ----------  ----------------------------------------
0x00005B4C  0x00006560        2581  0x00005B4C  0x00006572        2599  -          text_only   _000_btn_test
0x004A3D0E  0x004A4379        2862  -           -                    0  -          -           _000_btn_test.ss
0x004A437A  0x004AA2DB       58139  -           -                    0  0020/-     -           a01シーン０.ss

scene_data payload: same=0 text_only=1 real_diff=0 unavailable=0 INCOMPLETE=0
"""

# The build's `-m --apply` call, stdout and stderr merged as `tool.run_sync` reads them (`no changes to apply` goes to
# stderr, `applied N changes` to stdout, and the key lines between them are dropped as `tool.scrub` does). The tool
# prints one `applied` line per scene it changed, so two changed scenes give two lines that `parse_applied` sums.
APPLY_OUTPUT = """\
textmap: 00_妖刀01_01.dat: no changes to apply
textmap: 00_妖刀01_03.dat: no changes to apply
textmap: applied 1 changes
"""
