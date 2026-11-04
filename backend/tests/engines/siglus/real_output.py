"""Measured `siglus-ssu` 0.5.8 output, kept verbatim so the parsers are tested against what the tool really prints.

Taken on a copy of a real game's `Scene.pck` (Sana-chan): `-a` for the counts, `-a --payload ... --angou ...` for the
comparison, `-m --apply` for the applied count.
"""

COUNTS_OUTPUT = """\
==== Analyze ====
file: C:\\tmp\\Scene.pck
type: pck
sections: 4
const_profile: 2
key source try: 00112233
counts:
  inc_prop=356  inc_cmd=158
  scn_name=86  scn_data_index=86  scn_data_cnt=86
scene_names (preview): a01シーン０ a02シーン０
read_flags: 8433
read_flags_scenes: 48

==== Structure (ranges) ====
START       LAST        SIZE        ID         PAYLOAD     NAME
0x00000000  0x0000000F        16  -          -           header
0x00000010  0x000943FF      4210  inc_prop_list
"""

PAYLOAD_OUTPUT = """\
==== Compare ====
file1: C:\\tmp\\orig.pck
file2: C:\\tmp\\Scene.pck
type1: pck  size1=5719204 (0x005744A4)
type2: pck  size2=4843705 (0x004A4339)

Header differences:
  original_source_header_size: 614 -> 358

Section differences:
START1      LAST1       SIZE1       START2      LAST2       SIZE2       ID         PAYLOAD     NAME
0x00094417  0x00095488        4210  0x00094417  0x00095495        4223  -          text_only   a01シーン０
0x004A3D0E  0x004A4379        2862  -           -                    0  -          -           _000_btn_test.ss

scene_data payload: same=0 text_only=1 real_diff=0 unavailable=0 INCOMPLETE=0
"""

APPLY_OUTPUT = """\
key source try: 00112233
key source accepted: 00112233
textmap: applied 1 changes
textmap: a02.dat: no changes to apply
"""
